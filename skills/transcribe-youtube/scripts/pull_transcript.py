"""Pull YouTube transcripts (the "Show transcript" panel) into Markdown pages.

For each URL: read the video's metadata with yt-dlp, pick a caption track
(manual first, then auto-generated, in --lang order), download it as json3,
convert every caption chunk to `timestamp / text` pairs and write one page per
video from the template references/templates/transcript.md.

Output path:  {out}/{channel}/{date} {title}.md
  {channel}  safe channel name (omit with --no-channel-dir)
  {date}     --date-prefix: today (default, capture date) | published | none
  {title}    title without emoji and :/?#[]| characters

Template placeholders (filled by this script):
  {{URL}} {{TITLE_YAML}} {{CHANNEL_YAML}} {{PUBLISHED}} {{DURATION}}
  {{CAPTION_LANG}} {{CAPTION_KIND}} {{DESCRIPTION_YAML}} {{TODAY}} {{BODY}}

Per-item status (stdout, or "status" in --json):
  written          page written
  would-write      --dry-run: page would be written (nothing downloaded or written)
  skipped-exists   page already exists (use --force to rewrite)
  tracks           --list-tracks: caption tracks listed, nothing written
  no-captions      no track matches --lang/--policy; see "tracks" for what exists
  not-youtube      the argument is not a YouTube video/playlist URL or id
  error            yt-dlp failed; "hint" = bot-check | private | age-restricted |
                   unavailable | update-ytdlp | other, "detail" = last stderr lines

Exit codes:
  0  every item written / would-write / skipped-exists / tracks
  1  at least one item no-captions / not-youtube / error
  2  bad arguments
  3  yt-dlp not found (set TRANSCRIBE_YOUTUBE_YTDLP or install yt-dlp)

Env:
  TRANSCRIBE_YOUTUBE_YTDLP   yt-dlp command (default: yt-dlp on PATH)
  TRANSCRIBE_YOUTUBE_OUT     default --out (else ./vault/raw/yt-transcripts if it
                             exists, else the current directory)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yt_lib  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = SKILL_DIR / "references" / "templates" / "transcript.md"
OK = {"written", "would-write", "skipped-exists", "tracks"}


class YtDlpError(RuntimeError):
    def __init__(self, stderr: str):
        super().__init__(stderr)
        self.stderr = stderr


def ytdlp_cmd() -> list[str]:
    return shlex.split(os.environ.get("TRANSCRIBE_YOUTUBE_YTDLP", "yt-dlp"))


def run_ytdlp(args: list[str]) -> str:
    """Run yt-dlp, return stdout; raise YtDlpError with stderr on failure."""
    p = subprocess.run(ytdlp_cmd() + ["--no-warnings", "--no-update"] + args,
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise YtDlpError(p.stderr)
    return p.stdout


def fetch_info(url: str) -> dict:
    return json.loads(run_ytdlp(["-J", "--skip-download", "--no-playlist", url]))


def expand_playlist(url: str) -> list[str]:
    data = json.loads(run_ytdlp(["-J", "--flat-playlist", url]))
    return [f"https://www.youtube.com/watch?v={e['id']}" for e in data.get("entries") or [] if e.get("id")]


def download_json3(url: str, track: dict, workdir: Path) -> dict:
    flag = "--write-subs" if track["kind"] == "manual" else "--write-auto-subs"
    run_ytdlp(["--skip-download", "--no-playlist", flag, "--sub-langs", track["lang"],
               "--sub-format", "json3", "-o", str(workdir / "%(id)s.%(ext)s"), url])
    files = sorted(workdir.glob("*.json3"))
    if not files:
        raise YtDlpError(f"ERROR: no json3 file produced for track {track['lang']}")
    return json.loads(files[0].read_text(encoding="utf-8"))


def target_path(info: dict, out: Path, channel_dir: bool, date_prefix: str, today: str) -> Path:
    title = yt_lib.safe_filename(info.get("title") or info.get("id") or "untitled")
    date = {"today": today, "published": yt_lib.iso_date(info.get("upload_date")), "none": ""}[date_prefix]
    name = f"{date} {title}.md" if date else f"{title}.md"
    folder = out / yt_lib.safe_filename(info.get("channel") or info.get("uploader") or "unknown-channel") if channel_dir else out
    return folder / name


def render_page(template: str, info: dict, url: str, track: dict, segments: list, today: str) -> str:
    desc = " ".join((info.get("description") or "").split())[:300]
    return yt_lib.render_template(template, {
        "URL": url,
        "TITLE_YAML": yt_lib.yaml_quote(info.get("title") or ""),
        "CHANNEL_YAML": yt_lib.yaml_quote(info.get("channel") or info.get("uploader") or ""),
        "PUBLISHED": yt_lib.iso_date(info.get("upload_date")),
        "DURATION": info.get("duration_string") or "",
        "CAPTION_LANG": track["lang"],
        "CAPTION_KIND": track["kind"],
        "DESCRIPTION_YAML": yt_lib.yaml_quote(desc),
        "TODAY": today,
        "BODY": yt_lib.segments_to_markdown(segments),
    })


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".yt-", suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def process(url: str, a: argparse.Namespace, template: str) -> dict:
    vid = yt_lib.parse_video_id(url)
    item = {"url": url, "id": vid}
    if not vid:
        return {**item, "status": "not-youtube"}
    canon = f"https://www.youtube.com/watch?v={vid}"
    try:
        info = fetch_info(canon)
        item.update(title=info.get("title"), channel=info.get("channel"), tracks=yt_lib.list_tracks(info))
        if a.list_tracks:
            return {**item, "status": "tracks"}
        track = yt_lib.pick_track(info, a.lang, a.policy)
        if not track:
            return {**item, "status": "no-captions"}
        item["track"] = track
        path = target_path(info, a.out, not a.no_channel_dir, a.date_prefix, a.today)
        item["path"] = str(path)
        if path.exists() and not a.force:
            return {**item, "status": "skipped-exists"}
        if a.dry_run:
            return {**item, "status": "would-write"}
        with tempfile.TemporaryDirectory(prefix="yt-transcript-") as tmp:
            data = download_json3(canon, track, Path(tmp))
        segments = yt_lib.json3_to_segments(data)
        if not segments:
            return {**item, "status": "no-captions", "detail": "track downloaded but empty"}
        write_atomic(path, render_page(template, info, canon, track, segments, a.today))
        last = segments[-1]["start_ms"]
        return {**item, "status": "written", "segments": len(segments),
                "words": sum(len(s["text"].split()) for s in segments),
                "last_timestamp": yt_lib.format_timestamp(last)}
    except YtDlpError as e:
        tail = "\n".join(e.stderr.strip().splitlines()[-3:])
        return {**item, "status": "error", "hint": yt_lib.classify_error(e.stderr), "detail": tail}


def default_out() -> Path:
    env = os.environ.get("TRANSCRIBE_YOUTUBE_OUT")
    if env:
        return Path(env).expanduser()
    vault = Path("vault/raw/yt-transcripts")
    return vault if vault.is_dir() else Path(".")


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("urls", nargs="+", help="YouTube video URLs or ids (playlist URLs with --playlist)")
    p.add_argument("--out", type=Path, default=None, help="output folder (see TRANSCRIBE_YOUTUBE_OUT)")
    p.add_argument("--lang", default="en", help="caption language preference, comma list; '*' = any (default: en)")
    p.add_argument("--policy", default="prefer-manual",
                   choices=["prefer-manual", "prefer-auto", "manual-only", "auto-only"])
    p.add_argument("--date-prefix", default="today", choices=["today", "published", "none"])
    p.add_argument("--today", default=None, help="override today's date YYYY-MM-DD (tests, backfills)")
    p.add_argument("--no-channel-dir", action="store_true", help="write directly into --out")
    p.add_argument("--playlist", action="store_true", help="expand playlist URLs into their videos")
    p.add_argument("--list-tracks", action="store_true", help="only list caption tracks per video")
    p.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    p.add_argument("--force", action="store_true", help="rewrite an existing page")
    p.add_argument("--dry-run", action="store_true", help="resolve paths and tracks, download and write nothing")
    p.add_argument("--json", action="store_true", help="print a JSON report (for agents)")
    a = p.parse_args(argv)
    a.lang = [x.strip() for x in a.lang.split(",") if x.strip()]
    a.out = a.out or default_out()
    a.today = a.today or dt.date.today().isoformat()
    return a


def main(argv=None) -> int:
    a = parse_args(argv)
    if not shutil.which(ytdlp_cmd()[0]):
        print(f"transcribe-youtube: yt-dlp not found ({ytdlp_cmd()[0]})", file=sys.stderr)
        return 3
    template = a.template.read_text(encoding="utf-8")
    items: list[dict] = []
    for u in a.urls:
        if not yt_lib.is_playlist_url(u):
            print(f"transcribe-youtube: {u}", file=sys.stderr)
            items.append(process(u, a, template))
        elif not a.playlist:
            items.append({"url": u, "status": "not-youtube", "detail": "playlist URL: pass --playlist"})
        else:
            try:
                videos = expand_playlist(u)
            except YtDlpError as e:
                items.append({"url": u, "status": "error", "hint": yt_lib.classify_error(e.stderr),
                              "detail": e.stderr.strip()[-300:]})
                continue
            for v in videos:
                print(f"transcribe-youtube: {v}", file=sys.stderr)
                items.append(process(v, a, template))
    if a.json:
        print(json.dumps({"out": str(a.out), "items": items}, indent=2, ensure_ascii=False))
    else:
        for it in items:
            extra = it.get("path") or it.get("hint") or it.get("detail") or ""
            if it["status"] == "tracks":
                extra = json.dumps(it["tracks"])
            print(f"{it['status']}\t{it['url']}\t{extra}")
    return 0 if all(it["status"] in OK for it in items) else 1


if __name__ == "__main__":
    sys.exit(main())
