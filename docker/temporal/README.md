temporal
===

Local [Temporal](https://temporal.io) server for development, backed by PostgreSQL
(persistence + SQL visibility, no Elasticsearch — avoids clashing with `db-elasticsearch` on 9200).

Based on `samples-server-temporalio/compose/docker-compose-postgres.yml`
([temporalio/samples-server](https://github.com/temporalio/samples-server/tree/main/compose)).

## Services

| Service                     | Role                                              | Host port |
|-----------------------------|---------------------------------------------------|-----------|
| `postgresql`                | Temporal persistence + visibility DB              | `5432`    |
| `temporal-admin-tools`      | One-shot: creates DBs and applies schema          | —         |
| `temporal`                  | Temporal server (frontend gRPC)                   | `7233`    |
| `temporal-create-namespace` | One-shot: registers the `default` namespace       | —         |
| `temporal-ui`               | Web UI                                            | `8080`    |

Ports, versions and credentials are in [.env](.env).

## Usage

```bash
docker compose up -d
docker compose ps          # admin-tools / create-namespace should be "Exited (0)"
```

* Temporal gRPC endpoint : `localhost:7233`
* Web UI : [http://localhost:8080](http://localhost:8080)

Check with the [Temporal CLI](https://docs.temporal.io/cli) (`brew install temporal`):

```bash
temporal operator cluster health
temporal operator namespace list
```

Stop (keep data) / stop and wipe data:

```bash
docker compose down
docker compose down -v
```

## Files

* `scripts/setup-postgres.sh` — schema setup (copied from samples-server)
* `scripts/create-namespace.sh` — namespace bootstrap (copied; fixed upstream `$MAX_ATTdMPTS` typo)
* `dynamicconfig/development-sql.yaml` — dev dynamic config
