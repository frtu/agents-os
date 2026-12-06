"""Entry point: `uv run scheduler` or `python -m app`.

Starts the HTTP service (uvicorn serving `app.api:app`) and prints the docs URLs:
Swagger UI at `/api`, ReDoc at `/redoc`, the OpenAPI schema at `/openapi.json`.

When ``SKILL_WORKER_ENABLED`` is set, a skill worker polls Temporal beside the API
(spec 006 FR-6). Otherwise nothing polls and the HTTP service behaves as before.

Environment (``./start.sh`` loads ``.env``; variables already set in the shell win):
    APP_HOST (default 127.0.0.1), APP_PORT (default 8000)
    SKILL_WORKER_ENABLED, SKILL_TASK_QUEUES, SKILL_LLM_*  (spec 006; worker is off unless enabled)
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Mapping

import uvicorn

from app import __version__

logger = logging.getLogger("app.skill_worker")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
_TRUTHY = {"1", "true", "yes", "on"}


def base_url(host: str, port: int) -> str:
    """Browser-facing base URL: loopback and wildcard binds are shown as localhost."""
    display = "localhost" if host in ("127.0.0.1", "0.0.0.0", "::", "::1") else host
    return f"http://{display}:{port}"


def worker_enabled(env: Mapping[str, str] | None = None) -> bool:
    """spec 006 FR-6. Unset, empty, and false/0/no leave the worker off."""
    source = os.environ if env is None else env
    return source.get("SKILL_WORKER_ENABLED", "").strip().lower() in _TRUTHY


def task_queues(env: Mapping[str, str] | None = None) -> list[str]:
    """``SKILL_TASK_QUEUES`` as a comma-separated list. Default is ``skills``."""
    source = os.environ if env is None else env
    raw = source.get("SKILL_TASK_QUEUES", "skills")
    queues: list[str] = []
    for part in raw.split(","):
        name = part.strip()
        if name and name not in queues:
            queues.append(name)
    return queues or ["skills"]


def banner(base: str, *, queues: list[str] | None = None) -> str:
    worker = f"  Skill worker: polling {', '.join(queues)}\n" if queues else ""
    return (
        "\n"
        f"  Scheduler {__version__} — local service\n"
        f"  Swagger UI : {base}/api\n"
        f"  ReDoc      : {base}/redoc\n"
        f"  OpenAPI    : {base}/openapi.json\n"
        f"  Health     : {base}/health\n"
        f"{worker}"
        "\n"
        "  Press Ctrl+C to stop.\n"
    )


def main() -> None:
    host = os.getenv("APP_HOST", DEFAULT_HOST)
    port = int(os.getenv("APP_PORT", str(DEFAULT_PORT)))
    enabled = worker_enabled()
    print(banner(base_url(host, port), queues=task_queues() if enabled else None), flush=True)
    if enabled:
        asyncio.run(serve_with_worker(host, port))
    else:
        uvicorn.run("app.api:app", host=host, port=port, log_level="info")


async def serve_with_worker(host: str, port: int) -> None:
    """HTTP API plus one Temporal worker per skill queue (spec 006 FR-6).

    The API starts even when Temporal is down: connect is retried in the background
    until the server is asked to stop. A missing LLM URL does not block startup;
    that run fails later as a business error.
    """
    from contextlib import AsyncExitStack

    from temporalio.worker import Worker

    from app.skill_workflow import SkillWorkflow, execute_skill

    server = uvicorn.Server(uvicorn.Config("app.api:app", host=host, port=port, log_level="info"))
    serve_task = asyncio.create_task(server.serve())
    try:
        client = await _connect_temporal(server, serve_task)
        if serve_task.done():
            await serve_task
            return
        if client is None or server.should_exit:
            return
        async with AsyncExitStack() as stack:
            for queue in task_queues():
                logger.info("skill worker polling %s", queue)
                await stack.enter_async_context(
                    Worker(
                        client,
                        task_queue=queue,
                        workflows=[SkillWorkflow],
                        activities=[execute_skill],
                    )
                )
            await serve_task
    finally:
        server.should_exit = True
        if not serve_task.done():
            await serve_task


async def _connect_temporal(server: uvicorn.Server, serve_task: asyncio.Task) -> object | None:
    from temporalio.client import Client

    from app.temporal_schedule_client import TemporalSettings

    settings = TemporalSettings.from_env()
    while not server.should_exit and not serve_task.done():
        try:
            return await asyncio.wait_for(
                Client.connect(settings.address, namespace=settings.namespace),
                timeout=5,
            )
        except asyncio.TimeoutError:
            logger.warning("Temporal connect timed out at %s; retrying", settings.address)
        except Exception as exc:
            logger.warning("Temporal connect failed at %s (%s); retrying", settings.address, exc)
        await asyncio.sleep(1)
    return None


if __name__ == "__main__":
    main()
