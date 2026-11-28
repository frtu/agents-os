# Output doc — investigation-{slug}.md

Use for: the consolidated answers of one investigation, organised as concentric rings of
concepts (core → composed → peripheral). Created at step 3,
filled through step 4 waves, re-touched at each external-sources round. Companions:
`-log.md` holds the reasoning and superseded content; `-tbd.md` holds open items as checkboxes.

**The doc holds scoped facts.** Each fact carries its maturity (Proven · Documented ·
Reported · Unverified, see `SKILL.md` invariant 1), its evidence, and — in ≤ 1 clause — its
scope ("in the inspected demo job", "access denied, not verified"). No method narrative, no
"this supersedes/corrects" commentary, no workflow steps. One proven value per fact: when
values conflict or depend on a convention, write the proven part plus a one-line flag and
put the detail in the TBD's *Ambiguities & contradictions*. A reader with zero prior
knowledge gets the facts, how solid each one is, and where it stops applying.

---

```markdown
---
Category: investigation
Tags: [investigation, {subject-tags}]
Status: {IN PROGRESS | ANSWERED}
Source links:
- [{source-root}]({link}) — {what lives there}
Created: {date}
Last Updated: {date}
---

# {Consolidated subject — names the domain, not the ad-hoc ask}

{One paragraph: what this doc covers, for whom, and the decision it supports. No method,
no history.}

Maturity: **Proven** reproducible from code/config/data · **Documented** design doc or runbook
· **Reported** interview or stated claim · **Unverified** not found yet, under investigation.

## 1. Core — {what exists and how it is defined / stored}

{One line: what this ring covers.}

### 1.1 {Concept title — a noun phrase, e.g. "Source inventory"}

{Definition: 1–2 lines, in domain-neutral words a newcomer understands.}

| {Instance} | {Attribute} | Maturity | Evidence |
|------------|-------------|----------|----------|
| {name}     | {value}     | Proven   | {permalink at commit, line range} |
| {name}     | {value}     | Reported | {who, when} |
| {name}     | {claim}     | Unverified | not found in {sources searched} |

{Ambiguity flag, one line, only when needed: "{Attribute} depends on {convention/source};
proven: {the part all readings agree on}."}

**Limits.** {Optional: where the concept stops applying.}

### 1.2 {Concept title}

*Evidence checked {date}: {what was inspected}. Not performed: {benchmarks, live inspection,
reconciliation…}.*

## 2. Composed — {how the core is built / combined}

{One line: what this ring covers.}

### 2.1 {Concept title}

{Definition.} Builds on §1.x.

{Observed instances (table or bullets) → Limits → Evidence, as in 1.1.}

## 3. Peripheral — {cross-system, stateful, operational}

### 3.1 {Concept title}

{Definition.} Builds on §2.x.

{Observed instances, with scope notes for blocking gaps ("access denied — not verified").}

#### Limits to assess

{Only for a pattern the reader may adopt. Each limit cites a canonical vendor/standard doc
or a measured threshold from an existing record.}

#### Validation before adoption

| Validation | What must be demonstrated |
|------------|---------------------------|
| {area}     | {measurable check; reuse existing test plans / runbooks} |

*Evidence checked {date}: … Not performed: ….*

## Related

- {pages / docs actually cited above} — {what for}

## Source revisions

| Source | Class | Revision |
|--------|-------|----------|
| {repo web URL} | {production · deploy-config · platform · demo · docs · data} | {short sha, linked} |
```

Section shape (every concept, drop a block only when empty): **Definition** → **Builds on**
(composed/peripheral only) → **Observed instances** → **Limits** (→ *Limits to assess* +
*Validation before adoption* for adoptable patterns) → **Evidence** inlined next to each
fact. Each ring ends with its *Evidence checked* line. Ring intro lines name the 1–2 axes
that separate the ring's concepts (e.g. read vs write, stateless vs stateful).

Evidence format follows the destination (`SKILL.md` step 4): outside the vault, permalinks
pinned to the commit in *Source revisions*, line ranges, no local paths, no private
wikilinks. Inner-ring facts are reused by `§x.y` reference, never restated. Numbers
and quotes are inlined verbatim so later wiki edits can be diffed against this doc.

Section heading = the concept, not the question. The raw questions live in the TBD doc's
*Question traceability* table.


Self-review (one minute):
- Does each concept use only concepts from its ring or an inner one? Is every heading a concept, not a question?
- Does every fact carry a maturity and evidence? Does every Reported fact name who/when, every Unverified one where it was searched?
- Any "false / doesn't hold" resting only on absence? → Unverified + TBD item.
- Any fact with two competing values, or a superlative without its scanned universe? → one proven value + flag, detail to TBD.
- Any verdict opener or opinion adjective? → rephrase neutrally, attributed.
- Would a stranger understand it with no other doc open?
- Any local absolute path, `…/` elision or private wikilink in a doc leaving the vault? → permalink or inline.
- Any fact whose maturity exceeds its source class (demo → production)? → re-scope.
- Any evidence the audience won't act on? → log.
- Is there any sentence about method or history? → move it to the log. (Scope qualifiers stay.)
- Has any answer been contradicted elsewhere? → superseded content must be in the `-log.md`.
