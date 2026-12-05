#!/usr/bin/env python3
"""
recon_lib — util library: detect and record file moves done outside git.

A file moved with a plain `mv`, a file manager or an editor shows up in `git status` as an
unstaged deletion (` D old/path`) plus an untracked file (`?? new/path`). These
utils find those pairs by basename, compare content, and replay the move with
`git mv` so git records a rename.

Each function does one action; none prompts, prints, or decides which files to touch.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import PurePosixPath


class GitError(RuntimeError):
    """A git command failed."""


# --------------------------------------------------------------------------- #
# Git plumbing
# --------------------------------------------------------------------------- #

def git(repo: str, *args: str) -> str:
    res = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if res.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {res.stderr.strip()}")
    return res.stdout


def repo_root(path: str) -> str:
    return git(path, "rev-parse", "--show-toplevel").strip()


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #

def parse_porcelain_z(text: str) -> list[tuple[str, str]]:
    """Parse `git status --porcelain=v1 -z` into (XY, path). Rename entries keep the new path."""
    out: list[tuple[str, str]] = []
    parts = text.split("\0")
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        xy, path = entry[:2], entry[3:]
        if xy[0] in "RC":
            i += 1  # skip the source path that follows a rename/copy entry
        out.append((xy, path))
    return out


def list_deletions(repo: str) -> tuple[list[str], list[str]]:
    """Return (worktree_deleted, staged_deleted).

    worktree_deleted: still in the index, gone from disk (` D`) — `git mv` can replay these.
    staged_deleted:   already `git rm`-ed (`D `) — reported, not handled.
    """
    entries = parse_porcelain_z(git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=no"))
    worktree = sorted(p for xy, p in entries if xy[1] == "D" and xy[0] != "D")
    staged = sorted(p for xy, p in entries if xy[0] == "D")
    return worktree, staged


def list_untracked(repo: str) -> list[str]:
    """Untracked, non-ignored files, expanded to individual files."""
    out = git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    return sorted(p for p in out.split("\0") if p)


def match_by_name(deleted: list[str], untracked: list[str]) -> dict[str, list[str]]:
    """Map each deleted path to the untracked paths sharing its basename (excluding itself)."""
    by_name: dict[str, list[str]] = {}
    for p in untracked:
        by_name.setdefault(PurePosixPath(p).name, []).append(p)
    return {d: [c for c in by_name.get(PurePosixPath(d).name, []) if c != d] for d in deleted}


# --------------------------------------------------------------------------- #
# Comparison and move
# --------------------------------------------------------------------------- #

def same_content(repo: str, indexed_path: str, disk_path: str) -> bool:
    """True when the index blob of `indexed_path` equals the file at `disk_path` byte-for-byte."""
    old = git(repo, "rev-parse", f":{indexed_path}").strip()
    new = git(repo, "hash-object", "--", disk_path).strip()
    return old == new


def replay_move(repo: str, old: str, new: str) -> None:
    """Put `new` back at `old`, then `git mv old new`, so git records the rename.

    The working-tree content of `new` is preserved. On failure the file is moved back.
    """
    old_abs, new_abs = os.path.join(repo, old), os.path.join(repo, new)
    if os.path.lexists(old_abs):
        raise FileExistsError(f"old path exists on disk: {old}")
    created_dir = None
    parent = os.path.dirname(old_abs)
    if not os.path.isdir(parent):
        created_dir = parent
        os.makedirs(parent)
    os.rename(new_abs, old_abs)
    try:
        git(repo, "mv", "--", old, new)
    except GitError:
        os.rename(old_abs, new_abs)
        raise
    finally:
        if created_dir and os.path.isdir(created_dir) and not os.listdir(created_dir):
            os.removedirs(created_dir)
