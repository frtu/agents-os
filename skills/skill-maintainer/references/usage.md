# skill-maintainer — usage

## Quick start

```bash
S=<skills-dir>/skill-maintainer/scripts

# The skill itself runs through the agent; these are the conversation commands it uses.

# Recent sessions (both OpenCode and Claude Code), newest first
$S/skill-maintainer.sh conversations list --count 10
$S/skill-maintainer.sh conversations list --count 5 --directory /path/to/workspace

# Digest the most recent session (default count=1)
$S/skill-maintainer.sh conversations digest --json

# Digest the 3 most recent sessions in a workspace
$S/skill-maintainer.sh conversations digest --count 3 --directory /path/to/workspace

# Digest specific sessions by id (ses_* = OpenCode, anything else = Claude Code)
$S/skill-maintainer.sh conversations digest --session-id ses_dc8ab9daeffeUyOAPCDI2KD6sq

# Unit tests / deterministic evals
$S/skill-maintainer.sh --test
$S/skill-maintainer.sh --eval
```

## Options (`conversations digest`)

| Option | Effect |
| --- | --- |
| `--count N` | Digest the N most recent sessions. Default 1. Ignored when `--session-id` is given |
| `--directory DIR` | Only sessions whose recorded cwd contains this string |
| `--session-id ID` | Digest this session (repeatable). `ses_*` ids read OpenCode, others read Claude Code |
| `--db-path PATH` | Override the OpenCode db path (tests) |
| `--json` | Print the report as JSON (the agent contract) |

## Digest JSON contract

```json
{"digests": [{"session": {"session_id": "…", "backend": "opencode|claude",
                           "title": "…", "directory": "…"},
              "status": "read | read-error",
              "error": "…",
              "digest": {"user_prompts": ["verbatim user asks, deduped, newest first"],
                          "plan_steps": ["[status] step — the LAST todo snapshot"],
                          "questions": ["clarification questions asked, with options"],
                          "answers": ["the user's answers"],
                          "files_touched": ["paths seen in write/edit evidence"],
                          "tool_counts": {"bash": 27, "read": 11},
                          "narrative": ["assistant progress texts, truncated"],
                          "errors": ["failed tool calls"],
                          "event_count": 123}}]}
```

Notes: `user_prompts` skips `<command-…>`/system-reminder wrappers; long texts
truncate at 2000 chars (tool snippets at 400) with a `… [truncated, N chars]`
marker; `plan_steps` holds only the final todo snapshot.

## Statuses and exit codes

Per session: `read` | `read-error`. Exit codes: `0` = all read, `1` = nothing
found or ≥1 read-error, `2` = bad arguments.

## Storage backends

| Backend | Location | Read |
| --- | --- | --- |
| OpenCode | `~/.local/share/opencode/opencode.db` (SQLite: `session`, `message`, `part`) | opened read-only (`mode=ro`) |
| Claude Code | `~/.claude/projects/<munged-cwd>/<session-id>.jsonl` | streamed, errors replaced |

`latest_session` merges both backends, OpenCode first on ties (its part model
is richer), newest timestamp wins.

## Reuse as a library

```python
import sys; sys.path.insert(0, "<skills-dir>/skill-maintainer/scripts")
import conversation_lib as clib

sessions = clib.latest_session(3)                       # both backends, newest first
events = clib.read_opencode_session("ses_…")            # uniform event list
digest = clib.build_digest(events, sessions[0])         # the dict the agent reads
```

Utils raise `ConversationReadError`; the orchestrator maps errors to
`read-error` statuses and exit codes.
