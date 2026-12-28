"""spec 004-postgres-storage — PostgreSQL persistence integration tests.

Skipped unless a Postgres is reachable at DATABASE_URL / LCC_PG_URL
(default postgresql://lcc:lcc@localhost:5432/lcc) — set LCC_PG_TEST=1 to
hard-require it. The rest of the suite stays offline (in-memory SQLite,
tests/conftest.py); these tests exercise the real migration scripts and the
PgDatabase seam (spec 004 AC-1, AC-2, AC-3)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

MIGRATION_DIR = Path(__file__).resolve().parents[1] / "migration"
_DEFAULT_URL = "postgresql://lcc:lcc@localhost:5432/lcc"


def _pg_url() -> str:
    return os.getenv("DATABASE_URL") or os.getenv("LCC_PG_URL") or _DEFAULT_URL


def _pg_reachable() -> bool:
    if os.getenv("LCC_PG_TEST", "").lower() in ("1", "true", "yes"):
        return True
    try:
        import psycopg

        with psycopg.connect(_pg_url(), connect_timeout=2):
            return True
    except Exception:
        return False


# Live tests skip through the pg_url fixture (not a module-wide mark), so the
# offline checks in this module always run.
_PG_SKIP = "PostgreSQL not reachable (start temporal-postgresql; see README PostgreSQL store)"


@pytest.fixture()
def pg_url() -> str:
    """A scratch database per test: cloned config, fresh name, migrated clean."""
    import psycopg

    if not _pg_reachable():
        pytest.skip(_PG_SKIP)

    url = _pg_url()
    scratch = f"lcc_test_{os.getpid()}_{abs(hash('probe')) % 100000}"
    base = url.rsplit("/", 1)[0]
    admin = psycopg.connect(f"{base}/postgres", autocommit=True)
    with admin.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{scratch}"')
        cur.execute(f'CREATE DATABASE "{scratch}" OWNER "lcc"')
    admin.close()
    test_url = f"{base}/{scratch}"
    try:
        yield test_url
    finally:
        admin = psycopg.connect(f"{base}/postgres", autocommit=True)
        with admin.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{scratch}"')
        admin.close()


@pytest.fixture()
def migrated(pg_url: str) -> str:
    """Run the real migration runner against the scratch database."""
    env = dict(os.environ, DATABASE_URL=pg_url)
    for _ in range(2):  # AC-2: also proves the runner is idempotent
        proc = subprocess.run(
            [sys.executable, "-m", "migration.run"],
            env=env,
            capture_output=True,
            text=True,
            cwd=MIGRATION_DIR.parent,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
    return pg_url


def test_migrations_idempotent_ac2(migrated: str) -> None:
    """spec 004 AC-2: two runner runs leave one row per script, applied once."""
    import psycopg

    with psycopg.connect(migrated) as conn:
        rows = conn.execute(
            "SELECT version, count(*) FROM schema_migrations GROUP BY version"
        ).fetchall()
    versions = {r[0] for r in rows}
    assert versions == {"V1__aggregates.sql", "V2__schema_migrations.sql",
                        "V3__planning_columns.sql", "V4__parent_id.sql",
                        "V5__rename_eta.sql", "V6__priority_levels.sql"}
    assert all(r[1] == 1 for r in rows)


def test_aggregates_in_lcc_schema_ac3(migrated: str) -> None:
    """spec 004 AC-3: aggregates lives in schema lcc, nothing in public."""
    import psycopg

    with psycopg.connect(migrated) as conn:
        schemas = conn.execute(
            "SELECT table_schema FROM information_schema.tables "
            "WHERE table_name = 'aggregates'"
        ).fetchall()
    assert [s[0] for s in schemas] == ["lcc"]


def test_seed_save_restore_roundtrip_ac1(migrated: str, monkeypatch) -> None:
    """spec 004 AC-1: with DATABASE_URL set, seed → save → fresh instance →
    load_into restores identical state; no SQLite involved."""
    from app.config import Settings
    from app.infra.pg import PgDatabase
    from app.infra.seed import seed
    from app.infra.store import Store
    from app.workflow.simulation import SimulationEngine

    monkeypatch.setattr(
        "app.config.settings", Settings(database_url=migrated, sqlite_path=":memory:")
    )

    store = Store()
    engine = SimulationEngine(store)
    seed(store, engine)
    db1 = PgDatabase(migrated)
    db1.save(store)
    db1.close()

    restored = Store()
    db2 = PgDatabase(migrated)
    try:
        assert db2.has_data()
        db2.load_into(restored)
    finally:
        db2.close()  # before the fixture drops the database

    assert len(restored.initiatives) == len(store.initiatives)
    assert len(restored.stories) == len(store.stories)
    assert len(restored.tasks) == len(store.tasks)
    assert restored.execution_by_story == store.execution_by_story
    for sid, events in store.timelines.items():
        assert [e.id for e in restored.timelines[sid]] == [e.id for e in events]


def test_failed_migration_stops_and_keeps_earlier_ac5(pg_url: str, tmp_path, monkeypatch) -> None:
    """spec 004 AC-5 (FR-7): V1 ok, V2 broken, V3 ok → non-zero; only V1 applied."""
    import psycopg

    from migration import run as runner

    (tmp_path / "V1__ok.sql").write_text("CREATE TABLE lcc.t1 (x int);")
    (tmp_path / "V2__broken.sql").write_text("CREATE TABLE lcc.t2 (x no_such_type);")
    (tmp_path / "V3__ok.sql").write_text("CREATE TABLE lcc.t3 (x int);")
    monkeypatch.setenv("DATABASE_URL", pg_url)

    assert runner.main(tmp_path) == 1
    with psycopg.connect(pg_url) as conn:
        recorded = [r[0] for r in conn.execute("SELECT version FROM lcc.schema_migrations")]
        tables = {r[0] for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'lcc'"
        )}
    assert recorded == ["V1__ok.sql"]
    assert "t1" in tables and "t2" not in tables and "t3" not in tables


def test_version_order_is_numeric_ac5() -> None:
    """spec 004 FR-7: V2 sorts before V10."""
    from migration import run as runner

    import tempfile

    with tempfile.TemporaryDirectory() as d:
        for name in ("V10__b.sql", "V2__a.sql", "V1__x.sql"):
            Path(d, name).write_text("SELECT 1;")
        assert [p.name for p in runner.pending_scripts(Path(d))] == [
            "V1__x.sql", "V2__a.sql", "V10__b.sql",
        ]


def test_bookkeeping_in_lcc_whatever_search_path_ac6(pg_url: str) -> None:
    """spec 004 AC-6 (FR-8): a public-first session still writes lcc only, and
    the role's search_path setting is scoped to this database."""
    import psycopg

    url = pg_url + "?options=-csearch_path%3Dpublic"
    proc = subprocess.run(
        [sys.executable, "-m", "migration.run"],
        env=dict(os.environ, DATABASE_URL=url), capture_output=True, text=True,
        cwd=MIGRATION_DIR.parent, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    with psycopg.connect(pg_url) as conn:
        schemas = [r[0] for r in conn.execute(
            "SELECT table_schema FROM information_schema.tables "
            "WHERE table_name = 'schema_migrations'"
        )]
        scoped = conn.execute(
            "SELECT 1 FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase "
            "WHERE d.datname = current_database() AND s.setrole = "
            "(SELECT oid FROM pg_roles WHERE rolname = current_user)"
        ).fetchone()
    assert schemas == ["lcc"]
    assert scoped is not None


def test_unmigrated_database_error_names_the_fix_ac7(pg_url: str) -> None:
    """spec 004 AC-7 (FR-9)."""
    from app.infra.pg import PgDatabase

    with pytest.raises(RuntimeError, match="migration.run"):
        PgDatabase(pg_url)


def test_app_seeds_restores_and_probes_postgres_ac1(migrated: str, monkeypatch, caplog) -> None:
    """spec 004 AC-1 end to end through create_app, plus spec 003 readiness on
    Postgres: /ready is ready with a redacted postgresql label, and reports
    the cause when the connection dies."""
    import psycopg
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    monkeypatch.setattr(
        "app.config.settings",
        Settings(database_url=migrated, sqlite_path="/nonexistent/should-not-be-used.db",
                 simulation_tick_seconds=0, scheduler_tick_seconds=0),
    )

    with TestClient(create_app()) as client:
        ready = client.get("/ready")
        assert ready.status_code == 200, ready.text
        storage = next(c for c in ready.json()["checks"] if c["name"] == "storage")
        assert storage["detail"].startswith("postgresql://***@")
        assert ":lcc@" not in storage["detail"]  # credentials redacted
        first = client.get("/api/v1/initiatives").json()
        assert first

        # Kill the app's own backend connection: readiness must say why.
        pid = client.app.state.control_center.store.db._conn.info.backend_pid
        with psycopg.connect(migrated, autocommit=True) as other:
            other.execute("SELECT pg_terminate_backend(%s)", (pid,))
        broken = client.get("/ready")
        assert broken.status_code == 503
        failed = next(c for c in broken.json()["checks"] if c["name"] == "storage")
        assert failed["status"] == "fail" and failed["detail"]
        assert client.get("/health").status_code == 200

    with psycopg.connect(migrated) as conn:
        assert conn.execute("SELECT count(*) FROM lcc.aggregates").fetchone()[0] > 0

    import logging

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with TestClient(create_app()) as client:  # restart: restored, not reseeded
            again = client.get("/api/v1/initiatives").json()
    assert any("Restored state from PostgreSQL" in r.getMessage() for r in caplog.records)
    ids = lambda rows: [r["initiative"]["id"] for r in rows]  # noqa: E731
    assert ids(again) == ids(first)



def test_shell_database_url_does_not_leak_into_offline_suite_ac4() -> None:
    """spec 004 AC-4 / FR-6: conftest moves DATABASE_URL aside, so the default
    suite builds apps on in-memory SQLite whatever the developer exported."""
    from app.config import Settings

    assert "DATABASE_URL" not in os.environ
    assert Settings().database_url == ""


def test_planning_columns_match_documents_spec007_ac1(migrated: str) -> None:
    """spec 007 AC-1: query columns mirror planning documents, empty elsewhere."""
    from datetime import date

    import psycopg

    from app.domain.models import Assignee
    from app.infra.pg import PgDatabase
    from app.infra.seed import seed
    from app.infra.store import Store
    from app.workflow.simulation import SimulationEngine

    store = Store()
    seed(store, SimulationEngine(store))
    who = Assignee(display_name="Alice", account_id="acc-1")
    eta = {"source": "jira", "eta": "2027-01-06"}
    store.create_initiative("Garden", "Beds", id="PROJ", assignee=who, **eta)
    store.create_epic("PROJ", "Spring", "Sow", "P2", who, id="PROJ-1", **eta)
    store.create_story("PROJ-1", "Seeds", "Tomatoes", "P1", id="PROJ-2", assignee=who, **eta)
    store.create_task("PROJ-2", "Dig", "Deep", "P3", who, id="PROJ-3", **eta)
    db = PgDatabase(migrated)
    try:
        db.save(store)
        db.save(store)  # the full rewrite keeps the columns
    finally:
        db.close()
    cols = "source, title, content, assignee, priority, eta"
    with psycopg.connect(migrated) as conn:
        rows = {(r[0], r[1]): r[2:] for r in conn.execute(
            f"SELECT collection, id, {cols} FROM lcc.aggregates").fetchall()}
    day = date(2027, 1, 6)
    assert rows[("initiatives", "PROJ")] == ("jira", "Garden", "Beds", "Alice", None, day)
    assert rows[("epics", "PROJ-1")] == ("jira", "Spring", "Sow", "Alice", "P2", day)  # AC-11
    assert rows[("stories", "PROJ-2")] == ("jira", "Seeds", "Tomatoes", "Alice", "P1", day)
    assert rows[("tasks", "PROJ-3")] == ("jira", "Dig", "Deep", "Alice", "P3", day)
    others = [v for (c, _), v in rows.items()
              if c not in ("initiatives", "epics", "stories", "tasks")]
    assert others and all(v == (None,) * 6 for v in others)


def test_priorities_become_levels_spec012_ac2(migrated: str) -> None:
    """spec 012 AC-2: V6 converts numbers, in the documents and in the column."""
    import json
    from pathlib import Path

    import psycopg

    import migration.run as runner

    script = (Path(runner.__file__).parent / "V6__priority_levels.sql").read_text()
    with psycopg.connect(migrated, autocommit=True) as conn:
        conn.execute("DELETE FROM lcc.aggregates")
        for collection, id_, value in (("stories", "a", 0), ("stories", "b", 1), ("epics", "c", 2),
                                       ("tasks", "d", 9), ("tasks", "e", None),
                                       ("human_requests", "f", "high")):
            conn.execute("INSERT INTO lcc.aggregates(collection, id, ord, data) VALUES (%s,%s,0,%s)",
                         (collection, id_, json.dumps({"priority": value})))
        for _ in range(2):  # a second run changes nothing
            conn.execute(script)
            rows = {r[0]: r[1:] for r in conn.execute(
                "SELECT id, data->>'priority', priority FROM lcc.aggregates")}
            assert rows == {"a": ("P1", "P1"), "b": ("P2", "P2"), "c": ("P3", "P3"),
                            "d": ("P4", "P4"), "e": (None, None), "f": ("high", None)}
        conn.execute("DELETE FROM lcc.aggregates")


def test_parent_id_links_the_hierarchy_spec007_ac9_spec008_ac8(migrated: str) -> None:
    """spec 007 AC-9: task -> story -> epic -> initiative through parent_id."""
    import psycopg

    from app.infra.pg import PgDatabase
    from app.infra.seed import seed
    from app.infra.store import Store
    from app.workflow.simulation import SimulationEngine

    store = Store()
    seed(store, SimulationEngine(store))
    store.create_initiative("Garden", "", id="PROJ")
    store.create_epic("PROJ", "Spring", id="PROJ-1")
    store.create_story("PROJ-1", "Seeds", id="PROJ-2")
    store.create_story("PROJ", "Loose", id="PROJ-4")  # no epic: spec 008 FR-2
    store.create_task("PROJ-2", "Dig", id="PROJ-3")
    db = PgDatabase(migrated)
    try:
        db.save(store)
    finally:
        db.close()
    with psycopg.connect(migrated) as conn:
        chain = conn.execute(
            "SELECT s.id, e.id, i.id FROM lcc.aggregates t"
            " JOIN lcc.aggregates s ON s.collection = 'stories' AND s.id = t.parent_id"
            " JOIN lcc.aggregates e ON e.collection = 'epics' AND e.id = s.parent_id"
            " JOIN lcc.aggregates i ON i.collection = 'initiatives' AND i.id = e.parent_id"
            " WHERE t.collection = 'tasks' AND t.id = 'PROJ-3'").fetchall()
        loose = conn.execute(
            "SELECT parent_id FROM lcc.aggregates WHERE id = 'PROJ-4'").fetchone()[0]
        having = {r[0] for r in conn.execute(
            "SELECT DISTINCT collection FROM lcc.aggregates WHERE parent_id IS NOT NULL")}
        missing = conn.execute(
            "SELECT count(*) FROM lcc.aggregates WHERE parent_id IS NULL"
            " AND collection IN ('epics', 'stories', 'tasks')").fetchone()[0]
    assert chain == [("PROJ-2", "PROJ-1", "PROJ")]
    assert loose == "PROJ"
    assert having == {"epics", "stories", "tasks"} and missing == 0


def test_v5_renames_eta_in_saved_rows_spec007_ac10(pg_url: str, tmp_path, monkeypatch) -> None:
    """spec 007 AC-10, AC-11: V5 converts rows saved by the V4 layout."""
    import shutil
    from datetime import date

    import psycopg

    from migration import run as runner

    monkeypatch.setenv("DATABASE_URL", pg_url)
    for script in runner.pending_scripts():
        if not script.name.startswith("V5"):
            shutil.copy(script, tmp_path)
    assert runner.main(tmp_path) == 0
    with psycopg.connect(pg_url) as conn:
        conn.execute("""INSERT INTO lcc.aggregates(collection, id, data) VALUES
            ('initiatives', 'P', '{"id": "P", "source": "jira"}'),
            ('epics', 'epic_P', '{"id": "epic_P", "initiative_id": "P"}'),
            ('stories', 'P-1', '{"id": "P-1", "estimated_time_of_arrival": "2027-01-06"}')""")
    assert runner.main() == 0
    with psycopg.connect(pg_url) as conn:
        assert conn.execute("SELECT eta, data FROM lcc.aggregates WHERE id = 'P-1'").fetchone() \
            == (date(2027, 1, 6), {"id": "P-1", "eta": "2027-01-06"})
        assert conn.execute("SELECT source FROM lcc.aggregates WHERE id = 'epic_P'"
                            ).fetchone()[0] == "jira"
        assert conn.execute(
            "SELECT col_description('lcc.aggregates'::regclass, attnum) FROM pg_attribute"
            " WHERE attrelid = 'lcc.aggregates'::regclass AND attname = 'eta'"
        ).fetchone()[0] == "Estimated time of arrival"
