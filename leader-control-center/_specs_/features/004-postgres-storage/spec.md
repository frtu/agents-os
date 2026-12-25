# Feature Specification: 004 — PostgreSQL Storage

**Feature ID:** `004-postgres-storage`
**Status:** Approved
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

**Amends:** [backend/storage.md](../../../backend/storage.md) (SQLite overlay →
now amended by this feature: Postgres becomes the backend datastore) ·
[_specs_/database/data-model.md](../../database/data-model.md) (canonical
schema — unchanged, now realized on Postgres) ·
[_specs_/backend/architecture.md](../../backend/architecture.md) (infra-only
seam swap).

## Summary

The backend currently persists every aggregate as a JSON document into a local
SQLite file. This feature moves durability to the **PostgreSQL server already
provisioned by the Temporal docker stack** (`localhost:5432`, admin
`temporal/temporal`). The backend connects with a **dedicated user, database,
and schema** (`lcc`), isolated from Temporal's own tables. Migrations are
applied by dedicated, numbered, idempotent SQL scripts in `backend/migration/`
run by a small Python runner. Everything above the `infra/` seam is unchanged.

## Goals

- State survives restarts in Postgres, not SQLite.
- Zero changes to `application/`, `domain/`, `api/`, `workflow/` (infra-only
  swap, per the architecture invariant).
- Isolation from Temporal persistence: own role, own database, own schema.
- One-time idempotent bootstrap (role + database) and repeatable versioned
  schema migrations.

## Non-Goals

- The normalized per-entity schema of
  [`data-model.md`](../../database/data-model.md) (still deferred; the aggregate
  JSON document model is kept).
- Storage target-design D1–D9 (archive, event table, optimistic locking, views,
  artifact files, ULIDs…) — unchanged gaps, tracked in
  [`clarification.md`](../../clarification.md) KD-3…KD-10.
- Dropping SQLite support (the SQLite path stays available via `SQLITE_PATH`;
  Postgres is selected by `DATABASE_URL`).
- PgBouncer, connection pooling, or multi-replica writes.

## User Scenarios

- **Scenario 1 — Operator runs the stack with Postgres:** When the operator
  sets `DATABASE_URL` and runs `./start.sh`, the backend stores all state in
  Postgres; restarting the API restores the same state.
- **Scenario 2 — Operator applies a migration:** When a new numbered SQL file
  is added to `backend/migration/` and `python -m migration.run` is executed,
  only not-yet-applied scripts run, each in its own transaction.
- **Scenario 3 — Isolation:** When Temporal upgrades or re-creates its
  database objects, the Control Center data in the `lcc` database/schema is
  untouched.

## Functional Requirements

- **FR-1:** The backend MUST connect to Postgres using `DATABASE_URL`
  (`postgresql://…/…`), MUST NOT fall back to SQLite when it is set, and MUST
  use a dedicated role and database distinct from Temporal's.
- **FR-2:** A one-shot bootstrap script MUST be idempotently create the `lcc`
  role (with a dedicated password) and the `lcc` database, connecting as the
  Temporal admin over the admin `postgres` maintenance database.
- **FR-3:** Migrations MUST be numbered SQL files in `backend/migration/`,
  tracked in a `schema_migrations` table, applied in lexical order, each in its
  own transaction, and idempotent across re-runs.
- **FR-4:** The Postgres realization of the storage model MUST keep the
  aggregate persistence shape: a single `aggregates(collection, id, ord, data)`
  table inside the `lcc` schema (JSON documents), the same rows the SQLite
  implementation writes today.
  *(amended 2026-12-25 by [spec 007](../007-planning-source-fields/spec.md)
  FR-2: plus read-only query columns computed from `data`.)*
- **FR-5:** `PgDatabase` MUST provide the same seam as the SQLite `Database`
  (`has_data`, `load_into`, `save`, `close`) so `build_control_center` composes
  either backend without application/domain changes.
- **FR-6:** Tests MUST be able to run against Postgres when reachable
  (`LCC_PG_TEST=1`) and MUST skip cleanly otherwise; the default test path
  stays in-memory SQLite and fully offline.

> **Amendment 2026-12-25** (found running against a live Postgres): FR-7–FR-10
> and AC-5–AC-8 added; FR-3's "lexical order" is superseded by FR-7's version
> order.

- **FR-7:** The runner MUST apply scripts in version-number order (`V2` before
  `V10`) and MUST stop at the first failing script: every earlier script stays
  applied and recorded, the failing one is rolled back, later ones are not
  attempted, and the runner exits non-zero naming the failure.
- **FR-8:** Migration bookkeeping and objects MUST land in schema `lcc`
  whatever the connecting role or session `search_path`, and the runner MUST
  NOT change role settings beyond the target database.
- **FR-9:** Connecting the backend to a database whose schema is not migrated
  MUST fail with an error that says so and names how to migrate (P9).
- **FR-10:** `start.sh` MUST apply pending migrations before starting the
  backend when `DATABASE_URL` is set, MUST NOT start the backend when they
  fail, and MUST NOT run the migrator when `DATABASE_URL` is unset.

## Constraints & Assumptions

- The Postgres server is the one from `../docker/temporal` (v16, host port
  5432, admin `temporal/temporal`); start it with
  `docker compose -f ../docker/temporal/docker-compose.yml up -d postgresql`.
- Bootstrap requires admin rights; the runtime user (`lcc`) needs only
  connect/CRUD on the `lcc` schema of the `lcc` database.
- Postgres-specific SQL never leaves `app/infra/pg.py` and `migration/`.

## Acceptance Criteria

- [ ] **AC-1:** With `DATABASE_URL` set, starting the app seeds into Postgres on
      first run and restores the same state after a restart (no SQLite file
      created or read).
- [ ] **AC-2:** Running the migration runner twice leaves one row per script in
      `schema_migrations` and does not re-apply applied scripts.
- [ ] **AC-3:** `aggregates` lives in schema `lcc` of database `lcc`; Temporal's
      tables are untouched.
- [ ] **AC-4:** With `DATABASE_URL` unset, behavior is exactly as before
      (SQLite); tests pass offline unchanged.
- [ ] **AC-5:** With scripts V1 (ok), V2 (broken), V3 (ok), the runner exits
      non-zero; only V1 is applied and recorded, V3 is not attempted (FR-7).
- [ ] **AC-6:** Migrating through a session whose `search_path` is `public`
      still creates `schema_migrations` only in `lcc`, and the role's
      `search_path` setting is scoped to the migrated database (FR-8).
- [ ] **AC-7:** Connecting to an unmigrated database raises an error naming
      the migration command (FR-9).
- [ ] **AC-8:** `start.sh` runs the migrator before the backend when
      `DATABASE_URL` is set; a failing migration leaves no backend running; with
      `DATABASE_URL` unset the migrator is not run (FR-10).

## Open Questions

None.
