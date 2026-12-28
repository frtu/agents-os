"""Spec 013 — Jira scoped pull & sprint
(_specs_/features/013-jira-scoped-pull/spec.md). Offline: a fake port that answers by
JQL, httpx.MockTransport for the adapter, the real project-management skill on a
temporary workspace for notes (P8)."""
from __future__ import annotations

import json
import re
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.extensions.jira.http import HttpJira
from app.extensions.jira.main import create_app
from app.extensions.jira.scope import ScopeFilter, build_jql
from app.extensions.jira.sync import JiraError
from app.extensions.together.main import create_app as create_together_app
from tests.test_jira import BASE, SYNC, FakeJira
from tests.test_obsidian import base, pytestmark  # noqa: F401  (base: fixture)

SCOPE = 'project = "PROJ"'


class ScopedJira(FakeJira):
    """Answers a search by its JQL: `key in (…)` and `parent in (…)` as Jira would,
    `answers[jql]` for the others, else every issue. `refuse_bulk` fails `key in`."""

    def __init__(self) -> None:
        super().__init__()
        self.answers: dict[str, list[str]] = {}
        self.refuse_bulk = False

    def search(self, jql):
        self.calls.append(("search", jql))
        listed = re.fullmatch(r"(key|parent) in \((.*)\)", jql)
        if listed:
            if listed.group(1) == "key" and self.refuse_bulk:
                raise JiraError("An issue with key 'PROJ-9' does not exist", 400)
            keys = listed.group(2).split(", ")
            found = [i for i in self.issues.values()
                     if (i.key if listed.group(1) == "key" else i.parent_key) in keys]
        elif jql in self.answers:
            found = [self.issues[k] for k in self.answers[jql]]
        else:
            found = list(self.issues.values())
        return [replace(i) for i in found]

    def gets(self) -> list[str]:
        return [c[1] for c in self.calls if c[0] == "get"]


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def jira(client):
    fake = ScopedJira()
    client.app.state.control_center.configure_jira(SYNC, fake)
    return fake


def pull(client, **body) -> dict:
    r = client.post(f"{BASE}/jira/pull", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def acts(report: dict) -> list[tuple[str, str]]:
    return [(i["action"], i["key"]) for i in report["items"]]


def searches(jira) -> list[str]:
    return [c[1] for c in jira.calls if c[0] == "search"]


# --- AC-1 … AC-3 filters ---------------------------------------------------------------------
def test_project_and_open_sprint_make_the_jql_ac1(client, jira) -> None:
    # spec 013 AC-1
    pull(client, projectKey="PROJ", sprint="open")
    assert searches(jira)[0] == 'project = "PROJ" AND sprint in openSprints()'


@pytest.mark.parametrize(("sprint", "clause"), [
    ("42", "sprint = 42"), ("Sprint 12", 'sprint = "Sprint 12"'),
    ("future", "sprint in futureSprints()"), ("closed", "sprint in closedSprints()"),
    ("", None)])
def test_sprint_values_ac2(sprint, clause) -> None:
    # spec 013 AC-2
    jql = build_jql(SCOPE, ScopeFilter(sprint=sprint))
    assert jql == (f"{SCOPE} AND {clause}" if clause else SCOPE)


def test_unusable_sprint_is_refused_ac2(client, jira) -> None:
    # spec 013 AC-2
    r = client.post(f"{BASE}/jira/pull", json={"sprint": "a\nb"})
    assert r.status_code == 422 and "Invalid sprint" in r.json()["detail"]
    assert jira.calls == []


def test_time_frame_ac3(client, jira) -> None:
    # spec 013 AC-3
    pull(client, updatedSince="-7d", updatedUntil="2026-12-20")
    assert searches(jira)[0] == f'{SCOPE} AND updated >= -7d AND updated <= "2026-12-20 23:59"'
    r = client.post(f"{BASE}/jira/sync", json={"updatedSince": "last week"})
    assert r.status_code == 422 and "Invalid time frame" in r.json()["detail"]


# --- AC-4 epic ----------------------------------------------------------------------------
def test_epic_brings_its_stories_and_their_subtasks_ac4(client, jira) -> None:
    # spec 013 AC-4
    jira.add("PROJ-1", "Epic", summary="Beds")
    jira.add("PROJ-2", summary="Dig", parent_key="PROJ-1")
    jira.add("PROJ-3", "Sub-task", summary="Buy", is_subtask=True, parent_key="PROJ-2")
    jira.add("PROJ-9", summary="Elsewhere")
    epic_jql = f"{SCOPE} AND (key = PROJ-1 OR parent = PROJ-1)"
    jira.answers[epic_jql] = ["PROJ-1", "PROJ-2"]
    r = pull(client, epic="PROJ-1")
    assert searches(jira) == [epic_jql, "parent in (PROJ-2)"]
    assert acts(r) == [("created-local", k) for k in ("PROJ", "PROJ-1", "PROJ-2", "PROJ-3")]
    assert jira.gets() == []


# --- AC-5 JQL for a caller -------------------------------------------------------------------
def test_jql_endpoint_keeps_order_by_and_calls_nothing_ac5(client) -> None:
    # spec 013 AC-5
    fake = ScopedJira()
    client.app.state.control_center.configure_jira(
        replace(SYNC, project_key="", jql="project = X ORDER BY rank"), fake)
    r = client.get(f"{BASE}/jira/jql", params={"sprint": "open"})
    assert r.json() == {"jql": "(project = X) AND sprint in openSprints() ORDER BY rank"}
    r = client.get(f"{BASE}/jira/jql", params={"projectKey": "GARDEN", "epic": "GARDEN-1"})
    assert r.json()["jql"] == 'project = "GARDEN" AND (key = GARDEN-1 OR parent = GARDEN-1)'
    assert fake.calls == []


# --- AC-6 narrow run -----------------------------------------------------------------------
def test_narrow_run_reconciles_only_what_it_returned_ac6(client, jira) -> None:
    # spec 013 AC-6
    jira.add("PROJ-2", summary="Dig")
    jira.add("PROJ-3", summary="Rake")
    pull(client)
    jira.edit("PROJ-2", summary="Dig deep")
    jira.edit("PROJ-3", summary="Rake well")
    sprint_jql = f"{SCOPE} AND sprint in openSprints()"
    jira.answers[sprint_jql] = ["PROJ-2"]
    jira.calls.clear()
    r = pull(client, sprint="open")
    assert acts(r) == [("updated-local", "PROJ-2")]
    assert searches(jira) == [sprint_jql] and jira.gets() == []


# --- AC-7 bulk reads ---------------------------------------------------------------------
def test_missing_linked_issues_are_read_in_bulk_ac7(client, jira) -> None:
    # spec 013 AC-7
    for key in ("PROJ-2", "PROJ-3", "PROJ-4"):
        jira.add(key)
    pull(client)
    jira.answers[SCOPE] = []  # e.g. moved to another project
    jira.calls.clear()
    r = client.post(f"{BASE}/jira/sync", json={"direction": "pull"}).json()
    assert r["counts"] == {"unchanged": 3}
    assert searches(jira) == [SCOPE, "key in (PROJ-2, PROJ-3, PROJ-4)"]
    assert jira.gets() == []
    jira.refuse_bulk = True
    jira.calls.clear()
    r = client.post(f"{BASE}/jira/sync", json={"direction": "pull"}).json()
    assert r["counts"] == {"unchanged": 3}
    assert sorted(jira.gets()) == ["PROJ-2", "PROJ-3", "PROJ-4"]


# --- AC-8 sprint field -------------------------------------------------------------------
def _raw(key: str, **fields) -> dict:
    return {"key": key, "fields": {"summary": key, "issuetype": {"name": "Story"},
                                    "updated": "u1", **fields}}


SERVER_SPRINT = ("com.atlassian.greenhopper.service.sprint.Sprint@1f2[id=7,rapidViewId=3,"
                 "state={state},name={name},startDate=2026-12-01T09:00:00.000Z,sequence=7]")


def test_sprint_is_the_active_one_cloud_and_server_ac8() -> None:
    # spec 013 AC-8
    cloud = [{"id": 1, "name": "Sprint 1", "state": "closed"},
             {"id": 2, "name": "Sprint 2", "state": "active"}]
    server = [SERVER_SPRINT.format(state="CLOSED", name="Sprint 1"),
              SERVER_SPRINT.format(state="ACTIVE", name="Sprint 2, hot"),
              SERVER_SPRINT.format(state="FUTURE", name="Sprint 3")]
    issues = {"cloud": [_raw("PROJ-1", customfield_10020=cloud)],
              "server": [_raw("PROJ-1", customfield_10020=server)]}
    for deployment, page in issues.items():
        def handler(req, page=page):
            return httpx.Response(200, json={"issues": page, "isLast": True, "total": 1})
        port = HttpJira(replace(SYNC, deployment=deployment), transport=httpx.MockTransport(handler))
        expected = "Sprint 2, hot" if deployment == "server" else "Sprint 2"
        assert port.search("x")[0].sprint == expected
    # only closed ones: the last listed
    from app.extensions.jira.http import parse_sprint
    assert parse_sprint({"customfield_10020": cloud[:1]}, None) == "Sprint 1"
    assert parse_sprint({"customfield_1": "text"}, None) is None


def test_sprint_field_is_asked_of_jira_once_ac8() -> None:
    # spec 013 AC-8
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path))
        if req.url.path.endswith("/field"):
            return httpx.Response(200, json=[
                {"id": "customfield_1", "schema": {"custom": "x:text"}},
                {"id": "customfield_77", "schema": {
                    "custom": "com.pyxis.greenhopper.jira:gh-sprint"}}])
        fields = json.loads(req.content)["fields"]
        assert "customfield_77" in fields
        return httpx.Response(200, json={"issues": [_raw("PROJ-1", customfield_77=[
            {"name": "Sprint 5", "state": "active"}])], "isLast": True})

    port = HttpJira(replace(SYNC, sprint_field=""), transport=httpx.MockTransport(handler))
    assert port.search("x")[0].sprint == "Sprint 5"
    port.search("y")
    assert [s for s in seen if s[1].endswith("/field")] == [("GET", "/rest/api/2/field")]


def test_no_sprint_field_means_no_sprint_ac8() -> None:
    # spec 013 AC-8: Jira will not say; the pull goes on
    def handler(req):
        if req.url.path.endswith("/field"):
            return httpx.Response(403, json={"errorMessages": ["no"]})
        return httpx.Response(200, json={"issues": [_raw("PROJ-1")], "isLast": True})

    port = HttpJira(replace(SYNC, sprint_field=""), transport=httpx.MockTransport(handler))
    assert port.search("x")[0].sprint is None


# --- AC-9 Story sprint ----------------------------------------------------------------------
def test_story_gets_its_sprint_on_the_next_pull_ac9(client, jira) -> None:
    # spec 013 AC-9
    jira.add("PROJ-2", summary="Dig")
    pull(client)
    store = client.app.state.control_center.store
    assert store.stories["PROJ-2"].sprint is None
    jira.issues["PROJ-2"].sprint = "Sprint 3"  # Jira's `updated` unchanged
    r = pull(client)
    assert [(i["action"], i["detail"]) for i in r["items"]] == [("updated-local", "fields: sprint")]
    assert store.stories["PROJ-2"].sprint == "Sprint 3"
    story = client.get(f"{BASE}/stories").json()
    assert next(c["story"]["sprint"] for c in story if c["story"]["id"] == "PROJ-2") == "Sprint 3"
    assert acts(pull(client)) == [("unchanged", "PROJ-2")]


# --- AC-10 notes ----------------------------------------------------------------------------
def test_sprint_on_notes_ac10(base, monkeypatch) -> None:  # noqa: F811
    # spec 013 AC-10
    monkeypatch.setenv("JIRA_BASE_URL", SYNC.base_url)
    monkeypatch.setenv("LCC_EXTENSION", "obsidian,jira")
    monkeypatch.delenv("LCC_STORAGE", raising=False)
    with TestClient(create_together_app()) as c:
        fake = ScopedJira()
        c.app.state.control_center.configure_jira(SYNC, fake)
        fake.add("PROJ-1", "Epic", summary="Beds")
        fake.add("PROJ-2", summary="Dig", parent_key="PROJ-1", sprint="Sprint 3")

        def note() -> str:
            return next(base.rglob("story-dig.md")).read_text(encoding="utf-8")

        assert pull(c)["counts"] == {"created-local": 3}
        assert '\nSprint: "Sprint 3"\n' in note()
        fake.edit("PROJ-2", sprint="Sprint 4")
        r = pull(c)
        assert ("updated-local", "fields: sprint") in [(i["action"], i["detail"]) for i in r["items"]]
        assert '\nSprint: "Sprint 4"\n' in note()
        r = c.post(f"{BASE}/jira/sync", json={"direction": "both"}).json()
        assert r["counts"] == {"unchanged": 2}
