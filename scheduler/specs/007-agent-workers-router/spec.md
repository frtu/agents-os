# Feature Specification: Modular Agent Workers & Router

**Feature ID:** `007-agent-workers-router`
**Status:** In Review
**Created:** 2026-12-06 · **Last Updated:** 2026-12-06

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

Spec 006 embedded the Temporal skill worker and LLM adapter directly inside the HTTP application
package. As additional domain agents are introduced in separate folders — each with its own
instructions (`AGENTS.md`), skills (`skills/`), and optional task-queue override (`.env`) — the
worker needs to be decoupled from the HTTP application, runnable inside any agent folder, and able
to route requests across agents using a dedicated `router` skill.

By default, when no remote agent folders are configured, the system MUST remain in **simple mode**:
a single local worker block behaving identically to spec 006, with no `router` activity or extra
activity workers added. Only when remote agent folders are configured in a local JSON configuration
file are the `router` skill/activity and multi-agent discovery layered on top of the existing local
worker.

## Goals

- Separate Temporal worker execution from the HTTP scheduling service while keeping `.env`-gated
  activation from the service entry point (`SKILL_WORKER_ENABLED`).
- Preserve **simple mode** as the zero-config default: when no remote folders are configured, run
  only the single local block exactly as in spec 006.
- Enable activity workers to run standalone inside any agent folder, loading that folder's `.env`
  (for task-queue override, falling back to local), `AGENTS.md`, and `skills/` as LLM context.
- Give every activity/agent a discoverable `name` and `description` so requests can be matched to
  the right agent and `task_queue`.
- Provide a dedicated `router` skill (and activity, enabled only when remote folders are
  configured) that reads all available agents/activities and returns the target `task_queue`
  routing decision as JSON without dispatching.

## Non-Goals

- Automatically polling remote agent task queues from inside the local scheduler process: each
  remote agent folder runs its own activity worker process; the local JSON configuration is used
  for discovery and routing metadata.
- Automatic two-step dispatch inside the `router` skill: `router` is route-only and returns the
  routing target JSON for the caller or orchestrator to act on.
- Changing the schedule CRUD REST API or client SDK (specs 002–005).
- Adding tool-calling, streaming, or multi-turn agent loops beyond the spec 006 JSON-out LLM call.

## User Scenarios

- **Scenario 1 — simple mode (default, no remote folders):** As an operator starting the scheduler
  with `SKILL_WORKER_ENABLED=true` and no local JSON config (or an empty remote list), the local
  worker runs as a single block polling `SKILL_TASK_QUEUES` identically to spec 006 — no `router`
  activity is registered and LLM requests keep the exact spec 006 payload shape.
- **Scenario 2 — worker disabled:** As an operator leaving `SKILL_WORKER_ENABLED` unset/false,
  only the HTTP API runs and no worker starts.
- **Scenario 3 — remote folder configured with `.env` override:** As an operator adding a remote
  agent folder in the local JSON configuration whose `.env` sets `SKILL_TASK_QUEUES=finance`, the
  local worker adds the `router` activity on top of the existing local worker, and the discovery
  catalog advertises that agent with `task_queue: "finance"`, its `name`, its `description`, and
  the skills found under its `skills/` directory.
- **Scenario 4 — remote folder without `.env` override:** As an operator referencing a remote
  agent folder that has no `.env` (or sets no task queue), its resolved task queue falls back to
  the local task queue configuration.
- **Scenario 5 — standalone activity worker in an agent folder:** As an agent owner running the
  activity worker against a remote agent folder, the worker polls that folder's resolved task queue
  and injects that folder's `AGENTS.md` and matching `skills/<skill>/SKILL.md` as context when
  calling the LLM.
- **Scenario 6 — routing via the `router` skill:** As a workflow or caller invoking `router` with
  a request payload when remote folders are configured, the `router` activity reads the catalog of
  all available agents/activities (`name`, `description`, `task_queue`, skills), asks the LLM using
  the `router` skill instructions, and returns the routing decision JSON containing the target
  `task_queue` (without dispatching the target activity).

## Functional Requirements

- **FR-1 — Worker separation & `.env` activation:** Temporal worker, workflow, activity, and LLM
  execution MUST be separated from the HTTP API application into a dedicated worker package. The
  HTTP service entry point MUST activate the worker if and only if `.env` / environment configures
  activation (`SKILL_WORKER_ENABLED` truthy); when disabled, no worker is started.
- **FR-2 — Local JSON configuration & simple-mode default:** A local JSON configuration file
  (default `workers.json`, overridable via `WORKERS_CONFIG`) MAY declare remote agent folders.
  When the file is absent or configures no remote folders, the system MUST operate in **simple
  mode**: a single local block behaving identically to spec 006, with no `router` activity and no
  additional activity workers registered.
- **FR-3 — Remote agent folder loading & `.env` task-queue fallback:** For each configured remote
  folder (path resolved relative to the JSON config or absolute), the system MUST inspect:
  - optional `.env` — if it specifies a task queue override (`SKILL_TASK_QUEUES` or
    `SKILL_TASK_QUEUE`), use it; otherwise fall back to the local task queue (`SKILL_TASK_QUEUES`,
    default `skills`);
  - optional `AGENTS.md` — agent-level instructions;
  - optional `skills/` (and `skill/`) directory — skill folders containing `SKILL.md` with skill
    `name`, `description`, and instructions.
  A missing or unreadable configured remote folder path MUST fail with a clear configuration error
  rather than silently dropping the entry.
- **FR-4 — Named & described activities:** Every activity / agent entry MUST carry a non-empty
  `name` and `description` (sourced from the JSON config, `SKILL.md` frontmatter, or `AGENTS.md`
  fallback) together with its resolved `task_queue` and discovered skills, forming a structured
  catalog readable for routing.
- **FR-5 — Agent & skill context in LLM calls:** When executing a skill inside an agent folder
  that provides `AGENTS.md` and/or a matching `SKILL.md`, the executor MUST supply that context to
  the LLM alongside the `(skill, params)` request while preserving spec 006's JSON-object response
  contract and `BusinessException` / `TechnicalException` classification. When no context applies
  (including simple mode), the request shape MUST remain unchanged from spec 006.
- **FR-6 — `router` skill & activity (remote-configured mode only):** A `router` skill MUST define
  how to select a target agent/activity and `task_queue` from the catalog. **Only when one or more
  remote folders are configured**, the local worker MUST register the `router` activity on top of
  the existing local worker. Invoking `router` reads the live catalog of all available agents and
  activities (local block + configured remotes), calls the LLM with the `router` skill and catalog,
  and returns a JSON object specifying the chosen `task_queue` (plus `agent`, `activity`, and
  `reason`) **without dispatching** the target activity. A router LLM response missing a non-empty
  `task_queue` MUST be classified as a `TechnicalException`.
- **FR-7 — Standalone activity worker for any agent folder:** The worker package MUST be
  executable standalone targeting any agent folder (current directory or explicit path), loading
  that folder's `.env` (task-queue override, else local/process env fallback), `AGENTS.md`, and
  `skills/`, and polling its resolved task queue(s) with its activity worker (registering both the
  standard skill execution activity and the folder's named/described activity).

## Key Entities

- **AgentFolder** — A directory representing one agent block (local or remote), resolved with its
  `name`, `description`, `task_queue`, optional `.env` overrides, optional `AGENTS.md`, and
  discovered `skills`.
- **SkillDescriptor** — A discovered skill from `skills/<id>/SKILL.md` with `name`, `description`,
  and body content.
- **ActivityDescriptor** — Routing metadata for an available agent/activity (`name`, `description`,
  `task_queue`, `agent`, `skills`).
- **WorkersConfig** — The resolved configuration containing the `local` block and zero or more
  `remotes`; `is_simple_mode` is true iff `remotes` is empty.
- **RoutingDecision** — The JSON object returned by `router`: `{"task_queue", "agent", "activity",
  "reason"}`.

## Constraints & Assumptions

- Local process hosts the workflow worker, local activity worker, and (when remotes are configured)
  the `router` activity; remote folders run their own standalone worker processes.
- No new third-party runtime dependencies are required for parsing `.env` files, JSON config, or
  `SKILL.md` YAML frontmatter.
- Structured logs MUST continue to omit secrets (API keys, `.env` values) and full payloads
  (carrying forward spec 006 FR-7).
- `start.sh` reads the first `[project.scripts]` entry in `pyproject.toml`; the HTTP scheduler
  entry point MUST remain first so `./start.sh` behaviour is unchanged.

## Acceptance Criteria

- [ ] AC-1 With `SKILL_WORKER_ENABLED` unset, starting the scheduler serves only the HTTP API and
      does not start any worker (FR-1).
- [ ] AC-2 With `SKILL_WORKER_ENABLED=true` and no `workers.json` (or `agents: []`), the worker
      starts in **simple mode**: single local block polling `SKILL_TASK_QUEUES`, no `router`
      activity registered, and LLM calls send the exact spec 006 single-message payload (FR-2, FR-5).
- [ ] AC-3 With a remote folder configured in `workers.json` whose `.env` sets a custom task queue,
      its catalog entry uses that task queue; a remote folder without a task queue in `.env` falls
      back to the local task queue (FR-3).
- [ ] AC-4 Every local and remote agent/activity in the catalog exposes a `name`, `description`,
      `task_queue`, and any discovered `skills/*/SKILL.md` names & descriptions (FR-3, FR-4).
- [ ] AC-5 Executing an activity for an agent folder with `AGENTS.md` and a matching `SKILL.md`
      supplies both as system context to the LLM and returns its JSON object (FR-5).
- [ ] AC-6 When remote folders are configured, the `router` activity is added on top of the local
      worker; invoking `router` supplies `skill/router/SKILL.md` and the full activity/agent
      catalog to the LLM and returns the target `task_queue` JSON without dispatching (FR-6).
- [ ] AC-7 Running the worker standalone against an external agent folder starts an activity worker
      polling that folder's resolved task queue and executes activities using that folder's
      `AGENTS.md` and `skills/` (FR-7).

## Open Questions

- Should a future spec add an orchestrator workflow that calls `router` and then automatically
  dispatches a child workflow or activity to the returned `task_queue`? (Out of scope here;
  `router` is route-only per current requirements.)
- Should remote `.env` files also override `SKILL_LLM_*` settings when running standalone in that
  folder? (Proposed default: yes for standalone worker execution in that folder, falling back to
  process env when unset.)

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md` (P1 spec-first; this file precedes the code).
