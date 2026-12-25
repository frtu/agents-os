# Eval cases — second-brain

Each case pins **one** behaviour, following `skill-maintainer/references/templates/eval-case.md`. Script cases run in `../run_evals.py` (exit 0 = all pass); agent cases are scored after a real run.

| Case id | Behaviour | Kind | File |
| --- | --- | --- | --- |
| a-refresh-indexes-areas-and-projects | Every non-empty `product/{area}` and `projects/{project}` folder gets a README; the workspace README gets `## Product area` + `## Projects` before `## Dependencies` | script (E1) | `a-refresh-indexes-areas-and-projects.md` |
| b-hand-written-readme-kept | A README without the generated marker is never overwritten, but is still indexed (`skipped-exists`) | script (E2) | runner E2 |
| c-docs-blocks | Every `docs/wiki-schema*.md` and `docs/wiki-architecture*.md` gets exactly one managed block; other docs untouched | script (E3) | runner E3 |
| d-refresh-idempotent | A second refresh changes nothing | script (E4) | runner E4 |
| e-scaffold-workspace | `scaffold-workspace` creates bootstrap, skills/, sessions/, vault/, base + extension docs, and no README | script (E5) | runner E5 |
| f-scaffold-refuses-existing | A non-empty target folder → `exists`, exit 1, nothing written | script (E6) | runner E6 |
| g-new-workspace-needs-readme | A fresh workspace reports `missing-readme` until the agent writes the README | script (E7) | runner E7 |
| h-theme-asked-first | In mode B, the theme is the first question, before any file is read or written | agent | `h-theme-asked-first.md` |
| i-intros-written-for-new-folders | In mode C, every `needs-intro` item gets an agent-written intro before the real run; no default "Index of the …" intro survives | agent | `i-intros-written-for-new-folders.md` |

All fixtures are synthetic (`garden-club`, `Alice`); no real workspaces, people, paths or dates.
