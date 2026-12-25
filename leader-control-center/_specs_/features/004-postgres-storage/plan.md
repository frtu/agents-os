# Plan: 004 — PostgreSQL Storage

**Feature:** [004-postgres-storage](./spec.md) · **Created:** 2026-12-25

## Constitution Check

- **P7/P8 spec-first:** this plan precedes the code; tests land in the same
  change, one per AC.
- **Engine independence (no leak):** Postgres SQL is confined to `app/infra/`
  and `migration/`; `application/`/`domain/` keep depending on the seam only.
- **History is permanent:** the aggregate model is unchanged; rows are
  rewritten as full snapshots exactly as SQLite does today (D2/D3 gaps remain
  tracked, not regressed).

## Design

Connectivity (from `../docker/temporal/.env` + running container): host
`localhost`, port `5432`, admin `temporal/temporal`, PG 16.

Layering — swap the `Database` behind the existing `Store` write-through:

- `backend/migration/` — dedicated migration folder:
  - `000_bootstrap.sh` — idempotent one-shot: create role `lcc` (password
    from `LCC_PG_PASSWORD`, default `lcc`) and database `lcc`, grant
    privileges. Connects as `${POSTGRES_USER:-temporal}` over db `postgres`
    via `docker exec temporal-postgresql psql` (no psql required on the host).
  - `V1__aggregates.sql` — `CREATE SCHEMA IF NOT EXISTS lcc`; table
    `lcc.aggregates(collection, id, ord, data jsonb, PRIMARY KEY(collection, id))`
    — the exact SQLite shape, `data` as native `jsonb`.
  - `V2__schema_migrations.sql` — `lcc.schema_migrations(version text PRIMARY
    KEY, applied_at timestamptz)`.
  - `run.py` — the runner: applies pending `V*__*.sql` in lexical order, each
    in its own transaction, records the version. Idempotent (AC-2).
- `app/config.py` — add `database_url` (env `DATABASE_URL`, default empty) and
  `pg_schema` (default `lcc`).
- `app/infra/pg.py` — `PgDatabase` with the same interface as `app/infra/db.py`:
  `has_data()`, `load_into(store)`, `save(store)`, `close()`. Uses psycopg
  (`psycopg[binary]`), `search_path` pinned to the `lcc` schema, one lock-
  guarded connection (same threading model as SQLite), `data` serialized via
  `model_dump_json` and cast to `jsonb`.
- `app/application/service.py::build_control_center` — choose `PgDatabase` when
  `settings.database_url` is set, else the SQLite `Database` (FR-1). Log which
  store is in use.
- `pyproject.toml` — add `psycopg[binary]>=3.1` dependency.

## Test Plan

- `tests/test_pg_storage.py` — integration, **skipped unless Postgres is
  reachable** (`LCC_PG_TEST=1` or a successful connect to `localhost:5432`):
  - AC-1: migrate + save/load round-trip through `PgDatabase` on a scratch
    database; seed → save → new instance → `load_into` equality.
  - AC-2: run the migration runner twice; `schema_migrations` has one row per
    script, second run applies nothing.
  - AC-3: `aggregates` resolves in schema `lcc` of database `lcc`.
- AC-4: the existing offline suite (`uv run pytest`) is unchanged and green
  with `DATABASE_URL` unset.

## Tasks

1. Spec + plan (this change).
2. `migration/` scripts + runner; run `000_bootstrap.sh` + `run.py` against the
   live container.
3. `pg.py` + config + service wiring + dependency.
4. Tests; full backend suite green.
