---
name: jira-sync
description: >
  Move planning items between Jira and the Leader Control Center, in both directions, using the
  agent's own Jira login (an Atlassian MCP server) and the Control Center's REST API. Import: a
  Jira project, epic, sprint or time frame becomes initiatives, epics, stories (with their
  sprint) and tasks, stored in the
  database or as Obsidian notes. Export: an epic with its stories and tasks is created in Jira
  and the keys are recorded. Use when the user says "import PROJ from Jira", "import the current sprint",
  "pull what changed this week from Jira", "sync Jira into Obsidian", "refresh the status from Jira", "create this epic in Jira", "export the stories to
  Jira", "which items are not in Jira yet?". Not for reading the Control Center (skill
  `management`) nor for writing notes without Jira (skill `project-management`).
allowed-tools: Bash(curl *127.0.0.1*), Bash(curl *localhost*)
metadata:
  version: "0.2.0"
---

# Jira ↔ Control Center

The Control Center decides what to create, update or skip, and where it is stored. This skill
only carries issues between Jira and its API. Calls, fields and mappings: `references/usage.md`.

`API` is `http://127.0.0.1:8010/api/v1` unless the user says otherwise.

## Rules

- **Nothing is created in Jira before the user confirms the list** of issues to create.
- **The status goes one way:** read from Jira, never written. Do not transition an issue.
- Dry run first, in both directions, and show the result.
- Write notes and links through the API only, never by editing files.
- **Work in slices.** A whole project can take more than the five minutes a call may last.
  Pull one sprint, one epic or one time frame at a time (see below); never a whole large
  project in one call.

## Before starting

1. `GET {API}/jira/status`: `importEnabled` must be true, else `JIRA_BASE_URL` is not set.
   Its `host` must be the site the Jira tools read from: keys of another site would be wrong.
2. If the user names a workspace or product, add `?workspace=NAME` to every call.

With `syncEnabled: true` the service has its own token, and `/jira/pull` and
`/jira/push/epics/{id}` do the whole job: see `references/usage.md`. Give `/jira/pull` the
slice: `{"projectKey": "PROJ", "sprint": "open"}`, `{"epic": "PROJ-1"}` or
`{"updatedSince": "-7d"}`; it reads only that, and the rest in bulk.

## Slices

| The user asks for | Filter (`/jira/pull` body, or `/jira/jql` query) |
| --- | --- |
| a project | `projectKey` (any project, not only the configured one) |
| the current sprint · the next · a given one | `sprint`: `open` · `future` · its id or name |
| one epic, with its stories and sub-tasks | `epic`: its key |
| what changed lately, or between two dates | `updatedSince`, `updatedUntil`: `-7d`, `-2w`, `-12h` or `YYYY-MM-DD` |

Filters combine. A first import of a large project: its epics first
(`issuetype = Epic` in the project), then one sprint or one month of `updated` at a time,
oldest first. Afterwards, `updatedSince` of the last run keeps it current.

## Import (Jira → Control Center)

1. Get the JQL of the slice: `GET {API}/jira/jql?projectKey=PROJ&sprint=open` (same
   filters as above). Import the slice's epics first when they are not imported yet.
2. Search Jira with it, asking for the fields listed in `references/usage.md`, **the sprint
   field included**. **Read every page.** Sub-tasks of an epic's stories need a second
   search: `parent in (PROJ-2, PROJ-3)`.
3. Write the issues unchanged into a file: `{"issues": [...], "dryRun": true}`. More than a
   few hundred issues: split them into several files, epics in the first.
4. `POST {API}/jira/import` each file. Show the user the counts and every `conflict`,
   `skipped` and `error` line with its reason, then send it again without `dryRun`.
5. Next slice, until the scope is covered. Report. A line saying a status "is not in mapping.json" was read from its category: tell the
   user, who may want it added.

On `conflict`, ask which side wins, then send only those issues with `"prefer": "remote"`
(Jira) or `"local"`. Never choose for the user.

## Export (Control Center → Jira)

1. Find the epic: `GET {API}/epics`, or the `management` skill.
2. `GET {API}/jira/export?epicId=ID&projectKey=PROJ`: the items with no key yet, parents first.
3. Read the project's issue types in Jira. For each item take the first of `issueTypes` the
   project has; when `subtask` is true, its sub-task type, whatever its name. No match: stop and
   say which types the project has.
4. **Show the list and ask**: type, summary, parent, and what will differ (`statusWillDiffer`:
   Jira gives its own first status). Wait for a clear yes.
5. For each item, in the given order:
   1. Create the issue. Its parent is `parentKey`, else the key just created for `parentItemId`.
   2. Record it at once: `PUT {API}/jira-links/{collection}/{itemId}` with `{"key": "PROJ-7"}`.
6. If an item fails, leave out its children, go on with the others, and report it. **Before
   creating a failed item again**, search Jira for the same summary under the same parent: it
   may exist without its key recorded. If so, record that key instead.
7. Tell the user which items have a status to set in Jira (`statusWillDiffer`). Do not import
   these before that: Jira's first status would replace theirs. Their first import reports a
   conflict, because nothing was compared yet; `"prefer": "remote"` then settles it.

Running an export again is safe: linked items are no longer listed.
