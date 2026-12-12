"""Bash executor activity — run shell commands / .sh scripts (spec 008).

The dynamic workflow routes requests whose executor id (first argument, spec 006
FR-2) is ``bash`` here instead of the LLM activity (spec 008 FR-1). Execution is
opt-in via ``SKILL_BASH_ENABLED`` (spec 008 FR-3); failures follow the
BusinessException / TechnicalException taxonomy (spec 008 FR-4).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import time
from typing import Any

from temporalio import activity
from temporalio.exceptions import ApplicationError

from workers.activities import described_activity

_BASH_EXECUTOR = "bash"
_TRUTHY = {"1", "true", "yes", "on"}
_DEFAULT_TIMEOUT_SECONDS = 240.0
# Below the bash dispatch start-to-close (1h, workers/workflows.py) so Temporal's
# timeout never fires first (spec 008 FR-6).
_MAX_TIMEOUT_SECONDS = 3300.0
_TAIL_CHARS = 2000

__all__ = ["execute_bash"]


def bash_enabled(env: dict[str, str] | None = None) -> bool:
    """spec 008 FR-3. Truthy ``SKILL_BASH_ENABLED`` enables shell execution."""
    source = os.environ if env is None else env
    return source.get("SKILL_BASH_ENABLED", "").strip().lower() in _TRUTHY


def _business(message: str) -> ApplicationError:
    return ApplicationError(message, type="BusinessException", non_retryable=True)


def _technical(message: str) -> ApplicationError:
    return ApplicationError(message, type="TechnicalException")


def _tail(text: str) -> str:
    text = text[-_TAIL_CHARS:]
    return text


def _validate(params: dict) -> tuple[list[str], float, str | None]:
    """spec 008 FR-2. Exactly one of ``command`` / ``script``, plus optional knobs."""
    has_command = "command" in params
    has_script = "script" in params
    if has_command == has_script:
        raise _business("bash request must carry exactly one of 'command' or 'script'")

    args = params.get("args", [])
    if not isinstance(args, list) or not all(isinstance(a, (str, int, float, bool)) for a in args):
        raise _business("bash 'args' must be a list of scalars")
    argv_tail = [str(a) for a in args]

    timeout_raw = params.get("timeout", _DEFAULT_TIMEOUT_SECONDS)
    if isinstance(timeout_raw, bool) or not isinstance(timeout_raw, (int, float)):
        raise _business("bash 'timeout' must be a number of seconds")
    timeout = min(float(timeout_raw), _MAX_TIMEOUT_SECONDS)
    if timeout <= 0:
        raise _business("bash 'timeout' must be positive")

    cwd = params.get("cwd")
    if cwd is not None:
        if not isinstance(cwd, str) or not cwd.strip():
            raise _business("bash 'cwd' must be a non-empty path string")
        cwd = os.path.expanduser(cwd)
        if not os.path.isdir(cwd):
            raise _business(f"bash 'cwd' does not exist: {cwd}")

    if has_command:
        command = params.get("command")
        if not isinstance(command, str) or not command.strip():
            raise _business("bash 'command' must be a non-empty string")
        return ["bash", "-c", command, *argv_tail], timeout, cwd

    script = params.get("script")
    if not isinstance(script, str) or not script.strip():
        raise _business("bash 'script' must be a non-empty path string")
    script_path = os.path.expanduser(script)
    if not os.path.isfile(script_path):
        raise _business(f"bash script not found: {script}")
    if os.access(script_path, os.X_OK):
        return [script_path, *argv_tail], timeout, cwd
    return ["bash", script_path, *argv_tail], timeout, cwd


def _event(logger: Any, event: str, **fields: Any) -> None:
    """One JSON object per line (spec 006 FR-7, spec 008 FR-7). Never payloads."""
    logger.info(json.dumps({"event": event, **fields}))


async def _run_process(argv: list[str], *, timeout: float, cwd: str | None) -> dict:
    info = activity.info()
    fields = {"executor": _BASH_EXECUTOR, "queue": info.task_queue, "workflow_id": info.workflow_id}
    logger = activity.logger
    _event(logger, "bash_attempt_started", **fields)
    started = time.monotonic()
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
    except Exception as exc:
        _event(logger, "bash_attempt_failed", classification="TechnicalException", **fields)
        raise _technical("bash failed to start the process") from exc

    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        # spec 008 FR-6: kill the whole process group (children included, e.g.
        # scripts that spawn whisper), without waiting on a wedged pipe reader.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(proc.wait(), timeout=5)
        _event(logger, "bash_attempt_failed", classification="TechnicalException", **fields)
        raise _technical(f"bash timed out after {timeout:g}s")

    duration = round(time.monotonic() - started, 3)
    exit_code = proc.returncode
    result = {
        "exit_code": exit_code,
        "stdout_tail": _tail(stdout.decode(errors="replace")),
        "stderr_tail": _tail(stderr.decode(errors="replace")),
        "duration_seconds": duration,
    }
    if exit_code != 0:
        # spec 008 FR-7: a short truncated stderr tail may surface for debugging.
        tail = result["stderr_tail"].strip()
        message = f"bash exited with code {exit_code}"
        if tail:
            message = f"{message}: {tail[-500:]}"
        _event(logger, "bash_attempt_failed", classification="BusinessException", **fields)
        raise _business(message)

    _event(logger, "bash_attempt_finished", exit_code=exit_code, duration_seconds=duration, **fields)
    return result


@described_activity(
    name="execute_bash",
    description="Run a shell command or executable .sh script (opt-in via SKILL_BASH_ENABLED)",
)
async def execute_bash(skill: str, params: dict) -> dict:
    """Execute a shell command / .sh script (spec 008 FR-1, FR-2, FR-4)."""
    if skill != _BASH_EXECUTOR:
        raise _business(f"execute_bash received unexpected executor {skill!r}")
    if not isinstance(params, dict):
        raise _business("bash params must be a JSON object")
    if not bash_enabled():
        # spec 008 FR-3: no process is spawned when the gate is off.
        raise _business("shell execution is disabled; set SKILL_BASH_ENABLED=true to enable it")

    argv, timeout, cwd = _validate(params)
    return await _run_process(argv, timeout=timeout, cwd=cwd)
