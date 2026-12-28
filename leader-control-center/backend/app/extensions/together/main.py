"""ASGI entry point with the Jira and Obsidian extensions (spec 010 FR-8). The first one
named in LCC_EXTENSION is the primary; notes when it names none. LCC_STORAGE says where
new items are stored; by default, on the primary side (spec 012 FR-6).

    LCC_EXTENSION=obsidian,jira uv run uvicorn app.extensions.together.main:app --port 8010
"""
from __future__ import annotations

import os
from functools import partial

from fastapi import FastAPI

from app.config import storage_setting
from app.extensions import jira, obsidian
from app.extensions.together import TogetherControlCenter
from app.main import create_app as create_core_app


def create_app() -> FastAPI:
    notes_first = not os.environ.get("LCC_EXTENSION", "").strip().startswith("jira")
    # Obsidian last: its start receives the Jira control center to combine with.
    return obsidian.install(jira.install(create_core_app()),
                            combine=partial(TogetherControlCenter.combine,
                                            notes_first=notes_first, storage=storage_setting()))


app = create_app()
