# Cases — meeting-minutes

Registry of worked cases pairing the templates in `../templates/` with a concrete meeting shape. Read this README, then load only the matching case.

## Rules for adding a case

- One file per recurring meeting shape, named `{letter}-{slug}.md`.
- A case holds the **specifics**: theme sets that recur, tone references, extraction rules that only apply to this shape. The templates stay generic.
- Never add personal names, emails, user paths or private URLs — synthetic illustrations only.
- If a rule generalizes (applies to every meeting shape), promote it into the template instead.

## Registry

| Case | Shape | Pairs with | File |
|------|-------|------------|------|
| A | Security sign-off review: InfoSec probes a service's authorization path; 5 themes (background, runtime checks, threat deep-dive, infra concerns, risk acceptance); outcomes feed a risk document and a sign-off checklist | `minutes-qa.md` (full) + `minutes-key-points.md` (engineering-lead response draft) | [a-security-signoff-review.md](a-security-signoff-review.md) |
| B | Hiring interview: one candidate, one interview step; interview header (role, step, interviewer), 5 default themes incl. *Candidate's Questions*, strong/mixed/weak/neutral signal tags, no scores. Invoked by `/interview-2-capture-interview-q-a` for its `3a` note | `minutes-qa.md` (full or minimal) | [b-hiring-interview.md](b-hiring-interview.md) |
