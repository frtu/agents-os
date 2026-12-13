#!/usr/bin/env python3
"""
conversation_lib — atomic utils for reading past agent conversations.

Two storage backends, one output shape:

- OpenCode: SQLite at ~/.local/share/opencode/opencode.db
    (session, message, part tables; parts carry type text/reasoning/tool/todo/patch)
- Claude Code: JSONL files at ~/.claude/projects/<munged-cwd>/<session-id>.jsonl
    (rows typed user/assistant/system/...; tool_use in assistant content,
    tool_result in user content, TodoWrite/TaskCreate tool calls)

Function groups:

- session discovery: list_opencode_sessions, list_claude_sessions, latest_session
- readers: read_opencode_session, read_claude_session -> list of event dicts
- digest: build_digest -> conversation digest dict the agent reads back

Events are a uniform, source-agnostic list:
  {source, session_id, kind, role, ts, text} where kind is one of
  user | assistant_text | reasoning | tool_call | tool_result | question |
  answer | todo | summary

Pure where possible; the only I/O is reading the db / jsonl files. Utils raise
ConversationReadError; the orchestrator turns errors into statuses.
"""

from __future__ import annotations

import glob
import json
import os
import sqlite3
from pathlib import Path

DEFAULT_OPENCODE_DB = Path.home() / ".local/share/opencode/opencode.db"
DEFAULT_CLAUDE_PROJECTS = Path.home() / ".claude/projects"

# Tool payloads longer than this are truncated in the digest (evidence, not transcripts).
TOOL_SNIPPET_LIMIT = 400
# Texts longer than this are truncated.
TEXT_LIMIT = 2000


class ConversationReadError(ValueError):
    """Raised when a conversation source cannot be read."""


# --------------------------------------------------------------------------- #
# Session discovery
# --------------------------------------------------------------------------- #


def list_opencode_sessions(db_path: Path | str | None = None,
                           directory: str | None = None,
                           limit: int = 10) -> list[dict]:
    """List OpenCode sessions, newest first, as {session_id, title, directory, ts}.

    `directory` filters to sessions started in that working directory
    (substring match on the stored cwd). Raises ConversationReadError when the
    db is missing or the schema does not match.
    """
    path = Path(db_path) if db_path else DEFAULT_OPENCODE_DB
    if not path.exists():
        raise ConversationReadError(f"OpenCode db not found: {path}")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        rows = conn.execute(
            "SELECT id, title, directory, time_updated FROM session "
            "ORDER BY time_updated DESC LIMIT 200").fetchall()
        conn.close()
    except sqlite3.Error as exc:
        raise ConversationReadError(f"OpenCode db unreadable: {exc}") from exc
    sessions = [
        {"session_id": r[0], "title": r[1], "directory": r[2], "ts": r[3] // 1000}
        for r in rows
    ]
    if directory:
        sessions = [s for s in sessions if directory in s["directory"]]
    return sessions[:limit]


def list_claude_sessions(directory: str | None = None, limit: int = 10) -> list[dict]:
    """List Claude Code sessions (jsonl files), newest first.

    Returns {session_id, title, directory, ts}. `directory` filters by the
    session's recorded cwd. Raises ConversationReadError when the projects
    folder is missing.
    """
    root = DEFAULT_CLAUDE_PROJECTS
    if not root.is_dir():
        raise ConversationReadError(f"Claude projects folder not found: {root}")
    out = []
    for jsonl in sorted(root.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime,
                        reverse=True):
        session_id = jsonl.stem
        cwd, title = "", ""
        with jsonl.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not cwd and row.get("cwd"):
                    cwd = row["cwd"]
                if not title and row.get("aiTitle"):
                    title = row["aiTitle"]
                if cwd and title:
                    break
        if directory and directory not in cwd:
            continue
        out.append({"session_id": session_id, "title": title or session_id,
                    "directory": cwd, "ts": int(jsonl.stat().st_mtime)})
        if len(out) >= limit:
            break
    return out


def latest_session(count: int = 1, directory: str | None = None,
                   db_path: Path | str | None = None) -> list[dict]:
    """Return the `count` most recent sessions across both backends.

    OpenCode sessions come first (richer part model); Claude Code sessions
    follow. Each entry gains `backend`: "opencode" | "claude".
    """
    entries: list[dict] = []
    try:
        for s in list_opencode_sessions(db_path, directory, limit=max(count * 5, 20)):
            s["backend"] = "opencode"
            entries.append(s)
    except ConversationReadError:
        pass
    try:
        for s in list_claude_sessions(directory, limit=max(count * 5, 20)):
            s["backend"] = "claude"
            entries.append(s)
    except ConversationReadError:
        pass
    entries.sort(key=lambda s: s["ts"], reverse=True)
    opencode_first = [e for e in entries if e["backend"] == "opencode"]
    claude_after = [e for e in entries if e["backend"] != "opencode"]
    return (opencode_first + claude_after)[:count]


# --------------------------------------------------------------------------- #
# Readers — one uniform event list per backend
# --------------------------------------------------------------------------- #


def read_opencode_session(session_id: str, db_path: Path | str | None = None) -> list[dict]:
    """Read one OpenCode session into a uniform event list (chronological)."""
    path = Path(db_path) if db_path else DEFAULT_OPENCODE_DB
    if not path.exists():
        raise ConversationReadError(f"OpenCode db not found: {path}")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        rows = conn.execute(
            "SELECT p.data, json_extract(m.data, '$.role') FROM part p "
            "JOIN message m ON p.message_id = m.id "
            "WHERE m.session_id = ? ORDER BY p.time_created, p.id",
            (session_id,)).fetchall()
        meta = conn.execute(
            "SELECT title, directory FROM session WHERE id = ?",
            (session_id,)).fetchone()
        conn.close()
    except sqlite3.Error as exc:
        raise ConversationReadError(f"OpenCode session unreadable: {exc}") from exc
    if not meta:
        raise ConversationReadError(f"OpenCode session not found: {session_id}")

    events: list[dict] = []
    for data_json, message_role in rows:
        try:
            data = json.loads(data_json)
        except json.JSONDecodeError:
            continue
        if message_role:
            data["_message_role"] = str(message_role)
        events.extend(_opencode_part(data))
    return events


def _opencode_part(data: dict) -> list[dict]:
    """Convert one OpenCode `part` row into zero or more events.

    Parts carry no role of their own; the role lives on the parent message,
    which the reader passes in as `data["_message_role"]`.
    """
    role = str(data.get("_message_role") or data.get("role") or "assistant")
    ptype = data.get("type")
    if ptype == "text":
        text = str(data.get("text", ""))
        if not text:
            return []
        kind = "user" if role == "user" else "assistant_text"
        return [{"kind": kind, "role": role, "text": text}]
    if ptype == "reasoning":
        text = str(data.get("reasoning", "") or "")
        return [{"kind": "reasoning", "role": role, "text": text}] if text else []
    if ptype == "tool":
        return _opencode_tool(data, role)
    if ptype == "patch":
        files = data.get("files") or []
        if isinstance(files, list):
            names = [str(f) for f in files]
        else:
            names = []
        return [{"kind": "summary", "role": "assistant",
                 "text": "files touched: " + ", ".join(names)}] if names else []
    return []


def _opencode_tool(data: dict, role: str) -> list[dict]:
    """Convert one OpenCode tool part into tool_call / question / answer / todo events."""
    state = data.get("state") or {}
    tool = str(data.get("tool", ""))
    status = str(state.get("status", ""))
    raw_input = state.get("input")
    payload = raw_input if isinstance(raw_input, dict) else _try_json(raw_input) or {}
    raw_output = state.get("output")
    output_text = raw_output if isinstance(raw_output, str) else json.dumps(raw_output) if raw_output else ""
    events: list[dict] = []
    if tool == "question" and status in ("completed", "error"):
        for q in payload.get("questions", []) if isinstance(payload, dict) else []:
            qtext = str(q.get("question", ""))
            options = [str(o.get("label", "")) for o in q.get("options", [])]
            events.append({"kind": "question", "role": "assistant",
                           "text": qtext + (" | options: " + "; ".join(options) if options else "")})
        if status == "completed" and output_text:
            events.append({"kind": "answer", "role": "user", "text": output_text})
        return events
    if tool in ("todowrite", "todo_write", "TodoWrite"):
        todos = payload.get("todos") if isinstance(payload, dict) else None
        if isinstance(todos, list):
            items = [f"[{t.get('status', '?')}] {t.get('content', '')}" for t in todos
                     if isinstance(t, dict)]
            events.append({"kind": "todo", "role": "assistant", "text": "\n".join(items)})
            return events
    if status == "error":
        detail = output_text or json.dumps(payload)[:TOOL_SNIPPET_LIMIT]
        events.append({"kind": "tool_call", "role": "assistant",
                       "text": f"{tool} FAILED: {detail[:TOOL_SNIPPET_LIMIT]}"})
        return events
    snippet = _tool_snippet(tool, payload, output_text)
    events.append({"kind": "tool_call", "role": "assistant", "text": snippet})
    return events


def _tool_snippet(tool: str, payload: dict, output_text: str) -> str:
    """One-line tool evidence: tool name, key inputs, short output shape."""
    keys = [k for k in ("command", "filePath", "pattern", "description") if k in payload]
    head = "; ".join(f"{k}={str(payload[k])[:120]}" for k in keys) if keys else \
        json.dumps(payload)[:120]
    out = ""
    if output_text and output_text != "(no output)":
        out = f" -> {output_text[:TOOL_SNIPPET_LIMIT]}"
    return f"{tool}: {head}{out}"


def _try_json(raw) -> dict | None:
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def read_claude_session(session_id: str) -> list[dict]:
    """Read one Claude Code session (jsonl) into a uniform event list."""
    matches = glob.glob(str(DEFAULT_CLAUDE_PROJECTS / "*" / f"{session_id}.jsonl"))
    if not matches:
        raise ConversationReadError(f"Claude session not found: {session_id}")
    events: list[dict] = []
    with open(matches[0], encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            events.extend(_claude_row(row))
    return events


def _claude_row(row: dict) -> list[dict]:
    """Convert one Claude Code jsonl row into zero or more events."""
    rtype = row.get("type")
    message = row.get("message") or {}
    if rtype == "user":
        content = message.get("content")
        events: list[dict] = []
        if isinstance(content, str):
            if not content.startswith("<"):  # skip command caveats / system reminders
                events.append({"kind": "user", "role": "user", "text": content})
        elif isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "text" and not str(item.get("text", "")).startswith("<"):
                    events.append({"kind": "user", "role": "user", "text": str(item["text"])})
                elif item.get("type") == "tool_result":
                    body = item.get("content")
                    text = body if isinstance(body, str) else json.dumps(body)[:TOOL_SNIPPET_LIMIT]
                    events.append({"kind": "tool_result", "role": "user",
                                   "text": str(text)[:TOOL_SNIPPET_LIMIT]})
        return events
    if rtype == "assistant":
        events = []
        for item in message.get("content", []):
            if not isinstance(item, dict):
                continue
            if item.get("type") == "text":
                events.append({"kind": "assistant_text", "role": "assistant",
                               "text": str(item.get("text", ""))})
            elif item.get("type") == "thinking":
                events.append({"kind": "reasoning", "role": "assistant",
                               "text": str(item.get("thinking", ""))})
            elif item.get("type") == "tool_use":
                name = str(item.get("name", ""))
                payload = item.get("input") or {}
                if name.lower() in ("todowrite", "todo_write"):
                    todos = payload.get("todos") or []
                    items = [f"[{t.get('status', '?')}] {t.get('content', '')}" for t in todos
                             if isinstance(t, dict)]
                    events.append({"kind": "todo", "role": "assistant",
                                   "text": "\n".join(items)})
                else:
                    events.append({"kind": "tool_call", "role": "assistant",
                                   "text": _tool_snippet(name, payload, "")})
        return events
    return []


# --------------------------------------------------------------------------- #
# Digest
# --------------------------------------------------------------------------- #


def build_digest(events: list[dict], session: dict | None = None,
                 text_limit: int = TEXT_LIMIT) -> dict:
    """Reduce an event list into the digest dict the agent reads back.

    Keys: session, user_prompts, plan_steps, questions, answers, files_touched,
    tool_counts, narrative (assistant texts, truncated), errors, event_count.
    Truncates long texts to `text_limit`.
    """
    digest: dict = {
        "session": session or {},
        "user_prompts": [],
        "plan_steps": [],
        "questions": [],
        "answers": [],
        "files_touched": [],
        "tool_counts": {},
        "narrative": [],
        "errors": [],
        "event_count": len(events),
    }
    seen_files: set[str] = set()
    seen_prompts: set[str] = set()
    for event in events:
        kind, text = event.get("kind", ""), str(event.get("text", ""))
        if kind == "user" and text not in seen_prompts:
            seen_prompts.add(text)
            digest["user_prompts"].append(_clip(text, text_limit))
        elif kind == "assistant_text":
            digest["narrative"].append(_clip(text, text_limit))
        elif kind == "todo":
            # todo events are snapshots; the LAST one is the final plan state
            digest["plan_steps"] = [_clip(t, 200) for t in text.split("\n") if t.strip()]
        elif kind == "question":
            digest["questions"].append(_clip(text, 300))
        elif kind == "answer":
            digest["answers"].append(_clip(text, 500))
        elif kind == "tool_call":
            tool = text.split(":", 1)[0].split(" ", 1)[0].split(" FAILED")[0]
            digest["tool_counts"][tool] = digest["tool_counts"].get(tool, 0) + 1
            if text.startswith(("write:", "edit:")) or "filePath=" in text:
                for token in text.replace('"', " ").replace(",", " ").split():
                    # tokens look like key=/path/to/file or bare /path — take both
                    path_part = token.split("=", 1)[1] if "=" in token and "/" in token else token
                    if path_part.startswith("/") or path_part.startswith(
                            ("raw/", "vault/", "wiki/", "docs/")):
                        seen_files.add(path_part.rstrip(";,)"))
            if "FAILED" in text:
                digest["errors"].append(_clip(text, 300))
    digest["files_touched"] = sorted(seen_files)[:100]
    return digest


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + f" … [truncated, {len(text)} chars]"
