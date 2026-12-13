# Two-pass plan — {skill-name}: {create | refactor}

<!-- Template for pass 1 of ../skill-factory-two-pass.md. Copy it outside the skills folder and fill it in. Pass 2 executes it. -->

| Field | Value |
| --- | --- |
| Ask | {the user's request, verbatim} |
| Skill | `<skills-dir>/{skill-name}/` |
| Base | {`git rev-parse HEAD`} + {`git status --short` of the touched paths} |
| Decisions | {catalog decision from skill-factory step 2, design choices, answers to questions} |
| Status | pass 1 done / pass 2 in progress / pass 2 done / stopped at task {n} |

## Tasks

<!-- One row per state-changing action, in execution order. Kind: create | edit | move | delete | run | check | stage. -->

| # | Done | Step | Kind | Target | Action |
| --- | --- | --- | --- | --- | --- |
| 1 | [ ] | {factory step} | create | `{path}` | content below (§1) |
| 2 | [ ] | {factory step} | edit | `{path}` | old → new below (§2) |
| 3 | [ ] | 7 | check | `{name}/scripts/` | `{test command}` → exit 0 |
| 4 | [ ] | 7 | check | `{name}/` | leak scan: terms `{…}` → no hits |
| 5 | [ ] | 8 | stage | `{paths}` | `git add {paths}`, then `/change-management-1-stage` → `/change-management-9-log` |

## Task details

### §1 {path}

```
{exact file content}
```

### §2 {path}

Old:

```
{exact text, unique in the file}
```

New:

```
{replacement}
```

## Pass 2 log

<!-- Filled in pass 2: task #, result, and why it stopped if it did. -->
