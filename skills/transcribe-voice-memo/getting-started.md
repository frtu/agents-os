# Getting Started: Batch Transcribe

Run `scripts/batch_transcribe.sh` to transcribe your latest voice memos that don't yet have a transcript in your vault. It is a thin orchestrator over three modular steps — each is a standalone command you can compose yourself.

## Prerequisites

- `ffmpeg` (includes `ffprobe`): `brew install ffmpeg`
- whisper.cpp (recommended): `brew install whisper-cpp`, or `whisper`: `pip install openai-whisper`
- Python 3.8+

## Usage

```bash
bash scripts/batch_transcribe.sh <target_folder> [language] [limit] [--skip] [--dry-run]
```

| Argument        | Required | Default | Description                                                                          |
| --------------- | -------- | ------- | ------------------------------------------------------------------------------------ |
| `target_folder` | Yes      | —       | Final transcripts folder: `{workspace}/vault/raw/transcripts/` (nothing is appended) |
| `language`      | No       | English | Whisper language (e.g. English, French)                                              |
| `limit`         | No       | 10      | Maximum number of most recent recordings to consider                                 |
| `--skip`        | No       | off     | Skip recordings that already have a transcript instead of stopping there             |
| `--dry-run`     | No       | off     | Steps 1-2 run for real; step 3 only logs what it would do and writes nothing          |

| Environment var             | Default                  | Description                                                        |
| --------------------------- | ------------------------ | ------------------------------------------------------------------ |
| `VOICE_MEMO_RECORDINGS_DIR` | Apple Voice Memos folder | Recordings directory to list from (testing / non-standard layouts) |
| `BATCH_TASKS_JSON`          | temp `tasks.json`        | Keep the intermediate task-list JSON at this path                   |

## What it does

Transcripts are named `{recording-date} {recording-name}.md` — the date prefix
is the **recording's own time**, not the transcription day (falls back to today
only when the recording time is unknown).

1. **List** — `voice_memo list --json` emits one JSON object per recording:
   `title`, `path`, `recording_time`, `duration_seconds`, `file_size_bytes`.
2. **Plan** — `batch_plan.py` reconciles the recordings against the transcripts
   folder into a task-list JSON (deterministic, unit-tested): each recording
   becomes `pending`, `already-transcribed` (stop there unless `--skip`) or
   `duplicate-in-run`. The output filename is computed from `recording_time`.
3. **Execute** — `batch_execute.py` runs the task list: `--dry-run` only logs
   each pending task (source, output, language) and writes nothing; otherwise
   it calls `transcribe.sh <source> <language> <output>` per task. A failed
   task is logged and skipped; the run exits non-zero if any failed.

## Compose the steps yourself

Each step is standalone with a JSON stdin/stdout contract, so you can run them
one at a time, keep the intermediate JSON, or swap a step:

```bash
S=<skills-dir>/transcribe-voice-memo/scripts

# 1. list recordings as JSON metadata (one object per line)
PYTHONPATH=$S python3 -m voice_memo list --limit 10 --json > recordings.jsonl

# 2. reconcile into a task list (reads stdin, or --recordings-json FILE)
python3 $S/batch_plan.py \
    --transcripts-dir ~/my-workspace/vault/raw/transcripts \
    --recordings-json recordings.jsonl \
    --skip-existing > tasks.json

# 3a. log the plan without touching anything
python3 $S/batch_execute.py --tasks tasks.json --dry-run

# 3b. execute it (stateless: everything comes from the tasks file)
python3 $S/batch_execute.py --tasks tasks.json
```

`batch_execute.py` only acts on `"status": "pending"` tasks and ignores the
rest, so you can hand-edit the task list (drop an item, fix a path) before
executing. `--transcribe` overrides the transcription command per task
(default: `transcribe.sh` next to the script).

## Examples

```bash
# Transcribe the missing memos among the latest 10 (default), in English
bash scripts/batch_transcribe.sh ~/my-workspace/vault/raw/transcripts

# Same, but in French
bash scripts/batch_transcribe.sh ~/my-workspace/vault/raw/transcripts French

# Consider the 30 most recent recordings instead of 10
bash scripts/batch_transcribe.sh ~/my-workspace/vault/raw/transcripts English 30

# Fill gaps: skip already-transcribed memos and keep going
bash scripts/batch_transcribe.sh ~/my-workspace/vault/raw/transcripts English 10 --skip

# Preview the plan only: log what would be transcribed, write nothing
bash scripts/batch_transcribe.sh ~/my-workspace/vault/raw/transcripts English 10 --dry-run
```

## Notes

- Device selection (MPS vs CPU) and auto-retry are handled by `transcribe.sh` per recording
- A failed recording is logged and skipped; the script continues with the rest and exits non-zero at the end if any failed
- Existing transcripts are matched by recording name (the date prefix is ignored), so a memo transcribed on another day is still detected
- Recordings with duplicate titles are transcribed once (transcripts are keyed by title)
- Long runs take time — Whisper runs sequentially; roughly ~1 min of processing per minute of audio on CPU, faster on MPS
