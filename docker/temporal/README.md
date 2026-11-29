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

## Troubleshooting

### Web UI loads a blank page (Chrome 158+)

Symptom: <http://localhost:8080> returns `200` and the HTML shell, but the page stays
empty. The server and API are healthy. The browser console shows CSP violations like
`Refused to load the script ... because it violates the following Content Security Policy
directive: "script-src 'nonce-…' 'strict-dynamic'"`.

Cause: the UI sends a `Content-Security-Policy` header with `script-src 'nonce-…'
'strict-dynamic'`. The SvelteKit app loads its code chunks through
`<link rel="modulepreload">`, which carries no nonce. Older Chrome allowed those preloads;
Chrome 158 enforces `'strict-dynamic'` on them and blocks every chunk, so the app never
boots. Other browsers, and Chrome before 158, still render it.

Fix: use UI **`2.58.1` or newer**. That release sends nonces on the modulepreload links
([temporalio/ui#4125](https://github.com/temporalio/ui/issues/4125), fixed by
[temporalio/ui#4126](https://github.com/temporalio/ui/pull/4126)). The version is pinned in
[.env](.env) (`TEMPORAL_UI_VERSION`). Apply it with:

```bash
docker compose up -d temporal-ui   # pulls the new image and recreates the container
```

Then hard-reload the page (Cmd-Shift-R). Don't pin the UI below `2.58.1`.

## Files

* `scripts/setup-postgres.sh` — schema setup (copied from samples-server)
* `scripts/create-namespace.sh` — namespace bootstrap (copied; fixed upstream `$MAX_ATTdMPTS` typo)
* `dynamicconfig/development-sql.yaml` — dev dynamic config
