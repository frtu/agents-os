# Implementation Plan: Collection Lists & Extension Start

**Feature ID:** `010-story-list-and-extension-start` · **Spec:** [`spec.md`](spec.md)
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

## Constitution Check

- [x] P1 Human first — not affected; open Human Requests are shown per Story.
- [x] P2 Planning/Runtime/History — read-only.
- [x] P3 Thin routers — one `ControlCenter.get_stories()` call.
- [x] P4 / P5 Engine and provider independence — not affected.
- [x] P6 Contract lockstep — reuses `StoryCardView`, already in `types/domain.ts`.
- [x] P7 Spec first · P8 Tested — one test per AC, offline.
- [x] P9 Error transparency — unknown Initiative is 404, unknown extension names the values.
- [x] P10 Simplest thing — the list is built from the board projection.
- [x] P11 Ubiquitous language — Story, Initiative, extension.

## Components

- **application/service.py** — `get_stories(initiative_id=None)` flattens `get_board()`
  (FR-1, FR-2). Both extensions override `get_board`, so they inherit it (FR-3).
- **api/routers/** — `GET /stories`, `/epics`, `/tasks`, `/executions`, `/artifacts`,
  `/decisions`, each one facade call (FR-1, FR-7).
- **extensions/together/** — `TogetherControlCenter(JiraControlCenter)` holding the
  Obsidian one: reads concatenate, commands dispatch by owner (FR-8 … FR-11). The order in
  `LCC_EXTENSION` gives the primary; the other side's boards lose the Jira keys it holds.
- **extensions/jira/router.py** — the planning lists with the Jira models, otherwise the
  core response model would drop `jiraKey` / `jiraUrl` (FR-3).
- **main.py** — redirects, left out of OpenAPI (FR-6).
- **backend/start.sh** — `-x, --extension` / `LCC_EXTENSION` picks the ASGI module
  (FR-4, FR-5). **start.sh (root)** passes the option on.

## Interfaces / Contracts

| Method | Path | Returns | FR |
| ------ | ---- | ------- | -- |
| `GET` | `/api/v1/stories?initiativeId=` | `StoryCardView[]` · `404` | FR-1, FR-2 |
| `GET` | `/api/v1/epics?initiativeId=` | `Epic[]` · `404` | FR-7 |
| `GET` | `/api/v1/tasks?storyId=&initiativeId=` | `Task[]` · `404` | FR-7 |
| `GET` | `/api/v1/executions?storyId=&status=` | `StoryExecution[]` | FR-7 |
| `GET` | `/api/v1/artifacts?storyId=` · `/decisions?storyId=` | `Artifact[]` · `Decision[]` | FR-7 |
| `GET` | `/docs` | `307` → `/api` | FR-6 |
| `GET` | `/api/openapi.json` · `/api/v1/openapi.json` | `307` → `/openapi.json` | FR-6 |

`initiative` is accepted as a synonym of `initiativeId`: clients in the log send it, and
ignoring it would return every Story as if it were filtered.

## Test Plan

`tests/test_story_list.py` (AC-1, AC-2, AC-3 Jira, AC-6, AC-7), `tests/test_together.py`
(AC-8 … AC-11), `tests/test_obsidian.py`
(AC-3 Obsidian), `tests/test_start_script.py` (AC-4, AC-5).
