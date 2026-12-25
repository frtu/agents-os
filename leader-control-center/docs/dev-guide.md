# Developer Guide — Principles & Tips

Practical engineering guidance distilled from the spec-kit, the backend code,
and the start scripts. It does not restate the specs: read
[`../_specs_/constitution.md`](../_specs_/constitution.md) for the principles and
[`../getting-started.md`](../getting-started.md) for setup. This guide covers
the *how* and the gotchas.

---

## 1. Spec-first, in one change

- **Order:** spec → code → tests, landed together
  ([`../AGENTS.md`](../AGENTS.md#workflow--spec-first-mandatory)). A behaviour change
  with no spec is not done; a spec with no test is not done (P7, P8).
- **`spec.md` is what and why; `plan.md` is how.** Keep libraries, files, and
  endpoints out of `spec.md`; put them in `plan.md` (Constitution Check,
  interfaces, test plan).
- **Ids are forever.** FR/AC numbers are never renumbered; dropped ones are
  struck through with a dated reason. Code cites `# spec NNN FR-n`, tests cite
  `# spec NNN AC-n` and end their name with `_acN`.
- **Amend, don't fork.** A feature that changes an area spec adds a dated
  `> Amended by feature NNN` note there and lists it under **Amends**.
- **Status lives in the spec-kit:** the
  [`features/README.md`](../_specs_/features/README.md) index and each `tasks.md`.

## 2. Layers (enforced by `tests/test_constitution.py`)

```text
api/routers ──► application (ControlCenter) ──► domain
                       └──► workflow/port.py ──► adapter (simulation | temporal)
infra (store, event bus, SQLite) is reached by application only
```

- **Routers are thin** (P3): parse, call one facade method, shape the response.
  Need data from `infra/`? Add a facade method (e.g. `ControlCenter.readiness()`),
  never import `app.infra` from `api/`.
- **Engine concepts stay in `workflow/`** (P4): no `temporalio` import, and no
  WorkflowId / RunId / task queue on the wire.
- **Wire models inherit `Schema`** (camelCase). Business models live in
  `domain/models.py` and are mirrored in `frontend/src/types/domain.ts` (P6).
  Operational shapes the frontend never calls (probes) live in `api/schemas.py`.
- **Errors keep their cause** (P9): a caught exception's text reaches the
  Problem+JSON `detail`, the Timeline, or the check's `detail`.

## 3. Local runtime & start scripts

| Script | Role |
| ------ | ---- |
| `start.sh` (root) | Runs backend + frontend side by side; Ctrl+C stops both. |
| `backend/start.sh` | Backend lifecycle: `start` (background) · `fg` (default) · `stop` · `restart [--all]` · `status` · `logs`. |
| `scripts/start-lib.sh` | Shared helpers: `.env` loading, `lcc_log`, `lcc_require`, port checks, process-tree kill. |

- **Config precedence:** shell env > `backend/.env` > script defaults; CLI flags
  win. `.env` is created from `.env.example` on first run and is gitignored.
- **Docker dependency is generic:** `DOCKER_COMPOSE` (file or folder),
  `DOCKER_PORTS`, `DOCKER_READY_CMD`, `DOCKER_UI_PORT`. Compose runs inside the
  stack folder so the stack's own `.env` applies.
- **Who stops the stack:** only the run that started it (`.run/docker.started`
  marker), or `--all`. A stack that was already healthy is reused and left up.
- **Probes:** `GET /health` (liveness, no dependencies) and `GET /ready`
  (`503` + failing check). `./start.sh status` curls `/health`.
- **Safe by default:** the backend binds `127.0.0.1`; `HOST=0.0.0.0` logs a
  no-authentication warning (spec 003).
- **Exit codes:** `2` for an unknown option or a missing prerequisite (uv,
  Docker, compose file).

### Shell gotchas (learned the hard way)

- **`exec` drops traps.** `trap cleanup …; exec cmd` never runs `cleanup`. Run
  the server as a child (`cmd & wait $!`) when the script must clean up.
- **State across invocations needs a file.** A variable set by `start` is gone
  when `stop` runs in a new process — persist it under `.run/`.
- **Every command decides foreground explicitly.** A default of
  `FOREGROUND=true` silently made `restart` block.
- **macOS ships bash 3.2:** no associative arrays, no `${var,,}`, no `mapfile`;
  guard empty arrays with `${arr[@]+"${arr[@]}"}`.
- **Kill the tree, not the pid:** `uv run` → uvicorn → reloader children; use
  `lcc_kill_tree`.

## 4. Testing patterns

- **Offline and deterministic** (P8): `conftest.py` forces in-memory SQLite;
  no Temporal, no network.
- **Use `TestClient` as a context manager** (`with TestClient(create_app()) as c:`)
  so the lifespan runs (store built, startup warnings logged).
- **`settings` is read at import time:** patch the module attribute
  (`monkeypatch.setattr(app.main, "settings", Settings(host=…))`), not env vars,
  for lifespan behaviour; for defaults, `monkeypatch.delenv` then build `Settings()`.
- **Startup logs** go to the `uvicorn.error` logger — capture with
  `caplog.at_level(logging.WARNING, logger="uvicorn.error")`.
- **Simulate a broken dependency** by monkeypatching the infra method
  (`Database.ping`) and asserting the cause reaches the response.
- **Test shell scripts with shims:** put fake `docker` / `uv` / `curl` on `PATH`
  that record `"$PWD $*"`, point `RUN_DIR` at `tmp_path`, pick a free port, and
  always `stop` in `finally` (see `backend/tests/test_start_script.py`).
- **Gate before done:** `cd backend && uv run --extra dev pytest`, and
  `cd frontend && npm run typecheck && npm run build` when the contract moves.

## 5. Security & logging

- No authentication yet: keep the bind on loopback unless you know who can
  reach the port.
- Never put secrets in code, docs, tests, the event log, or log lines; `.env`
  stays gitignored. A generic error message is acceptable only when the real
  one would leak a secret (P9).
- Log under `uvicorn.error` so app lines share uvicorn's format; log absolute
  paths for state files (where data lives is a common surprise).

## 6. Docs sync checklist

When you change… | …also update
--- | ---
an env var, CLI flag, or `start.sh` command | `backend/README.md` (Configuration), `backend/.env.example`, `AGENTS.md` run commands
an endpoint | `_specs_/api/rest-api.md` (before coding), `models.py` ↔ `domain.ts`
a principle | `_specs_/constitution.md` (version bump) first
a new invariant, pitfall, or test pattern | this guide
