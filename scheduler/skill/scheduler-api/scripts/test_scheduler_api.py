"""Tests for scheduler_api (CLI) through main(argv), against a loopback stub of the service.
run: ./scheduler-api.sh --test   (live: SCHEDULER_API_TEST_LIVE=1 with the service running)"""

from __future__ import annotations

import io
import json
import os
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlparse

import scheduler_api as cli

VIEW = {"id": "weekly-report", "name": "Weekly report", "active": True, "deleted": False,
        "summary": "Weekly on Mon at 09:00 (UTC)", "next_run": "2026-12-07T09:00:00Z",
        "workflow": "W", "task_queue": "q", "managed": True}


class Stub:
    """Records requests; answers from ``routes[(method, path)] = (status, json)``."""

    def __init__(self):
        self.calls: list[dict] = []
        self.routes: dict[tuple[str, str], tuple[int, object]] = {}
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                u = urlparse(self.path)
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                stub.calls.append({"method": self.command, "path": u.path,
                                   "query": {k: v[0] for k, v in parse_qs(u.query).items()},
                                   "body": json.loads(raw) if raw else None})
                status, payload = stub.routes.get((self.command, u.path), (200, VIEW))
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_DELETE = _serve

            def log_message(self, *a):  # keep test output clean
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02},
                         daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class CliTest(unittest.TestCase):
    def setUp(self):
        self.stub = Stub()

    def tearDown(self):
        self.stub.close()

    def run_cli(self, *argv: str, as_json: bool = True) -> tuple[int, object, str]:
        out, err = io.StringIO(), io.StringIO()
        args = ["--url", self.stub.url] + (["--json"] if as_json else []) + list(argv)
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(args)
        text = out.getvalue()
        return code, (json.loads(text) if as_json and text else text), err.getvalue()

    # ---------------------------------------------------------------- read
    def test_list_default_active(self):
        self.stub.routes[("GET", "/schedules")] = (200, [VIEW])
        code, res, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertEqual(self.stub.calls[0]["query"], {"status": "active"})
        self.assertEqual(res["data"][0]["id"], "weekly-report")

    def test_list_human_table(self):
        self.stub.routes[("GET", "/schedules")] = (200, [VIEW])
        code, text, _ = self.run_cli("list", "--status", "all", as_json=False)
        self.assertEqual(code, 0)
        self.assertIn("NEXT RUN", text)
        self.assertEqual(self.stub.calls[0]["query"], {"status": "all"})

    def test_json_flag_after_command(self):
        self.stub.routes[("GET", "/schedules/deleted")] = (200, [])
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["deleted", "--json", "--url", self.stub.url])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["data"], [])

    # ---------------------------------------------------------------- create / update
    def test_create_builds_body(self):
        code, _, _ = self.run_cli(
            "create", "--name", "Weekly report", "--workflow", "W", "--task-queue", "q",
            "--weekly", "mon,wed", "--at", "09:30", "--tz", "Europe/Paris",
            "--arg", "eu-west", "--arg", "3", "--force")
        self.assertEqual(code, 0)
        call = self.stub.calls[0]
        self.assertEqual((call["method"], call["path"]), ("POST", "/schedules"))
        self.assertEqual(call["query"], {"force": "true"})
        self.assertEqual(call["body"]["recurrence"],
                         {"kind": "weekly", "days": ["mon", "wed"], "at": "09:30"})
        self.assertEqual(call["body"]["args"], ["eu-west", 3])
        self.assertEqual(call["body"]["timezone"], "Europe/Paris")

    def test_create_dry_run_sends_nothing(self):
        code, res, _ = self.run_cli(
            "create", "--name", "X", "--workflow", "W", "--task-queue", "q",
            "--every", "15m", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(self.stub.calls, [])
        self.assertTrue(res["data"]["dry_run"])
        self.assertEqual(res["data"]["body"]["recurrence"], {"kind": "interval", "every": "PT15M"})

    def test_create_missing_field_exit_2(self):
        code, res, _ = self.run_cli("create", "--name", "X", "--cron", "0 1 * * *")
        self.assertEqual(code, 2)
        self.assertEqual(res["error"], "bad_arguments")
        self.assertEqual(self.stub.calls, [])

    def test_update_patch_only_given(self):
        code, _, _ = self.run_cli("update", "weekly-report", "--name", "N",
                                  "--monthly-weekday", "2:tue", "--at", "8")
        self.assertEqual(code, 0)
        call = self.stub.calls[0]
        self.assertEqual((call["method"], call["path"]), ("PATCH", "/schedules/weekly-report"))
        self.assertEqual(call["body"], {"name": "N", "recurrence": {
            "kind": "monthly_weekday", "week": 2, "weekday": "tue", "at": "08:00"}})
        self.assertEqual(call["query"], {})

    # ---------------------------------------------------------------- lifecycle
    def test_toggle_run_delete_restore(self):
        self.stub.routes[("POST", "/schedules/weekly-report/run")] = (
            202, {"schedule_id": "weekly-report", "status": "triggered"})
        for argv in (["activate", "weekly-report"], ["deactivate", "weekly-report"],
                     ["run", "weekly-report"], ["delete", "weekly-report", "--reason", "old"],
                     ["restore", "weekly-report", "--active", "false"]):
            self.assertEqual(self.run_cli(*argv)[0], 0, argv)
        got = [(c["method"], c["path"], c["query"]) for c in self.stub.calls]
        self.assertEqual(got, [
            ("POST", "/schedules/weekly-report/activate", {}),
            ("POST", "/schedules/weekly-report/deactivate", {}),
            ("POST", "/schedules/weekly-report/run", {}),
            ("DELETE", "/schedules/weekly-report", {"reason": "old"}),
            ("POST", "/schedules/weekly-report/restore", {"active": "false"}),
        ])

    def test_delete_dry_run(self):
        code, res, _ = self.run_cli("delete", "weekly-report", "-n")
        self.assertEqual(code, 0)
        self.assertEqual(res["data"]["method"], "DELETE")
        self.assertEqual(self.stub.calls, [])

    # ---------------------------------------------------------------- executions
    def test_executions_and_overview(self):
        report = {"schedule": VIEW, "upcoming": [], "next_run": None, "executions": []}
        self.stub.routes[("GET", "/schedules/weekly-report/executions")] = (200, report)
        self.stub.routes[("GET", "/executions")] = (200, [report])
        self.assertEqual(self.run_cli("executions", "weekly-report", "--limit", "5")[0], 0)
        self.assertEqual(self.stub.calls[0]["query"], {"limit": "5", "upcoming": "5"})
        code, text, _ = self.run_cli("overview", as_json=False)
        self.assertEqual(code, 0)
        self.assertIn("LAST STATUS", text)

    # ---------------------------------------------------------------- errors
    def test_conflict_exit_1_with_conflicts(self):
        self.stub.routes[("POST", "/schedules")] = (
            409, {"error": "conflict", "message": "similar schedule exists", "conflicts": [VIEW]})
        code, text, err = self.run_cli(
            "create", "--name", "X", "--workflow", "W", "--task-queue", "q", "--every", "1h",
            as_json=False)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 409 conflict", err)
        self.assertIn("weekly-report", err)

    def test_validation_message(self):
        self.stub.routes[("POST", "/schedules")] = (422, {"detail": [
            {"loc": ["body", "timezone"], "msg": "Value error, unknown time zone"}]})
        code, res, _ = self.run_cli("create", "--name", "X", "--workflow", "W",
                                    "--task-queue", "q", "--every", "1h", "--tz", "Mars")
        self.assertEqual(code, 1)
        self.assertEqual(res["error"], "validation")
        self.assertIn("timezone: Value error", res["message"])

    def test_temporal_unavailable_exit_4(self):
        self.stub.routes[("GET", "/schedules")] = (
            503, {"error": "temporal_unavailable", "message": "down", "conflicts": []})
        code, res, _ = self.run_cli("list")
        self.assertEqual(code, 4)
        self.assertEqual(res["error"], "temporal_unavailable")

    def test_unreachable_exit_3(self):
        url = self.stub.url
        self.stub.close()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = cli.main(["--url", url, "--json", "health"])
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out.getvalue())["error"], "service_unreachable")
        self.stub = Stub()  # tearDown closes a live one

    def test_env_url(self):
        with mock.patch.dict(os.environ, {"SCHEDULER_API_URL": self.stub.url}), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["health"]), 0)


@unittest.skipUnless(os.environ.get("SCHEDULER_API_TEST_LIVE") == "1",
                     "set SCHEDULER_API_TEST_LIVE=1 with the scheduler service running")
class LiveTest(unittest.TestCase):
    def test_health_and_list(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["health"]), 0)
            self.assertEqual(cli.main(["list", "--status", "all"]), 0)


if __name__ == "__main__":
    unittest.main()
