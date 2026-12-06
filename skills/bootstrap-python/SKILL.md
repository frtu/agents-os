---
name: bootstrap-python
description: >
  Bootstrap a new, empty Python project skeleton with uv + hatchling (pyproject.toml, an
  application package with a CLI entry point, a pytest smoke test, .gitignore, .env.example,
  README, an executable start.sh to start/stop it via uv, optionally with a docker compose stack,
  by default a FastAPI HTTP service exposing Swagger UI at /api (--no-api for a plain CLI), and a
  docs/architecture-<name>.md component-diagram skeleton agents keep current) and a spec-first Spec-Kit layout (memory/constitution.md, specs/README.md,
  spec/plan/tasks templates, a first feature spec), plus AGENTS.md with CLAUDE.md importing it.
  Use when the user says "bootstrap a new python project", "scaffold a python repo",
  "new project with pyproject and speckit", "init a uv project with specs", or "start a
  project like <other repo> but empty". Structure only, no domain content; it does not
  write the specs themselves or add dependencies.
allowed-tools: Bash(*bootstrap-python/scripts/bootstrap_python.py*) Bash(uv *) Read Skill AskUserQuestion
version: 0.9.0
---

# Bootstrap Python

Make an empty but runnable Python project in one pass. It should install, run and pass its
tests on the first try, follow the spec-first workflow, and hold no content copied from
another project. Every file comes from a template the script fills; the agent only picks the
values and handles the result.

## Files

| File | Load when |
| --- | --- |
| `references/templates/project/` | Only to **change the generated format** (add a file, reword AGENTS.md, change `.gitignore`). Edit the template; the next run picks it up |
| [`references/variables.md`](references/variables.md) | **Always**, at step 1: every variable, its rule, and the question to ask when it's missing |
| [`references/usage.md`](references/usage.md) | You need path rules, statuses or exit codes beyond `--help` |

You don't need to read the scripts or templates to run the skill. `--help` and `usage.md` are enough.

## Process

1. **Resolve every variable — gate.** Read [`references/variables.md`](references/variables.md)
   and fill each *ask* variable (`target`, `--name`, `--package`, `--description`, `--python`,
   `--api`/`--no-api`, `--port`, `--docker-path`)
   from the request or conversation context. Ask for **all** missing ones in a single round
   (AskUserQuestion, suggested default first). Validate, show the resolved table, and **do not
   run the script until every variable is resolved.** Defaults are suggestions, never silent
   fallbacks.
2. **Dry run** when the target already has files:
   ```bash
   python3 <skills-dir>/bootstrap-python/scripts/bootstrap_python.py <target> [options] --dry-run --json
   ```
3. **Render and verify:**
   ```bash
   python3 <skills-dir>/bootstrap-python/scripts/bootstrap_python.py <target> [options] --verify --json
   ```
4. **Handle each status:**

   | Status | Follow-up |
   | --- | --- |
   | `written`, `skipped-identical` | Nothing to do |
   | `skipped-exists` | Show the file to the user. Re-run with `--force` only if they agree to overwrite it |
   | `verify.ok = false` | Report the failing step (`uv`, `sync`, `test`) and its output. Don't hide it |
   | exit `2` | Bad name, package or template: fix the argument and re-run |

5. **Report** the tree, the commands (`uv sync --extra dev`, `uv run <name>`,
   `uv run --extra dev pytest`, `./start.sh start|stop|status`, `./start.sh restart` for app-only
   or `--all` to also bounce the docker stack), with `--api` the Swagger URL
   (`http://localhost:<port>/api`, plus `/redoc`, `/openapi.json`, `/health`), and the TODO
   placeholders the user must fill: the description,
   the project-specific principles in the constitution (Principle 1 — Spec-first development
   ships pre-ratified; Principle 2+ are placeholders), and `specs/001-<name>/spec.md`.

## Rules

- Never copy content from a reference project the user names. Use it only to confirm the layout.
- Don't add dependencies, features or extra specs. That is the user's next step, spec-first.
  The only shipped dependencies are the `--api` ones (`fastapi`, `uvicorn[standard]`, dev `httpx2`).
- With `--api`, Swagger stays at `/api` (`docs_url`) and its URL is documented in the banner,
  README, AGENTS.md and the architecture doc. Change all four together, in the template.
- With `--api`, the generated AGENTS.md carries the pattern for exposing a feature in Swagger
  (one `<feature>_api.py` router + `install(app)`, `openapi_examples`, one error body, lazy
  downstream dependencies overridden in tests). Keep it in step with `__PACKAGE__/api.py`.
- Implementation status lives only in the generated `specs/README.md` (`- [ ]` / `- [x]` per
  feature and FR; Constitution Principle 1 step 5). Never add a status section to `AGENTS.md`.
- Change the generated format only by editing `references/templates/project/`, never inline.
- The start command lives in `pyproject.toml` (`[project.scripts]`); `start.sh` only reads it.
  Never hard-code a start command in `start.sh`.
- `docs/architecture-<name>.md` is a generic skeleton (same headings as
  `/architecture-reverse-engineering`). Never fill it with guessed dependencies; the generated
  `AGENTS.md` makes agents update it as infra and dependencies are added.
- Docker dependencies go in `.env` as `DOCKER_PATH` (relative to the project root); `start.sh`
  starts/stops that compose stack. Tell the user to `cp .env.example .env` to activate it.
  (Generated `start.sh` also copies `.env.example` → `.env` on first run; `restart` touches only
  the app unless `--all` is passed.)

## Chaining

When the target is inside a git repo, stage the generated files by explicit path, including
`uv.lock` (`--verify` creates it). Then run `/change-management-1-stage` → `/change-management-9-log`.
Never commit.
