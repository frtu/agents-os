"""Jira extension (spec 005): links and bidirectional sync (assignee included,
a core field since spec 006), added on
top of the core without modifying it.

    from app.main import create_app
    from app.extensions.jira import install
    app = install(create_app())        # or run app.extensions.jira.main:app

`install(app)`:
1. replaces the core planning routes whose wire shape grows (same path +
   method) with the extension's subclassed models, and mounts the /jira routes;
2. wraps the core lifespan: once the core ControlCenter is built, it is
   extended into a `JiraControlCenter` (same store, engine and services) backed
   by the extension's own `ext_jira` table, and swapped into app.state;
3. maps an unreachable Jira to 502 (P9).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

API_PREFIX = "/api/v1"
log = logging.getLogger("uvicorn.error")


def install(app: FastAPI) -> FastAPI:
    from app.extensions.jira.router import jira_router, planning_router
    from app.extensions.jira.sync import UpstreamError

    replaced = {
        (API_PREFIX + route.path, method)
        for route in planning_router.routes for method in route.methods
    }
    _drop_core_routes(app, replaced)
    _mount_before_catch_alls(app, planning_router)
    _mount_before_catch_alls(app, jira_router)
    app.openapi_schema = None

    async def upstream_handler(request: Request, exc: UpstreamError) -> JSONResponse:
        return JSONResponse(status_code=502, media_type="application/problem+json", content={
            "type": "about:blank", "title": "Bad Gateway", "status": 502,
            "detail": exc.message, "instance": str(request.url.path)})

    app.add_exception_handler(UpstreamError, upstream_handler)

    core_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: FastAPI):
        async with core_lifespan(a) as state:
            sidecar = start(a)
            try:
                yield state
            finally:
                sidecar.close()
                port = a.state.control_center.jira_sync.port
                if hasattr(port, "close"):
                    port.close()

    app.router.lifespan_context = lifespan
    return app


def _drop_core_routes(app: FastAPI, replaced: set[tuple[str, str]]) -> None:
    """Remove the replaced core routes from *this app's* route list only. The
    core's module-level routers are never mutated: a core router that holds a
    replaced route is swapped, in this app, for a filtered copy holding the same
    route objects (FastAPI >= 0.140 keeps included routers as lazy wrappers;
    older versions flatten them into APIRoute objects, handled too)."""
    from fastapi import APIRouter

    def hit(path: str, methods) -> bool:
        return any((path, m) in replaced for m in methods or ())

    routes = app.router.routes
    for index in range(len(routes) - 1, -1, -1):
        route = routes[index]
        if isinstance(route, APIRoute):
            if hit(route.path, route.methods):
                del routes[index]
            continue
        original = getattr(route, "original_router", None)
        if original is None:
            continue
        prefix = getattr(getattr(route, "include_context", None), "prefix", API_PREFIX)
        keep = [r for r in original.routes
                if not (isinstance(r, APIRoute) and hit(prefix + r.path, r.methods))]
        if len(keep) == len(original.routes):
            continue
        copy = APIRouter(tags=list(original.tags))
        copy.routes.extend(keep)
        app.include_router(copy, prefix=prefix)
        routes[index] = routes.pop()


def _mount_before_catch_alls(app: FastAPI, router) -> None:
    """Add the routes ahead of mounts (the /ui console) so nothing shadows them."""
    before = len(app.router.routes)
    app.include_router(router, prefix=API_PREFIX)
    added = app.router.routes[before:]
    del app.router.routes[before:]
    first_mount = next((i for i, r in enumerate(app.router.routes)
                        if not isinstance(r, APIRoute) and getattr(r, "path", None) == "/ui"),
                       len(app.router.routes))
    app.router.routes[first_mount:first_mount] = added


def start(app: FastAPI):
    """Extend the running core ControlCenter (FR-1, FR-2, FR-14). An invalid
    JIRA_BASE_URL / JIRA_DEPLOYMENT raises JiraConfigError, failing startup."""
    from app.config import settings
    from app.extensions.jira.config import JiraConfig
    from app.extensions.jira.control_center import JiraControlCenter
    from app.extensions.jira.repository import open_sidecar

    config = JiraConfig.from_env()
    port = None
    if not config.missing_for_sync():
        from app.extensions.jira.http import HttpJira

        port = HttpJira(config)
    sidecar = open_sidecar(settings)
    app.state.control_center = JiraControlCenter.extend(
        app.state.control_center, config, sidecar, port)
    if config.base_url:
        log.info("Jira extension: links on %s (%s); sync %s", config.host, config.deployment,
                 "enabled" if port else "off, missing " + ", ".join(config.missing_for_sync()))
    else:
        log.info("Jira extension loaded; JIRA_BASE_URL unset, links and sync off")
    return sidecar
