"""ASGI entry point with the Obsidian extension: the core app, extended.

    uv run uvicorn app.extensions.obsidian.main:app --port 8010
"""
from __future__ import annotations

from fastapi import FastAPI

from app.extensions.obsidian import install
from app.main import create_app as create_core_app


def create_app() -> FastAPI:
    return install(create_core_app())


app = create_app()
