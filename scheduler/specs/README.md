# Spec Kit — Scheduler

Specification documents for building the scheduler, following the GitHub Spec-Kit flow:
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

## Features

| ID | Feature | Status |
|----|---------|--------|
| 001 | [scheduler](001-scheduler/spec.md) | Draft |
| 002 | [temporal-schedule-client](002-temporal-schedule-client/spec.md) | Draft |
