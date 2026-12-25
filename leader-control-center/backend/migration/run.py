#!/usr/bin/env python
"""Migration runner — spec 004 FR-3.

Applies pending `V*__*.sql` scripts from this directory to the Postgres
database named by DATABASE_URL (or LCC_PG_URL / the individual LCC_PG_*
variables), in version order, each in its own transaction, recording the
version in `lcc.schema_migrations`. Re-runs are no-ops. The first failing
script stops the run: earlier scripts stay applied, later ones are not
attempted (spec 004 FR-7). Bookkeeping is always in schema `lcc`, whatever the
connecting role, and the role's search_path is changed for the target
database only (FR-8).

Usage:
    cd backend && uv run python -m migration.run
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent
# Only versioned scripts participate; the bootstrap is a shell script.
_SCRIPT_RE = re.compile(r"^V(\d+)__[\w-]+\.sql$")


def default_url() -> str:
    url = os.getenv("DATABASE_URL") or os.getenv("LCC_PG_URL") or ""
    if url:
        return url
    return "postgresql://{user}:{password}@{host}:{port}/{db}".format(
        user=os.getenv("LCC_PG_USER", "lcc"),
        password=os.getenv("LCC_PG_PASSWORD", "lcc"),
        host=os.getenv("LCC_PG_HOST", "localhost"),
        port=os.getenv("LCC_PG_PORT", "5432"),
        db=os.getenv("LCC_PG_DB", "lcc"),
    )


def _safe_target(url: str) -> str:
    """host:port/dbname only — never the user, password or other parameters."""
    from psycopg.conninfo import conninfo_to_dict

    try:
        p = conninfo_to_dict(url)
    except Exception:  # noqa: BLE001
        return "(unparseable DSN)"
    port = f":{p['port']}" if p.get("port") else ""
    return f"{p.get('host') or 'localhost'}{port}/{p.get('dbname') or ''}"


def pending_scripts(directory: Path | None = None) -> list[Path]:
    """Versioned scripts in numeric order (V2 before V10)."""
    found = [
        p for p in (directory or MIGRATIONS_DIR).glob("V*__*.sql") if _SCRIPT_RE.match(p.name)
    ]
    return sorted(found, key=lambda p: (int(_SCRIPT_RE.match(p.name).group(1)), p.name))


def checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main(migrations_dir: Path | None = None) -> int:
    import psycopg
    from psycopg import sql

    url = default_url()
    scripts = pending_scripts(migrations_dir)
    if not scripts:
        print("no migration scripts found")
        return 0

    # autocommit: every `conn.transaction()` below is a real top-level
    # transaction. Without it the first SELECT opens an implicit transaction,
    # each script becomes a savepoint inside it, and one rollback undoes
    # scripts already reported as applied (spec 004 FR-3, FR-7).
    with psycopg.connect(url, autocommit=True) as conn:
        # FR-3/FR-8: bookkeeping and objects live in the dedicated `lcc`
        # schema — never in `public` (which Temporal's own stack also uses).
        # Qualified names: a role-level search_path only applies to new
        # sessions, so unqualified DDL here would follow "$user", public.
        with conn.transaction():
            conn.execute("CREATE SCHEMA IF NOT EXISTS lcc")
            db = conn.execute("SELECT current_database()").fetchone()[0]
            # Scoped to this database: a role-wide setting would also change
            # every other database the role uses (e.g. Temporal's).
            conn.execute(
                sql.SQL("ALTER ROLE CURRENT_USER IN DATABASE {} SET search_path TO lcc").format(
                    sql.Identifier(db)
                )
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS lcc.schema_migrations ("
                "version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
            )
        applied = {
            row[0]
            for row in conn.execute("SELECT version FROM lcc.schema_migrations").fetchall()
        }

        for index, script in enumerate(scripts):
            version = script.name  # full filename is the version marker
            if version in applied:
                print(f"  = {version} (already applied)")
                continue
            body = script.read_text()
            try:
                with conn.transaction():  # FR-3: each script in its own transaction
                    conn.execute(body)
                    conn.execute(
                        "INSERT INTO lcc.schema_migrations (version) VALUES (%s)", (version,)
                    )
            except psycopg.Error as exc:
                # FR-7: stop here — later scripts may depend on this one.
                skipped = [p.name for p in scripts[index + 1 :] if p.name not in applied]
                print(f"  ! {version} FAILED (rolled back): {exc}", file=sys.stderr)
                if skipped:
                    print(f"  not attempted: {', '.join(skipped)}", file=sys.stderr)
                return 1
            print(f"  + {version} (checksum {checksum(body.encode())[:12]})")

    print(f"migrations up to date at {_safe_target(url)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
