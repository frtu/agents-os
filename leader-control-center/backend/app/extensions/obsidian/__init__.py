"""Obsidian extension (spec 009): the planning API on a workspace of notes, by
delegation to the `project-management` skill, without modifying the core.

    from app.main import create_app
    from app.extensions.obsidian import install
    app = install(create_app())        # or run app.extensions.obsidian.main:app

`install(app)`:
1. mounts the /obsidian routes; the core routes stay (same wire models);
2. overrides the `get_control_center` dependency, so every route accepts an
   optional `?workspace=`;
3. maps NotAvailableError to 501 and SkillError to 502 (P9);
4. wraps the core lifespan: the core ControlCenter, once built, is extended into
   an `ObsidianControlCenter` and swapped into app.state.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

API_PREFIX = "/api/v1"
log = logging.getLogger("uvicorn.error")


def install(app: FastAPI) -> FastAPI:
    from app.api.deps import get_control_center
    from app.extensions.obsidian.router import router, workspace_control_center
    from app.extensions.obsidian.skill import NotAvailableError, SkillError

    app.include_router(router, prefix=API_PREFIX)
    app.dependency_overrides[get_control_center] = workspace_control_center
    _map_error(app, NotAvailableError, 501, "Not Available")
    _map_error(app, SkillError, 502, "Bad Gateway")

    core_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: FastAPI):
        async with core_lifespan(a) as state:
            start(a)
            yield state

    app.router.lifespan_context = lifespan
    return app


def _map_error(app: FastAPI, error: type[Exception], status: int, title: str) -> None:
    async def handler(request: Request, exc) -> JSONResponse:
        return JSONResponse(status_code=status, media_type="application/problem+json", content={
            "type": "about:blank", "title": title, "status": status,
            "detail": exc.message, "instance": str(request.url.path)})

    app.add_exception_handler(error, handler)


def start(app: FastAPI) -> None:
    """Extend the running core ControlCenter. An invalid setting raises
    ObsidianConfigError, failing startup (FR-1)."""
    from app.extensions.obsidian.config import ObsidianConfig
    from app.extensions.obsidian.control_center import ObsidianControlCenter
    from app.extensions.obsidian.planning import ObsidianPlanning

    config = ObsidianConfig.from_env()
    app.state.control_center = ObsidianControlCenter.extend(
        app.state.control_center, ObsidianPlanning(config))
    if config.workspaces_path:
        log.info("Obsidian extension: %d workspaces, default %s",
                 len(config.workspaces()), config.workspace or "(none)")
    else:
        log.info("Obsidian extension loaded; OBSIDIAN_WORKSPACES_PATH unset, planning calls "
                 "will be refused")
