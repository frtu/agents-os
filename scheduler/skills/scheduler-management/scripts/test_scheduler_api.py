"""Tests for scheduler_api (generic SDK runner) against a loopback stub of the service.
run: python3 -m unittest discover -s <skills-dir>/scheduler-management/scripts -p 'test_*.py'
(The SDK itself is tested in the scheduler repo: tests/test_scheduler_client.py.)"""

from __future__ import annotations

import io
import json
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlparse

import scheduler_api as cli

VIEW = {"id": "weekly-report", "name": "Weekly report", "workflow": "W", "task_queue": "q",
        "summary": "Weekly on Mon at 09:00 (UTC)", "active": True}


class Stub:
    """Records requests; answers ``routes[(method, path)]`` or (200, VIEW)."""

    def __init__(self):
        self.calls, self.routes, stub = [], {}, self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                u = urlparse(self.path)
                n = int(self.headers.get("content-length") or 0)
                stub.calls.append((self.command, u.path,
                                   {k: v[0] for k, v in parse_qs(u.query).items()},
                                   json.loads(self.rfile.read(n)) if n else None))
                status, payload = stub.routes.get((self.command, u.path), (200, VIEW))
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = _serve

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02},
                         daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.stub = Stub()

    def tearDown(self):
        self.stub.close()

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = cli.main(["--url", self.stub.url, *argv])
        return code, json.loads(out.getvalue())

    def test_split_args(self):
        self.assertEqual(cli.split_args(["x", "a=1", "b=hi", "c=null", '{"k":1}']),
                         (["x", {"k": 1}], {"a": 1, "b": "hi", "c": None}))

    def test_positional_and_keywords_reach_the_sdk(self):
        code, res = self.run_cli("get", "weekly-report")
        self.assertEqual((code, res["data"]["id"]), (0, "weekly-report"))
        self.run_cli("list", "status=all")
        self.run_cli("create", "name=Weekly report", "workflow=W", "task_queue=q",
                     'recurrence={"kind":"daily","at":"07:00"}', "force=true")
        self.assertEqual(self.stub.calls[0][:2], ("GET", "/schedules/weekly-report"))
        self.assertEqual(self.stub.calls[1][2], {"status": "all"})
        method, path, query, body = self.stub.calls[2]
        self.assertEqual((method, path, query), ("POST", "/schedules", {"force": "true"}))
        self.assertEqual(body["recurrence"], {"kind": "daily", "at": "07:00"})

    def test_dry_run_sends_nothing(self):
        code, res = self.run_cli("--dry-run", "soft_delete", "weekly-report", "reason=old")
        self.assertEqual(code, 0)
        self.assertEqual(res["data"]["method"], "DELETE")
        self.assertEqual(res["data"]["query"], {"reason": "old"})
        self.assertEqual(self.stub.calls, [])

    def test_bad_method_and_arguments_exit_2(self):
        self.assertEqual(self.run_cli("explode")[0], 2)
        code, res = self.run_cli("get")  # missing schedule_id
        self.assertEqual((code, res["error"]), (2, "bad_arguments"))
        self.assertEqual(self.run_cli("update", "x", "colour=red")[0], 2)
        self.assertEqual(self.stub.calls, [])

    def test_api_errors(self):
        self.stub.routes[("POST", "/schedules")] = (
            409, {"error": "conflict", "message": "similar", "conflicts": [VIEW]})
        self.stub.routes[("GET", "/schedules")] = (
            503, {"error": "temporal_unavailable", "message": "down"})
        code, res = self.run_cli("create", "name=X", "workflow=W", "task_queue=q",
                                 'recurrence={"kind":"cron","expression":"0 1 * * *"}')
        self.assertEqual((code, res["error"], res["status"]), (1, "conflict", 409))
        self.assertEqual(res["conflicts"][0]["id"], "weekly-report")
        code, res = self.run_cli("list")
        self.assertEqual((code, res["error"]), (4, "temporal_unavailable"))

    def test_unreachable_exit_3(self):
        url = self.stub.url
        self.stub.close()
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["--url", url, "health"])
        self.assertEqual((code, json.loads(out.getvalue())["error"]), (3, "service_unreachable"))
        self.stub = Stub()

    def test_sdk_not_found_exit_2(self):
        out = io.StringIO()
        with mock.patch.object(cli, "load_sdk", side_effect=ImportError("not found")), \
                redirect_stdout(out):
            code = cli.main(["health"])
        self.assertEqual((code, json.loads(out.getvalue())["error"]), (2, "sdk_not_found"))

    def test_help_lists_sdk_methods(self):
        text = cli.help_text(cli.load_sdk())
        for name in ("create(", "executions(", "soft_delete(", "restore("):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
