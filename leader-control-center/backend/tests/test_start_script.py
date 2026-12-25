"""backend/start.sh lifecycle: executable, --help/unknown option, uv/docker
prerequisites, and the docker compose stack it starts/stops with the app.

Offline: `docker` and `uv` are shims on PATH that record their calls, and
RUN_DIR points at a temp folder so a real run's pid/log is never touched."""
from __future__ import annotations

import os
import socket
import subprocess
import time
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
START = BACKEND / "start.sh"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def sandbox(tmp_path: Path) -> dict:
    """Shim bin dir (docker + uv), a compose stack folder, and a base env."""
    bin_dir, stack, run_dir = tmp_path / "bin", tmp_path / "stack", tmp_path / "run"
    for d in (bin_dir, stack, run_dir):
        d.mkdir()
    (stack / "docker-compose.yml").write_text("services: {}\n")
    calls, up = tmp_path / "docker-calls.log", tmp_path / "stack-up"

    docker = bin_dir / "docker"
    docker.write_text(
        "#!/bin/sh\n"
        f'echo "$PWD $*" >> "{calls}"\n'
        'case "$*" in\n'
        f'  *" up "*|*" up") touch "{up}" ;;\n'
        f'  *" down"*) rm -f "{up}" ;;\n'
        f'  *"ps --format"*) [ -f "{up}" ] && echo "running healthy" ;;\n'
        "esac\n"
        "exit 0\n"
    )
    uv = bin_dir / "uv"
    uv.write_text('#!/bin/sh\n[ "$1" = run ] && exec sleep 60\nexit 0\n')
    for shim in (docker, uv):
        shim.chmod(0o755)

    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "RUN_DIR": str(run_dir),
        "DOCKER_COMPOSE": str(stack),
        "DOCKER_PORTS": "",
        "DOCKER_READY_CMD": "",
        "DOCKER_UI_PORT": "",
        "PORT": str(_free_port()),
        "STOP_TIMEOUT": "2",
    }
    return {"env": env, "stack": stack, "calls": calls, "run_dir": run_dir, "bin": bin_dir}


def run(sandbox: dict, *args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(START), *args], cwd=BACKEND, capture_output=True, text=True,
        timeout=60, env={**sandbox["env"], **env},
    )


def docker_calls(sandbox: dict) -> list[str]:
    path: Path = sandbox["calls"]
    return path.read_text().splitlines() if path.exists() else []


def test_start_script_is_executable() -> None:
    assert START.is_file()
    assert os.access(START, os.X_OK)


def test_help_and_unknown_option(sandbox: dict) -> None:
    help_ = run(sandbox, "--help")
    assert help_.returncode == 0
    assert "--no-docker" in help_.stdout and "DOCKER_COMPOSE" in help_.stdout
    assert run(sandbox, "bogus").returncode == 2


def test_status_without_docker_reports_not_running(sandbox: dict) -> None:
    res = run(sandbox, "status", "--no-docker")
    assert res.returncode == 1
    assert "Backend not running" in res.stderr
    assert docker_calls(sandbox) == []


def test_missing_compose_file_fails_fast(sandbox: dict, tmp_path: Path) -> None:
    res = run(sandbox, "start", "--skip-sync", DOCKER_COMPOSE=str(tmp_path / "nope"))
    assert res.returncode == 2
    assert "docker compose file not found" in res.stderr


def test_missing_uv_fails_fast(sandbox: dict) -> None:
    (sandbox["bin"] / "uv").unlink()
    path = os.pathsep.join(
        p for p in sandbox["env"]["PATH"].split(os.pathsep)
        if not (Path(p) / "uv").exists()
    )
    res = run(sandbox, "start", "--no-docker", PATH=path)
    assert res.returncode == 2
    assert "uv not found" in res.stderr


def test_start_then_stop_brings_stack_up_and_down(sandbox: dict) -> None:
    started = run(sandbox, "start", "--skip-sync")
    assert started.returncode == 0, started.stderr
    pid_file = sandbox["run_dir"] / "backend.pid"
    assert pid_file.is_file()
    assert (sandbox["run_dir"] / "docker.started").is_file()

    # compose runs inside the stack folder, so the stack's own .env applies.
    ups = [c for c in docker_calls(sandbox) if " up -d" in c]
    assert ups and ups[0].startswith(f"{sandbox['stack']} compose -f docker-compose.yml")

    # A separate `stop` process still tears down the stack `start` brought up.
    stopped = run(sandbox, "stop")
    assert stopped.returncode == 0, stopped.stderr
    assert not pid_file.exists()
    assert any(c.endswith(" down") for c in docker_calls(sandbox))
    assert not (sandbox["run_dir"] / "docker.started").exists()


def test_restart_without_all_leaves_stack_alone(sandbox: dict) -> None:
    assert run(sandbox, "start", "--skip-sync").returncode == 0
    before = len(docker_calls(sandbox))
    try:
        res = run(sandbox, "restart", "--skip-sync")
        assert res.returncode == 0, res.stderr
        new = docker_calls(sandbox)[before:]
        assert not any(" up" in c or " down" in c for c in new)
    finally:
        run(sandbox, "stop", "--all")
        time.sleep(0.1)


def test_already_healthy_stack_is_reused_and_left_running(sandbox: dict) -> None:
    run(sandbox, "start", "--skip-sync")  # brings it up (marker written)
    run(sandbox, "stop", "--no-docker")   # app only; stack keeps running
    (sandbox["run_dir"] / "docker.started").unlink()  # as if started elsewhere

    res = run(sandbox, "start", "--skip-sync")
    assert "already running; reusing it" in res.stderr
    run(sandbox, "stop")
    assert not any(c.endswith(" down") for c in docker_calls(sandbox))


@pytest.mark.parametrize(("curl_exit", "expected"), [(0, "Health: ok"), (7, "Health: NOT answering")])
def test_status_probes_liveness_ac7(sandbox: dict, curl_exit: int, expected: str) -> None:
    # spec 003 AC-7: `status` reports the liveness probe; endpoints list both probes.
    curl = sandbox["bin"] / "curl"
    curl.write_text(f"#!/bin/sh\nexit {curl_exit}\n")
    curl.chmod(0o755)
    started = run(sandbox, "start", "--skip-sync", "--no-docker")
    try:
        assert started.returncode == 0, started.stderr
        assert "/health" in started.stderr and "/ready" in started.stderr
        status = run(sandbox, "status", "--no-docker")
        assert status.returncode == 0
        assert expected in status.stderr
    finally:
        run(sandbox, "stop", "--no-docker")


def test_non_loopback_host_warns(sandbox: dict) -> None:
    # spec 003 FR-7 (script side): exposing the API logs a no-auth warning.
    res = run(sandbox, "start", "--skip-sync", "--no-docker", "-h", "0.0.0.0")
    try:
        assert "NO authentication" in res.stderr
    finally:
        run(sandbox, "stop", "--no-docker")
