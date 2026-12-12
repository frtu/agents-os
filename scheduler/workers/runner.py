"""Temporal worker runner for both API-embedded and standalone agent-folder modes (spec 007 FR-1, FR-2, FR-6, FR-7)."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable, Mapping
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from workers.activities import (
    execute_skill,
    make_execute_skill_activity,
    make_named_activity,
    make_router_activity,
)
from workers.bash import execute_bash
from workers.config import (
    AgentFolder,
    WorkersConfig,
    load_agent_folder,
    load_workers_config,
    task_queues,
    worker_enabled,
)
from workers.workflows import RoutableSkillWorkflow, SkillWorkflow

logger = logging.getLogger("workers.runner")

__all__ = [
    "build_agent_worker_activities",
    "build_local_worker_components",
    "run_agent_worker",
    "serve_with_api",
    "task_queues",
    "worker_enabled",
]


def build_local_worker_components(
    config: WorkersConfig,
    *,
    router_skill_path: Path | None = None,
) -> tuple[list[type], list[Callable[..., Any]]]:
    """Return `(workflows, activities)` for the local scheduler worker (spec 007 FR-2, FR-6).

    - **Simple mode** (no remote folders configured): returns the exact spec-006
      `SkillWorkflow` + `execute_skill` with no `router` or extra activities.
    - **Remote-configured mode**: layers `router` activity + `RoutableSkillWorkflow`
      on top of the local `execute_skill` worker.
    """
    if config.is_simple_mode:
        return [SkillWorkflow], [execute_skill, execute_bash]  # spec 008 FR-1

    activities: list[Callable[..., Any]] = [
        make_execute_skill_activity(config.local, use_context=True),
        execute_bash,  # spec 008 FR-1
        make_router_activity(config, router_skill_path=router_skill_path),
    ]
    if config.local.name not in ("execute_skill", "router"):
        activities.append(make_named_activity(config.local, use_context=True))
    return [RoutableSkillWorkflow], activities


def build_agent_worker_activities(folder: AgentFolder) -> list[Callable[..., Any]]:
    """Return activities registered by a standalone agent-folder worker (spec 007 FR-4, FR-7)."""
    activities: list[Callable[..., Any]] = [
        make_execute_skill_activity(folder, use_context=True),
        execute_bash,  # spec 008 FR-1
    ]
    if folder.name not in ("execute_skill", "router"):
        activities.append(make_named_activity(folder, use_context=True))
    return activities


def _temporal_connection_settings(env: Mapping[str, str] | None = None) -> tuple[str, str]:
    """Read `TEMPORAL_ADDRESS` / `TEMPORAL_NAMESPACE` without requiring `app` imports."""
    source = os.environ if env is None else env
    address = (source.get("TEMPORAL_ADDRESS") or "").strip() or "localhost:7233"
    namespace = (source.get("TEMPORAL_NAMESPACE") or "").strip() or "default"
    return address, namespace


async def _connect_temporal(
    *,
    env: Mapping[str, str] | None = None,
    stop_check: Callable[[], bool] | None = None,
) -> Any | None:
    from temporalio.client import Client

    address, namespace = _temporal_connection_settings(env)
    while not (stop_check and stop_check()):
        try:
            return await asyncio.wait_for(
                Client.connect(address, namespace=namespace),
                timeout=5,
            )
        except asyncio.TimeoutError:
            logger.warning("Temporal connect timed out at %s; retrying", address)
        except Exception as exc:
            logger.warning("Temporal connect failed at %s (%s); retrying", address, exc)
        await asyncio.sleep(1)
    return None


async def serve_with_api(
    host: str,
    port: int,
    *,
    local_dir: Path | None = None,
    config_path: Path | None = None,
) -> None:
    """Run the HTTP API plus local Temporal worker(s) (spec 006 FR-6, spec 007 FR-1, FR-2, FR-6).

    The API starts even when Temporal is down: connect is retried in the background
    until the server is asked to stop. A missing LLM URL does not block startup;
    that run fails later as a business error.
    """
    import uvicorn
    from temporalio.worker import Worker

    config = load_workers_config(local_dir=local_dir, config_path=config_path)
    workflows, activities = build_local_worker_components(config)

    server = uvicorn.Server(uvicorn.Config("app.api:app", host=host, port=port, log_level="info"))
    serve_task = asyncio.create_task(server.serve())
    try:
        client = await _connect_temporal(
            stop_check=lambda: server.should_exit or serve_task.done(),
        )
        if serve_task.done():
            await serve_task
            return
        if client is None or server.should_exit:
            return
        mode_desc = (
            "simple mode"
            if config.is_simple_mode
            else f"router mode ({len(config.remotes)} remote agent(s) discovered)"
        )
        async with AsyncExitStack() as stack:
            for queue in config.local.task_queues:
                logger.info("skill worker polling %s (%s)", queue, mode_desc)
                await stack.enter_async_context(
                    Worker(
                        client,
                        task_queue=queue,
                        workflows=workflows,
                        activities=activities,
                    )
                )
            await serve_task
    finally:
        server.should_exit = True
        if not serve_task.done():
            await serve_task


async def run_agent_worker(
    folder_path: Path | str,
    *,
    mode: str = "activity",
    config_path: Path | str | None = None,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Run a standalone Temporal worker for any agent folder (spec 007 FR-7).

    - ``mode="activity"`` (default): runs an activity-only worker polling the
      folder's resolved task queue(s) (`.env` override else local/process env).
    - ``mode="full"``: runs both workflows and activities using `WorkersConfig`.
    """
    from temporalio.worker import Worker

    if mode not in ("activity", "full"):
        raise ValueError(f"Unsupported worker mode {mode!r}; expected 'activity' or 'full'")

    target = Path(folder_path).expanduser().resolve()
    if mode == "full":
        config = load_workers_config(local_dir=target, config_path=config_path)
        workflows, activities = build_local_worker_components(config)
        queues = config.local.task_queues
        merged_env = {**os.environ, **config.local.env_overrides}
    else:
        folder = load_agent_folder(target, local_env=os.environ, is_local=False)
        workflows = []
        activities = build_agent_worker_activities(folder)
        queues = folder.task_queues
        merged_env = {**os.environ, **folder.env_overrides}

    stop = stop_event or asyncio.Event()
    client = await _connect_temporal(env=merged_env, stop_check=stop.is_set)
    if client is None or stop.is_set():
        return

    async with AsyncExitStack() as stack:
        for queue in queues:
            logger.info("agent worker (%s) polling %s for %s", mode, queue, target.name)
            await stack.enter_async_context(
                Worker(
                    client,
                    task_queue=queue,
                    workflows=workflows,
                    activities=activities,
                )
            )
        await stop.wait()
