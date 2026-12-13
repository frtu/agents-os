---
name: transcribe-voice-memo
description: >
  Transcribe Apple Voice Memos using Whisper. Use when the user asks to
  "transcribe a voice memo", "transcribe recording", "convert voice memo
  to text", or mentions Voice Memos transcription. Supports direct
  invocation with memo name and language to skip prompts.
compatibility: Requires python3, ffprobe, whisper.cpp (brew install whisper-cpp) or openai-whisper
allowed-tools: Bash(PYTHONPATH=scripts python3 -m voice_memo*), Bash(PYTHONPATH=scripts python3 -m mode_selection*), Bash(bash scripts/transcribe.sh*)
metadata:
  version: "1.2.0"
variables:
  recording_path: "~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/*.m4a"
  target_path: "raw/transcripts/{recording-date} {recording-name}.md"
  max_recordings: 10
---

# Transcribe Voice Memo

Transcribe Apple Voice Memos to markdown using OpenAI Whisper.

## Argument Parsing

Parse the user's request for these optional inputs:

| Input         | How to detect                          | Example phrases                                               |
| ------------- | -------------------------------------- | ------------------------------------------------------------- |
| **Memo name** | Quoted text, backticks, or "named X"   | `Meeting-Notes`, "named Daily Standup", the one called Review |
| **Language**  | "in English", "from French", "English" | "transcribe in French", "from English"                        |
| **Latest**    | "latest", "most recent", "last"        | "transcribe latest voice memo"                                |

When inputs are provided, skip the corresponding prompts.

## Workflow

1. **Find recording** — If name/latest provided, filter directly; otherwise list and prompt
2. **Determine language** — If language provided, use it; otherwise prompt (default: English)
3. **Transcribe** — Run whisper with selected language
4. **Format output** — Apply template and save to `{target_path}`

## Step 1: Find Recording

**If user provided a memo name or "latest":**

```bash
PYTHONPATH=scripts python3 -m voice_memo list --name "<name_or_latest>"
```

This returns matching recordings. If exactly one match, proceed directly to transcription.
If multiple matches, present them for selection. If no matches, show all recent and ask.

**If no name provided:**

```bash
PYTHONPATH=scripts python3 -m voice_memo list --limit {max_recordings}
```

Present the list using AskUserQuestion with recording titles as options.

Output format: `title;path` (CSV), one per line, newest first.

## Step 2: Determine Language

**If user specified language** (e.g., "in English", "from French"): use it directly.

**Otherwise**, use **English** as the default (skip the prompt).

## Step 3: Transcribe

Run the transcription script:

```bash
bash scripts/transcribe.sh "<recording_path>" "<language>" "<output_path>" [device]
```

Arguments:
- `recording_path`: Full path to the .m4a file (from step 1 selection)
- `language`: "English", "French" or allow user to type
- `output_path`: **Absolute** path for the output markdown file (must be in user's vault, not skill folder)
- `device`: (optional) "auto" (default), "mps", or "cpu"

The output path should be constructed as an **absolute path** in the user's current working directory (the vault where the skill was invoked), NOT in the skill folder:
1. Start with the current working directory (e.g., `/Users/xxx`)
2. Append `{target_path}` template: `raw/transcripts/{recording-date} {recording-name}.md`
3. Replace `{recording-date}` with the recording's own date (`YYYY-MM-DD`, from the file's modification time; today only if unknown) — this matches the batch flow
4. Replace `{recording-name}` with the recording title (sanitized for filename)

Example: If invoked from `/Users/xxx`, output to:
`/Users/xxx/raw/transcripts/2026-08-04 Meeting Notes.md`

### Engines (auto-detected)

| Engine | When | Notes |
| ------ | ---- | ----- |
| `whisper-cpp` (default) | `whisper-cli` + ggml model present | ffmpeg converts m4a → wav; **Silero VAD** gates decoding to speech only; `-mc 0 -bs 1 -sns` for loop resistance |
| `openai` | `whisper` pip CLI present | Original path: MPS risk evaluation + CPU fallback |

Override with `WHISPER_ENGINE=whisper-cpp|openai`. Model paths: `WHISPER_MODEL`
(default `~/.cache/whisper/ggml-large-v3-turbo.bin`), `WHISPER_VAD_MODEL`
(default `~/.cache/whisper/ggml-silero-v5.1.2.bin`; download via
`models/download-vad-model.sh silero-v5.1.2 ~/.cache/whisper` from whisper.cpp).

### Quality guard (hallucination detection)

Every transcript is scanned by `scripts/quality_guard.py` before being written
with the template. It detects the real 2026-11-10 failure class (MPS hallucination
loop on non-speech audio: "It's so delicious." ×60):

- **Repetition loop** — same line ≥ 6× (whole transcript), except a loop confined
  to the last 25% of lines ("tail loop": post-meeting noise) which only warns
- **Non-content dominance** — > 60% ASR markers (`*sad music*`) / filler lines
- **Content density** — < 2 dictionary words per content line

Behavior: healthy → output written normally. Corrupted → CPU retry with
conservative settings; if that recovers, the CPU transcript is used; if both
corrupt, the output is written **with a `guard: true` footer and exit code 3**
— never ingest it. `QUALITY_GUARD=off` disables (not recommended).

### MPS Risk Evaluation (openai engine only)

With `device=auto`, the script scores the risk that Whisper fails on the GPU (MPS) and picks
the device. The scoring reads `config/risk_thresholds.json` **as-is**. No agent or LLM is
involved, and running a transcription never changes the thresholds.

| Factor | Why it adds risk |
| ------ | ---------------- |
| Long duration (above the *warn* / *safe* bounds) | NaN/inf errors accumulate over long audio in Whisper's attention layers |
| Recent MPS failure (within the failure window) | GPU state may still be unstable |
| Low free GPU memory | Memory pressure |
| High bitrate | Complex audio |

The score maps to a level (low → MPS, moderate → MPS with CPU fallback, high or critical →
CPU). The points, bounds and cut-offs live **only** in the JSON. Print them with:

```bash
PYTHONPATH=scripts python3 -m mode_selection show-config
```

### Auto-retry on MPS failure (openai engine)

If MPS fails with a tensor error, the script records the failure in `.mps_failures` and
retries on CPU, with no manual step. While the failure window is open, later runs see the
recent failure and go to CPU directly.

Every run also appends its outcome (duration, bitrate, codec, device, success, risk score) to
`config/transcription_stats.csv`. That is local data for calibration, not versioned. Logging
never changes the thresholds.

## Without an agent (apply-only)

Both scripts run from a plain shell, a cron job or a teammate's machine. They use the
thresholds as they are; the dictionary is **used, never grown**.

```bash
S=<skills-dir>/transcribe-voice-memo/scripts
bash $S/batch_transcribe.sh "<vault>/raw/transcripts/" English 10   # newest memos without a transcript
bash $S/batch_transcribe.sh "<vault>/raw/transcripts/" English 10 --skip   # fill gaps: skip existing, keep going
bash $S/batch_transcribe.sh "<vault>/raw/transcripts/" English 10 --dry-run   # log the plan, write nothing
VOICE_MEMO_RISK_CONFIG=/path/to/pinned-thresholds.json bash $S/batch_transcribe.sh "<vault>/raw/transcripts/"
```

`batch_transcribe.sh` is a thin orchestrator over three modular, independently
runnable steps with a JSON stdin/stdout contract — compose them yourself when
the one-shot run isn't enough (details and examples in
[`getting-started.md`](./getting-started.md)):

1. **List** — `PYTHONPATH=scripts python3 -m voice_memo list --json` emits one
   JSON object per recording (`title`, `path`, `recording_time`,
   `duration_seconds`, `file_size_bytes`).
2. **Plan** — `batch_plan.py` reconciles recordings vs the transcripts folder
   into a task-list JSON (deterministic, unit-tested).
3. **Execute** — `batch_execute.py --tasks tasks.json` runs the pending tasks
   (stateless: everything comes from the JSON); `--dry-run` only logs them.

Transcripts are named `{recording-date} {title}.md` — the date prefix is the
recording's own time, not the transcription day. Existing transcripts are
matched by title (date prefix ignored); without `--skip` the plan stops at the
first already-transcribed recording.

`VOICE_MEMO_RISK_CONFIG` points the scripts at another thresholds file, e.g. a
pinned copy shared across machines. `VOICE_MEMO_RECORDINGS_DIR` overrides the
recordings folder the batch lists from (default: the Apple Voice Memos folder).
`BATCH_TASKS_JSON` keeps the intermediate task-list JSON at that path instead of a temporary `tasks.json`.

## Maintain the thresholds (optional: agent layer)

Calibration is the optional layer that makes the thresholds **evolve** from the logged
outcomes. It is a nice-to-have. Run it when the user asks, or offer it once after a
transcription reported an MPS failure. Never as a side effect of transcribing.

1. **Analyze.** `PYTHONPATH=scripts python3 -m mode_selection analyze`: MPS success and failure
   counts, longest success, shortest failure, suggested bounds.
2. **Preview.** `PYTHONPATH=scripts python3 -m mode_selection calibrate --dry-run` prints
   `old -> new` for the duration bounds.
3. **Ask, then apply.** Show the user the `old -> new` lines and the sample size behind them.
   Apply with `PYTHONPATH=scripts python3 -m mode_selection calibrate` only on their OK. Then
   report one line per changed value.

If the analysis prints `no_suggestion` (and `calibrate` refuses), duration does not separate
MPS successes from failures on this machine, e.g. MPS also fails on very short memos. Don't
force a value. Tell the user, and suggest `device=cpu` (or a pinned config) instead.

## Variables

- `{recording_path}`: Glob pattern for voice memo source files
  - Default: `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/*.m4a`
- `{target_path}`: Output path template
  - Default: `raw/transcripts/{recording-date} {recording-name}.md`

## Output Format

The transcript is saved using the template in `references/transcribe_template.md`.
The frontmatter includes `source_file: "{recording-path}"` — the original
recording's full path, filled by `scripts/transcribe.sh` from its first argument
(so both the interactive and batch flows capture it).

## Prerequisites

Ensure dependencies are installed (either engine):
- `ffmpeg` (includes `ffprobe`): `brew install ffmpeg`
- whisper.cpp (recommended): `brew install whisper-cpp` + ggml model + silero VAD model in `~/.cache/whisper/`
- or `whisper`: `pip install openai-whisper`
- Python 3.8+

**For reliable, verified transcription use the `transcribe-voice-memo-orchestration` skill** — it wraps this one with the quality guard, CPU retry (`-cpu` suffix), transcript comparison and user notification.
