"""Entry point: `uv run scheduler` or `python -m app`.

Starts the HTTP service (uvicorn serving `app.api:app`) and prints the docs URLs:
Swagger UI at `/api`, ReDoc at `/redoc`, the OpenAPI schema at `/openapi.json`.

When ``SKILL_WORKER_ENABLED`` is set in ``.env`` / environment, delegates to the
`workers/` package to poll Temporal beside the API (spec 006 FR-6, spec 007 FR-1).
Otherwise nothing polls and the HTTP service behaves as before.

Environment (``./start.sh`` loads ``.env``; variables already set in the shell win):
    APP_HOST (default 127.0.0.1), APP_PORT (default 8000)
    SKILL_WORKER_ENABLED, SKILL_TASK_QUEUES, WORKERS_CONFIG, SKILL_LLM_*
"""

from __future__ import annotations

import asyncio
import os

import uvicorn

from app import __version__
from workers.config import task_queues, worker_enabled

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def base_url(host: str, port: int) -> str:
    """Browser-facing base URL: loopback and wildcard binds are shown as localhost."""
    display = "localhost" if host in ("127.0.0.1", "0.0.0.0", "::", "::1") else host
    return f"http://{display}:{port}"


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
        # spec 007 FR-1: activate the split `workers/` package only when configured.
        from workers.runner import serve_with_api

        asyncio.run(serve_with_api(host, port))
    else:
        uvicorn.run("app.api:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
