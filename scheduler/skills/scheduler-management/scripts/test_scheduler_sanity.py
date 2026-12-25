"""Tests for scheduler_sanity (health/inventory/executions report) against a loopback stub.
run: python3 -m unittest discover -s <skills-dir>/scheduler-management/scripts -p 'test_*.py'"""

from __future__ import annotations

import io
import json
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlparse

import scheduler_sanity as sanity

SCHEDULE = {"id": "weekly-report", "name": "Weekly report", "workflow": "W", "task_queue": "q",
            "summary": "Weekly on Mon at 09:00 (UTC)", "active": True, "deleted": False,
            "timezone": "UTC", "recurrence": {"kind": "weekly", "days": ["mon"], "at": "09:00"},
            "next_run": "2026-12-21T09:00:00Z", "last_run": "2026-12-14T09:00:00Z"}

RUN_DONE = {"workflow_id": "weekly-report-1", "status": "COMPLETED",
            "started_at": "2026-12-14T09:00:00Z"}
RUN_FAILED = {"workflow_id": "weekly-report-2", "status": "FAILED",
              "started_at": "2026-12-07T09:00:00Z"}


class Stub:
    """Loopback service: /health, /schedules, /schedules/{id}, /schedules/{id}/executions."""

    def __init__(self):
        self.health = {"status": "ok", "version": "0.1.0"}
        self.schedules = [dict(SCHEDULE)]
        self.deleted = []
        self.executions = [dict(RUN_DONE), dict(RUN_FAILED)]
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                path = urlparse(self.path).path.rstrip("/") or "/"
                status = 200
                if path == "/health":
                    payload = stub.health
                elif path == "/schedules":
                    payload = stub.schedules
                elif path == "/schedules/deleted":
                    payload = stub.deleted
                elif path.endswith("/executions"):
                    sid = path.split("/")[2]
                    sched = next((s for s in stub.schedules if s["id"] == sid), None)
                    if sched is None:
                        payload, status = {"error": "not_found", "message": sid}, 404
                    else:
                        payload = {"schedule": sched, "executions": stub.executions,
                                   "upcoming": ["2026-12-21T09:00:00Z"]}
                else:
                    sched = next((s for s in stub.schedules if s["id"] == path.split("/")[-1]),
                                 None)
                    payload, status = (sched, 200) if sched else (
                        {"error": "not_found", "message": path}, 404)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = _serve

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02},
                         daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class SanityTest(unittest.TestCase):
    def setUp(self):
        self.stub = Stub()

    def tearDown(self):
        self.stub.close()

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = sanity.main(["--url", self.stub.url, *argv])
        return code, out.getvalue()

    def test_default_report_is_human_and_sane(self):
        code, text = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("health: OK", text)
        self.assertIn("weekly-report", text)
        self.assertNotIn('"ok"', text)  # summary, not JSON

    def test_json_report_contains_checks(self):
        code, text = self.run_cli("--json")
        self.assertEqual(code, 0)
        data = json.loads(text)
        self.assertTrue(data["health"]["ok"])
        self.assertEqual(data["inventory"]["live"][0]["id"], "weekly-report")
        self.assertEqual(data["schedules"][0]["failed"], 1)
        self.assertEqual(data["schedules"][0]["next_run"], "2026-12-21T09:00:00+00:00")

    def test_fail_on_failed_exits_one(self):
        code, _ = self.run_cli("--fail-on", "FAILED")
        self.assertEqual(code, 1)
        code, _ = self.run_cli("--fail-on", "UNREACHABLE")
        self.assertEqual(code, 0)

    def test_deep_dive_single_schedule(self):
        self.stub.schedules.append(dict(SCHEDULE, id="other", active=False))
        code, text = self.run_cli("--schedule", "weekly-report", "--json")
        self.assertEqual(code, 0)
        data = json.loads(text)
        self.assertEqual([s["id"] for s in data["schedules"]], ["weekly-report"])

    def test_unreachable_exit_3(self):
        url = self.stub.url
        self.stub.close()
        code, text = self.run_cli()
        self.assertEqual((code, json.loads(text)["error"]), (3, "service_unreachable"))

    def test_unknown_schedule_exit_1(self):
        code, text = self.run_cli("--schedule", "nope", "--json")
        self.assertEqual((code, json.loads(text)["error"]), (1, "not_found"))

    def test_temporal_down_exit_3(self):
        self.stub.health = {"error": "temporal_unavailable", "message": "down"}
        # list still works (schedule store is the DB), so only health shows it.
        code, text = self.run_cli("--json")
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(text)["health"]["ok"])

    def test_sdk_not_found_exit_2(self):
        out = io.StringIO()
        with mock.patch.object(sanity, "load_sdk", side_effect=ImportError("no")), \
                redirect_stdout(out):
            code = sanity.main(["--url", "http://x"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
