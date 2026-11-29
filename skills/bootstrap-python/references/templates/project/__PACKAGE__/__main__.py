{{^API}}
"""Entry point: `uv run {{PROJECT_NAME}}` or `python -m {{PACKAGE}}`."""
{{/API}}
{{#API}}
"""Entry point: `uv run {{PROJECT_NAME}}` or `python -m {{PACKAGE}}`.

Starts the HTTP service (uvicorn serving `{{PACKAGE}}.api:app`) and prints the docs URLs:
Swagger UI at `/api`, ReDoc at `/redoc`, the OpenAPI schema at `/openapi.json`.

Environment (`./start.sh` loads `.env`; variables already set in the shell win):
    APP_HOST (default 127.0.0.1), APP_PORT (default {{PORT}})
"""
{{/API}}

{{#API}}
from __future__ import annotations

import os

import uvicorn

{{/API}}
from {{PACKAGE}} import __version__
{{#API}}

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = {{PORT}}


def base_url(host: str, port: int) -> str:
    """Browser-facing base URL: loopback and wildcard binds are shown as localhost."""
    display = "localhost" if host in ("127.0.0.1", "0.0.0.0", "::", "::1") else host
    return f"http://{display}:{port}"


def banner(base: str) -> str:
    return (
        "\n"
        f"  {{TITLE}} {__version__} — local service\n"
        f"  Swagger UI : {base}/api\n"
        f"  ReDoc      : {base}/redoc\n"
        f"  OpenAPI    : {base}/openapi.json\n"
        f"  Health     : {base}/health\n"
        "\n"
        "  Press Ctrl+C to stop.\n"
    )
{{/API}}


def main() -> None:
{{^API}}
    print(f"{{PROJECT_NAME}} {__version__}")
{{/API}}
{{#API}}
    host = os.getenv("APP_HOST", DEFAULT_HOST)
    port = int(os.getenv("APP_PORT", str(DEFAULT_PORT)))
    print(banner(base_url(host, port)), flush=True)
    uvicorn.run("{{PACKAGE}}.api:app", host=host, port=port, log_level="info")
{{/API}}


if __name__ == "__main__":
    main()
