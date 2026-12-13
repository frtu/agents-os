#!/usr/bin/env python3
"""test_conversation_lib — unit tests for conversation readers and digest builder.

Run: skill-maintainer.sh --test  (or python3 -m unittest discover -s scripts -p 'test_*.py')
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import conversation_lib as clib


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

OPENCODE_SESSION_ID = "ses_test000000000000000000"


def make_opencode_db(db_path: Path) -> None:
    """Create a minimal OpenCode-shaped db with one rich session."""
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE session (id text PRIMARY KEY, title text, directory text,
                              time_updated integer);
        CREATE TABLE message (id text PRIMARY KEY, session_id text, time_created integer,
                              data text);
        CREATE TABLE part (id text PRIMARY KEY, message_id text, session_id text,
                           time_created integer, data text);
    """)
    conn.execute("INSERT INTO session VALUES (?,?,?,?)",
                 (OPENCODE_SESSION_ID, "Build the widget parser",
                  "/work/widgets", 1700000000000))

    messages = [
        ("m1", 1700000000000, '{"role":"user","agent":"build"}'),
        ("m2", 1700000001000, '{"role":"assistant","agent":"build"}'),
        ("m3", 1700000002000, '{"role":"assistant","agent":"build"}'),
        ("m4", 1700000003000, '{"role":"assistant","agent":"build"}'),
        ("m5", 1700000004000, '{"role":"assistant","agent":"build"}'),
        ("m6", 1700000005000, '{"role":"assistant","agent":"build"}'),
        ("m7", 1700000006000, '{"role":"assistant","agent":"build"}'),
    ]
    conn.executemany("INSERT INTO message VALUES (?,?,?,?)",
                     [(mid, OPENCODE_SESSION_ID, ts, data) for mid, ts, data in messages])

    # parts carry no role — the reader joins it from the message row
    parts = [
        ("p1", "m1", '{"type":"text","text":"Create a widget parser skill"}'),
        ("p2", "m2", '{"type":"text","text":"Plan: inspect sources, write lib"}'),
        ("p3", "m3", json.dumps({"type": "tool", "tool": "todowrite", "state": {
            "status": "completed",
            "input": {"todos": [{"content": "Write lib", "status": "in_progress"},
                                 {"content": "Write tests", "status": "pending"}]}}})),
        ("p4", "m4", json.dumps({"type": "tool", "tool": "write", "state": {
            "status": "completed",
            "input": {"filePath": "/work/widgets/widget_lib.py"},
            "output": "ok", "title": "write"}})),
        ("p5", "m5", json.dumps({"type": "tool", "tool": "bash", "state": {
            "status": "error", "input": {"command": "pytest"},
            "output": "2 failed"}})),
        ("p6", "m6", json.dumps({"type": "tool", "tool": "question", "state": {
            "status": "completed",
            "input": {"questions": [{"question": "Which folder?", "options": [
                {"label": "scripts"}, {"label": "src"}]}]},
            "output": 'User has answered your questions: "Which folder?"="scripts"'}})),
        ("p7", "m7", json.dumps({"type": "patch", "files": ["/work/widgets/widget_lib.py"]})),
    ]
    conn.executemany("INSERT INTO part VALUES (?,?,?,?,?)",
                     [(pid, mid, OPENCODE_SESSION_ID, 1700000000000, data)
                      for pid, mid, data in parts])
    conn.commit()
    conn.close()


# --------------------------------------------------------------------------- #
# OpenCode reader
# --------------------------------------------------------------------------- #


class OpencodeReaderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "opencode.db"
        make_opencode_db(self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def test_list_sessions(self):
        sessions = clib.list_opencode_sessions(self.db)
        self.assertEqual(sessions[0]["session_id"], OPENCODE_SESSION_ID)
        self.assertEqual(sessions[0]["title"], "Build the widget parser")

    def test_list_sessions_directory_filter(self):
        sessions = clib.list_opencode_sessions(self.db, directory="/other")
        self.assertEqual(sessions, [])

    def test_read_events(self):
        events = clib.read_opencode_session(OPENCODE_SESSION_ID, db_path=self.db)
        kinds = [e["kind"] for e in events]
        for expected in ("user", "assistant_text", "todo", "tool_call", "answer"):
            self.assertIn(expected, kinds, kinds)

    def test_missing_db_raises(self):
        with self.assertRaises(clib.ConversationReadError):
            clib.read_opencode_session("ses_x", db_path=self.db / "nope.db")

    def test_unknown_session_raises(self):
        with self.assertRaises(clib.ConversationReadError):
            clib.read_opencode_session("ses_missing", db_path=self.db)


# --------------------------------------------------------------------------- #
# Claude reader
# --------------------------------------------------------------------------- #


class ClaudeReaderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.project = self.root / "-work-widgets"
        self.project.mkdir()
        self.session_id = "abc123"
        rows = [
            {"type": "user", "cwd": "/work/widgets", "message":
                {"content": "Build me a greeter"}},
            {"type": "assistant", "message": {"content": [
                {"type": "thinking", "thinking": "where to put it?"},
                {"type": "text", "text": "I'll create the folder"},
                {"type": "tool_use", "name": "Write",
                 "input": {"filePath": "/work/widgets/greet.py", "content": "..."}},
            ]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "content": "File created successfully"},
            ]}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "TaskCreate",
                 "input": {"subject": "Write tests", "description": "cover greet()"}},
            ]}},
            {"type": "user", "message": {"content": "<system-reminder>noise</system-reminder>"}},
        ]
        (self.project / f"{self.session_id}.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows), encoding="utf-8")
        self.saved_root = clib.DEFAULT_CLAUDE_PROJECTS
        clib.DEFAULT_CLAUDE_PROJECTS = self.root

    def tearDown(self):
        clib.DEFAULT_CLAUDE_PROJECTS = self.saved_root
        self._tmp.cleanup()

    def test_list_sessions(self):
        sessions = clib.list_claude_sessions()
        self.assertEqual(sessions[0]["session_id"], self.session_id)
        self.assertEqual(sessions[0]["directory"], "/work/widgets")

    def test_read_events(self):
        events = clib.read_claude_session(self.session_id)
        kinds = [e["kind"] for e in events]
        self.assertIn("user", kinds)
        self.assertIn("reasoning", kinds)
        self.assertIn("assistant_text", kinds)
        self.assertIn("tool_call", kinds)
        self.assertIn("tool_result", kinds)
        # system-reminder user rows are skipped
        self.assertEqual(len([e for e in events if e["kind"] == "user"]), 1)

    def test_missing_session_raises(self):
        with self.assertRaises(clib.ConversationReadError):
            clib.read_claude_session("nope")


# --------------------------------------------------------------------------- #
# Digest
# --------------------------------------------------------------------------- #


class DigestTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "opencode.db"
        make_opencode_db(self.db)
        self.session = {"session_id": OPENCODE_SESSION_ID, "backend": "opencode",
                        "title": "Build the widget parser"}

    def tearDown(self):
        self._tmp.cleanup()

    def test_digest_from_opencode_session(self):
        events = clib.read_opencode_session(OPENCODE_SESSION_ID, db_path=self.db)
        digest = clib.build_digest(events, self.session)
        self.assertIn("Create a widget parser skill", digest["user_prompts"][0])
        self.assertEqual(digest["session"]["title"], "Build the widget parser")
        # todo snapshots: the LAST snapshot wins (final plan state); the fixture
        # has a single snapshot holding two todos
        self.assertEqual(digest["plan_steps"],
                         ["[in_progress] Write lib", "[pending] Write tests"])
        self.assertTrue(any("Which folder?" in q for q in digest["questions"]))
        self.assertTrue(any("scripts" in a for a in digest["answers"]))
        self.assertTrue(any("FAILED" in e for e in digest["errors"]))
        self.assertGreater(digest["tool_counts"].get("write", 0), 0)

    def test_digest_dedupes_prompts(self):
        events = [{"kind": "user", "text": "same"}, {"kind": "user", "text": "same"}]
        digest = clib.build_digest(events)
        self.assertEqual(len(digest["user_prompts"]), 1)

    def test_digest_truncates(self):
        events = [{"kind": "assistant_text", "text": "x" * 5000}]
        digest = clib.build_digest(events, text_limit=100)
        self.assertLess(len(digest["narrative"][0]), 200)
        self.assertIn("truncated", digest["narrative"][0])

    def test_files_touched(self):
        events = [{"kind": "tool_call", "text": "write: filePath=/work/widgets/widget_lib.py"}]
        digest = clib.build_digest(events)
        self.assertIn("/work/widgets/widget_lib.py", digest["files_touched"])


class LatestSessionTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "opencode.db"
        make_opencode_db(self.db)
        self.saved_db = clib.DEFAULT_OPENCODE_DB
        clib.DEFAULT_OPENCODE_DB = self.db

    def tearDown(self):
        clib.DEFAULT_OPENCODE_DB = self.saved_db
        self._tmp.cleanup()

    def test_latest_prefers_newest(self):
        entries = clib.latest_session(1)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["backend"], "opencode")

    def test_missing_claude_projects_is_tolerated(self):
        self.saved_projects = clib.DEFAULT_CLAUDE_PROJECTS
        clib.DEFAULT_CLAUDE_PROJECTS = Path(self._tmp.name) / "nope"
        try:
            entries = clib.latest_session(1)
            self.assertEqual(len(entries), 1)
        finally:
            clib.DEFAULT_CLAUDE_PROJECTS = self.saved_projects


if __name__ == "__main__":
    unittest.main()
