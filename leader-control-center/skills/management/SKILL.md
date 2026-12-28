---
name: management
description: >
  Read the Leader Control Center's planning and runtime data through its REST API: initiatives,
  epics, stories, tasks, boards, story executions, timelines, human requests (the Attention
  Queue), decisions, artifacts, notifications, schedules, workflow and activity definitions,
  capabilities and providers. Read-only. Use when the user says "list the epics", "show the
  stories of <initiative>", "which stories are blocked?", "what's waiting for me?", "what's in
  the attention queue", "show the tasks of story X", "what happened in execution X", "is the
  control center up?". Not for changing anything (start, approve, retry, create, edit): those
  go through the console or the API's commands. Not for editing the Control Center's code.
allowed-tools: Bash(python3 *management/scripts/lcc_query.py*)
metadata:
  version: "0.4.0"
---

# Control Center queries

One read-only runner reads any concept from the Leader Control Center API and prints JSON:

```bash
python3 <skills-dir>/management/scripts/lcc_query.py [--fields a,b] [--limit N] <concept> [ID] [key=VALUE …]
```

`--help` lists the concepts; `references/usage.md` has the full table (routes, filters, output,
exit codes). Read it before an unusual query.

```bash
Q="python3 <skills-dir>/management/scripts/lcc_query.py"
$Q initiatives                        # Initiative → its epics, story count, open requests
$Q epics                              # every Epic with its Initiative (zero or more each)
$Q epic EPIC_ID                       # the epic + its stories
$Q stories column=Blocked             # every board; initiative=ID narrows
$Q story STORY_ID                     # story + board column + execution + tasks
$Q tasks STORY_ID                     # epic-tasks EPIC_ID: of all its stories
$Q attention                          # open Human Requests, all initiatives
$Q execution EXEC_ID                  # also: timeline, decisions, decision-history
$Q schedules initiative=ID            # also: schedule ID, schedule-runs ID
$Q workflows | activities | capabilities | providers | notifications | health | ready
$Q jira-links PROJ-7                  # which item is linked to a Jira key; `jira` = sync status
$Q get /any/read/route                # escape hatch, GET under /api/v1
```

## The concepts the user names

| The user says… | Concept |
| --- | --- |
| initiative, project, board | `initiatives`, `initiative ID`, `board ID` |
| epic | `epics`, `epic ID` |
| story, card, item on the board | `stories [filters]`, `story ID` |
| task, step of a story | `tasks STORY_ID` (or `story ID`) |
| product, workspace, "only for X" | `workspace=NAME` on any concept; `workspaces` lists the names |
| all runs, "what failed" | `executions`, `executions status=Failed` |
| run, execution, progress of a story | `execution ID` (the id is in the story's `execution`) |
| what happened, history, log of a run | `timeline EXEC_ID`, `decision-history EXEC_ID` |
| waiting for me, needs approval, pending decisions | `attention` (all) or `decisions EXEC_ID` |
| output, document produced | `artifacts STORY_ID`, `artifact ID` |
| recurring, scheduled story | `schedules`, `schedule ID`, `schedule-runs ID` |
| workflow template, blueprint | `workflows`, `workflow ID` |
| capability, provider, model | `capabilities`, `providers` |
| done, finished, in review, backlog | `progress=Approved`, `InReview`, `NotStarted` on `stories` / `epics`; `column=Completed` |
| urgent, top priority | `priority=P0` (highest) … `P4` |
| not in Jira yet | `jira-export EPIC_ID` |
| Jira ticket, PROJ-123, "link to Jira" | `jira-links KEY`; filter rows on `jiraKey=`; `jira` for status |
| owner, assigned to, who works on | filter `assignee.displayName=*name*` on `stories` / `epics` |

Portfolio has no API route: there is a single default portfolio (`portfolioId` on each initiative).

## Ids: opaque at the core, note names on a workspace

Ids are opaque strings — never parse them. On an Obsidian-backed portfolio
(spec 009) an id **is the planning note's name**, and the `project-management`
skill's placement convention names notes `{kind}-{slug}` (`initiative-…`,
`epic-…`, `story-…`/`bug-…`, `task-…`). There, a user naming "epic-onboarding"
means `epic epic-onboarding` — pass it as the id itself, do not resolve the
title. Two consequences of the same convention:

- A bare title also matches the slug after the `{kind}-` prefix: "Weaving"
  matches id `epic-weave` (step 2 below).
- Parent fallbacks line up: the note's `Parent`, else its `Project`; the
  API's `epicId` on a Story is its Epic or, without one, its Initiative.

## Workspace: this skill names it, `project-management` takes a product

**Same name, two words:** the workspace here is the product there. `workspace=seeds` in this
skill shows what `/project-management` recorded with `--product-line "seeds"`.

`workspace=NAME` limits any query to one workspace. `workspaces` gives the names and their type:

- `product`: the items that belong to that product (their own `products`, else their parent's);
- `folder`: a notes workspace (Obsidian extension). It wins over a product of the same name.

When the user goes on to create or import notes with `/project-management`, that skill knows no
workspace, only a product. Resolve the name here first, then pass it on: type `product` →
`--product-line "NAME"`; type `folder` → that folder as `--vault`, with the product the user names.
A name that is not listed yet is a new product: confirm the spelling, then pass it the same way.

## Process

1. **Reach the service:** `health`. Exit `3`: it isn't running. Offer to start the backend
   from `leader-control-center/backend/` with `./start.sh start --no-docker` (the whole stack:
   `./start.sh` in `leader-control-center/`); run it only on a yes. Another host or port: `--url` or `LCC_API_URL`.
2. **Resolve names to ids.** Users name things by title ("the promotion initiative", "the diagrams
   story"). List the parent concept with `--fields id,title` (for stories: `stories
   title=*word*`) and match the title **or the slug after the id's `{kind}-` prefix**. One
   match: use it, and show the id. Several: ask which one, listing the candidates **with their
   ids**. None: say so and show the closest titles.
3. **Ask only for what is missing.** If the question needs a scope you can't infer (which
   initiative? which story?), ask one question naming the candidates. Never guess an id.
4. **Query narrowly:** filter (`column=Blocked`, `execution.status=Failed`, `type=Approval`) and
   trim with `--fields`, rather than dumping a whole board.
5. **Answer in plain words**, not raw JSON: counts, titles and states, with ids in backticks for
   follow-ups. Group stories by board column when listing a board. Times are ISO from the API:
   say which zone they are in.
6. **Outcome** (exit code · `error`):

   | Exit · error | Follow-up |
   | --- | --- |
   | 1 · `not_found` | Wrong id: back to step 2 |
   | 1 · `refused` | Report `message` |
   | 2 · `bad_arguments` | Your call is wrong: check `--help` / `references/usage.md`, fix, retry |
   | 3 · `service_unreachable` | Step 1 |
   | 4 · `server_error` | Report `message` (it carries the API's `detail`); `ready` shows which dependency is down |

## Rules

- Read-only. This skill never starts, approves, retries, creates or edits anything. When the user
  wants a change, say which console action or API command does it; don't call it. That includes
  Jira: attaching keys and import / pull / push / sync are API commands (`/jira-links/…`, `/jira/pull`,
  `/jira/push/…`, `/jira/sync`, with `dryRun` first), not this skill.
- Planning (initiatives, epics, stories, tasks) states intent; runtime (executions, timeline,
  decisions) is what ran. Say which one an answer comes from when it matters ("planned: Ready,
  running: Waiting for approval").
- Field names on the wire are camelCase (`epicId`, `openHumanRequests`): use them in filters
  and `--fields`.
