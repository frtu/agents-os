# Case A — Security sign-off review

**Shape:** an InfoSec (or equivalent review function) sign-off of a service ahead of launch. The reviewing side probes enforcement; the owning side demonstrates code and agrees next steps. The minutes feed a formal risk document and a sign-off checklist project — both kept elsewhere in the vault.

## Where the themes come from

A review of this shape almost always yields five Q&A themes, in this order:

1. **Background & Setup** — how the system works today; the reviewer's prepared questions.
2. **Runtime checks** — token/identity validation along the call chain; who verifies what.
3. **Threat deep-dive** (the core) — the specific threat class under review; the enforcement mechanics demo.
4. **Infra/data concerns** — the data-layer gap (e.g. missing ownership labels) and its migration cost.
5. **Risk acceptance & governance** — worst case, risk document, who decides.

Extract with these rules:

- In theme 3, capture **every enforcement discussed as an inventory row**: level (dataset/region/record), status (live / agreed-not-built / gap), and the exact mechanism. The reviewer counts on completeness — a missing row reads as a missing control.
- Failure-mode questions ("what if the translation has a bug?") are the highest-value content — nest them with `↳` and preserve the honest answers verbatim.
- The "who owns the risk decision" answer names a role, not a person.

## Key-points recap specifics

The owning side's response draft (for posting back to the requirements thread) follows `minutes-key-points.md` with:

- **Opening:** thanks the review function by name, acknowledges the requirements.
- **Bullets:** mirror the enforcement inventory — one per live control, then the agreed next steps as the final bullet.
- **Tone:** plain declaratives; keep contractual qualifiers ("MUST", "fail closed") exactly as settled.

## Synthetic mini-example (illustrative values only)

Minutes Q&A, theme 3:

```markdown
### Q: "Once the decision service answers, how is the result injected into the query — to stop a caller reading another tenant's rows?"
- Enforcement shown live: two channels, legacy and current; current template carries a security zone
- Caller selections always run on top of the injected filter — never around it

  ↳ **Follow-up: "What if the translation itself has a bug?"**
  - Honest answer: consumer-side bugs sit outside the decision system's surface
  - Reviewer: "make disregard structurally impossible" — two prior incidents cited

**In short:** decision point sound; enforcement translation is the soft spot, covered at SDLC time only. · *Signal:* ⚠️
```

Key-points recap, bullet 1:

```markdown
- At runtime, user context is authorised per request: the policy filter is injected into every query, and user selections run on top of it — never around it.
```
