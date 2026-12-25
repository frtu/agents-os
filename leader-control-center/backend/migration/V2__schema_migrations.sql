-- spec 004 FR-3 — migration bookkeeping. One row per applied V*__*.sql,
-- written by migration/run.py in the same transaction as the migration.
CREATE TABLE IF NOT EXISTS lcc.schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT ON lcc.schema_migrations TO lcc;
