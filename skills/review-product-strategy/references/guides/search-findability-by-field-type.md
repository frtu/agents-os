# Guide — Search findability by field type

**Load when:** a spec, strategy or pitch claims "users can find X by searching", lists findability
requirements, sells "better search" as the solution, or shows a search demo. The guide forces a
**per-field matching contract**: what a human can type, which mistakes are forgiven, how results
are ranked, and what "no results" looks like. Cases: C (problem = "search everything"), D (solution
= "we added fuzzy search"), E (undefined search metrics), H ("users want better search" as
evidence). Pairs with `pain-points-and-evidence.md` (finding a record is a workflow slice) and
`metrics-and-traction.md` (search metrics need definitions).

## The claim to enforce

"Search" is not one feature. Every searchable field has a **type**, and the type decides the
matching behaviour. A spec that says "the user can search" without declaring the type of each field
is incomplete. The same word covers exact-match IDs and typo-tolerant nicknames, which must behave
in **opposite** ways: tolerance that helps a nickname returns the wrong record for an ID.

Classify by **meaning and task, not database type**. An invoice *number* is an identifier, an
invoice *title* is a human label, and both are strings.

| # | Type | AKA | Examples | Human error to tolerate | Must never happen |
|---|------|-----|----------|-------------------------|-------------------|
| 1 | Identifier | exact / machine reference | UUID, payment reference, invoice ID, transaction ID, order number, IBAN | none: copy-paste; case and whitespace only | a near-miss returned as a hit |
| 2 | Human label | tolerant / fuzzy match | person name, company or merchant name, card name, nickname, beneficiary | case, accents, separators, word order, typos, short forms (via aliases) | the user must know the exact spelling |
| 3 | Contact | exact lookup + fragment discovery | email, username, phone | case; fragments of a remembered address | a full address matching other people |
| 4 | Controlled vocabulary | code list / picklist (the "enum") | currency (HKD, USD), country, status, category | case; display labels and synonyms | a typo turning one code into another |
| 5 | Free text | full-text | description, notes, memo, title | word order, word forms, extra or missing words | no ranking: the answer buried on page 5 |
| 6 | Amount / date | interpreted value or range | amount, balance, created date, due date | formats (`1,000.00`, `1k`), operators ("over 500"), relative dates ("last month") | fuzzy numbers; a silent time-zone or locale guess |

## Default moves

1. **Inventory the searchable fields.** List every field the claim covers. "Users can search
   invoices" is not a requirement: *which* invoice fields?
2. **Classify each field** into one of the six types above. A field that fits none probably should
   not be searchable. Name the field that is missing a type.
3. **Demand the contract per field**: accepted input, tolerated mistakes, ranking, "no results"
   behaviour. Use the spec lines below as the bar.
4. **Check the evidence behind the pain.** Findability pain shows up as past behaviour: search
   logs, tickets and workarounds (table below). "Users want better search" is an opinion (Case H).
5. **Check the metric.** A search improvement needs a defined before/after in the same units
   (P4, P6). "Search is 30% better" is Case E.
6. **Check the acceptance tests.** They must search the way a forgetful human types (typos,
   fragments, reordered words, accents, ambiguity), not the way a machine stores.

---

## 1. Identifiers — exact match only

Machine-generated references copied, pasted or read from a document: UUID, payment short reference,
invoice ID, transaction ID, order number, IBAN.

- **Exact match only.** No fuzzy matching, no synonyms: one character of difference is a different
  record, so a near-miss is dangerous noise. Twenty characters pick one record out of millions;
  tolerance only adds wrong answers.
- **Case-insensitive and whitespace-trimmed** where the format allows (`AB12…` = `ab12…`); strip
  copy-paste artefacts (leading/trailing spaces, line breaks, a pasted label like `Ref: `).
- **Prefix:** decide explicitly whether a **unique prefix** is enough (first 8 characters of a
  UUID). Allowed only where the prefix is guaranteed unique in scope; otherwise it returns several
  records and the contract "zero or one" breaks.
- **Masked values:** "last 4 digits" is a display convenience with many matches, not an identifier
  search. If it is searchable, it is a filter returning a list; say so.
- **Same token, different role:** an ID typed into a global search may be the record's own key
  (one result) or a foreign key on related records (an account ID matches thousands of
  transactions). The spec must say which one wins, and how the list case is shown.

**Spec line:** "Searching `<field>` returns zero or one record, only on full match (case-insensitive,
whitespace-trimmed). No typo tolerance; a miss returns 'no results', never near-misses."

**Acceptance:** pasted with spaces ✔, lower case ✔, one character changed ✘ (no result, not a
neighbour), prefix only where declared.

## 2. Human labels — tolerant match

Values a human wrote for another human: person name, company or merchant name, card name, account
nickname, beneficiary. Short strings, typed from memory, often on a phone.

Four tolerances, specified separately:

| Tolerance | Forgives | `Frédéric Tu` is found by | `Marie-Jeanne` is found by |
|-----------|----------|---------------------------|----------------------------|
| **Blur** (normalised words) | case, accents, separators (`-`, `'`, `.`), word order | `frederic`, `FREDERIC TU`, `tu frederic` | `marie jeanne`, `MARIE-JEANNE`, `jeanne` |
| **Typo** (edit distance) | a missing, extra, wrong or swapped letter per word | `fredric`, `frederik` | `marei jeanne`, `marie jeane` |
| **Prefix** (type-ahead) | an unfinished word | `fred`, `fre tu` | `mar jea` |
| **Alias** (data, not matching) | short forms and nicknames that are not prefixes | `Fredo` only if recorded as an alias | `MJ` only if recorded |

Rules that specs routinely miss:

- **Typo tolerance scales with word length.** One or two edits on long words, **none on very short
  words** (`Tu`, `Li`): one edit on a two-letter word matches almost anything. Specs that say "one
  typo everywhere" are wrong for short names.
- **Glued words are not found by blur.** `mariejeanne` is one word that was never stored; only a
  typo rule may rescue a short glued part (`frederictu` = `frederic` + 2 letters). Decide whether
  that matters, and test it.
- **Typo tolerance reaches other people.** `jane` is one letter from `Jade`; `jeanne` is two
  from `Jane`. Fuzzy hits must rank **below** exact and prefix hits, and the result must show enough
  (full name, role, last activity) for the user to tell people apart.
- **Prefix vs alias:** `fred` finds `Frédéric` because it is how the name starts. `Bob` →
  `Robert`, `Sasha` → `Alexandra`, `Peggy` → `Margaret` are not prefixes and not typos. They match
  only through an **alias field** someone maintains. The engine folds characters; it cannot invent
  nicknames. Spec the alias field and its owner.
- **Match on a folded form, display the real value.** The user types `jose`; the screen shows
  `José`.

### People names (first / last, legal)
- Fold accents (é→e, ü→u) and decide transliteration up front. `ü`→`u` is folding; `ü`→`ue`
  (`Müller` = `Mueller`) is a separate rule that must be requested explicitly.
- Case-folding surprises (`MCDONALD` vs `McDonald`, `D'Arcy`, `O'Brien`): any part should match
  (`arcy`, `brien`). Decide whether the apostrophe-free form (`darcy`) must match.
- Legal name vs display name vs preferred name: index the ones users know, display one, and say
  which is which.
- Multi-part names (`Jean-Pierre`, `María José`): any part matches, in any order.

### Organisations
- One entity, several strings: legal name, trade name, acronym (*Amazon Web Services / AWS /
  Amazon*). Require a curated **alias list** on the record; do not guess acronyms.
- Ignore legal suffixes when matching (`Ltd`, `Inc`, `GmbH`, `SARL`, `S.r.l.`), and make sure a
  query that is *only* a suffix (`ltd`) doesn't return every company.
- Possessives and punctuation (`Dante's`, `AT&T`, `Toys"R"Us`): declare the expected matches.

**Spec line:** "`<field>` is found case-, accent- and separator-insensitively, in any word order,
by full value or prefix. Typos are tolerated per word, scaled by word length (none on words of 1–2
characters). Nicknames, short forms and acronyms match only via the record's alias list. Ranking:
exact > prefix > alias > typo."

**Acceptance:** reordered ✔, accents dropped ✔, one typo ✔, glued words (declared outcome),
short form (alias only), near-namesake ranks below the exact person.

## 3. Contact details — exact lookup and fragment discovery

Email, username, phone. One value, **two jobs**:

1. **Lookup:** someone pastes `marie-jeanne.martin@example.fr` and wants that person: exact,
   case-insensitive, zero or one result.
2. **Discovery:** someone remembers `martin` or `marie jeanne`: fragment match on the parts
   between `.`, `_`, `+`, `@`, `-`.

- A pasted **full address must not run as a fragment search**: split into `example`, `fr`, it
  matches everyone at the same domain.
- No typo tolerance on full addresses (one character = another mailbox).
- Phone numbers: normalise to digits (and country code) at input; then treat as an identifier.
  Decide whether partial numbers are searchable.

**Spec line:** "A full `<field>` value matches exactly (case-insensitive). Fragments separated by
`. _ + @ -` match as words. No typo tolerance."

## 4. Controlled vocabularies — fixed code lists (the "enum")

A closed set maintained by the system: currency (`HKD`, `USD`), country, status (`SETTLED`),
category, language. PM-friendly name: **code list / picklist**.

- **Case-insensitive, always:** `hkd`, `Hkd`, `HKD` are the same code. That is the only tolerance a
  code gets.
- **No typo tolerance:** `HKD` and `SGD` are one edit apart, `PAID` and `PAIR` too. Fuzzy matching
  silently returns the wrong value. An unknown code is an input-validation error, not a guess.
- **Search the display label and synonyms too:** "Hong Kong dollar" → `HKD`; "unpaid",
  "outstanding" → `PENDING`. Spec the synonym list, its locale and its owner. This translation
  happens **before** matching (query understanding), never by fuzzing the code.
- **Codes become filters, not text matches:** the interpreted value is shown as a removable filter
  ("Status: Pending ✕") so the user can see and correct it.
- The list is closed: invalid codes are rejected at input, with the allowed values shown.

**Spec line:** "`<field>` matches code, display label or listed synonym, case-insensitively,
exact only. Matched values are shown as filters. Unknown codes are rejected with the allowed values
shown."

## 5. Free text — word-subset match

Multi-word prose the user half-remembers: description, notes, memo, comments, titles.

- **Any subset of the query words matches,** in any order: "paying card for travel" finds records
  containing those words, not the literal phrase.
- **Word forms match** (`invoice` = `invoices` = `invoiced`) through language-specific stemming;
  the spec must say which languages. Multi-language content needs a per-language rule.
- Word order, tense, punctuation and case don't matter; accents are folded as in type 2.
- **Ranking is part of the spec:** records matching more words, rarer words, or the words close
  together come first. Subset matching without ranking buries the answer.
- Decide explicitly: does `"quotes"` mean exact phrase? Are 1–2-character queries allowed? Are
  common words ("the", "for") ignored?
- Typo tolerance on free text is optional and costs relevance on long documents; ask for it only
  where users type from memory.

**Spec line:** "`<field>` matches any subset of the query words in any order, including word forms
(`<languages>`); results ranked by number, rarity and proximity of matched words; a quoted phrase
matches exactly."

## 6. Amounts and dates — interpreted, never fuzzed

`1,000.00 USD`, "over 500", "between 10 and 20", "last month", "March 2024", "yesterday" are
**values and ranges**, not text.

- **Interpret, then filter.** Parse into a number or a date range and show the interpretation
  ("Amount ≥ 500 USD", "1–31 Oct 2026, Europe/London") as an editable filter.
- **No fuzzy numbers:** `1000` and `1001` are different amounts. Never reinterpret `1000` as `100`
  or drop the currency.
- **Locale and ambiguity:** `03/04/2026` is 3 April or 4 March; `1.000` is one thousand or one.
  The spec says which locale conventions are supported and when the user is asked.
- **Time zone is part of the requirement:** "today" in London and New York are different 24-hour
  windows. State the zone used and the inclusive/exclusive boundaries of every range.
- **Relative dates** ("last month", "this week") are optional. When supported, spec the exact
  window (calendar month or last 30 days?).
- Amounts always travel with their **currency**; a bare number on a multi-currency field is
  ambiguous.

**Spec line:** "`<field>` accepts `<formats>` and operators `<list>`; the interpreted value or range
(with currency / time zone) is shown as a filter. Ambiguous input asks; no fuzzy numeric matching."

---

## Cross-cutting requirements

- **Multi-field queries.** "AWS HKD invoice 4021" mixes an organisation, a code, an entity word and
  maybe an ID. The spec needs an explicit precedence: identifiers first (zero-or-one), codes and
  values as filters, labels and free text ranked. "Search all fields equally" is not a precedence.
- **Entity words.** "invoices from AWS" names *what kind of record* is wanted. Say whether such words
  restrict the result type or are matched as text.
- **No results, per type.** Identifier and code types say "no results" (and may offer the valid
  format or values). Tolerant types offer recovery: show the interpreted filters, suggest the
  nearest names, offer to widen the search. A contract without its recovery path is incomplete.
- **Explain the match.** Users trust results they understand: highlight the matched part, show the
  interpreted filters, label typo-matched results as approximate.
- **Consistency across products.** The same field type must behave the same everywhere it is
  searched. Divergence ("works in one screen, not in the other") reads as a bug to users and
  becomes a support stream.
- **Scope out loud.** Non-Latin scripts, IME input, transliteration, voice input: out of scope is
  fine, undocumented is not.

## Evidence that findability is the pain (P3, P5)

| Strong | Weak |
|--------|------|
| Search logs: zero-result queries, repeated reformulations, abandoned searches, with counts | "Users complain search is bad" |
| Support tickets / chats tagged "can't find", with volume and examples | One executive's failed search |
| Workarounds: exporting to a spreadsheet to Ctrl+F, asking a colleague for the ID, bookmarking records | "Competitor X has fuzzy search" |
| Time-to-find measured in a session or a usability test | A survey: "would you like better search?" |
| Concrete failing queries, typed by real users, per field type | A demo where the presenter pastes an exact ID |

The failing queries are the most useful artefact: each one classifies into a field type and a
missing tolerance, which turns "search is bad" into a fixable requirement.

## Metrics that define "better search" (P4, P6)

A search improvement claim needs one of these, **defined** and with a baseline:

| Metric | Definition to demand |
|--------|---------------------|
| Zero-result rate | share of searches returning nothing, per field type or surface |
| First-page success | share of searches where the user opens a result from the first page |
| Reformulation rate | share of searches followed by another search within N seconds |
| Time to find | median time from first keystroke to opening the right record |
| "Can't find" tickets | volume per week, before vs after |
| Wrong-hit rate | share of exact-type searches (IDs, codes) returning a near-miss: must be zero |

Typo tolerance lowers zero-result rate **and** can raise the wrong-hit rate. Ask for both.

## Questions to fire

- "List the searchable fields. Which of the six types is each one?" No per-field answer = incomplete.
- "The demo pastes an exact ID. What happens when I type the customer's name with a typo?"
- "Which typos are forgiven, and on which fields? Is that the same on a two-letter word?"
- "Where do nicknames, short forms and acronyms come from: a maintained field, or wishful thinking?
  Who owns it?"
- "When a typo matches a different person, how does the user tell them apart?"
- "How does 'unpaid' become a status, and 'last month' a date range? Which time zone?"
- "In 'AWS HKD invoice 4021', which part wins?"
- "What does the user see when nothing matches, per field type?"
- "What is the zero-result rate today, and what will it be after? Measured how?"
- "Which real failing queries does this fix? Show three."

## Traps

- **One global "fuzzy" toggle** for every field: fuzzy IDs and codes are wrong, strict nicknames
  are unusable.
- **Typo tolerance on short codes** (`HKD`→`SGD`, `PAID`→`PAIR`): silently wrong answers.
- **"Accent folding solves nicknames"**: `frederic` finds `Frédéric`; `Bob` never finds `Robert`
  without alias data.
- **"One typo allowed" on every word**: on two-letter words it matches almost anything.
- **Fuzzy without ranking or disambiguation**: the right person is there, under a namesake.
- **Subset matching without ranking**: "1,000 results, none of them on the first page".
- **Numbers and dates searched as text**: "over 500" matching the string `500`, or `2024` matching
  an invoice number.
- **Silent interpretation**: the system guesses a locale, currency or time zone and doesn't show it.
- **Happy-path acceptance tests**: only the exact stored string is tested.
- **"Better search" as the solution slide** (Case D) with no field list, no failing queries and no
  metric (Case E).

## Severity (for the critique)

| Severity | Finding |
|----------|---------|
| ❌ Blocker | Tolerance on identifiers, contacts or codes (wrong record returned); amounts or dates matched as text; no field-type classification at all |
| ⚠️ Major | Tolerant types without ranking or disambiguation; no "no results" behaviour; aliases assumed but not owned; time zone or locale unstated; no metric or baseline |
| ⚠️ Minor | Edge cases undecided (prefix length, glued words, transliteration, 1–2-character queries); scripts and input methods not scoped |

## Prepare mode — findability scaffold

Pre-fill only what the user's material states; everything else stays `[need input]` /
`[need evidence]`.

| Field | Type (1–6) | Users type… | Tolerated | Must not happen | Ranking | No results | Evidence (failing queries, tickets) | Metric |
|-------|-----------|-------------|-----------|-----------------|---------|------------|-------------------------------------|--------|
| `[field]` | `[need input]` | `[need evidence]` | `[need input]` | `[need input]` | `[need input]` | `[need input]` | `[need evidence]` | `[need input]` |

## Signals of success

The spec's field table has a **Search type** column next to every field; each type maps to one
matching contract, one ranking rule and one "no results" behaviour; aliases and synonyms have an
owner; interpreted values are shown as filters; the claimed improvement has a defined metric with a
baseline; and the acceptance tests search the way a forgetful human types, not the way a machine
stores.
