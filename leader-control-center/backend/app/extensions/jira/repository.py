"""Sidecar persistence for the Jira extension (spec 005 FR-10): its own table
`ext_jira(collection, id, data)` next to the core `aggregates` table, in the same
SQLite file or Postgres database. Rows are written per change (not snapshots),
so the core store, its schema and its migrations are untouched.

collection: `links` (id "{collection}:{item_id}" -> JiraLink JSON). The
assignee is a core field (spec 006), stored with its planning item."""
from __future__ import annotations

import os
import sqlite3
import threading

_SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS ext_jira (
    collection TEXT NOT NULL,
    id         TEXT NOT NULL,
    data       TEXT NOT NULL,
    PRIMARY KEY (collection, id)
)"""

_PG_DDL = """
CREATE TABLE IF NOT EXISTS lcc.ext_jira (
    collection TEXT  NOT NULL,
    id         TEXT  NOT NULL,
    data       JSONB NOT NULL,
    PRIMARY KEY (collection, id)
)"""


class SqliteSidecar:
    def __init__(self, path: str) -> None:
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute(_SQLITE_DDL)
        self._conn.commit()
        self._lock = threading.Lock()

    def load(self) -> list[tuple[str, str, str]]:
        with self._lock:
            return self._conn.execute("SELECT collection, id, data FROM ext_jira").fetchall()

    def put(self, collection: str, id_: str, data: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO ext_jira(collection, id, data) VALUES (?, ?, ?) "
                "ON CONFLICT(collection, id) DO UPDATE SET data = excluded.data",
                (collection, id_, data))

    def delete(self, collection: str, id_: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM ext_jira WHERE collection = ? AND id = ?",
                               (collection, id_))

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class PgSidecar:
    """Same rows on Postgres, in the `lcc` schema of the core database (the
    runtime role owns that schema, so the extension creates its own table)."""

    def __init__(self, dsn: str) -> None:
        import psycopg

        self._conn = psycopg.connect(dsn, autocommit=True)
        self._conn.execute(_PG_DDL)
        self._lock = threading.Lock()

    def load(self) -> list[tuple[str, str, str]]:
        import json

        with self._lock:
            rows = self._conn.execute("SELECT collection, id, data FROM lcc.ext_jira").fetchall()
        return [(c, i, json.dumps(d)) for c, i, d in rows]

    def put(self, collection: str, id_: str, data: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO lcc.ext_jira(collection, id, data) VALUES (%s, %s, %s::jsonb) "
                "ON CONFLICT (collection, id) DO UPDATE SET data = EXCLUDED.data",
                (collection, id_, data))

    def delete(self, collection: str, id_: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM lcc.ext_jira WHERE collection = %s AND id = %s",
                               (collection, id_))

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def open_sidecar(core_settings):
    """Follow the core's store choice (spec 004 FR-1): Postgres when
    DATABASE_URL is set, else the same SQLite file."""
    if core_settings.database_url:
        return PgSidecar(core_settings.database_url)
    return SqliteSidecar(core_settings.sqlite_path)
