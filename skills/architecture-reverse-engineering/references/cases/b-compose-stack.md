---
case: b
name: compose-stack
shape: The repo assembles a local or sandbox stack from public images (a large compose file, connector and job definitions, operating scripts) instead of building one service
---

# Case B — Compose stacks

**Use when the target repo is a stack, not a service**: a `docker-compose.yml` (or several) that
wires public images together (database, broker, stream processor, search engine, UIs), plus the
small things the repo owns: connector definitions, job projects submitted to a cluster,
migrations, index templates, notebooks and the scripts that operate it. Typical examples: a
local data pipeline, a dev environment, a demo or lab stack.

The evidence rules of [`../classification.md`](../classification.md) don't change, and its
*Verify before you write* checks matter most here: in a stack, most mistakes are wiring and
version mistakes, not missing components.

## How to recognise a compose stack

Strong signals (any two → treat as this case):

- One or more compose files with **many services** (≥ 4), most of them `image:` lines, few or no
  `build:` lines.
- Connector or job **definitions** as data: JSON/YAML with a connector class, a job jar or
  module, an SQL script per stream.
- Several small projects in sub-folders that build artefacts **for** a stack service (a job jar
  submitted to a cluster, a plugin, a UDF), each with its own manifest.
- An operations layer: `scripts/`, a `Makefile` or task runner calling `docker compose`, health
  checks, `.env` carrying ports and versions.
- Notebooks or consoles used to explore the stores.

Not this case: a service repo whose compose file only brings up its own dependencies for local
tests (that's the default process; the compose file is just evidence for its middleware).

## File kinds in a compose stack (and what each reveals)

| Kind | Recognise by | Reveals |
| --- | --- | --- |
| **Compose services** | `services:` entries with `image:` | One runtime component each. Image + tag is its runtime spec; `ports:` is its host surface; `depends_on` / `healthcheck` give start order, not data flow |
| **Profiles and one-shots** | `profiles:`, `restart: "no"`, a `command:` that exits | Tools that run on demand (migrations, seeders, loaders). Draw them as dashed tooling, not as always-on services |
| **Mounts** | `volumes:` bind mounts | Which repo files actually reach a container (init scripts, configs, plugins, job jars). Every owned file should map to one; one that maps to nothing is a *Wiring* finding |
| **Env interpolation** | `${VAR}` / `${VAR:-default}` in compose, values in `.env` | Versions, ports, credentials' **key names**. Resolve the value from `.env` and cite both (the gate only sees `.env` key names) |
| **Listeners and addresses** | broker listeners, `host.docker.internal`, `localhost:<port>` in configs | Which clients talk over the internal network vs the host port. A client on the host address is a portability finding |
| **Connector / job definitions** | JSON/YAML registered over REST, job projects with a manifest | One component per connector or job: source/sink class, the exact topics, slots, groups, indices it reads and writes. They fill the producer / consumer matrix |
| **Job projects** | sub-folder with its own build file, artefact submitted to a cluster | Language and library pins of the job; compare its framework version with the cluster image (*Version skew*) |
| **Store definitions** | migrations, index templates, ingest pipelines, schemas | What the stack owns inside each store (schemas, indices, pipelines): the store is shared infrastructure, the definitions are owned |
| **Operations layer** | `scripts/`, task runner, health script | The upstream entry point (operator / agent) and the endpoints each component exposes |

## Classification adjustments

- **The service is the stack.** The middle subgraph holds the stack's runtime services; the repo's
  own artefacts (definitions, jobs, migrations, templates) form their own group, "code owned here",
  separate from "runtime images". Upstream is the operator, the scripts and the notebooks; there is
  usually no external caller.
- **Containers are not all middleware.** A database or broker image is middleware; a UI image
  (broker console, search UI) is a downstream reader; a migration image is tooling.
- **Connectors and jobs are the edges that matter.** Draw each connector or job as a node between
  the stores it joins, with the exact topic, slot, index or group names on its edges (copied, in
  the components table, in backticks).
- **Two paths to the same sink are both real.** When a connector path and a job path both write to
  one store, draw both and name the index or table each one writes.

## Honesty additions

- **Unpinned images** (`:latest`, no tag) are a runtime-specs finding: "not pinned".
- **Published ports with nothing behind them** and **placeholder folders** are ⚠ clues, low
  confidence.
- **Sample and legacy projects** keep their own rows, with what they target today (topic, cluster
  address, version). If their targets don't exist in the stack, say so: it is the most useful
  thing a reader learns about them.
- **Security off is a finding, not a gap**: plaintext listeners, disabled auth and fixed
  credentials are stated per component (key names, never values).

## Output adjustments

- **Summary**: say it is a stack, what flows end to end, and how it is operated.
- **Diagram**: subgraphs "code owned here" and "runtime images" inside the stack; stores in
  downstream; UIs in downstream or cross-cutting; external downloads (plugin registries, artefact
  hubs) as dashed cross-cutting nodes.
- **Runtime specs**: one row per image (exact tag, resolved from `.env` when interpolated), one row
  per job project (language, framework, connector pins), and a version-skew row for each mismatch.
- **Components not defined in this repo**: drift rows, unwired files, one-sided topics, version
  skew, published ports with no user.
