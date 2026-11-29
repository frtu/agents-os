# Scheduler Constitution

The non-negotiable principles for this project. Every spec, plan, and task MUST comply. When a
plan conflicts with the constitution, the constitution wins; amend it deliberately (with a
version bump and an amendment note) rather than working around it.

Version: 0.2.0 · Ratified: 2026-11-29 · Last amended: 2026-11-29

> **Amendment 0.2.0 (2026-11-29) — MINOR:** Principle 1 added (spec-first development). The spec → code → tests workflow in `AGENTS.md` is now a ratified, binding principle checked in every `plan.md`, aligned with leader-assistant (CLAUDE.md workflow / P11).
>
> Amendment notes go here, newest first: `**Amendment X.Y.Z (YYYY-MM-DD) — MAJOR|MINOR|PATCH:** what changed and why.`

---

## Principle 1 — Spec-first development

Specs are the source of truth; code and tests are downstream of them. Every change to
application behaviour (features, behavioural fixes, API/CLI changes) MUST follow this order:

1. **Spec first.** Capture the change in `specs/NNN-<feature>/spec.md` (and `plan.md` /
   `tasks.md` when scope warrants) as numbered, testable **FR-N** requirements with
   **Acceptance Criteria** — before any code is written. If the change touches a principle,
   amend this constitution first.
2. **Then implement.** Code MUST satisfy the spec and cite the requirement it implements
   (e.g. `# spec 001 FR-2`).
3. **Then test.** A change is not done until it lands with tests that map back to its FR/AC ids
   (e.g. `test_..._fr2`) and the suite passes.
4. **Keep in sync.** Spec, code and tests MUST agree at the end of every change. When
   implementation forces a design change, update the spec — never let it drift.

- Pure non-behavioural chores (formatting, typos, dependency bumps) MAY skip step 1.
- When in doubt, write the spec.

## Principle 2 — [NAME]

[…]

---

## Governance

- **Versioning:** MAJOR = principle removed or redefined; MINOR = principle added or materially
  extended; PATCH = clarification or wording.
- **Compliance:** every `plan.md` carries a Constitution Check against these principles.
