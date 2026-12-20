"""Synthetic fixtures for tests and evals: a fake yt-dlp and its canned videos.

Run as a script, this file *is* the fake yt-dlp: it answers the three call
shapes pull_transcript.py uses (-J info, -J --flat-playlist, subtitle download)
from the folder named by FAKE_YTDLP_FIXTURES. Nothing touches the network.

Videos (all illustrative):
  aaaaaaaaaa1  manual "en" + auto "en-orig"; emoji and colon in the title
  bbbbbbbbbb2  auto only ("en-orig", "en", "fr" translation); rolling aAppend
               events and a timestamp past one hour
  ccccccccccc  no captions at all
  ddddddddddd  yt-dlp fails: "Video unavailable"
  PLAYLIST     playlist URL (list=PLdemo) → aaaaaaaaaa1, bbbbbbbbbb2
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve()


def _ev(ms, text, **kw):
    return {"tStartMs": ms, "dDurationMs": 2000, "segs": [{"utf8": text}], **kw}


VIDEOS = {
    "aaaaaaaaaa1": {
        "info": {"id": "aaaaaaaaaa1", "title": "Plan a Garden: A Beginner Guide 🚀",
                 "channel": "Acme Studio", "upload_date": "20250314", "duration_string": "3:05",
                 "description": "How Alice plans a garden.\nSecond line.",
                 "subtitles": {"en": [{"ext": "json3"}], "live_chat": [{"ext": "json"}]},
                 "automatic_captions": {"en-orig": [{"ext": "json3"}], "en": [{"ext": "json3"}]}},
        "tracks": {
            "en": {"events": [_ev(0, "Welcome back."), _ev(2500, "Today: soil."),
                              _ev(185000, "See you next time.")]},
            "en-orig": {"events": [_ev(0, "welcome back")]},
        },
    },
    "bbbbbbbbbb2": {
        "info": {"id": "bbbbbbbbbb2", "title": "Long Talk", "channel": "Retrieval Lab",
                 "upload_date": "20240102", "duration_string": "1:02:00", "description": "",
                 "subtitles": {},
                 "automatic_captions": {"en-orig": [{}], "en": [{}], "fr": [{}]}},
        "tracks": {
            "en-orig": {"events": [
                {"tStartMs": 0, "dDurationMs": 999999, "id": 1, "wpWinPosId": 1},
                _ev(0, "the new"), {"tStartMs": 1500, "aAppend": 1, "segs": [{"utf8": "\n"}]},
                {"tStartMs": 1600, "segs": [{"utf8": "plugin"}, {"utf8": " got", "tOffsetMs": 300}]},
                {"tStartMs": 3000, "segs": [{"utf8": "\n"}]},
                _ev(3725000, "thanks for watching"),
            ]},
            "en": {"events": [_ev(0, "translated")]},
        },
    },
    "ccccccccccc": {
        "info": {"id": "ccccccccccc", "title": "Silent Film", "channel": "Acme Studio",
                 "upload_date": "20230501", "subtitles": {}, "automatic_captions": {}},
        "tracks": {},
    },
    "ddddddddddd": {"error": "ERROR: [youtube] ddddddddddd: Video unavailable. This video has been removed"},
}


def build(folder: Path) -> Path:
    """Write the canned videos into folder; return it."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "videos.json").write_text(json.dumps(VIDEOS), encoding="utf-8")
    return folder


def fake_command(folder: Path) -> str:
    """Value for TRANSCRIBE_YOUTUBE_YTDLP that runs this fake against folder."""
    return f"{sys.executable} {HERE}"


def _vid(url: str) -> str:
    sys.path.insert(0, str(HERE.parent))
    import yt_lib
    return yt_lib.parse_video_id(url) or ""


def _main(argv: list[str]) -> int:
    videos = json.loads((Path(os.environ["FAKE_YTDLP_FIXTURES"]) / "videos.json").read_text())
    url = argv[-1]
    if "--flat-playlist" in argv:
        print(json.dumps({"entries": [{"id": "aaaaaaaaaa1"}, {"id": "bbbbbbbbbb2"}]}))
        return 0
    v = videos.get(_vid(url))
    if v is None or "error" in v:
        print(v["error"] if v else "ERROR: Unsupported URL", file=sys.stderr)
        return 1
    if "-J" in argv:
        print(json.dumps(v["info"]))
        return 0
    lang = argv[argv.index("--sub-langs") + 1]
    tmpl = argv[argv.index("-o") + 1]
    if lang in v["tracks"]:
        out = Path(tmpl.replace("%(id)s", v["info"]["id"]).replace("%(ext)s", f"{lang}.json3"))
        out.write_text(json.dumps(v["tracks"][lang]), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
