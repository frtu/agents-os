"""ASGI entry point with the Jira extension: the core app, extended.

    uv run uvicorn app.extensions.jira.main:app --port 8010
"""
from __future__ import annotations

from fastapi import FastAPI

from app.extensions.jira import install
from app.main import create_app as create_core_app


def create_app() -> FastAPI:
    return install(create_core_app())


app = create_app()
