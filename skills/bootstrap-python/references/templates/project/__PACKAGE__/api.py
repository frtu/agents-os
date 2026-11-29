{{#API}}
"""HTTP surface (FastAPI). FastAPI generates the OpenAPI schema from the routes and their
pydantic models and serves the interactive docs:

    Swagger UI : /api           (docs_url; `/` redirects here)
    ReDoc      : /redoc
    OpenAPI    : /openapi.json
    Health     : /health

Add a route here (spec-first: its FR id in the docstring) and it shows up in Swagger.
Feature routes go in their own module, ``{{PACKAGE}}/<feature>_api.py`` (an ``APIRouter`` plus
``install(app)``), mounted below — see AGENTS.md, "Adding a feature's routes".
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from {{PACKAGE}} import __version__

SWAGGER_PATH = "/api"

app = FastAPI(
    title="{{TITLE}} API",
    version=__version__,
    description="{{DESCRIPTION}}",
    docs_url=SWAGGER_PATH,
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=[{"name": "ops", "description": "Liveness"}],
)

# Mount feature controllers here, e.g.:
#   from {{PACKAGE}} import orders_api
#   orders_api.install(app)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Open the base URL, land on Swagger."""
    return RedirectResponse(SWAGGER_PATH)


@app.get("/health", tags=["ops"], summary="Liveness probe")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
{{/API}}
