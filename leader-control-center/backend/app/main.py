"""FastAPI application factory. Boots the control center (restoring state from
SQLite or seeding on first run), mounts the REST + WebSocket API under /api/v1,
and runs the simulation engine on a background tick so executions advance, raise
Human Requests, and produce Artifacts without any external engine (Temporal slots
in behind the same port later)."""
from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api import ws
from app.api.errors import register_error_handlers
from app.api.routers import (
    activity_definitions,
    artifacts,
    ops,
    attention,
    boards,
    catalog,
    executions,
    notifications,
    schedules,
    stories,
    tasks,
    workflows,
)
from app.application.service import build_control_center
from app.config import settings, storage_setting

if TYPE_CHECKING:
    from app.ui.client import ConsoleApi

_API_PREFIX = "/api/v1"
CONSOLE_PATH = "/ui"  # spec 002 FR-1
# spec 010 FR-6: usual API description addresses -> where it is served.
_DOCS_REDIRECTS = {
    "/docs": "/api",
    "/api/openapi.json": "/openapi.json",
    f"{_API_PREFIX}/openapi.json": "/openapi.json",
}

# Log under uvicorn's own logger so our lines share its formatting and level.
log = logging.getLogger("uvicorn.error")


async def _simulation_loop(app: FastAPI) -> None:
    interval = settings.simulation_tick_seconds
    while True:
        await asyncio.sleep(interval)
        # A single bad tick must not silently kill the background task — log it
        # and keep ticking so the engine recovers on the next iteration.
        try:
            app.state.control_center.engine.tick()
        except Exception:
            log.exception("Simulation tick failed; continuing")


async def _scheduler_loop(app: FastAPI) -> None:
    interval = settings.scheduler_tick_seconds
    while True:
        await asyncio.sleep(interval)
        # Fire due Schedule occurrences and settle finished runs; a failing tick
        # is logged and retried on the next one.
        try:
            app.state.control_center.schedules.tick()
        except Exception:
            log.exception("Scheduler tick failed; continuing")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info(
        "Starting Leader Control Center (tick=%.1fs, cors=%s)",
        settings.simulation_tick_seconds,
        ", ".join(settings.cors_origins) or "(none)",
    )
    if not settings.is_loopback:
        # spec 003 FR-7: exposing the API beyond this machine must be visible.
        log.warning(
            "Backend bound to %s (not loopback): the API has NO authentication — "
            "anyone who can reach this port can drive it. Set HOST=127.0.0.1 to keep it local.",
            settings.host,
        )
    storage = storage_setting()
    if storage and storage not in app.state.storages:  # spec 012 FR-6
        raise ValueError(f"LCC_STORAGE={storage} cannot be used: this service stores planning "
                         f"items in {', '.join(sorted(app.state.storages))} (see LCC_EXTENSION)")
    app.state.control_center = build_control_center()
    tick_task: asyncio.Task | None = None
    if settings.simulation_tick_seconds > 0:
        tick_task = asyncio.create_task(_simulation_loop(app))
        log.info("Simulation engine ticking every %.1fs", settings.simulation_tick_seconds)
    else:
        log.info("Simulation engine disabled (SIMULATION_TICK_SECONDS<=0)")
    scheduler_task: asyncio.Task | None = None
    if settings.scheduler_tick_seconds > 0:
        scheduler_task = asyncio.create_task(_scheduler_loop(app))
        log.info("Scheduler ticking every %.1fs", settings.scheduler_tick_seconds)
    else:
        log.info("Scheduler disabled (SCHEDULER_TICK_SECONDS<=0)")
    try:
        yield
    finally:
        log.info("Shutting down — cancelling tick loops and closing SQLite")
        for task in (tick_task, scheduler_task):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        db = app.state.control_center.store.db
        if db is not None:
            db.close()


def _redirect(target: str):
    async def handler() -> RedirectResponse:
        return RedirectResponse(target)
    return handler


def create_app() -> FastAPI:
    app = FastAPI(
        title="Leader Control Center",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api",  # Swagger UI; routes live under /api/v1
    )

    app.state.storages = {"core"}  # an extension adds its own (spec 012 FR-6)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)

    # spec 003 FR-5: operational probes, outside the business API path.
    app.include_router(ops.router)

    for router in (
        boards.router,
        stories.router,
        tasks.router,
        executions.router,
        artifacts.router,
        attention.router,
        catalog.router,
        notifications.router,
        workflows.router,
        activity_definitions.router,
        schedules.router,
        ws.router,
    ):
        app.include_router(router, prefix=_API_PREFIX)

    for path, target in _DOCS_REDIRECTS.items():
        app.add_api_route(path, _redirect(target),
                          include_in_schema=False, response_class=RedirectResponse)

    # spec 002 FR-1: mount the Gradio console last, under its own prefix, so it
    # never shadows /api (Swagger) or /api/v1 (REST + WebSocket).
    if settings.console_ui_enabled:
        mount_console(app)

    return app


def mount_console(app: FastAPI, api: "ConsoleApi | None" = None) -> FastAPI:
    import gradio as gr  # heavy import; only when the console is enabled

    from app.ui.client import default_api
    from app.ui.console import build_console

    console = build_console(api or default_api(settings.console_base_url()))
    return gr.mount_gradio_app(app, console, path=CONSOLE_PATH)


app = create_app()
