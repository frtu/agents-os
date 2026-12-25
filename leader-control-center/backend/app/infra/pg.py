"""PostgreSQL persistence — spec 004 FR-4, FR-5.

The Postgres realization of the same aggregate persistence model the SQLite
`Database` (app/infra/db.py) implements: one JSON document per aggregate in
`aggregates(collection, id, ord, data)`, written through on every domain event.
`data` is native `jsonb`. Rows live in the dedicated `lcc` schema of the `lcc`
database (see ../../migration/); the connection's `search_path` is pinned there.

Implements the identical seam (`has_data` / `load_into` / `save` / `close`) so
`build_control_center` composes either backend; nothing outside `app/infra/`
knows which is in use. Postgres-specific SQL is confined to this module and
`migration/`."""
from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

import psycopg

from app.domain.models import (
    ActivityDefinition,
    Artifact,
    Capability,
    Decision,
    HumanRequest,
    Initiative,
    Notification,
    Provider,
    Schedule,
    ScheduleRun,
    Story,
    StoryExecution,
    Task,
    TimelineEvent,
    WorkflowDefinition,
)

if TYPE_CHECKING:
    from app.infra.store import Store

# The schema every object lives in (spec 004 AC-3); never `public`.
SCHEMA = "lcc"

# Plain dict[id, Model] collections: store attribute name -> (collection, model).
# Kept in lockstep with app/infra/db.py — same collections, same order.
_MAPPED = (
    ("initiatives", "initiatives", Initiative),
    ("stories", "stories", Story),
    ("tasks", "tasks", Task),
    ("capabilities", "capabilities", Capability),
    ("providers", "providers", Provider),
    ("workflow_definitions", "workflow_definitions", WorkflowDefinition),
    ("executions", "story_executions", StoryExecution),
    ("human_requests", "human_requests", HumanRequest),
    ("decisions", "decisions", Decision),
    ("activity_definitions", "activity_definitions", ActivityDefinition),
    ("schedules", "schedules", Schedule),
    ("schedule_runs", "schedule_runs", ScheduleRun),
)


def redact_dsn(dsn: str) -> str:
    """Log- and probe-safe label for a DSN: host, port and database only.

    Built from the parsed connection parameters, never by editing the raw
    string, so no DSN form (URL userinfo, `?password=`, `key=value`) can leak
    a password or user name into logs or the unauthenticated /ready probe."""
    from psycopg.conninfo import conninfo_to_dict

    try:
        params = conninfo_to_dict(dsn)
    except Exception:  # noqa: BLE001 - never echo an unparseable DSN
        return "postgresql://*** (unparseable DSN)"
    host = params.get("host") or "localhost"
    port = f":{params['port']}" if params.get("port") else ""
    return f"postgresql://***@{host}{port}/{params.get('dbname') or ''}"


class PgDatabase:
    """Durable seam behind the Store, backed by Postgres. One lock-guarded
    connection — the tick loop and sync route handlers may both trigger a
    write-through save, so writes serialize exactly like the SQLite adapter."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        # search_path from the DSN would be easy to miss; pin the dedicated
        # schema explicitly so unqualified SQL here always hits `lcc`.
        # autocommit: plain SELECTs (has_data/load_into) must not open an
        # implicit transaction — that would turn save()'s `transaction()`
        # block into a savepoint inside a transaction nobody commits, and
        # every write would be lost on close().
        self._conn = psycopg.connect(
            dsn, autocommit=True, options=f"-c search_path={SCHEMA}"
        )
        try:
            self._conn.execute("SELECT 1 FROM schema_migrations LIMIT 1")
        except psycopg.errors.UndefinedTable as exc:
            self._conn.close()
            # P9: say what is wrong and how to fix it (spec 004 FR-9).
            raise RuntimeError(
                "PostgreSQL schema 'lcc' is not migrated in this database — run "
                "`cd backend && uv run python -m migration.run` (./start.sh applies "
                "pending migrations automatically when DATABASE_URL is set)"
            ) from exc
        self._lock = threading.Lock()

    # -- write-through -----------------------------------------------------
    def save(self, store: "Store") -> None:
        rows: list[tuple[str, str, int, str]] = []
        for attr, collection, _model in _MAPPED:
            for id_, model in getattr(store, attr).items():
                rows.append((collection, id_, 0, model.model_dump_json()))
        for id_, epic in store.epics.items():
            rows.append(
                (
                    "epics",
                    id_,
                    0,
                    json.dumps(
                        {
                            "id": epic.id,
                            "initiative_id": epic.initiative_id,
                            "title": epic.title,
                        }
                    ),
                )
            )
        # list-per-key collections: `ord` preserves in-list order.
        for artifacts in store.artifacts_by_story.values():
            for ord_, art in enumerate(artifacts):
                rows.append(("artifacts", art.id, ord_, art.model_dump_json()))
        for events in store.timelines.values():
            for ord_, ev in enumerate(events):
                rows.append(("timeline", ev.id, ord_, ev.model_dump_json()))
        for ord_, n in enumerate(store.notifications):
            rows.append(("notifications", n.id, ord_, n.model_dump_json()))

        with self._lock, self._conn.transaction():  # single transaction
            with self._conn.cursor() as cur:
                cur.execute("DELETE FROM aggregates")
                cur.executemany(
                    "INSERT INTO aggregates(collection, id, ord, data) VALUES (%s, %s, %s, %s::jsonb)",
                    rows,
                )

    # -- load --------------------------------------------------------------
    def load_into(self, store: "Store") -> None:
        from app.infra.store import EpicRow

        with self._lock:
            rows = self._conn.execute(
                "SELECT collection, id, ord, data FROM aggregates ORDER BY ord"
            ).fetchall()

        buckets: dict[str, list[tuple[str, str]]] = {}
        for collection, id_, _ord, data in rows:
            # jsonb is returned as a parsed dict; Pydantic wants the JSON text.
            buckets.setdefault(collection, []).append(
                (id_, data if isinstance(data, str) else json.dumps(data))
            )

        for attr, collection, model in _MAPPED:
            target = getattr(store, attr)
            for id_, data in buckets.get(collection, []):
                target[id_] = model.model_validate_json(data)

        for id_, data in buckets.get("epics", []):
            d = json.loads(data)
            store.epics[id_] = EpicRow(d["id"], d["initiative_id"], d["title"])

        for _id, data in buckets.get("artifacts", []):
            art = Artifact.model_validate_json(data)
            store.artifacts_by_story.setdefault(art.story_id, []).append(art)

        for _id, data in buckets.get("timeline", []):
            ev = TimelineEvent.model_validate_json(data)
            store.timelines.setdefault(ev.execution_id, []).append(ev)

        for _id, data in buckets.get("notifications", []):
            store.notifications.append(Notification.model_validate_json(data))

        # Derived indexes, rebuilt from the loaded aggregates.
        store.execution_by_story = {
            ex.story_id: ex.id for ex in store.executions.values()
        }
        store.seeded = True

    def has_data(self) -> bool:
        with self._lock:
            return (
                self._conn.execute("SELECT 1 FROM aggregates LIMIT 1").fetchone()
                is not None
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- readiness probe (spec 003 FR-3; same seam as the SQLite adapter) ---
    def ping(self) -> None:
        """Trivial query for the readiness probe; raises on failure."""
        with self._lock:
            self._conn.execute("SELECT 1").fetchone()

    def describe(self) -> str:
        """Label for logs and the readiness probe; see redact_dsn."""
        return redact_dsn(self.dsn)
