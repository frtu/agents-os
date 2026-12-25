"""Test isolation: force an in-memory SQLite database so every `create_app()`
starts from a fresh seed (the smoke tests assert the seeded shape). This must run
before app.config is imported, so it is set at conftest import time.

A DATABASE_URL exported in the developer's shell would otherwise switch every
`create_app()` to PostgreSQL (spec 004 FR-1); the default suite must stay
offline (spec 004 FR-6, AC-4). It is moved to LCC_PG_URL, which only the live
tests in test_pg_storage.py read (they opt in explicitly)."""
from __future__ import annotations

import os

os.environ["SQLITE_PATH"] = ":memory:"
_dsn = os.environ.pop("DATABASE_URL", "")
if _dsn:
    os.environ.setdefault("LCC_PG_URL", _dsn)
