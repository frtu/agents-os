#!/usr/bin/env bash
# spec 004 FR-2 — One-shot idempotent bootstrap of the Control Center's
# dedicated Postgres role and database, isolated from Temporal's persistence.
#
# Connects as the Temporal admin (POSTGRES_USER/POSTGRES_PASSWORD, default
# temporal/temporal) over the `postgres` maintenance database and creates:
#   role  lcc  (password ${LCC_PG_PASSWORD:-lcc})  — LOGIN, no superuser
#   db    lcc  (owner lcc)
# Runtime grants (schema/tables) are applied by V1__aggregates.sql.
#
# Usage:  ./000_bootstrap.sh            (expects the temporal-postgresql
#                                        container up; see README)
set -euo pipefail

CONTAINER=${POSTGRES_CONTAINER:-temporal-postgresql}
ADMIN_USER=${POSTGRES_USER:-temporal}
ADMIN_PASSWORD=${POSTGRES_PASSWORD:-temporal}
LCC_USER=${LCC_PG_USER:-lcc}
LCC_PASSWORD=${LCC_PG_PASSWORD:-lcc}
LCC_DB=${LCC_PG_DB:-lcc}

pg() {
  # -i: forward stdin (heredoc SQL) into the container. `-e PGPASSWORD` with
  # no value copies it from this process's environment, so the password never
  # appears on the docker command line (visible to every local user in `ps`).
  PGPASSWORD="$ADMIN_PASSWORD" docker exec -i -e PGPASSWORD "$CONTAINER" \
    psql -U "$ADMIN_USER" -d postgres -v ON_ERROR_STOP=1 -qtAX "$@"
}

# CREATE ROLE / DATABASE are not transactional; the EXISTS guards make the
# re-run a no-op.
# CREATEDB: the integration tests (tests/test_pg_storage.py) create/destroy
# scratch databases per test. Not SUPERUSER; runtime needs nothing beyond this.
pg <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '$LCC_USER') THEN
    CREATE ROLE "$LCC_USER" LOGIN PASSWORD '$LCC_PASSWORD' CREATEDB;
  ELSE
    ALTER ROLE "$LCC_USER" WITH LOGIN PASSWORD '$LCC_PASSWORD' CREATEDB;
  END IF;
END
\$\$;
SQL

if [ "$(pg -c "SELECT 1 FROM pg_database WHERE datname = '$LCC_DB'")" != "1" ]; then
  pg -c "CREATE DATABASE \"$LCC_DB\" OWNER \"$LCC_USER\";"
else
  echo "database $LCC_DB already exists"
fi

# Future migrations land in the lcc schema; let the owner manage it.
pg -d "$LCC_DB" -c "ALTER DATABASE \"$LCC_DB\" OWNER TO \"$LCC_USER\";"

echo "bootstrap ok: role=$LCC_USER db=$LCC_DB"
