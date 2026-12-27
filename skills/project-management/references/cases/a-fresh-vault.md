---
case: a-fresh-vault
vault-shape: fresh vault, no vault/ tree, no existing PM system
pattern: default paths; base + pages land together in one folder
---

# Case A — Fresh vault

A brand-new Obsidian vault with no `vault/wiki/` tree and no prior PM system.

## Input

```
my-vault/
└── .obsidian/
```

Invoked as:

```bash
scripts/project-management.sh "Plan a Garden" --vault my-vault
```

## What the scaffold does

- `--notes-dir` falls back to `projects/` (the `vault/wiki/projects` default
  does not exist), so `my-vault/projects/` is created holding:
  - `project management.base` — the dashboard (one view per kind, Attention,
    Project Board cards, Archive)
  - `project management embed.base` — the views embedded in pages
  - `initiative-plan-a-garden/initiative-plan-a-garden.md` — the project's
    own subfolder, schema frontmatter + body skeleton (placement convention)
- `vault-scan` reports `kind_notes: 1`.

## After scaffolding (agent judgement)

- Fill Goal/Scope; leave the embed line intact.
- Tell the user to enable the Bases core plugin (Settings → Core plugins) if
  the vault is new, since a fresh vault may not have it on yet.
- Pair a note template with the New button per kind only when the user asks
  for tasks/epics (out of scope for the default page).
