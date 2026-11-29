---
case: a
name: infra-configs
shape: The repo declares deployments instead of containing an app (CD app definitions, chart pins, values overlays, CRD instances)
---

# Case A — Infra-config repos

**Use when the target repo is not an application but the platform that declares
applications**: infra-config repositories (deployment declarations reconciled by a
CD controller), Helm charts, Kubernetes manifests, and app-values trees. The
shipped scanner (`scripts/scan_repo.py`) was built for app repos; this case tells
the agent what to look for in an infra-config repo, what each file kind means
there, and how to turn declarative resources into the same component-diagram
output. Load it at step 2 (right after the scan) whenever the repo matches the
signals below.

Infra-config repos follow the same evidence rules as app repos: every component
cites a file, guesses are ⚠ with confidence, no secret values. Only the
*what to look for* changes.

## How to recognise an infra repo

Strong signals (any two → treat as infra case):

- Deployment tooling at the root: CD/reconciliation controllers configured by
  declaration (`argocd`, `flux`, `kustomize`, `skaffold`, `helmfile`) rather
  than a build file.
- App entries that only point at a chart and a values overlay — files with a
  handful of keys like `chartPath`/`chart`, `namespace`, `serviceName`/`name`,
  `targetRevision`/`branch` — one pair of files per environment/region
  combination.
- Version-pinned wrapper charts whose only job is to depend on a chart from an
  internal registry (name, version, dependency list in a chart manifest).
- Values trees that mirror a path taxonomy rather than an application: nested
  directories that vary by environment, cloud provider, or region, merged in
  order of depth.
- Mostly YAML, no compilable source: `files_by_kind` shows `config`/`infra`
  dominant and `source` absent or tiny.
- An onboarding script/scaffold that generates the above per new service.

Note that an infra-config repo usually contains *two* distinct graphs: the **declared
workloads** (the apps/operators it reconciles — each chart+values combination
is a component) and the **delivery system itself** (the CD controller, its
apps, the chart registry, the CI that triggers syncs). Draw both layers, and
keep them visually separate in the diagram.

## File kinds in an infra repo (and what each reveals)

| Kind                                    | Recognise by                                                                                         | Reveals                                                                                                                                                                                                                                                                                                                                    |
| --------------------------------------- | ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Operator app definition**             | Small file: chart reference + namespace + service name + git revision, grouped per env/region        | The unit of deployment: which chart, which target cluster/namespace, which branch tracks it, blue/green or canary overlays. The `serviceName` is the component name                                                                                                                                                                        |
| **Helm chart pin** (`Chart.yaml`-style) | name, version, appVersion, dependency on a registry                                                  | The real chart + version per environment. Watch for: same dependency pinned at different versions per environment (version skew), wrapper charts whose name differs from the dependency they pin (copy-paste lineage), stale comments inherited from sibling charts                                                                        |
| **Values overlays**                     | Nested per env/provider/region; base → env → region merge                                            | The effective spec: resource name, image/OS version, sizing (replicas, cpu/memory requests+limits, disk, storage classes), node pools/selectors, feature toggles, auth/secret references (names only), disable/enable flags. Empty overlay files are the norm — blue/green tracks that carry no config divergence are a finding, not noise |
| **CRD instances** (`kind:` blocks)      | `apiVersion: <operator-domain>/…` + `kind:`                                                          | The actual workload declared: database, cache, search cluster, queue operator resource. The operator domain (e.g. `*.io`, `*.k8s.elastic.co`-style) names the platform; the instance name + namespace name the component                                                                                                                   |
| **Cross-resource wiring**               | Fields referencing other clusters/services: remote-cluster/seed lists, replication, peer registries  | Federation edges between components — often the only place a cross-region or cross-team link is visible. Entries that are name-only (no seeds/hosts) mean connection details live in the chart or elsewhere: mark medium/low confidence                                                                                                    |
| **Secrets wiring**                      | ExternalSecret/sealed-secret/vault references with a vault path or secret name                       | Auth edges. Record secret *names/paths* and which component consumes them; never values. A vault path is also an evidence trail for which consumer uses which store                                                                                                                                                                        |
| **Consumer references**                 | Env vars in app-values pointing at hosts/URIs of other components (`*_HOST`, `*_URI`, `*_CLUSTER_*`) | Downstream edges *from* workloads *to* infra, without leaving the repo. Note in-repo service names vs operator-native service names — two naming conventions for the same component is a finding                                                                                                                                           |
| **Scaffold/onboard config**             | Script + template that generates app entries                                                         | Confirms the app-definition format and the intended env/region taxonomy. Also lists the chart catalogue                                                                                                                                                                                                                                    |
| **Catalog / ownership metadata**        | Catalog-info style manifests                                                                         | Component name, owner team, lifecycle — use as the component identity before falling back to path names                                                                                                                                                                                                                                    |

## Reading the path taxonomy (folders as clues, not facts)

Directory names are **evidence to interpret, never structure to trust**. Two
orthogonal axes usually hide in the same path, and confusing them corrupts the
whole diagram:

| Axis                   | Typical markers (verify per repo)                                                                                   | What it decides                                                                                        |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Environment / maturity | terms implying progression: build-up stages, names like stage 0/1/2, copies of the same app at increasing stability | Which deployments are real vs preview/scratch; whether non-prod runs the same topology or a shrunk one |
| Provider / platform    | cloud provider names, on-prem markers, country-cloud variants                                                       | Different clouds for the same service → separate component instances per provider                      |
| Region / placement     | geo codes, city/area codes, numbered zones, distance-coded names                                                    | Availability and data-residency topology; drives the diagram's grouping                                |
| Cluster / partition    | cluster identifiers in the path                                                                                     | The unit the deployment actually lands in                                                              |
| Release track          | color words (blue/green), track words (a/b, canary)                                                                 | Two CD app entries for one component; usually only one carries real values                             |

Procedure: (1) collect all first/second/third path segments across app
definitions; (2) for each, test the axis by checking whether the values are
ordered (env), enumerable geographies (region), or independent (provider);
(3) state the inferred taxonomy in the doc with example paths; (4) never
hardcode a specific folder word — a new repo may use different tokens for the
same axis.

## Infra-specific classification adjustments

Map onto the standard buckets:

- Each declared workload (app definition + chart + merged values) → **service**
  layer node, one per (service × environment-facet) that differs structurally.
  Same chart, same values shape, only region differs → one component with a
  topology table, not N nodes.
- The CD controller and its application CRDs → **cross-cutting**
  (delivery), with dashed edges to every deployed component.
- Chart registry, artifact registry, CI triggers → **cross-cutting**.
- External Secrets operator / vault sources → **auth** edges; the operator is
  a cross-cutting node.
- Remote-cluster/peer registries between workloads → **downstream** edges
  between the workload nodes (bidirectional where mutual).
- Operators whose CRDs are consumed but defined elsewhere → **inferred (⚠)**:
  the CRD kind is evidence the operator exists, not the operator itself.

### Version and skew findings (infra's "runtime specs")

The general *Version skew* check of [`../classification.md`](../classification.md) applies; infra
repos add the per-environment view. The runtime-specs table gains these rows — each citing the values file that
pins it:

- Declared platform version per component (e.g. a database/search-engine
  version in values) vs the chart's `appVersion` — a mismatch is a finding
  (values win; the appVersion is metadata, not the deployed version).
- Version spread of the *same* component across environments/regions — drift
  (one region on a newer minor) is a finding worth surfacing.
- Sizing asymmetry across regions of the same component (counts, memory,
  disk) — present as a per-region topology table.

### Honesty additions for infra

- **Empty overlays are data**: report "blue track exists but carries no
  config" rather than omitting it.
- **Vestigial deployments are data**: an app defined for an environment/region
  where its target cannot exist (e.g. pointing at an in-cluster address of
  another region) is an anomaly to report, not to silently drop.
- **Absent controls are findings**: if no snapshot/backup, PDB,
  updateStrategy, or TLS config appears anywhere in the values, state "not
  configured in this repo (chart-internal or managed elsewhere)" instead of
  assuming it exists.
- **Connection details live somewhere else**: name-only references (a remote
  cluster by name, a secret by name) mean the actual seeds/hosts are templated
  in a chart from a registry — mark confidence medium and name the missing
  repo as the open question.

## Output adjustments

Use the same component-diagram template with these substitutions:

- *Summary*: state the deployment model (CD controller, chart source),
  the number of distinct components and the env/region spread.
- *Component diagram*: one subgraph per environment facet is usually clearer
  than per architectural layer; keep a separate dashed subgraph for the
  delivery system (controller, registry, CI).
- *Components and evidence*: add a column (or fold into *What flows*) for
  **environment/region instances** (e.g. `prod in 4 regions`), citing the app
  definitions.
- *Runtime specs*: platform versions, chart versions per environment, storage
  classes, node pools — with the skew findings above.
- *Components not defined in this repo*: operators, the internal chart
  (registry-only), out-of-repo services referenced by name, and any
  "deployed elsewhere, referenced here" system, each with the clue and
  confidence.
