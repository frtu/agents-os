"""Entry point: `uv run scheduler` or `python -m app`.

Starts the HTTP service (uvicorn serving `app.api:app`) and prints the docs URLs:
Swagger UI at `/api`, ReDoc at `/redoc`, the OpenAPI schema at `/openapi.json`.

Environment (`./start.sh` loads `.env`; variables already set in the shell win):
    APP_HOST (default 127.0.0.1), APP_PORT (default 8000)
"""

from __future__ import annotations

import os

import uvicorn

from app import __version__

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def base_url(host: str, port: int) -> str:
    """Browser-facing base URL: loopback and wildcard binds are shown as localhost."""
    display = "localhost" if host in ("127.0.0.1", "0.0.0.0", "::", "::1") else host
    return f"http://{display}:{port}"


def banner(base: str) -> str:
    return (
        "\n"
        f"  Scheduler {__version__} — local service\n"
        f"  Swagger UI : {base}/api\n"
        f"  ReDoc      : {base}/redoc\n"
        f"  OpenAPI    : {base}/openapi.json\n"
        f"  Health     : {base}/health\n"
        "\n"
        "  Press Ctrl+C to stop.\n"
    )


def main() -> None:
    host = os.getenv("APP_HOST", DEFAULT_HOST)
    port = int(os.getenv("APP_PORT", str(DEFAULT_PORT)))
    print(banner(base_url(host, port)), flush=True)
    uvicorn.run("app.api:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
