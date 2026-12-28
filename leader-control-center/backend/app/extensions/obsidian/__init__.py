"""Obsidian extension (spec 009): the planning API on a workspace of notes, by
delegation to the `project-management` skill, without modifying the core.

    from app.main import create_app
    from app.extensions.obsidian import install
    app = install(create_app())        # or run app.extensions.obsidian.main:app

`install(app)`:
1. mounts the /obsidian routes; the core routes stay (same wire models);
2. makes `?workspace=` (a core parameter, spec 011) name a notes folder first;
3. maps NotAvailableError to 501 and SkillError to 502 (P9);
4. wraps the core lifespan: the core ControlCenter, once built, is extended into
   an `ObsidianControlCenter` and swapped into app.state.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

API_PREFIX = "/api/v1"
log = logging.getLogger("uvicorn.error")


def install(app: FastAPI, combine: Callable | None = None) -> FastAPI:
    """`combine(current, notes)`: the control center to serve instead of the notes
    alone (used by app.extensions.together)."""
    from app.extensions.obsidian.router import router
    from app.extensions.obsidian.skill import NotAvailableError, SkillError

    app.include_router(router, prefix=API_PREFIX)
    # Alone, this extension keeps all planning in notes (spec 012 FR-6).
    app.state.storages = {"core", "obsidian"} if combine else {"obsidian"}
    _map_error(app, NotAvailableError, 501, "Not Available")
    _map_error(app, SkillError, 502, "Bad Gateway")

    core_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: FastAPI):
        async with core_lifespan(a) as state:
            start(a, combine)
            yield state

    app.router.lifespan_context = lifespan
    return app


def _map_error(app: FastAPI, error: type[Exception], status: int, title: str) -> None:
    async def handler(request: Request, exc) -> JSONResponse:
        return JSONResponse(status_code=status, media_type="application/problem+json", content={
            "type": "about:blank", "title": title, "status": status,
            "detail": exc.message, "instance": str(request.url.path)})

    app.add_exception_handler(error, handler)


def start(app: FastAPI, combine: Callable | None = None) -> None:
    """Extend the running core ControlCenter. An invalid setting raises
    ObsidianConfigError, failing startup (FR-1)."""
    from app.config import storage_setting
    from app.extensions.obsidian.config import ObsidianConfig, ObsidianConfigError
    from app.extensions.obsidian.control_center import ObsidianControlCenter
    from app.extensions.obsidian.planning import ObsidianPlanning

    config = ObsidianConfig.from_env()
    if storage_setting() == "obsidian" and (config.missing() or not config.workspace):
        raise ObsidianConfigError("LCC_STORAGE=obsidian needs OBSIDIAN_WORKSPACES_PATH and "
                                  "OBSIDIAN_WORKSPACE_DEFAULT")
    current = app.state.control_center
    notes = ObsidianControlCenter.extend(current, ObsidianPlanning(config))
    app.state.control_center = combine(current, notes) if combine else notes
    if config.workspaces_path:
        log.info("Obsidian extension: %d workspaces, default %s",
                 len(config.workspaces()), config.workspace or "(none)")
    else:
        log.info("Obsidian extension loaded; OBSIDIAN_WORKSPACES_PATH unset, planning calls "
                 "will be refused")
