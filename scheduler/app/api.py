"""HTTP surface (FastAPI). FastAPI generates the OpenAPI schema from the routes and their
pydantic models and serves the interactive docs:

    Swagger UI : /api           (docs_url; `/` redirects here)
    ReDoc      : /redoc
    OpenAPI    : /openapi.json
    Health     : /health

Add a route here (spec-first: its FR id in the docstring) and it shows up in Swagger.
Schedule routes (spec 004) live in ``app/schedule_api.py`` and are mounted by ``install``.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app import __version__, schedule_api

SWAGGER_PATH = "/api"

app = FastAPI(
    title="Scheduler API",
    version=__version__,
    description=(
        "Manage Temporal Schedules: create calendar-style recurrences, modify, toggle, run now, "
        "soft delete / restore and read executions. Temporal: `TEMPORAL_ADDRESS` "
        "(default `localhost:7233`)."
    ),
    openapi_tags=[
        {"name": "schedules", "description": "Read, create and modify schedules (spec 004 FR-2..4)"},
        {"name": "lifecycle", "description": "Activate / deactivate / run now (FR-5, FR-6)"},
        {"name": "soft delete", "description": "Soft delete → `DELETED-<id>`, restore (FR-7)"},
        {"name": "executions", "description": "Recent runs and upcoming runs (FR-8)"},
        {"name": "ops", "description": "Liveness"},
    ],
    docs_url=SWAGGER_PATH,
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


schedule_api.install(app)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Open the base URL, land on Swagger."""
    return RedirectResponse(SWAGGER_PATH)


@app.get("/health", tags=["ops"], summary="Liveness probe")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
