# Log companion — investigation-{slug}-log.md

Use for: the reasoning behind the answers — method notes, trade-offs, why an interpretation
beat another, and superseded claims with their evidence. Every entry dated; nothing here is
current evidence; the main doc never references this file.

Trigger: create it the first time content leaves the main doc (a revised claim, a removed
consideration, a method note) — don't wait for the run to end.

---

```markdown
---
Category: investigation
Tags: [investigation, log, considerations, superseded]
Status: LOG — reasoning and superseded revisions behind [[{main-output-doc}]]
Source links:
- [[{main-output-doc}]]
Created: {date}
Last Updated: {date}
---

# Log — {subject}

Considerations, justifications, and superseded revisions for
[[{main-output-doc}]]. Nothing here is current evidence; the main doc owns the answers.

## Method (workflow)

{How the investigation ran: rounds, sources, tagging scheme. Only as much as needed to
read the log entries.}

## Doc structure rationale

{Why each concept sits in its ring (what it builds on) and why the raw questions were
split / merged that way — one short paragraph.}

## {date} — {what changed}: {topic}

**Superseded answer (v{n}).** {what the earlier revision claimed, with its evidence table
or bullets — verbatim enough to be auditable}

**Why superseded.** {what Proven evidence contradicted it, from where, and how the picture
changed. Absence of evidence never supersedes a claim — it makes it Unverified.}

## Removed considerations (from earlier revisions)

- **{§x.y}** — "{consideration or caveat as it appeared, quoted}"
- {…}
```

Self-review (one minute):
- Is every entry dated and reachable from a main-doc claim that changed?
- Does each superseded entry keep the old evidence (not just the old conclusion)?
- Would deleting this file lose the only copy of any current fact? → if yes, that fact
  belongs in the main doc.
