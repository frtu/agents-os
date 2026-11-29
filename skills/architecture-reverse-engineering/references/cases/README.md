# Cases — repo shapes

The default process (scan → `references/classification.md` → template) is built for an
**application repo**: a microservice, a monolith or a library with source code. It needs no
case file. A case exists only when a repo shape changes **what to look for**, what each file
kind means, or how the output is laid out. The evidence rules never change.

Loading rule: after the scan (`SKILL.md` step 2), match the repo against the *shape* column and
load **at most one** case. No match → the default process, as is.

| Case              | Shape to match                                                                                                                          | What it changes                                                                                                                      | File                                         |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------- |
| — (default)       | Application repo / microservice: compilable source, manifests, a Dockerfile                                                             | Nothing: `classification.md` + the template, as is                                                                                   | —                                            |
| A — infra-configs | The repo declares deployments instead of containing an app: CD app definitions, chart pins, values overlays, CRD instances; mostly YAML | Infra file kinds, path-taxonomy reading (environment · provider · region · release track), version-skew findings, output adjustments | [`a-infra-configs.md`](./a-infra-configs.md) |
| B — compose-stack | The repo assembles a local or sandbox stack from public images: a large compose file, connector and job definitions, operating scripts; few or no `build:` lines | Service = the stack; code owned vs runtime images; mounts, env interpolation, listeners, connector/job wiring, job-vs-cluster version skew | [`b-compose-stack.md`](./b-compose-stack.md) |

## Case file contract

- Frontmatter: `case` (letter), `name` (slug), `shape` (one line, the same as the registry row).
- Body: *How to recognise* (signals) → *File kinds* (what each reveals) → *Classification
  adjustments* (mapped onto the standard buckets of `classification.md`) → *Honesty additions* →
  *Output adjustments* (substitutions in the template's sections). Cite `classification.md` and
  the template; never restate them.
- Generic only: tool categories and public tool names as recognition signals, never an
  organisation's repo, cluster, region or service names (those go in the local signals overlay).

## Growing the library

- Add a case only for a **new repo shape** that changes what to look for (e.g. a data-pipeline
  repo, a mobile app, a monorepo of many services), not for each repo scanned. A variant of an
  existing shape goes into that case.
- One file `{letter}-{slug}.md` + one row here. `SKILL.md` doesn't change.
- A rule that turns out to apply to every shape moves up into `classification.md`.
- Next free letter: **c**.
