# Eval cases — project-management

Synthetic cases pinning the skill's contract. Runner: `python3 evals/run_evals.py` (exit 0 = all pass).

| Case | Behaviour | File |
| --- | --- | --- |
| E1 | a-create-project-pages-and-dashboard — one page per name with full schema frontmatter; a dashboard `.base` with a vault-wide `Kind` filter and an embed `.base` filtering on `this.file` | runner E1 |
| E2 | b-idempotent-rerun-skip — second run reports `skipped-exists` / `base-exists`, never overwrites | runner E2 |
| E3 | c-dry-run-writes-nothing — `--dry-run` reports statuses, writes zero files | runner E3 |
| E4 | d-invalid-name-errors — unsatisfiable name → status `error`, exit code 1 | runner E4 |
| E5 | e-full-hierarchy — initiative → epic → story / bug → task, each with the right `Parent` and `Project` | runner E5 |
| E6 | f-wrong-parent-refused — a task directly under a project → status `error`, nothing written | runner E6 |
| E7 | g-portfolio-and-product-trackers — sections added to a workspace page and a product page, second run changes nothing | runner E7 |
| E8 | h-modify-and-soft-delete — `--set` changes only the named properties, `--delete` adds `Deleted: true` and keeps the file, every base view handles the flag | runner E8 |
| E9 | i-owner-on-create — `--owner` writes the assignee to `Owner` of the new page | runner E9 |
| E10 | j-owner-links-to-member-page — a name with a page in `people/members/` is written as `[[page\|name]]` | runner E10 |
| E11 | k-product-line-on-every-kind — written on the project, taken by its children | runner E11 |
| E12 | l-project-links-to-workspace-page — a new project gets the workspace page as `Parent`, which the `Embedded Projects` view filters on | runner E12 |

All fixtures are synthetic temp-dir vaults (`Plan a Garden`, `Paint a Fence`); no real projects, people, paths or dates.
