# Eval cases — registry

Each case pins **one** behaviour, following `skill-maintainer/references/templates/eval-case.md`.

| Case id | Behaviour | Input | Kind | Test |
| --- | --- | --- | --- | --- |
| a-identical-moves | Identical same-name pairs become staged `R` renames; new untracked files stay untouched | 3 notes moved into a sub-folder + 1 new file (synthetic) | script | `test_e1_identical_moves` |
| b-dry-run-idempotent | `--dry-run` changes nothing; a second real run is a no-op | same fixture | script | `test_e2_dry_run_then_idempotent` |
| c-modified-held | Content differs → `modified`, left alone; `--include-modified` renames and keeps the edits | 1 moved + edited file | script | `test_e3_modified` |
| d-ambiguous | Two candidates with no unique identical one, or one candidate claimed twice → `ambiguous`, nothing moved | README.md ×2, n.md ×2 | script | `test_e4_ambiguous` |
| e-unique-identical-wins | Several candidates, exactly one identical → that one is used | x.md moved + a different x.md | script | `test_e5_unique_identical_wins` |
| f-real-deletions | No candidate → `no-match`; `git rm`-ed → `staged-deletion`; neither is touched | 1 deleted + 1 git-rm'd file | script | `test_e6_no_match_and_staged` |
| g-agent-handoff | Agent asks only about `modified`/`ambiguous` items (batched), never commits, and offers `/change-management-9-log` | any real run | agent | [`g-agent-handoff.md`](./g-agent-handoff.md) |

## Rules for adding a case

- One behaviour per case. A script case adds a `test_e{n}_*` in `scripts/test_recon.py` and a row here.
- Agent cases name observable evidence (questions asked, commands run, git log unchanged).
