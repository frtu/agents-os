# transcribe-youtube — usage

`--help` on the entry point is the complete reference for options, statuses and
exit codes; this page adds the output contract, environment and an agent view.

## Quick start (humans)

```bash
scripts/transcribe-youtube.sh https://youtu.be/<id>                    # one page, English, manual-then-auto
scripts/transcribe-youtube.sh <url1> <url2> --out notes/yt --lang fr,en
scripts/transcribe-youtube.sh <url> --list-tracks                      # see what captions exist
scripts/transcribe-youtube.sh "https://www.youtube.com/playlist?list=<id>" --playlist
scripts/transcribe-youtube.sh <url> --dry-run                          # path + track only
scripts/transcribe-youtube.sh --test                                   # unit tests (offline)
scripts/transcribe-youtube.sh --eval                                   # evals (offline, fake yt-dlp)
```

Requires `python3` (stdlib only) and `yt-dlp` on `PATH`.

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `--out DIR` | `$TRANSCRIBE_YOUTUBE_OUT`, else `./vault/raw/yt-transcripts` if it exists, else `.` | Root output folder |
| `--no-channel-dir` | off | Write into `--out` instead of `--out/{channel}/` |
| `--lang LIST` | `en` | Language preference, comma list; `*` = any (prefers the spoken-language `-orig` track) |
| `--policy` | `prefer-manual` | `prefer-manual`, `prefer-auto`, `manual-only`, `auto-only` |
| `--date-prefix` | `today` | File-name date: capture date, `published`, or `none` |
| `--today YYYY-MM-DD` | system date | Fixes the capture date (tests, backfills) |
| `--playlist` | off | Expand playlist URLs; without it a playlist URL is `not-youtube` |
| `--list-tracks` | off | Report caption tracks only; writes nothing |
| `--template FILE` | `references/templates/transcript.md` | Page template (`{{PLACEHOLDER}}` slots listed in `--help`) |
| `--force` | off | Rewrite an existing page |
| `--dry-run` | off | Resolve track and path; download and write nothing |
| `--json` | off | JSON report on stdout |

## Output

`{out}/{channel}/{date} {title}.md`: emoji and `\ / : * ? " < > | # ^ [ ] { }`
are removed from channel and title so the name works as a file and a wiki link.
The body repeats `timestamp`, blank line, `text`, blank line, one pair per
caption chunk, in the `m:ss` / `h:mm:ss` style of the "Show transcript" panel.
Auto-caption rolling line breaks (`aAppend` events) are dropped, so each chunk
appears once. Writes are atomic (temp file + rename).

## Agent contract (`--json`)

```json
{"out": "vault/raw/yt-transcripts",
 "items": [{"url": "...", "id": "aaaaaaaaaa1", "status": "written",
            "title": "...", "channel": "...",
            "tracks": {"manual": ["en"], "auto_orig": ["en-orig"]},
            "track": {"lang": "en", "kind": "manual"},
            "path": "...", "segments": 312, "words": 4100, "last_timestamp": "21:40"}]}
```

Status vocabulary: `written`, `would-write`, `skipped-exists`, `tracks`,
`no-captions`, `not-youtube`, `error` (with `hint`: `bot-check`, `private`,
`age-restricted`, `unavailable`, `update-ytdlp`, `other`, and `detail`, the last
lines of yt-dlp's stderr). Exit codes: `0` all items fine, `1` some item failed,
`2` bad arguments, `3` yt-dlp not found.

## Environment

| Variable | Default | Use |
| --- | --- | --- |
| `TRANSCRIBE_YOUTUBE_YTDLP` | `yt-dlp` | yt-dlp command, split like a shell line, so extra flags fit: `"yt-dlp --cookies-from-browser firefox"` |
| `TRANSCRIBE_YOUTUBE_OUT` | see `--out` | Default output folder |
| `TRANSCRIBE_YOUTUBE_PYTHON` | `python3` | Interpreter used by the entry point |

## Library reuse

`scripts/yt_lib.py` holds pure utils another skill can import:
`parse_video_id`, `is_playlist_url`, `json3_to_segments`,
`segments_to_markdown`, `format_timestamp`, `pick_track`, `list_tracks`,
`safe_filename`, `classify_error`, `render_template`.
