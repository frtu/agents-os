"""Evals for transcribe-youtube: end-to-end through the entry point, offline.

Each E-number pins one case in cases/. A fake yt-dlp (scripts/_fixture.py)
serves synthetic videos, so no network and no real data are used.
Exit 0 when every eval passes, 1 otherwise.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import _fixture  # noqa: E402

ENTRY = SKILL / "scripts" / "transcribe-youtube.sh"
A, B, C, D = ("https://www.youtube.com/watch?v=aaaaaaaaaa1", "https://youtu.be/bbbbbbbbbb2",
              "https://youtu.be/ccccccccccc", "https://youtu.be/ddddddddddd")


def run(env, *args):
    p = subprocess.run([str(ENTRY), *args, "--today", "2025-06-01", "--json"],
                       capture_output=True, text=True, env=env)
    return p.returncode, json.loads(p.stdout)["items"] if p.stdout.strip() else []


def main():
    results = []

    def check(name, ok, note=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {note}")

    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture.build(Path(tmp) / "fx")
        out = Path(tmp) / "out"
        env = {**os.environ, "TRANSCRIBE_YOUTUBE_YTDLP": _fixture.fake_command(fx),
               "FAKE_YTDLP_FIXTURES": str(fx), "TRANSCRIBE_YOUTUBE_OUT": str(out)}

        # E1 a-single-video-page
        code, items = run(env, A)
        page = out / "Acme Studio" / "2025-06-01 Plan a Garden A Beginner Guide.md"
        text = page.read_text() if page.exists() else ""
        body = text.split("---\n", 2)[2] if text.count("---\n") >= 2 else ""
        pairs = re.findall(r"^(\d+:\d{2}(?::\d{2})?)\n\n(.+)$", body, re.M)
        check("E1 a-single-video-page", code == 0 and len(pairs) == 3 and "Ref link: " + A in text,
              f"pairs={len(pairs)}")

        # E2 b-status-vocabulary
        code, items = run(env, "https://example.com/x", C, D, "https://www.youtube.com/playlist?list=PLdemo")
        got = [(i["status"], i.get("hint")) for i in items]
        want = [("not-youtube", None), ("no-captions", None), ("error", "unavailable"), ("not-youtube", None)]
        check("E2 b-status-vocabulary", code == 1 and got == want, str(got))

        # E3 c-idempotent-safe-writes
        before = page.read_bytes()
        _, again = run(env, A)
        _, dry = run(env, B, "--dry-run")
        check("E3 c-idempotent-safe-writes",
              again[0]["status"] == "skipped-exists" and page.read_bytes() == before
              and dry[0]["status"] == "would-write" and not Path(dry[0]["path"]).exists())

        # E4 d-track-choice
        _, auto = run(env, B)
        _, listed = run(env, B, "--list-tracks")
        check("E4 d-track-choice", auto[0]["track"] == {"lang": "en-orig", "kind": "auto"}
              and listed[0]["tracks"] == {"manual": [], "auto_orig": ["en-orig"]}
              and auto[0]["last_timestamp"] == "1:02:05")

    # E5 e-no-identifying-info
    home = "/" + "Users/|/" + "home/"  # split so this file does not match itself
    pat = re.compile(home + r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}")
    hits = [str(p.relative_to(SKILL)) for p in SKILL.rglob("*")
            if p.is_file() and p.suffix in {".py", ".md", ".sh"} and pat.search(p.read_text())]
    check("E5 e-no-identifying-info", not hits, ", ".join(hits))

    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
