# Eval: meeting-minutes — template contract (script)

## Case

| Field | Value |
| --- | --- |
| Case id | d-template-contract |
| Skill | meeting-minutes |
| Behaviour | Both templates carry their contracted sections; skill body states the combined-order convention and sibling-skill boundaries; no leak patterns in any skill file |
| Source | Script-backed (`scripts/test_meeting_minutes.py`) |

## Run

```bash
python3 -m unittest discover -s scripts -p 'test_*.py'
```

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Template sections present | script | Q&A: frontmatter fields, Themes at a Glance, Q: blocks, ↳ follow-ups, In short/Signal, Notable Quotes, Open Threads, Related, Minimal variant |
| 2 | Key-points shape present | script | "response (draft", "recap of what we agreed on", Agreements-only rule, tone-mirror rule, "Full detail" pointer, Self-review with traceability line |
| 3 | Skill conventions | script | "key points **on top**" order statement; interview/retrospective boundaries named |
| 4 | Leak scan | script | Zero hits for user-path, email or URL patterns across all skill `.md` files |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
| 2026-12-19 | 0.1.0 | pass | 14 tests, OK |
