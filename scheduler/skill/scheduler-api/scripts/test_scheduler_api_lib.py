"""Tests for scheduler_api_lib. run: ./scheduler-api.sh --test"""

from __future__ import annotations

import unittest

import scheduler_api_lib as lib


class DurationTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(lib.parse_duration("15m"), "PT15M")
        self.assertEqual(lib.parse_duration("2H"), "PT2H")
        self.assertEqual(lib.parse_duration("1d"), "P1D")
        self.assertEqual(lib.parse_duration(" 90s "), "PT90S")

    def test_bad(self):
        for bad in ("15", "m", "1w", "0m", "-5m"):
            with self.assertRaises(ValueError, msg=bad):
                lib.parse_duration(bad)


class RecurrenceTest(unittest.TestCase):
    def test_calendar_kinds(self):
        self.assertEqual(lib.build_recurrence(weekly="Mon, wednesday", at="9:30"),
                         {"kind": "weekly", "days": ["mon", "wed"], "at": "09:30"})
        self.assertEqual(lib.build_recurrence(daily=True, weekdays_only=True, at="7"),
                         {"kind": "daily", "at": "07:00", "weekdays_only": True})
        self.assertEqual(lib.build_recurrence(monthly=15, at="08:00"),
                         {"kind": "monthly", "day": 15, "at": "08:00"})
        self.assertEqual(lib.build_recurrence(monthly_weekday="2:Tuesday", at="08:00"),
                         {"kind": "monthly_weekday", "week": 2, "weekday": "tue", "at": "08:00"})
        self.assertEqual(lib.build_recurrence(yearly="03-01", at="0:00"),
                         {"kind": "yearly", "month": 3, "day": 1, "at": "00:00"})

    def test_other_kinds(self):
        self.assertEqual(lib.build_recurrence(once="2027-01-05T10:00"),
                         {"kind": "once", "at": "2027-01-05T10:00"})
        self.assertEqual(lib.build_recurrence(every="15m"),
                         {"kind": "interval", "every": "PT15M"})
        self.assertEqual(lib.build_recurrence(cron="0 9 * * 1-5"),
                         {"kind": "cron", "expression": "0 9 * * 1-5"})
        self.assertEqual(lib.build_recurrence(raw='{"kind": "daily", "at": "06:00"}'),
                         {"kind": "daily", "at": "06:00"})
        self.assertIsNone(lib.build_recurrence())

    def test_errors(self):
        cases = [
            dict(weekly="mon"),                         # no --at
            dict(weekly="mon", cron="* * * * *", at="9"),  # two kinds
            dict(weekly="funday", at="9"),
            dict(monthly_weekday="2tue", at="9"),
            dict(yearly="March 1", at="9"),
            dict(at="09:00"),                           # --at alone
            dict(every="15m", weekdays_only=True),
            dict(daily=True, at="25:00"),
            dict(raw='["x"]'),
        ]
        for kw in cases:
            with self.assertRaises(ValueError, msg=kw):
                lib.build_recurrence(**kw)


class BodyTest(unittest.TestCase):
    REC = {"kind": "cron", "expression": "0 1 * * *"}

    def test_create_overlays_base(self):
        body = lib.build_create_body(
            {"name": "Old", "workflow": "W", "task_queue": "q", "recurrence": self.REC,
             "note": "keep"},
            name="New", args=[1], timezone="Europe/Paris", inactive=True)
        self.assertEqual(body["name"], "New")
        self.assertEqual(body["note"], "keep")
        self.assertEqual(body["timezone"], "Europe/Paris")
        self.assertIs(body["active"], False)
        self.assertNotIn("id", body)

    def test_create_missing_fields(self):
        with self.assertRaisesRegex(ValueError, "--workflow, --task-queue, --recurrence"):
            lib.build_create_body(name="x")

    def test_update_only_given(self):
        self.assertEqual(lib.build_update_body(name="N", clear_ends_at=True),
                         {"name": "N", "ends_at": None})
        with self.assertRaises(ValueError):
            lib.build_update_body()

    def test_arg_values(self):
        self.assertEqual(lib.parse_arg_value("42"), 42)
        self.assertEqual(lib.parse_arg_value('{"a": 1}'), {"a": 1})
        self.assertEqual(lib.parse_arg_value("eu-west"), "eu-west")

    def test_path_quotes_id(self):
        self.assertEqual(lib.schedule_path("a b/c", "run"), "/schedules/a%20b%2Fc/run")


class FormatTest(unittest.TestCase):
    VIEW = {"id": "weekly-report", "name": "Weekly report", "active": True, "deleted": False,
            "summary": "Weekly on Mon at 09:00 (UTC)", "next_run": "2026-12-07T09:00:00Z",
            "last_run": None, "workflow": "W", "task_queue": "q", "managed": True}

    def test_fmt_time(self):
        self.assertEqual(lib.fmt_time("2026-12-08T07:00:00Z"), "2026-12-08 07:00Z")
        self.assertEqual(lib.fmt_time("2026-12-08T07:00:00.123+00:00"), "2026-12-08 07:00Z")
        self.assertEqual(lib.fmt_time("2026-12-08T08:00:00+01:00"), "2026-12-08 08:00+01:00")
        self.assertEqual(lib.fmt_time(None), "—")

    def test_list_and_view(self):
        table = lib.format_list([self.VIEW])
        self.assertIn("weekly-report", table)
        self.assertIn("2026-12-07 09:00Z", table)
        self.assertEqual(lib.format_list([]), "(none)")
        deleted = {**self.VIEW, "deleted": True, "active": False,
                   "original_id": "weekly-report", "deleted_at": "2026-11-29T10:00:00Z"}
        text = lib.format_view(deleted)
        self.assertRegex(text, r"state\s+: deleted")
        self.assertIn("original id", text)

    def test_executions_and_overview(self):
        report = {"schedule": self.VIEW, "upcoming": ["2026-12-07T09:00:00Z",
                                                      "2026-12-14T09:00:00Z"],
                  "next_run": "2026-12-07T09:00:00Z",
                  "executions": [{"workflow_id": "weekly-report-2026-11-30T09:00:00Z",
                                  "status": "FAILED", "scheduled_at": "2026-11-30T09:00:00Z",
                                  "started_at": "2026-11-30T09:00:01Z", "closed_at": None}]}
        text = lib.format_executions(report)
        self.assertIn("next run : 2026-12-07 09:00Z", text)
        self.assertIn("upcoming : 2026-12-07 09:00Z, 2026-12-14 09:00Z", text)
        self.assertIn("FAILED", text)
        over = lib.format_overview([report, {**report, "executions": []}])
        self.assertIn("FAILED", over)
        self.assertIn("—", over)


if __name__ == "__main__":
    unittest.main()
