# Guide — Search findability by field type

**Load when:** a spec or pitch claims "users can find X by searching" — to force a per-field matching contract: what a human can type, which mistakes are forgiven, and what the results look like. Pairs with `pain-points-and-evidence.md` (finding-by-search is a workflow slice; vague findability is Case C material).

## The claim to enforce

"Search" is not one feature. Every searchable field has a **type**, and the type decides the matching behaviour. A spec that says "the user can search" without declaring the type is incomplete: the same word covers exact-match IDs and typo-tolerant nicknames, which must behave in opposite ways.

| # | Type | AKA | Examples | Human error to tolerate |
|---|------|-----|----------|------------------------|
| 1 | Identifier | exact / machine reference | UUID, machine ID, payment reference, invoice ID, transaction ID | none — copy-paste |
| 2 | Human label | fuzzy / tolerant match | card name, account nickname, label, beneficiary name | case, accents, typos, aliases |
| 3 | Controlled vocabulary | code list / picklist (the "enum") | currency (HKD, USD), country, status, category | case only |
| 4 | Free text | full-text | description, notes, memo | word order, extra/fewer words |

---

## 1. Identifiers — exact match only

Machine-generated references typed or pasted in full: UUID, machine ID, payment short reference, invoice ID, transaction ID, order number.

- Exact keyword match only. No fuzzy, no synonyms — a one-character difference is a different record; near-misses are dangerous noise.
- Case-insensitive for hex identifiers (`AB12…` = `ab12…`); trim whitespace and copy-paste artifacts.
- Decide explicitly: is a **unique prefix** enough (first 8 chars of a UUID)? Allowed only where the prefix is guaranteed unique in scope.
- "Last 4 digits" is a display convenience, not a search — say so in the spec.

**Spec line:** "Searching `<field>` returns zero or one record, only on full match (case-insensitive, whitespace-trimmed). No typo tolerance; a miss returns 'no results', never near-misses."

## 2. Human labels — tolerant match

Values a human wrote for another human: card name, account nickname, label, beneficiary name. Short strings, typed from memory, on phones.

- Case-insensitive and **accent-folded**: `Frédéric` found by `frederic`.
- **Prefix-as-you-type** (type-ahead): `fred` matches "Frédéric's travel card".
- **Typo tolerance**: 1–2 edits (missing/extra/swapped/transposed char), ranked below exact matches.
- Match on a folded form; always display the real value.

### People names (first / last, legal)
- Fold accents (é→e, ü→u) and decide case-folding surprises up front (`MCDONALD` vs `McDonald`).
- **Short forms are data, not magic**: `Fred` finds `Frédéric` only if the record has an alias/nickname field. The engine folds characters; it cannot invent nicknames. Spec the alias field.
- Legal name vs display name: index both, display one, and say which is which.
- Multi-part names (`Jean-Pierre`, `María José`): any token matches (`jean`, `jose`).

### Organisations
- One entity, several strings: legal name, trade name, acronym — *Amazon Web Services / AWS / Amazon*. Require a curated **alias list** on the record; do not guess acronyms.
- Ignore legal suffixes when matching (`Ltd`, `Inc`, `GmbH`, `SARL`).

**Spec line:** "`<field>` is found case-, accent- and typo-insensitively by full value or prefix. Nicknames, short forms and acronyms match via the record's alias list. Ranking: exact > prefix > fuzzy."

## 3. Controlled vocabularies — fixed code lists (the "enum")

PM-friendly name for enum: **code list / picklist** — a closed set maintained by the system: currency (`HKD`, `USD`), country, status (`SETTLED`), category, language.

- **Case-insensitive, always**: `hkd`, `Hkd`, `HKD` are the same code. That is the only tolerance a code gets.
- **No typo tolerance on short codes**: `HKD` vs `SGD` are one edit apart — fuzzy matching returns the wrong currency. An unknown code is an input-validation error, not a guess.
- Search the **display label** too: "Hong Kong dollar" → `HKD`. Spec which locale's label is indexed.
- The list is closed: invalid codes are rejected at input, not searched.

**Spec line:** "`<field>` matches code or display label, case-insensitively, exact only. Unknown codes are rejected at input with the allowed values shown."

## 4. Free text — word-subset match

Multi-word prose the user only half-remembers: description, notes, memo, titles.

- **Any subset of the query words matches**: "paying card for travel" finds records containing any of those words, in any order — not the literal phrase.
- Word order, tense, punctuation and case don't matter; accents folded as in type 2.
- **Ranking is part of the spec**: records matching more words (or the rarer words) come first — subset matching without ranking buries the answer on page 5.
- Decide explicitly: does `"quotes"` mean exact phrase? And are 1–2-character queries allowed on free text, or disabled?

**Spec line:** "`<field>` matches any subset of the query words in any order; results ranked by number and rarity of matched words; quoted phrase = exact phrase."

---

## Questions to fire (spec review)

- For every searchable field: which of the four types is it? If the spec has no per-field answer, it is incomplete.
- The demo types a copy-pasted ID — that proves nothing about label or free-text search.
- Where do aliases, nicknames and acronyms come from — a curated field, or wishful thinking?
- Mixed queries ("AWS HKD invoice 4021"): which field wins? Multi-field search needs explicit precedence.
- What does "no results" look like per type? Fuzzy types suggest alternatives; identifier and code types must not.
- Non-Latin scripts and IME input: is accent-folding enough, or out of scope? Out of scope is fine — undocumented is not.

## Traps

- One global "fuzzy search" toggle for all four types: fuzzy IDs are wrong, non-fuzzy nicknames are unusable.
- Typo tolerance on short codes (`HKD`→`SGD`): silently wrong answers.
- Assuming accent folding solves nicknames: `frederic` finds `Frédéric`; `Fred` does not. Alias data is a separate requirement.
- Subset matching with no ranking: "1,000 results, none of them on the first page".
- An acceptance test that only covers the happy-path exact string.

## Signals of success

The spec's field table has a **Search type** column next to every field; each type maps to one matching contract and one "no results" behaviour; the acceptance tests search the way a forgetful human types, not the way a machine stores.
