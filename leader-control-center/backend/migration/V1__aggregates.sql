-- spec 004 FR-4 — the aggregate persistence model, realized on Postgres.
-- Same rows the SQLite implementation writes (see ../app/infra/db.py): one
-- JSON document per aggregate, `ord` preserving in-list order. `data` is
-- native jsonb so SQL tooling can query it directly.
CREATE SCHEMA IF NOT EXISTS lcc;

CREATE TABLE IF NOT EXISTS lcc.aggregates (
    collection TEXT   NOT NULL,
    id         TEXT   NOT NULL,
    ord        INTEGER NOT NULL DEFAULT 0,
    data       JSONB  NOT NULL,
    PRIMARY KEY (collection, id)
);

-- The runtime role owns the schema (it may be different from the db owner in
-- managed deployments); these grants keep the dedicated `lcc` user sufficient.
GRANT USAGE ON SCHEMA lcc TO lcc;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA lcc TO lcc;
