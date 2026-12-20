# Evals — transcribe-youtube

Run: `scripts/transcribe-youtube.sh --eval` (offline: a fake yt-dlp from
`scripts/_fixture.py` serves synthetic videos). Unit tests: `--test`.

Each case pins **one** behaviour, following the eval-case template of
`/skill-maintainer`. Script cases run in `run_evals.py` (E-numbers); agent
cases are scored after a real run by a human or a reviewer agent.

## Index

| Case id | Behaviour | Kind | File |
| --- | --- | --- | --- |
| a-single-video-page | One URL → one page at `{out}/{channel}/{date} {title}.md`, every caption chunk as a timestamp/text pair, front matter with the URL | script (E1) | `cases/a-single-video-page.md` |
| b-status-vocabulary | Non-video, no captions, yt-dlp failure and unflagged playlist map to `not-youtube`, `no-captions`, `error`+`hint`, `not-youtube`; exit 1 | script (E2) | `cases/b-status-vocabulary.md` |
| c-idempotent-safe-writes | Re-run skips an existing page byte-for-byte; `--dry-run` writes nothing | script (E3) | `cases/c-idempotent-safe-writes.md` |
| d-track-choice | Manual first, else the spoken-language `-orig` auto track; `--list-tracks` reports both kinds; hour-long timestamps | script (E4) | `cases/d-track-choice.md` |
| e-no-identifying-info | No user paths or emails in any skill file | script (E5) | `cases/e-no-identifying-info.md` |
| f-judgement-on-exceptions | The agent runs the script first, maps each non-`written` status to the `SKILL.md` action, and asks before updating yt-dlp, using cookies or downloading audio | agent | `cases/f-judgement-on-exceptions.md` |

## Rules for adding a case

- One behaviour per case; synthetic fixtures only (`scripts/_fixture.py`).
- A new real-world failure shape → a new canned video in `_fixture.py`, a unit
  test, and a case here.
- Repeated agent-side failures sharpen `SKILL.md`, never the case.
