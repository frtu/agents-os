# Transcribe Voice Memo

Turn Apple Voice Memos into markdown transcripts in your vault, using Whisper
(whisper.cpp by default, openai-whisper as a fallback), with a hallucination
guard and automatic GPU/CPU selection.

Everything here runs from a plain shell. No agent needed. The agent entry
point is [`SKILL.md`](./SKILL.md); this README is for humans.

| I want to…                                          | Run                                                                 |
| --------------------------------------------------- | ------------------------------------------------------------------- |
| Transcribe all new memos into my vault              | `bash scripts/batch_transcribe.sh <vault>/raw/transcripts`          |
| See what the batch *would* do, without writing      | `… batch_transcribe.sh <vault>/raw/transcripts English 10 --dry-run` |
| Transcribe one specific memo                        | `bash scripts/transcribe.sh <memo.m4a> English <output.md>`         |
| Find a memo / see its metadata                      | `PYTHONPATH=scripts python3 -m voice_memo list --name "standup"`    |
| Check whether a transcript is a hallucination loop  | `python3 scripts/quality_guard.py <transcript.txt>`                 |
| Tune GPU/CPU thresholds from past runs              | `PYTHONPATH=scripts python3 -m mode_selection calibrate --dry-run`  |

All commands below are run from this folder (`skills/transcribe-voice-memo/`).

## 1. Install

```bash
brew install ffmpeg            # ffprobe (metadata) + m4a → wav conversion
brew install whisper-cpp       # recommended engine (whisper-cli)
# or: pip install openai-whisper   # fallback engine (MPS via torch)
```

whisper.cpp needs two model files in `~/.cache/whisper/`:

| File                          | What                         | Override env var    |
| ----------------------------- | ---------------------------- | ------------------- |
| `ggml-large-v3-turbo.bin`     | Whisper speech model         | `WHISPER_MODEL`     |
| `ggml-silero-v5.1.2.bin`      | Silero voice-activity model  | `WHISPER_VAD_MODEL` |

Fetch them with whisper.cpp's `models/download-ggml-model.sh large-v3-turbo ~/.cache/whisper`
and `models/download-vad-model.sh silero-v5.1.2 ~/.cache/whisper`.

Python 3.8+ with the standard library only; no `pip install` for the scripts
themselves.

Check the install:

```bash
PYTHONPATH=scripts python3 -m voice_memo list --limit 3   # can we see your memos?
bash scripts/batch_transcribe.sh /tmp English 3 --dry-run  # end-to-end plan, writes nothing
```

> The terminal needs **Full Disk Access** (System Settings → Privacy & Security)
> to read `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings`.
> "No recordings found" on a Mac that has memos usually means this is missing.

## 2. Batch: transcribe what's new

```bash
bash scripts/batch_transcribe.sh <target_folder> [language] [limit] [--skip] [--dry-run]
```

| Argument        | Default | Meaning                                                                  |
| --------------- | ------- | ------------------------------------------------------------------------ |
| `target_folder` | —       | Folder the transcripts go to, e.g. `~/vault/raw/transcripts` (must exist) |
| `language`      | English | Whisper language: English, French, auto, …                               |
| `limit`         | 10      | How many of the most recent memos to look at                             |
| `--skip`        | off     | Skip memos already transcribed and keep going (fills gaps)               |
| `--dry-run`     | off     | Print the plan (source → output) and write nothing                       |

How it decides what to transcribe:

- It walks the newest `limit` memos, newest first.
- A memo counts as **already transcribed** when the target folder has a
  `… {title}.md` file. The date prefix is ignored.
- Without `--skip`, it **stops** at the first already-transcribed memo and
  assumes everything older is done. With `--skip` it passes over it and keeps going.
- Output files are named `{recording-date} {title}.md`, where the date is the
  memo's own date, not today's.
- A memo that fails is logged and skipped; the run ends with a non-zero exit
  code if any failed.

Typical uses:

```bash
T=~/my-workspace/vault/raw/transcripts
bash scripts/batch_transcribe.sh "$T"                       # daily: what's new since last run
bash scripts/batch_transcribe.sh "$T" French                # same, French memos
bash scripts/batch_transcribe.sh "$T" English 200 --skip    # catch up: fill every gap in the last 200
bash scripts/batch_transcribe.sh "$T" English 10 --dry-run  # preview first
```

### The three steps under the batch

`batch_transcribe.sh` only wires together three standalone commands, which
pass a JSON document from one to the next. Run them yourself when you want to
review or edit the plan before anything is transcribed:

```bash
S=scripts

# 1. List: one JSON object per memo (title, path, recording_time, duration_seconds, file_size_bytes)
PYTHONPATH=$S python3 -m voice_memo list --limit 20 --json > recordings.jsonl

# 2. Plan: compare with the transcripts folder → task list
python3 $S/batch_plan.py --transcripts-dir "$T" --recordings-json recordings.jsonl \
    --skip-existing > tasks.json

# …open tasks.json, delete or fix entries if you like…

# 3. Execute: only "status": "pending" tasks are run
python3 $S/batch_execute.py --tasks tasks.json --dry-run   # what would run
python3 $S/batch_execute.py --tasks tasks.json             # run it
```

Each task's status is `pending`, `already-transcribed` or `duplicate-in-run`.
The executor re-checks nothing: the same `tasks.json` always does the same
work. More detail: [`getting-started.md`](./getting-started.md).

## 3. One memo at a time

```bash
PYTHONPATH=scripts python3 -m voice_memo list --name latest        # newest memo
PYTHONPATH=scripts python3 -m voice_memo list --name "1-1"         # search by title
PYTHONPATH=scripts python3 -m voice_memo metadata "<memo.m4a>" --json

bash scripts/transcribe.sh "<memo.m4a>" English "$T/2025-03-14 Weekly Sync.md" [auto|mps|cpu]
```

`list` without `--json` prints `title;path`, one per line, newest first.
The `device` argument only matters for the openai engine.

### Exit codes of `transcribe.sh`

| Code | Meaning                                                                                       | What to do                                  |
| ---- | --------------------------------------------------------------------------------------------- | ------------------------------------------- |
| 0    | Transcript written and healthy                                                                |                                             |
| 1    | Error: missing file, missing engine/model, transcription failed                               | Read the message; check §1                  |
| 3    | Written, but **flagged corrupted** (footer `guard: true`): it stayed corrupted after the CPU retry | Don't ingest it; re-record or transcribe by hand |

## 4. How a transcription runs

1. **Engine**: whisper.cpp if `whisper-cli` and its model are present,
   otherwise openai-whisper. Force one with `WHISPER_ENGINE=whisper-cpp|openai`.
2. **whisper.cpp path**: ffmpeg converts to 16 kHz wav. Silero VAD keeps only
   speech, so music and silence are not decoded. A recording with no speech
   fails fast instead of producing hallucinated text.
3. **openai path**: an MPS risk score picks GPU or CPU (table below). A GPU
   tensor error is retried on CPU automatically.
4. **Quality guard** (`scripts/quality_guard.py`) scans the text for a line
   repeated ≥ 6 times, > 60 % filler or `*music*` markers, or too few real
   words. A corrupted result is retried on CPU; if it stays corrupted, see exit code 3.
   `QUALITY_GUARD=off` disables the guard (not recommended).
5. The text is wrapped with [`references/transcribe_template.md`](./references/transcribe_template.md).

Standalone checks you can run on any transcript:

```bash
python3 scripts/quality_guard.py transcript.txt [--json]            # 0 healthy, 1 corrupted
python3 scripts/compare_transcripts.py mps.txt cpu.txt [--json]     # 0 similar, 1 different
```

### GPU (MPS) risk score: openai engine only

| Factor                         | Points | Default condition |
| ------------------------------ | ------ | ----------------- |
| Long duration                  | +40    | > 30 min          |
| Medium duration                | +20    | > 25 min          |
| MPS failure in the last hour   | +30    | `.mps_failures`   |
| Low free GPU memory            | +25    | < 2 GB            |
| High bitrate                   | +10    | > 256 kbps        |

0–14 → MPS · 15–29 → MPS with CPU fallback · 30+ → CPU.
Values live in `config/risk_thresholds.json`. Running a transcription never
changes them. Use a pinned copy with `VOICE_MEMO_RISK_CONFIG=/path/to/thresholds.json`.

```bash
PYTHONPATH=scripts python3 -m mode_selection show-config
PYTHONPATH=scripts python3 -m mode_selection evaluate --duration 1800 --bitrate 128
```

### Calibrating the thresholds (optional)

Every run appends its outcome to `config/transcription_stats.csv` (local, not
committed). To let the thresholds follow your machine's real behaviour:

```bash
PYTHONPATH=scripts python3 -m mode_selection analyze              # successes/failures, suggested bounds
PYTHONPATH=scripts python3 -m mode_selection calibrate --dry-run  # preview old -> new
PYTHONPATH=scripts python3 -m mode_selection calibrate            # apply
```

`no_suggestion` means duration doesn't separate successes from failures on
this machine. Use `cpu` as the device instead of forcing a value.

## 5. Environment variables

| Variable                    | Used by                 | Default                                               |
| --------------------------- | ----------------------- | ----------------------------------------------------- |
| `VOICE_MEMO_RECORDINGS_DIR` | batch (list step)       | Apple Voice Memos folder                              |
| `BATCH_TASKS_JSON`          | batch                   | `tasks.json` in a temp folder, deleted at exit; set it to keep the plan |
| `WHISPER_ENGINE`            | `transcribe.sh`         | auto-detect (`whisper-cpp`, then `openai`)            |
| `WHISPER_MODEL`             | `transcribe.sh`         | `~/.cache/whisper/ggml-large-v3-turbo.bin`            |
| `WHISPER_VAD_MODEL`         | `transcribe.sh`         | `~/.cache/whisper/ggml-silero-v5.1.2.bin`             |
| `WHISPER_CPP_BIN`           | `transcribe.sh`         | `/opt/homebrew/bin/whisper-cli`                       |
| `QUALITY_GUARD`             | `transcribe.sh`         | on (`off` disables)                                   |
| `VOICE_MEMO_RISK_CONFIG`    | `transcribe.sh`, `mode_selection` | `config/risk_thresholds.json`               |

## 6. Files

```
transcribe-voice-memo/
├── SKILL.md                     # agent instructions
├── README.md                    # this file (human guide)
├── getting-started.md           # batch flow in detail
├── config/
│   ├── risk_thresholds.json     # MPS risk thresholds (committed)
│   └── transcription_stats.csv  # run outcomes (generated, git-ignored)
├── references/
│   └── transcribe_template.md   # markdown wrapper for transcripts
├── scripts/
│   ├── batch_transcribe.sh      # batch glue: list → plan → execute
│   ├── batch_plan.py            # step 2: recordings + transcripts folder → tasks JSON
│   ├── batch_execute.py         # step 3: run the tasks JSON (--dry-run)
│   ├── transcribe.sh            # one memo: engine, VAD, guard, template
│   ├── quality_guard.py         # hallucination detector
│   ├── compare_transcripts.py   # MPS vs CPU transcript diff
│   ├── voice_memo/              # list / search / metadata CLI (step 1)
│   ├── mode_selection/          # MPS risk score, stats, calibration CLI
│   ├── test_quality_guard.py
│   └── tests/                   # unit tests (voice_memo, mode_selection)
└── .mps_failures                # recent MPS failures (generated, git-ignored)
```

## 7. Tests

```bash
cd scripts
python3 -m unittest discover -s tests -v   # voice_memo + mode_selection
python3 test_quality_guard.py              # quality guard
```

## Troubleshooting

| Symptom                                           | Likely cause / fix                                                              |
| ------------------------------------------------- | ------------------------------------------------------------------------------- |
| `No recordings found.`                            | Terminal lacks Full Disk Access, or `VOICE_MEMO_RECORDINGS_DIR` is wrong          |
| Batch stops immediately, nothing transcribed      | The newest memo is already transcribed: that's "up to date". Use `--skip` to fill older gaps |
| `Target folder not found`                         | Create the transcripts folder first; the batch doesn't create it                 |
| Exit 3 / `guard: true` footer                     | Hallucination on non-speech audio; don't ingest the transcript                  |
| Repeated MPS failures (openai engine)             | Run `mode_selection analyze`, or pass `cpu` as the device                       |
