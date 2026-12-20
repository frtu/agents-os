"""Atomic utils for transcribe-youtube: one action per function, no I/O decisions.

Pure functions (text/dicts in, text/dicts out) so the orchestrator and tests can
reuse them. Nothing here calls yt-dlp or touches the file system.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qs, urlparse

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def parse_video_id(url: str) -> str | None:
    """Return the 11-char video id of a YouTube URL (or a bare id), else None.

    Handles watch?v=, youtu.be/, /shorts/, /live/, /embed/ and /v/ forms.
    """
    s = url.strip()
    if _ID_RE.match(s):
        return s
    u = urlparse(s if "://" in s else "https://" + s)
    host = (u.hostname or "").lower()
    if host.endswith("youtu.be"):
        cand = u.path.strip("/").split("/")[0]
        return cand if _ID_RE.match(cand) else None
    if "youtube" not in host:
        return None
    v = parse_qs(u.query).get("v", [""])[0]
    if _ID_RE.match(v):
        return v
    parts = [p for p in u.path.split("/") if p]
    if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed", "v"):
        return parts[1] if _ID_RE.match(parts[1]) else None
    return None


def is_playlist_url(url: str) -> bool:
    """True when the URL names a playlist (list=) without a single video id."""
    u = urlparse(url if "://" in url else "https://" + url)
    has_list = "list" in parse_qs(u.query)
    return (has_list and parse_video_id(url) is None) or u.path.rstrip("/") == "/playlist"


def format_timestamp(ms: int) -> str:
    """Milliseconds → transcript-panel style `m:ss` or `h:mm:ss`."""
    sec = max(0, int(ms)) // 1000
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def json3_to_segments(data: dict) -> list[dict]:
    """YouTube json3 captions → ordered segments [{start_ms, text}].

    Skips append-only events (`aAppend`, the rolling line breaks of
    auto-captions) and empty events, so each panel line appears once.
    """
    out = []
    for ev in data.get("events", []):
        if "segs" not in ev or ev.get("aAppend"):
            continue
        text = "".join(s.get("utf8", "") for s in ev["segs"])
        text = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
        if text:
            out.append({"start_ms": int(ev.get("tStartMs", 0)), "text": text})
    return out


def segments_to_markdown(segments: list[dict]) -> str:
    """Segments → body: timestamp line, blank, text line, blank (repeated)."""
    return "\n\n".join(f"{format_timestamp(s['start_ms'])}\n\n{s['text']}" for s in segments)


def pick_track(info: dict, langs: list[str], policy: str = "prefer-manual") -> dict | None:
    """Choose a caption track from yt-dlp's info dict.

    langs: preference order, e.g. ["en", "fr"]; "*" matches any language.
    policy: prefer-manual | prefer-auto | manual-only | auto-only.
    Returns {"lang": <yt-dlp sub-lang key>, "kind": "manual"|"auto"} or None.
    Auto tracks prefer `{lang}-orig` (the spoken-language ASR), then `{lang}`.
    """
    manual = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    manual = {k: v for k, v in manual.items() if k != "live_chat"}

    def find(tracks: dict, kind: str):
        keys = list(tracks)
        for lang in langs:
            if lang == "*":
                orig = [k for k in keys if k.endswith("-orig")] if kind == "auto" else []
                pick = orig[0] if orig else (keys[0] if keys else None)
                if pick:
                    return {"lang": pick, "kind": kind}
                continue
            cands = ([f"{lang}-orig"] if kind == "auto" else []) + [lang]
            cands += sorted(k for k in keys if k.split("-")[0] == lang and k not in cands)
            for c in cands:
                if c in tracks:
                    return {"lang": c, "kind": kind}
        return None

    order = {
        "prefer-manual": [(manual, "manual"), (auto, "auto")],
        "prefer-auto": [(auto, "auto"), (manual, "manual")],
        "manual-only": [(manual, "manual")],
        "auto-only": [(auto, "auto")],
    }[policy]
    for tracks, kind in order:
        hit = find(tracks, kind)
        if hit:
            return hit
    return None


def list_tracks(info: dict) -> dict:
    """{"manual": [langs], "auto_orig": [langs]} — what the agent can choose from.

    Auto tracks are reduced to the `-orig` ones (machine translations dropped).
    """
    manual = sorted(k for k in (info.get("subtitles") or {}) if k != "live_chat")
    auto = sorted(k for k in (info.get("automatic_captions") or {}) if k.endswith("-orig"))
    return {"manual": manual, "auto_orig": auto}


_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\uFE0F\u200d]"
)
_BAD_FS = re.compile(r'[\\/:*?"<>|#^\[\]{}]')


def safe_filename(text: str, max_len: int = 120) -> str:
    """Title/channel → a file-system and wiki-link safe name (emoji, :/?#[] removed)."""
    s = unicodedata.normalize("NFC", text)
    s = _EMOJI_RE.sub("", s)
    s = _BAD_FS.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return s[:max_len].rstrip(" .-") or "untitled"


def iso_date(yyyymmdd: str | None) -> str:
    """yt-dlp upload_date `20250314` → `2025-03-14`; empty when unknown."""
    if not yyyymmdd or not re.fullmatch(r"\d{8}", yyyymmdd):
        return ""
    return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"


def yaml_quote(value: str) -> str:
    """Double-quoted YAML scalar, safe for titles with colons, quotes or emoji."""
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_template(template: str, values: dict) -> str:
    """Fill `{{PLACEHOLDER}}` slots; raise KeyError on any slot left unfilled."""
    out = template
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", str(v))
    left = re.findall(r"\{\{([A-Z_]+)\}\}", out)
    if left:
        raise KeyError(f"unfilled placeholders: {sorted(set(left))}")
    return out


_ERROR_HINTS = [
    ("bot-check", ("sign in to confirm", "not a bot", "po token", "429", "too many requests")),
    ("private", ("private video", "members-only", "join this channel")),
    ("age-restricted", ("age-restricted", "confirm your age", "inappropriate for some users")),
    ("unavailable", ("video unavailable", "has been removed", "does not exist", "not available")),
    ("update-ytdlp", ("please report this issue", "unable to extract", "nsig extraction failed",
                      "older than", "signature extraction failed")),
]


def classify_error(stderr: str) -> str:
    """Map yt-dlp stderr to a hint the agent acts on (see SKILL.md status table).

    Returns one of: bot-check, private, age-restricted, unavailable,
    update-ytdlp, other. First match in the order above wins.
    """
    low = stderr.lower()
    errors = "\n".join(l for l in low.splitlines() if "error" in l) or low
    for hint, needles in _ERROR_HINTS:
        if any(n in errors for n in needles):
            return hint
    return "other"
