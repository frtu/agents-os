# Eval: transcribe-youtube — No user paths or emails in any skill file

## Case

| Field | Value |
| --- | --- |
| Case id | e-no-identifying-info |
| Skill | transcribe-youtube |
| Behaviour | No user paths or emails in any skill file |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

Every `.py`, `.md`, `.sh` file of the skill.

## Run

`run_evals.py` E5; the factory leak scan with the source terms runs at creation time

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | No user home path (macOS or Linux) or email pattern | script | zero hits |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
