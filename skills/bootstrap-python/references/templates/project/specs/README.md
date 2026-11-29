# Spec Kit — {{TITLE}}

Specification documents for building {{PROJECT_NAME}}, following the GitHub Spec-Kit flow:
**constitution → spec → plan → tasks**.

```text
memory/constitution.md       # ratified, versioned principles — the compliance gate
specs/
├── _templates/              # spec / plan / tasks meta-templates
└── NNN-<feature>/
    ├── spec.md              # WHAT and WHY (no tech)
    ├── plan.md              # HOW (architecture, stack, Constitution Check)
    └── tasks.md             # ordered build steps
```

## Adding a feature

1. Copy `_templates/spec-template.md` to `specs/NNN-<short-name>/spec.md` (next free number).
2. Once the spec is reviewed, add `plan.md` and `tasks.md` from the templates.
3. Later features win over earlier ones on conflict; note the amendment in the earlier spec.

4. Add the feature to the list below (unticked) in the same change as its `spec.md`.

## Features — implementation status

This list is the **single place** that tracks implementation status (never `AGENTS.md`).
Tick a requirement `- [x]` when its code **and** linked tests (`test_..._frN`) have landed and
`uv run --extra dev pytest` passes; tick the feature when all its requirements are ticked.

- [ ] **001 — [{{PROJECT_NAME}}](001-{{PROJECT_NAME}}/spec.md)** — no requirements yet
  - [ ] FR-1 …

### Backlog — not yet specced

- [ ] …
