# Eval: second-brain — refresh indexes product areas and projects

## Case

| Field | Value |
| --- | --- |
| Case id | a-refresh-indexes-areas-and-projects |
| Skill | second-brain |
| Behaviour | Mode C writes one README per non-empty area/project folder and rebuilds the workspace README's two index sections |
| Source | synthetic fixture (`scripts/_fixture.py`: workspace `garden-club`) |

## Input

`scripts/_fixture.py::make_workspace` — areas `entities` (2 pages), `persona` (empty), `features` (pages + a subfolder with its own README), `tools` (hand-written README); projects `initiative-dark-mode`, `product-greenhouse` (8 nested visit folders).

## Run

`second-brain.sh refresh-readmes --workspace {tmp}/garden-club --json`

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | New folder READMEs | script | `entities` and `product-greenhouse` READMEs report `written` |
| 2 | Empty area skipped | script | `persona` reports `skipped-empty` |
| 3 | Index sections placed | script | `## Product area` and `## Projects` exist and precede `## Dependencies` |
| 4 | Nested folders compacted | script | `product-greenhouse/README.md` has a `Folder / Pages` table |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
| | | pass | `run_evals.py` E1 at creation |
