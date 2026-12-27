---
name: change-management-9-log
description: >
  Final step in change workflows. Creates a structured commit message from the staged
  changes (the conversation is only supporting context), displays it for user to copy,
  then appends to wiki/log.md. Use after staging or refactoring when ready to document
  the change, or when the user says "gen msg", "commit message".
allowed-tools: Bash Read Edit Glob
---

# Change Management: Log

Final step in any change workflow. Creates a structured commit message and logs it.

## When to Use

Call this skill after:
- `/change-management-1-stage` has staged files
- `/change-management-2-refactor` has moved files
- Any workflow that should be documented before commit

## Source of Truth: the staged changes

The message describes **what is in the git index**, compared with the last commit. Files are
often edited, staged or unstaged by hand after the agent's work, so what the agent remembers
doing may no longer be what gets committed.

| Source | Use it for | Never for |
| --- | --- | --- |
| Staged diff (primary) | What changed: type, subject, file lists, every bullet | — |
| Conversation and caller parameters (supporting) | Why: the trigger, the intent, a decision the diff can't show | Claiming a change that is not staged |

When they disagree, the staged diff wins.

## Input Parameters

All optional, supporting information: check them against the staged diff before using them.

| Parameter       | Description                                         | Example                                          |
| --------------- | --------------------------------------------------- | ------------------------------------------------ |
| `operation`     | Type of operation performed                         | `ingest`, `refactor`, `pre-interview`            |
| `subject`       | Short name for the change set                       | `access-control-systems`, `Candidate Fred T`     |
| `trigger`       | Original user instruction                           | `ingest article on access control`               |
| `input_files`   | List of source files read                           | `raw/notes/article.md`                           |
| `created_files` | List of new pages created                           | `wiki/sources/source-article.md`                 |
| `updated_files` | List of pages updated                               | `wiki/portal.md`                                 |
| `moved_files`   | List of moves (for refactor operations)             | `old/path.md → new/path.md`                      |

## Workflow

### 0. Read the Staged Changes

Every time, even right after `/change-management-1-stage`, or when a message was already
generated earlier in the conversation:

```bash
git status --short                  # staged / unstaged / untracked
git diff --cached --stat -M         # files and size
git diff --cached --name-status -M  # A / M / D / R → Created / Updated / Deleted / Moved
git diff --cached -M                # content: read it, don't guess it from the file names
```

For a large diff, read it file by file (`git diff --cached -- {path}`) rather than skipping
part of it. Then check:

- **Staged but unknown to you** (changed by hand): describe it from its diff.
- **Known to you but not staged:** leave it out of the message.
- **Partly staged** (`MM`, `AM`): describe the staged version only, and tell the user that
  the file has later changes that are not staged.
- **Intermediate states:** compare with the last commit, not with earlier drafts of the
  session. Something added then removed before the commit is not a change.

### 1. Generate Commit Message

Derive `type`, `subject` and the file lists from the staged diff; take `Trigger` from the
user's instruction only if it matches what is staged. Leave out a line that has no content.

Create a structured commit message following conventional format:

**Format:**
```
{type}: {subject}

{operation}: {subject}
Trigger: {original user instruction}
Input: {input_files as comma-separated list}
Created: {created_files as comma-separated list}
Updated: {updated_files as comma-separated list}
Deleted: {deleted_files if any}
Moved: {moved_files if any}
```

Before displaying it, re-read each line: it must point to something in the staged diff.

**Type mapping:**
- `ingest` → `feat`
- `refactor` → `refactor`
- `pre-interview`, `post-interview` → `feat`
- `fix` → `fix`

**Example:**
```
feat: ingest access-control-systems

ingest: access-control-systems
Trigger: ingest article on access control
Input: raw/notes/access-control-article.md
Created: source-access-control.md, rbac.md, abac.md
Updated: portal.md, log.md
```

### 2. Display for User

Output the commit message in a copyable format:

```
╔══════════════════════════════════════════════════════════════════╗
║ COMMIT MESSAGE — copy below                                       ║
╠══════════════════════════════════════════════════════════════════╣

feat: ingest access-control-systems

ingest: access-control-systems
Trigger: ingest article on access control
Input: raw/notes/access-control-article.md
Created: source-access-control.md, rbac.md, abac.md
Updated: portal.md, log.md

╚══════════════════════════════════════════════════════════════════╝
```

### 3. Append to wiki/log.md

Find the most recent log entry (first entry after frontmatter) and append
the change context block.

**Log entry format:**
```markdown
**Change context:**
```
{operation}: {subject}
Trigger: {trigger}
Input: {input_files}
Created: {created_files}
Updated: {updated_files}
```
```

**Location:** Append to the MOST RECENT entry in `wiki/log.md` (the first
`## YYYY-MM-DD` section after frontmatter).

### 4. Stage log.md

```bash
git add wiki/log.md
```

### 5. Report Completion

```
Change logged.

Files staged: {N}
Log entry appended to wiki/log.md

To commit:
  git commit -m "$(pbpaste)"   # if you copied the message
  git commit                   # to edit interactively
```

This is the end of the auto-chain (see the router's Auto-Chaining section) — stop here.
Never run `git commit` yourself unless the user explicitly asks for it in that turn.

## Edge Cases

**Missing log.md:** Warn user but still display commit message. They can create
log.md manually or commit without the log entry.

**No recent entry:** If log.md has no `## YYYY-MM-DD` entries, create a new one
for today's date.

**Nothing staged:** Report "Nothing staged" with the list of unstaged files, and stop. Don't
write a message from the conversation, and don't stage files unless the user asks.

**Unrelated changes staged together:** Write one message covering all of them, and suggest a
split if they would read better as separate commits.

## Integration

This skill is the final step in change workflows:

```
/second-brain-ingest
    ↓
/change-management-1-stage
    ↓
/change-management-9-log  ← you are here
    ↓
user: git commit
```
