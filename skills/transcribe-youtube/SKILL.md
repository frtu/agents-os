---
name: transcribe-youtube
description: Pull the transcript of any YouTube video (the "Show transcript" panel) into one Markdown page per video: every caption chunk as a timestamp + text pair, with front matter (URL, title, channel, published date, duration, caption track), written to {out}/{channel}/{date} {title}.md. A stdlib script does all the deterministic work through yt-dlp (track choice manual-then-auto, json3 download, conversion, safe file names, idempotent writes, playlists); the agent steps in only when the script reports no captions, a language choice, or a yt-dlp failure. Use when the user says "pull the transcript of this YouTube video", "get the YouTube transcript", "capture Show transcript into a page", "transcribe this YouTube link", or pastes youtube.com / youtu.be links and wants the text. Differs from /transcribe-voice-memo (local audio through Whisper) and /second-brain-ingest (turns a saved source into wiki pages; run it after this skill).
allowed-tools: Bash(*transcribe-youtube/scripts/transcribe-youtube.sh*), Read
---

# YouTube transcript — scripts first, judgement on exceptions

One command turns YouTube URLs into transcript pages. **Don't read the sources
to run the skill**: `transcribe-youtube.sh --help` and
[`references/usage.md`](references/usage.md) are enough. The page format lives
in [`references/templates/transcript.md`](references/templates/transcript.md):
edit the template, not the script, to change front matter or layout.

## Files

| File | Load when |
| --- | --- |
| `references/usage.md` | Always before the first run in a session: options, statuses, exit codes, env vars |
| `references/templates/transcript.md` | Only if the user wants a different page format (edit it, or pass `--template`) |
| `evals/README.md` | Only when changing this skill |

## Process

1. **Collect the inputs.** URLs or video ids from the request. Decide from the
   request, never by asking when it is clear:
   - **Output folder**: what the user named; else the default
     (`./vault/raw/yt-transcripts` when it exists, else the current folder).
     Pages go in a channel subfolder unless the user wants them flat
     (`--no-channel-dir`).
   - **Language**: the language the user asked for, else `en`. If the video
     is clearly in another language, or the user wants "the original", go to
     step 2 first.
   - **Playlist URL**: pass `--playlist` only if the user wants every video;
     otherwise ask which ones.

2. **Unsure about the language or caption kind?** List the tracks first, which
   writes nothing:

   ```bash
   <skills-dir>/transcribe-youtube/scripts/transcribe-youtube.sh <url> --list-tracks
   ```

   `manual` = uploaded subtitles (best quality); `auto_orig` = YouTube's
   speech recognition in the spoken language. Choose `--lang` (comma list,
   `*` = any) and `--policy` from the result.

3. **Pull.**

   ```bash
   <skills-dir>/transcribe-youtube/scripts/transcribe-youtube.sh <url> [<url> ...] \
       [--out <folder>] [--lang en] [--json]
   ```

   Use `--json` and branch on each item's `status`:

   | Status | What you do |
   | --- | --- |
   | `written` | Report the path, segment count and last timestamp. If `track.kind` is `auto`, say it is machine-generated (no punctuation guarantees, misheard words) |
   | `skipped-exists` | Say the page already exists. Re-run with `--force` only if the user wants it rewritten |
   | `no-captions` | Read `tracks`. Other languages exist → offer them (or re-run with `--lang '*'`). Nothing at all → the "Show transcript" panel does not exist for this video either; say so and offer to download the audio and transcribe it locally (ask first: it is slow) |
   | `not-youtube` | Say which argument was not a video; a playlist needs `--playlist` |
   | `error` + `hint: update-ytdlp` | yt-dlp is out of date with YouTube. Ask the user before updating it (`pip install -U yt-dlp`, or their package manager), then re-run |
   | `error` + `hint: bot-check` / `private` / `age-restricted` | YouTube wants a signed-in session. Ask the user before using their browser cookies, then re-run with `TRANSCRIBE_YOUTUBE_YTDLP="yt-dlp --cookies-from-browser <browser>"`. If they decline and a browser tool is available, open the page, click "Show transcript" and copy the panel into a page that follows the template by hand |
   | `error` + `hint: unavailable` | The video is removed or region-blocked; report it, no retry |
   | `error` + `hint: other` | Show `detail` to the user; don't guess a fix |

   Exit code `3` means yt-dlp is not installed: tell the user and stop.

4. **Report** one line per video (path, track, segments), the failures with
   the action taken or proposed. Offer `/second-brain-ingest` to turn the
   transcripts into wiki pages.

## Rules

- **Scripts do the mechanical work.** Never rebuild a transcript by hand when
  the script can produce it; the browser fallback in step 3 is the only
  exception.
- **Never overwrite silently.** `--force` only on the user's request.
- **Ask before** updating software, using browser cookies, or downloading
  audio. Everything else follows from the request and the defaults.
- **The page is the source of truth.** Findings, summaries and notes go after
  ingestion, not into the transcript page.

## Chaining

- `/second-brain-ingest`: ingest the written pages into the wiki.
- `/change-management-1-stage`: stage the new pages when the user asks.
