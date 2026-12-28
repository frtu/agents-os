# Deployment

> MVP-depth spec.

Deployment topology for a single-Portfolio MVP. The design keeps the API
available even when the workflow engine is degraded (Availability NFR).

---

## Components

```
┌────────────┐     ┌──────────────┐     ┌──────────────┐
│  Frontend  │────▶│  Backend API │────▶│  PostgreSQL  │
│  (React)   │◀────│  (FastAPI)   │     └──────────────┘
└────────────┘  ws └──────┬───────┘
                          │ port/adapter
                   ┌──────▼───────┐
                   │   Temporal   │
                   │  (+ workers) │
                   └──────────────┘
```

- **Frontend:** static build served via CDN/host.
- **Backend API:** FastAPI app (REST + WebSocket).
- **Workers:** Temporal workflow/activity workers (may be separate processes).
- **PostgreSQL:** planning, runtime, events, projections.
- **Temporal:** durable execution engine.

---

## Environments

- Local: docker-compose (API, Postgres, Temporal, workers). The backend binds
  to loopback (`127.0.0.1`) by default; binding to another address is opt-in
  (`HOST`) and logs a no-authentication warning until auth lands
  ([feature 003](../features/003-runtime-health-and-local-bind/spec.md) FR-6, FR-7).
- Staging/Prod: containerized services; Temporal managed or self-hosted.

---

## Configuration

- Secrets (provider credentials, DB, Temporal) via environment/secret manager;
  never in code or the event log.
- Provider config and the Capability Catalog are data, not deployment artifacts.
- **Jira (amended 2026-12-25, [spec 005](../features/005-jira-links/spec.md)).**
  Optional `JIRA_BASE_URL` (https) turns on links. Sync also needs
  `JIRA_DEPLOYMENT` (`cloud` | `server`), `JIRA_PROJECT_KEY`, and credentials
  (`JIRA_EMAIL` + `JIRA_API_TOKEN` on cloud, a personal access token in
  `JIRA_API_TOKEN` on server). Tokens live in the environment only and are never
  logged or returned. An invalid base URL stops startup.
- **Extension (amended 2026-12-27, [spec 010](../features/010-story-list-and-extension-start/spec.md)).**
  `LCC_EXTENSION` (`core`, `jira`, `obsidian`, or both separated by a comma; default
  `core`) selects what the start command loads; its `--extension` option wins. With both,
  the first is the primary.
- **Storage (amended 2026-12-27, [spec 012](../features/012-planning-storage-and-exchange/spec.md)).**
  `LCC_STORAGE` (`core`, `obsidian`) says where new Initiatives and imported items are stored.
  Default: `obsidian` when it is the first extension, else `core`. A value the loaded
  extensions or their settings cannot serve stops startup.
- **Obsidian (amended 2026-12-27, [spec 009](../features/009-obsidian-workspaces/spec.md)).**
  `OBSIDIAN_WORKSPACES_PATH` (absolute base path) turns the extension on;
  `OBSIDIAN_WORKSPACE_DEFAULT` sets the default workspace. The host needs `bash`,
  `python3` and the `project-management` skill. An invalid setting stops startup.

---

## Resilience

- API and workers scale independently.
- If Temporal is unreachable: reads (board, timeline, artifacts) keep working;
  execution commands return `503` with a retriable error. See
  [../observability/observability.md](../observability/observability.md).
- Projections are rebuildable from the event log after recovery.

---

## Future

- Multi-Portfolio isolation
- Horizontal scaling of workers per task queue
- Blue/green or rolling deploys with schema migrations
- Additional workflow-engine deployments via adapters
