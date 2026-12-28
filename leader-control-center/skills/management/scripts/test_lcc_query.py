"""Offline tests for lcc_query.py: a fake fetch serves synthetic API JSON, no network."""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lcc_query as q  # noqa: E402

INI = lambda i, title: {"id": i, "title": title, "status": "Ready",  # noqa: E731
                        "portfolioId": "portfolio_default"}
STORY = lambda i, epic, title, status="Ready": {"id": i, "epicId": epic,  # noqa: E731
                                                "title": title, "status": status,
                                                "priority": "P2"}

ROUTES = {
    "/api/v1/initiatives": [
        {"initiative": INI("ini_garden", "Garden club"), "epicId": "ini_garden",
         "epics": [{"id": "epic_garden", "title": "Spring", "status": "Ready"}],
         "storyCount": 2, "openHumanRequests": 1},
        {"initiative": INI("ini_library", "Library"), "epicId": "ini_library", "epics": [],
         "storyCount": 1, "openHumanRequests": 0},
        # an Obsidian-backed workspace (spec 009): ids are the notes' stems,
        # prefixed per the project-management skill's placement convention
        {"initiative": INI("initiative-loom", "Loom"), "epicId": "initiative-loom",
         "epics": [{"id": "epic-weave", "title": "Weaving", "status": "Ready"}],
         "storyCount": 1, "openHumanRequests": 0},
    ],
    "/api/v1/initiatives/initiative-loom/board": {
        "initiative": INI("initiative-loom", "Loom"), "epicId": "initiative-loom",
         "epics": [{"id": "epic-weave", "title": "Weaving", "status": "Ready"}],
        "openHumanRequests": 0,
        "columns": {
            "Ready": [{"story": STORY("story-shuttle", "epic-weave", "Pass the shuttle"),
                       "column": "Ready", "execution": None, "openHumanRequests": 0}],
        },
    },
    "/api/v1/initiatives/ini_garden/board": {
        "initiative": INI("ini_garden", "Garden club"), "epicId": "ini_garden",
         "epics": [{"id": "epic_garden", "title": "Spring", "status": "Ready"}],
        "openHumanRequests": 1,
        "columns": {
            "Todo": [{"story": STORY("st_seeds", "epic_garden", "Order seeds"),
                      "column": "Todo", "execution": None, "openHumanRequests": 0}],
            "Blocked": [{"story": STORY("st_plan", "ini_garden", "Plan beds"),
                         "column": "Blocked", "openHumanRequests": 1,
                         "execution": {"id": "ex_1", "status": "Waiting"}}],
        },
    },
    "/api/v1/initiatives/ini_library/board": {
        "initiative": INI("ini_library", "Library"), "epicId": "ini_library", "epics": [],
        "openHumanRequests": 0,
        "columns": {"Completed": [{"story": STORY("st_shelf", "ini_library", "Sort shelf",
                                                  "Done"),
                                   "column": "Completed", "execution": None,
                                   "openHumanRequests": 0}]},
    },
    "/api/v1/stories/st_plan/tasks": [{"id": "t_1", "storyId": "st_plan", "name": "Measure"}],
    "/api/v1/tasks?epicId=epic_garden": [{"id": "t_2", "storyId": "st_seeds"}],
    "/api/v1/jira/export?epicId=epic_garden&projectKey=PROJ": {"epicId": "epic_garden", "items": []},
    "/api/v1/executions/ex_1/timeline": [{"id": "tl_1"}, {"id": "tl_2"}],
    "/api/v1/attention": [{"id": "hr_1", "storyId": "st_plan", "type": "Approval"}],
    "/api/v1/schedules": [{"id": "sch_all"}],
    "/api/v1/schedules?initiative_id=ini_garden": [{"id": "sch_garden"}],
    "/api/v1/schedules?initiative_id=ini_garden&include_archived=true": [{"id": "sch_old"}],
    "/health": {"status": "ok"},
    "/api/v1/jira/status": {"linksEnabled": True, "syncEnabled": False, "missing": ["JIRA_API_TOKEN"]},
    "/api/v1/jira-links?key=PROJ-7": [{"collection": "stories", "itemId": "st_plan", "key": "PROJ-7"}],
}


class FakeFetch:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, path: str):
        self.calls.append(path)
        if path not in ROUTES:
            raise q.ApiError(1, "not_found", f"GET {path}: Not Found", 404)
        return json.loads(json.dumps(ROUTES[path]))


def call(*argv: str, fetch=None):
    fetch = fetch or FakeFetch()
    out = io.StringIO()
    with redirect_stdout(out):
        code = q.main(list(argv), fetch)
    return code, json.loads(out.getvalue()), fetch


class Planning(unittest.TestCase):
    def test_epics_listed_with_their_initiative(self):
        code, out, _ = call("epics")
        self.assertEqual(code, 0)
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["data"][0], {"id": "epic_garden", "title": "Spring",
                                          "initiativeId": "ini_garden",
                                          "initiativeTitle": "Garden club", "status": "Ready",
                                          "progress": None,
                                          "priority": None, "assignee": None, "source": None,
                                          "eta": None, "jiraKey": None, "jiraUrl": None})

    def test_epic_lists_its_stories(self):
        code, out, _ = call("epic", "epic_garden")
        self.assertEqual(code, 0)
        self.assertEqual([s["id"] for s in out["data"]["stories"]], ["st_seeds"])  # st_plan is directly under the initiative
        self.assertEqual(out["data"]["storyCount"], 1)

    def test_initiative_counts_columns(self):
        _, out, _ = call("initiative", "ini_garden")
        self.assertEqual(out["data"]["epics"], ["epic_garden"])
        self.assertEqual(out["data"]["storiesByColumn"], {"Todo": 1, "Blocked": 1})

    def test_stories_span_every_board(self):
        _, out, fetch = call("stories")
        self.assertEqual([s["id"] for s in out["data"]],
                         ["st_seeds", "st_plan", "st_shelf", "story-shuttle"])
        self.assertIn("/api/v1/initiatives/ini_library/board", fetch.calls)

    def test_note_name_ids_work_as_is(self):
        # spec 009 + the placement convention: a `{kind}-` id is the id itself
        _, out, fetch = call("epic", "epic-weave")
        self.assertEqual(fetch.calls[0], "/api/v1/initiatives")
        self.assertEqual([s["id"] for s in out["data"]["stories"]], ["story-shuttle"])
        _, out, _ = call("stories", "initiative=initiative-loom")
        self.assertEqual([s["id"] for s in out["data"]], ["story-shuttle"])
        _, out, _ = call("epics", "title=*weav*")  # bare title matches too
        self.assertEqual(out["data"][0]["id"], "epic-weave")

    def test_stories_initiative_narrows_to_one_board(self):
        _, out, fetch = call("stories", "initiative=ini_library")
        self.assertEqual([s["id"] for s in out["data"]], ["st_shelf"])
        self.assertNotIn("/api/v1/initiatives", fetch.calls)

    def test_story_includes_tasks_and_execution(self):
        _, out, _ = call("story", "st_plan")
        self.assertEqual(out["data"]["column"], "Blocked")
        self.assertEqual(out["data"]["execution"]["id"], "ex_1")
        self.assertEqual(out["data"]["tasks"][0]["name"], "Measure")

    def test_what_is_under_an_epic(self):
        # spec 012 FR-10, FR-11
        self.assertEqual(call("epic-tasks", "epic_garden")[1]["data"][0]["id"], "t_2")
        self.assertEqual(call("jira-export", "epic_garden", "project=PROJ")[1]["data"]["items"], [])

    def test_tasks_maps_to_story_route(self):
        _, out, fetch = call("tasks", "st_plan")
        self.assertEqual(fetch.calls, ["/api/v1/stories/st_plan/tasks"])
        self.assertEqual(out["count"], 1)


class Filtering(unittest.TestCase):
    def test_equality_is_case_insensitive(self):
        _, out, _ = call("stories", "column=blocked")
        self.assertEqual([s["id"] for s in out["data"]], ["st_plan"])

    def test_dotted_path_and_substring(self):
        _, out, _ = call("stories", "execution.status=waiting")
        self.assertEqual([s["id"] for s in out["data"]], ["st_plan"])
        _, out, _ = call("stories", "title=*shelf*")
        self.assertEqual([s["id"] for s in out["data"]], ["st_shelf"])

    def test_null_field_matches_null(self):
        _, out, _ = call("stories", "execution=null")
        self.assertEqual([s["id"] for s in out["data"]], ["st_seeds", "st_shelf", "story-shuttle"])

    def test_fields_and_limit(self):
        _, out, _ = call("--fields", "id,execution.status", "--limit", "1", "stories",
                         "column=Blocked")
        self.assertEqual(out["data"], [{"id": "st_plan", "execution": {"status": "Waiting"}}])

    def test_filter_on_single_object_is_rejected(self):
        code, out, _ = call("story", "st_plan", "column=Todo")
        self.assertEqual((code, out["error"]), (2, "bad_arguments"))


class Routes(unittest.TestCase):
    def test_schedules_query_uses_snake_case_names(self):
        _, out, fetch = call("schedules", "initiative=ini_garden", "archived=true")
        self.assertEqual(fetch.calls[-1],
                         "/api/v1/schedules?initiative_id=ini_garden&include_archived=true")
        self.assertEqual(out["data"], [{"id": "sch_old"}])

    def test_workspace_goes_on_every_call(self):
        fetch = FakeFetch()
        fetch_in = q.in_workspace(lambda p: fetch.calls.append(p) or [], "My Seeds")
        for path in ("/api/v1/initiatives", "/api/v1/tasks?storyId=a", "/health"):
            fetch_in(path)
        self.assertEqual(fetch.calls, ["/api/v1/initiatives?workspace=My+Seeds",
                                       "/api/v1/tasks?storyId=a&workspace=My+Seeds", "/health"])

    def test_workspace_is_a_scope_not_a_field_filter(self):
        seen = []

        def fetch(path):
            seen.append(path)
            return [{"id": "x", "status": "Failed"}]

        rows = q.run("executions", ["workspace=Seeds", "status=Failed", "story=s1"], fetch)
        self.assertEqual([r["id"] for r in rows], ["x"])
        self.assertEqual(seen, ["/api/v1/executions?storyId=s1&status=Failed&workspace=Seeds"])
        self.assertEqual(len(q.run("workspaces", [], fetch)), 1)

    def test_alias_and_escape_hatch(self):
        _, out, _ = call("human-requests")
        self.assertEqual(out["data"][0]["id"], "hr_1")
        _, out, fetch = call("get", "/executions/ex_1/timeline")
        self.assertEqual((fetch.calls, out["count"]), (["/api/v1/executions/ex_1/timeline"], 2))

    def test_health_is_outside_api_prefix(self):
        _, out, fetch = call("health")
        self.assertEqual((fetch.calls, out["data"]), (["/health"], {"status": "ok"}))

    def test_ids_are_url_encoded(self):
        _, _, fetch = call("tasks", "a/b c")
        self.assertEqual(fetch.calls, ["/api/v1/stories/a%2Fb%20c/tasks"])


class Jira(unittest.TestCase):
    def test_jira_status_and_find_by_key(self):
        _, out, _ = call("jira")
        self.assertEqual(out["data"]["missing"], ["JIRA_API_TOKEN"])
        _, out, fetch = call("jira-links", "PROJ-7")
        self.assertEqual(fetch.calls, ["/api/v1/jira-links?key=PROJ-7"])
        self.assertEqual(out["data"][0]["itemId"], "st_plan")

    def test_jira_key_filter_on_stories(self):
        routes = json.loads(json.dumps(ROUTES))
        card = routes["/api/v1/initiatives/ini_garden/board"]["columns"]["Blocked"][0]
        card["story"].update(jiraKey="PROJ-7", jiraUrl="https://jira.example.com/browse/PROJ-7")

        def fetch(path):
            return json.loads(json.dumps(routes[path]))
        _, out, _ = call("stories", "jiraKey=PROJ-7", "--fields", "id,jiraUrl", fetch=fetch)
        self.assertEqual(out["data"], [{"id": "st_plan",
                                        "jiraUrl": "https://jira.example.com/browse/PROJ-7"}])


class Errors(unittest.TestCase):
    def test_unknown_concept_exits_2(self):
        code, out, _ = call("portfolios")
        self.assertEqual((code, out["error"]), (2, "bad_arguments"))
        self.assertIn("epics", out["message"])

    def test_missing_or_extra_id_exits_2(self):
        self.assertEqual(call("story")[0], 2)
        self.assertEqual(call("epics", "epic_garden")[0], 2)

    def test_unknown_story_exits_1(self):
        code, out, _ = call("story", "st_missing")
        self.assertEqual((code, out["error"], out["status"]), (1, "not_found", 404))

    def test_unreachable_service_exits_3(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = q.main(["--url", "http://127.0.0.1:9", "--timeout", "2", "health"])
        payload = json.loads(out.getvalue())
        self.assertEqual((code, payload["error"]), (3, "service_unreachable"))


if __name__ == "__main__":
    unittest.main()
