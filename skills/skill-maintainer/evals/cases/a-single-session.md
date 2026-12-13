# Eval case a-single-session

| Field | Value |
| --- | --- |
| Case id | a-single-session |
| Skill | skill-maintainer |
| Behaviour | The `count=1` default digests exactly the most recent session, and the design brief quotes its verbatim prompts |
| Source | The 3-session synthetic fixture in `scripts/test_conversation_lib.py`; same shape as a real day of work |

## Input

The fixture db (built by `evals/run_evals.py`, eval E2) or, for a live run, the
agent's most recent session with the trigger phrase
*"create a skill from what we just did"*.

## Run

```bash
skill-maintainer.sh conversations digest --count 1 --json
```

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Digest contains exactly 1 session | script | `len(digests) == 1` and exit 0 (E2) |
| 2 | The session is the newest one | script | `session_id` matches the fixture's newest session |
| 3 | Design brief §1 quotes the user prompt verbatim | agent | the brief's "What the user asked for" contains the prompt text unaltered, not a paraphrase |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
