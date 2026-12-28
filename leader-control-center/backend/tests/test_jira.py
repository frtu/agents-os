"""Spec 005 — Jira extension: links, bidirectional sync, assignees
(_specs_/features/005-jira-links/spec.md). The extension builds on the core
without modifying it (app/extensions/jira). Offline: an in-memory FakeJira port
for the sync, httpx.MockTransport for the HTTP adapter (P8)."""
from __future__ import annotations

import json
import logging
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.extensions.jira.config import JiraConfig, JiraConfigError
from app.extensions.jira.http import HttpJira
from app.extensions.jira.links import JiraLinks
from app.extensions.jira.main import create_app
from app.extensions.jira.models import JiraLink
from app.infra.db import Database
from app.extensions.jira.sync import IssueFields, JiraError, JiraIssue
from app.infra.store import Store
from tests.test_pg_storage import migrated, pg_url  # noqa: F401  (live fixtures)

BASE = "/api/v1"
STORY = "story_packet"  # seeded, under init_promo
INITIATIVE = "init_promo"
TOKEN = "s3cr3t-token-value"
SYNC = JiraConfig(base_url="https://jira.example.com", deployment="cloud",
                  project_key="PROJ", email="bot@example.com", api_token=TOKEN,
                  sprint_field="customfield_10020")  # no field lookup (spec 013 FR-9)


class FakeJira:
    """In-memory JiraPort. `updated` ticks on every write so change detection
    sees remote edits; `fail` makes chosen keys raise JiraError."""

    def __init__(self) -> None:
        self.issues: dict[str, JiraIssue] = {}
        self.clock = 0
        self.seq = 100
        self.fail: dict[str, str] = {}
        self.calls: list[tuple] = []

    def _tick(self) -> str:
        self.clock += 1
        return f"2026-12-25T10:00:{self.clock:02d}.000+0000"

    def add(self, key: str, issue_type: str = "Story", **kw) -> JiraIssue:
        issue = JiraIssue(key=key, issue_type=issue_type, summary=kw.pop("summary", key),
                          updated=self._tick(), **kw)
        self.issues[key] = issue
        return issue

    def edit(self, key: str, **kw) -> None:
        issue = self.issues[key]
        for k, v in kw.items():
            setattr(issue, k, v)
        issue.updated = self._tick()

    def search(self, jql: str) -> list[JiraIssue]:
        self.calls.append(("search", jql))
        return [replace(i) for i in self.issues.values()]

    def get(self, key: str) -> JiraIssue | None:
        self.calls.append(("get", key))
        if key in self.fail:
            raise JiraError(self.fail[key], 400)
        issue = self.issues.get(key)
        return replace(issue) if issue else None

    def create(self, kind: str, fields: IssueFields) -> str:
        self.calls.append(("create", kind, fields))
        self.seq += 1
        key = f"PROJ-{self.seq}"
        self.add(key, "Epic" if kind == "epic" else "Story", summary=fields.summary,
                 description=fields.description, parent_key=fields.parent_key,
                 assignee_id=fields.assignee_id if fields.set_assignee else None)
        return key

    def update(self, key: str, fields: IssueFields) -> None:
        self.calls.append(("update", key, fields))
        if key in self.fail:
            raise JiraError(self.fail[key], 400)
        changes = {"summary": fields.summary, "description": fields.description}
        if fields.set_assignee:
            changes["assignee_id"] = fields.assignee_id
        self.edit(key, **changes)

    def writes(self) -> list[tuple]:
        return [c for c in self.calls if c[0] in ("create", "update")]


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def jira(client):
    fake = FakeJira()
    client.app.state.control_center.configure_jira(SYNC, fake)
    return fake


def cc(client):
    return client.app.state.control_center


def story(client, story_id=STORY) -> dict:
    board = client.get(f"{BASE}/initiatives/{INITIATIVE}/board").json()
    for cards in board["columns"].values():
        for card in cards:
            if card["story"]["id"] == story_id:
                return card["story"]
    for ini in client.get(f"{BASE}/initiatives").json():
        b = client.get(f"{BASE}/initiatives/{ini['initiative']['id']}/board").json()
        for cards in b["columns"].values():
            for card in cards:
                if card["story"]["id"] == story_id:
                    return card["story"]
    raise AssertionError(f"story {story_id} not on any board")


def actions(report: dict) -> list[tuple[str, str | None]]:
    return [(i["action"], i["key"]) for i in report["items"]]


def link(client, key: str, collection="stories", item=STORY) -> None:
    r = client.put(f"{BASE}/jira-links/{collection}/{item}", json={"key": key})
    assert r.status_code == 200, r.text


# --- links (FR-1 … FR-13) -------------------------------------------------------------
def test_link_derives_browse_url_ac1(client) -> None:
    # spec 005 AC-1
    cc(client).configure_jira(JiraConfig(base_url="https://jira.example.com"))
    link(client, "PROJ-123")
    s = story(client)
    assert s["jiraKey"] == "PROJ-123"
    assert s["jiraUrl"] == "https://jira.example.com/browse/PROJ-123"


def test_no_base_url_means_no_link_ac2(client) -> None:
    # spec 005 AC-2
    before = client.get(f"{BASE}/initiatives").json()
    link(client, "PROJ-123")
    s = story(client)
    assert (s["jiraKey"], s["jiraUrl"]) == ("PROJ-123", None)
    after = client.get(f"{BASE}/initiatives").json()
    assert after == before  # nothing else changes while the feature is off


@pytest.mark.parametrize("base", ["https://jira.example.com/jira/", "https://jira.example.com/jira"])
def test_base_url_trailing_slash_and_context_path_ac3(base) -> None:
    # spec 005 AC-3
    assert JiraConfig(base_url=base).url_for("PROJ-123") == \
        "https://jira.example.com/jira/browse/PROJ-123"


def test_non_https_base_url_stops_startup_naming_setting_ac3(monkeypatch) -> None:
    # spec 005 AC-3 (FR-2): startup fails fast, names the setting, shows no full URL
    monkeypatch.setenv("JIRA_BASE_URL", "http://jira.example.com/secret-path")
    with pytest.raises(JiraConfigError) as exc:
        with TestClient(create_app()):
            pass
    assert "JIRA_BASE_URL" in str(exc.value)
    assert "secret-path" not in str(exc.value)


@pytest.mark.parametrize("bad", ["proj 123", "PROJ123", "123", "proj-1", ""])
def test_invalid_key_refused_nothing_recorded_ac4(client, bad) -> None:
    # spec 005 AC-4
    r = client.put(f"{BASE}/jira-links/stories/{STORY}", json={"key": bad})
    assert r.status_code == 422
    assert "PROJ-123" in r.json()["detail"]
    assert cc(client).jira_links.links == {}


def test_unknown_item_not_found_ac5(client) -> None:
    # spec 005 AC-5
    r = client.put(f"{BASE}/jira-links/stories/story_nope", json={"key": "PROJ-1"})
    assert r.status_code == 404
    assert "Story" in r.json()["detail"] and "story_nope" in r.json()["detail"]


def test_replace_and_idempotent_detach_ac6(client) -> None:
    # spec 005 AC-6
    link(client, "PROJ-1")
    link(client, "PROJ-2")
    assert story(client)["jiraKey"] == "PROJ-2"
    assert client.delete(f"{BASE}/jira-links/stories/{STORY}").status_code == 204
    assert story(client)["jiraKey"] is None
    assert client.delete(f"{BASE}/jira-links/stories/{STORY}").status_code == 204


def test_link_does_not_touch_planning_item_ac7(client) -> None:
    # spec 005 AC-7 (FR-7)
    before = story(client)
    link(client, "PROJ-1")
    client.delete(f"{BASE}/jira-links/stories/{STORY}")
    after = story(client)
    for field in ("version", "title", "status", "updatedAt"):
        assert after[field] == before[field]


def test_initiative_epic_and_task_links_ac8(client) -> None:
    # spec 005 AC-8 (spec 008: an epic keeps its own link); tasks link too
    cc(client).configure_jira(JiraConfig(base_url="https://jira.example.com"))
    link(client, "PROJ-10", "epics", f"epic_{INITIATIVE}")
    ini = next(i for i in client.get(f"{BASE}/initiatives").json()
               if i["initiative"]["id"] == INITIATIVE)
    assert ini["epics"][0]["jiraUrl"] == "https://jira.example.com/browse/PROJ-10"
    assert ini["initiative"]["jiraUrl"] is None
    link(client, "PROJ-12", "initiatives", INITIATIVE)
    assert cc(client).jira_links.get("initiatives", INITIATIVE).key == "PROJ-12"
    task = client.get(f"{BASE}/stories/{STORY}/tasks").json()[0]
    link(client, "PROJ-11", "tasks", task["id"])
    assert client.get(f"{BASE}/stories/{STORY}/tasks").json()[0]["jiraKey"] == "PROJ-11"


def test_find_by_key_ac9(client) -> None:
    # spec 005 AC-9
    link(client, "PROJ-123")
    found = client.get(f"{BASE}/jira-links", params={"key": "PROJ-123"}).json()
    assert [(f["collection"], f["itemId"], f["title"]) for f in found] == \
        [("stories", STORY, "Write promotion document")]
    assert client.get(f"{BASE}/jira-links", params={"key": "PROJ-999"}).json() == []


def _roundtrip(open_db) -> None:
    from app.infra.seed import seed
    from app.workflow.simulation import SimulationEngine

    store = Store()
    seed(store, SimulationEngine(store))
    store.db = open_db()
    link = JiraLink(id=f"stories:{STORY}", collection="stories", item_id=STORY, key="PROJ-5",
                    linked_at="2026-12-26T10:00:00.000Z", remote_updated="r1", local_version=3)
    # Same key as old_key: a baseline-only write, which must persist too.
    JiraLinks(store, JiraConfig()).put_link(link, old_key="PROJ-5", by="test")
    store.db.close()
    db, restored = open_db(), Store()
    try:
        db.load_into(restored)
        assert JiraLinks(restored, JiraConfig()).get("stories", STORY) == link
    finally:
        db.close()


def test_links_survive_restart_sqlite_ac10(tmp_path) -> None:
    # spec 005 AC-10, spec 007 AC-5 (SQLite): links live in aggregates, no other table
    path = str(tmp_path / "lcc.db")
    _roundtrip(lambda: Database(path))
    import sqlite3
    tables = {r[0] for r in sqlite3.connect(path).execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert tables == {"aggregates"}


def test_links_survive_restart_postgres_ac10(migrated) -> None:  # noqa: F811
    # spec 005 AC-10, spec 007 AC-5 (Postgres, live; skips without a reachable server)
    from app.infra.pg import PgDatabase

    _roundtrip(lambda: PgDatabase(migrated))


def test_attach_and_detach_emit_one_event_each_ac11(client) -> None:
    # spec 005 AC-11
    seen = []
    cc(client).store.bus.subscribe(seen.append)
    link(client, "PROJ-1")
    link(client, "PROJ-2")
    client.delete(f"{BASE}/jira-links/stories/{STORY}")
    events = [m for m in seen if (m.payload or {}).get("extension") == "jira"]
    assert [(e.payload["oldKey"], e.payload["newKey"]) for e in events] == \
        [(None, "PROJ-1"), ("PROJ-1", "PROJ-2"), ("PROJ-2", None)]
    assert all(e.payload["itemId"] == STORY for e in events)


# --- sync (amendment: FR-14 … FR-23) ---------------------------------------------------
def test_sync_refused_when_settings_missing_ac13(client) -> None:
    # spec 005 AC-13
    for method, path, body in (("post", "/jira/sync", {}), ("post", "/jira/pull", {}),
                               ("post", f"/jira/push/stories/{STORY}", {})):
        r = getattr(client, method)(BASE + path, json=body)
        assert r.status_code == 422
        assert "JIRA_BASE_URL" in r.json()["detail"] and "JIRA_API_TOKEN" in r.json()["detail"]


def test_pull_scope_imports_epic_and_story_ac14(client, jira) -> None:
    # spec 005 AC-14
    jira.add("PROJ-1", "Epic", summary="Garden club", description="Beds and seeds")
    jira.add("PROJ-2", summary="Order seeds", description="Tomatoes", parent_key="PROJ-1",
             priority="High", assignee_id="acc-1", assignee_name="Alice")
    report = client.post(f"{BASE}/jira/pull", json={}).json()
    assert actions(report) == [("created-local", k) for k in ("PROJ", "PROJ-1", "PROJ-2")]
    epic_id = report["items"][1]["itemId"]
    story_id = report["items"][2]["itemId"]
    s = cc(client).store.stories[story_id]
    assert (s.title, s.description, s.priority) == ("Order seeds", "Tomatoes", "P1")
    assert s.assignee.display_name == "Alice" and s.assignee.account_id == "acc-1"
    assert s.epic_id == epic_id
    assert cc(client).store.initiative_for_story(story_id).id == "PROJ"
    assert cc(client).jira_links.get("epics", epic_id).key == "PROJ-1"
    assert jira.writes() == []


def test_pull_single_key_imports_parent_and_subtask_ac15(client, jira) -> None:
    # spec 005 AC-15
    jira.add("PROJ-1", "Epic", summary="Library")
    jira.add("PROJ-2", summary="Sort shelf", parent_key="PROJ-1")
    jira.add("PROJ-3", summary="Loose story")
    jira.add("PROJ-4", "Sub-task", summary="Step", is_subtask=True, parent_key="PROJ-2")
    r = client.post(f"{BASE}/jira/pull", json={"key": "PROJ-2"}).json()
    assert actions(r) == [("created-local", k) for k in ("PROJ", "PROJ-1", "PROJ-2")]
    r = client.post(f"{BASE}/jira/pull", json={"key": "PROJ-3"}).json()
    assert actions(r) == [("created-local", "PROJ-3")]
    assert "directly under PROJ" in r["items"][0]["detail"]  # spec 008 FR-8 (was: Misc)
    r = client.post(f"{BASE}/jira/pull", json={"key": "PROJ-4"}).json()
    assert actions(r) == [("created-local", "PROJ-4")]  # a Task since spec 007 FR-5


def test_push_unlinked_story_creates_epic_then_story_ac16(client, jira) -> None:
    # spec 005 AC-16
    r = client.post(f"{BASE}/jira/push/stories/{STORY}", json={}).json()
    assert [(i["collection"], i["action"]) for i in r["items"]] == \
        [("epics", "created-remote"), ("stories", "created-remote")]
    epic_key, story_key = r["items"][0]["key"], r["items"][1]["key"]
    creates = [c for c in jira.calls if c[0] == "create"]
    assert [c[1] for c in creates] == ["epic", "story"]
    assert creates[1][2].parent_key == epic_key
    assert story(client)["jiraKey"] == story_key
    assert cc(client).jira_links.get("epics", f"epic_{INITIATIVE}").key == epic_key


def test_push_linked_story_updates_issue_ac17(client, jira) -> None:
    # spec 005 AC-17
    client.post(f"{BASE}/jira/push/stories/{STORY}", json={})
    key = story(client)["jiraKey"]
    client.patch(f"{BASE}/stories/{STORY}", json={
        "title": "Write the promotion packet", "description": "v2",
        "assignee": {"displayName": "Alice", "accountId": "acc-1"}})
    r = client.post(f"{BASE}/jira/push/stories/{STORY}", json={}).json()
    assert actions(r) == [("updated-remote", key)]
    issue = jira.issues[key]
    assert (issue.summary, issue.description, issue.assignee_id) == \
        ("Write the promotion packet", "v2", "acc-1")


def test_sync_pulls_remote_pushes_local_and_reports_unchanged_ac18(client, jira) -> None:
    # spec 005 AC-18
    jira.add("PROJ-1", "Epic", summary="Garden club")
    jira.add("PROJ-2", summary="Order seeds", parent_key="PROJ-1")
    jira.add("PROJ-3", summary="Plan beds", parent_key="PROJ-1")
    first = client.post(f"{BASE}/jira/sync", json={}).json()
    ids = {i["key"]: i["itemId"] for i in first["items"]}
    assert client.post(f"{BASE}/jira/sync", json={}).json()["counts"] == {"unchanged": 3}

    jira.edit("PROJ-2", summary="Order more seeds")  # remote only
    client.patch(f"{BASE}/stories/{ids['PROJ-3']}", json={"title": "Plan raised beds"})  # local only
    r = client.post(f"{BASE}/jira/sync", json={}).json()
    by_key = {i["key"]: i["action"] for i in r["items"]}
    assert by_key == {"PROJ-1": "unchanged", "PROJ-2": "updated-local", "PROJ-3": "updated-remote"}
    assert cc(client).store.stories[ids["PROJ-2"]].title == "Order more seeds"
    assert jira.issues["PROJ-3"].summary == "Plan raised beds"
    assert client.post(f"{BASE}/jira/sync", json={}).json()["counts"] == {"unchanged": 3}


def test_conflict_left_alone_unless_preferred_ac19(client, jira) -> None:
    # spec 005 AC-19
    jira.add("PROJ-2", summary="Order seeds")
    sid = client.post(f"{BASE}/jira/pull", json={}).json()["items"][-1]["itemId"]
    jira.edit("PROJ-2", summary="Remote title")
    client.patch(f"{BASE}/stories/{sid}", json={"title": "Local title"})
    writes = len(jira.writes())
    r = client.post(f"{BASE}/jira/sync", json={}).json()
    assert actions(r) == [("conflict", "PROJ-2")]
    assert "prefer" in r["items"][0]["detail"]
    assert cc(client).store.stories[sid].title == "Local title"
    assert jira.issues["PROJ-2"].summary == "Remote title" and len(jira.writes()) == writes

    r = client.post(f"{BASE}/jira/sync", json={"prefer": "remote"}).json()
    assert actions(r) == [("updated-local", "PROJ-2")]
    assert cc(client).store.stories[sid].title == "Remote title"

    jira.edit("PROJ-2", summary="Remote again")
    client.patch(f"{BASE}/stories/{sid}", json={"title": "Local wins"})
    r = client.post(f"{BASE}/jira/sync", json={"prefer": "local"}).json()
    assert actions(r) == [("updated-remote", "PROJ-2")]
    assert jira.issues["PROJ-2"].summary == "Local wins"


def test_dry_run_reports_same_actions_changes_nothing_ac20(client, jira) -> None:
    # spec 005 AC-20
    jira.add("PROJ-1", "Epic", summary="Garden club")
    jira.add("PROJ-2", summary="Order seeds", parent_key="PROJ-1")
    store = cc(client).store
    links = cc(client).jira_links
    before = (len(store.initiatives), len(store.stories), dict(links.links))
    dry = client.post(f"{BASE}/jira/sync", json={"dryRun": True, "pushNew": True}).json()
    assert dry["dryRun"] is True
    assert (len(store.initiatives), len(store.stories), dict(links.links)) == before
    assert jira.writes() == []
    real = client.post(f"{BASE}/jira/sync", json={"pushNew": True}).json()
    strip = lambda rep: sorted((i["collection"], i["action"], i["title"]) for i in rep["items"])  # noqa: E731
    assert strip(dry) == strip(real)


def test_jira_error_on_one_item_reported_others_continue_ac21(client, jira) -> None:
    # spec 005 AC-21
    jira.add("PROJ-2", summary="A")
    jira.add("PROJ-3", summary="B")
    items = client.post(f"{BASE}/jira/pull", json={}).json()["items"]
    sid = {i["key"]: i["itemId"] for i in items}
    for key in ("PROJ-2", "PROJ-3"):
        client.patch(f"{BASE}/stories/{sid[key]}", json={"title": f"{key} local"})
    jira.fail["PROJ-2"] = "Field 'summary' cannot be set. It is not on the appropriate screen"
    r = client.post(f"{BASE}/jira/sync", json={"direction": "push"}).json()
    by_key = {i["key"]: i for i in r["items"]}
    assert by_key["PROJ-2"]["action"] == "error"
    assert "not on the appropriate screen" in by_key["PROJ-2"]["detail"]
    assert by_key["PROJ-3"]["action"] == "updated-remote"


def test_assignee_on_create_edit_and_not_pushed_without_account_ac22(client, jira) -> None:
    # spec 005 AC-22
    ini = client.post(f"{BASE}/initiatives", json={
        "title": "Library", "assignee": {"displayName": "Alice"}}).json()
    assert ini["assignee"] == {"displayName": "Alice", "accountId": None}
    epic_id = ini["id"]  # directly under it (spec 008 FR-2)
    s = client.post(f"{BASE}/stories", json={
        "epicId": epic_id, "title": "Sort shelf",
        "assignee": {"displayName": "Bob", "accountId": "acc-2"}}).json()
    assert s["assignee"]["accountId"] == "acc-2"
    # omitted = unchanged, null = unassigned
    kept = client.patch(f"{BASE}/stories/{s['id']}", json={"title": "Sort shelves"}).json()
    assert kept["assignee"]["displayName"] == "Bob"
    cleared = client.patch(f"{BASE}/initiatives/{ini['id']}",
                           json={"title": "Library", "assignee": None}).json()
    assert cleared["assignee"] is None
    client.patch(f"{BASE}/stories/{s['id']}",
                 json={"title": "Sort shelves", "assignee": {"displayName": "Alice"}})
    r = client.post(f"{BASE}/jira/push/stories/{s['id']}", json={}).json()
    assert r["items"][0]["action"] == "created-remote"
    assert "assignee not pushed" in r["items"][0]["detail"]
    assert jira.calls[-2][2].set_assignee is False  # create call kept Jira's assignee


def test_same_key_on_two_stories_is_a_conflict_ac23(client, jira) -> None:
    # spec 005 AC-23
    jira.add("PROJ-9", summary="Shared")
    other = cc(client).store.create_story(f"epic_{INITIATIVE}", "Another").id
    link(client, "PROJ-9")
    link(client, "PROJ-9", item=other)
    r = client.post(f"{BASE}/jira/sync", json={"prefer": "remote"}).json()
    conflicts = [i for i in r["items"] if i["action"] == "conflict"]
    assert sorted(i["itemId"] for i in conflicts) == sorted([STORY, other])
    assert jira.writes() == []


def test_credentials_never_exposed_ac24(client, jira, caplog) -> None:
    # spec 005 AC-24
    caplog.set_level(logging.DEBUG)
    jira.add("PROJ-2", summary="A")
    jira.fail["PROJ-2"] = "Bad request"
    bodies = [
        client.get(f"{BASE}/jira/status").text,
        client.post(f"{BASE}/jira/pull", json={}).text,
        client.post(f"{BASE}/jira/sync", json={"direction": "push", "prefer": "local"}).text,
    ]
    assert TOKEN not in repr(SYNC)
    for text in bodies + [caplog.text]:
        assert TOKEN not in text and "bot@example.com" not in text


# --- HTTP adapter (FR-14) ------------------------------------------------------------
def _adapter(deployment: str, handler) -> HttpJira:
    cfg = replace(SYNC, deployment=deployment)
    return HttpJira(cfg, transport=httpx.MockTransport(handler))


def _raw(key: str, **fields) -> dict:
    base = {"summary": key, "issuetype": {"name": "Story"}, "updated": "u1"}
    return {"key": key, "fields": {**base, **fields}}


def test_cloud_search_pages_with_token_and_basic_auth_ac24() -> None:
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        body = json.loads(req.content)
        if body.get("nextPageToken") is None:
            return httpx.Response(200, json={"issues": [_raw("PROJ-1")], "nextPageToken": "t2"})
        return httpx.Response(200, json={"issues": [_raw("PROJ-2")], "isLast": True})

    issues = _adapter("cloud", handler).search('project = "PROJ"')
    assert [i.key for i in issues] == ["PROJ-1", "PROJ-2"]
    assert all(r.url.path == "/rest/api/2/search/jql" for r in seen)
    assert seen[0].headers["Authorization"].startswith("Basic ")


def test_cloud_search_stops_on_repeated_token() -> None:
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(200, json={"issues": [_raw(f"PROJ-{len(calls)}")], "nextPageToken": "same"})

    assert len(_adapter("cloud", handler).search("x")) == 2 and len(calls) == 2


def test_server_search_pages_with_start_at_and_bearer() -> None:
    seen = []

    def handler(req):
        seen.append(req)
        start = json.loads(req.content)["startAt"]
        page = [_raw("PROJ-1")] if start == 0 else [_raw("PROJ-2")]
        return httpx.Response(200, json={"issues": page, "total": 2})

    issues = _adapter("server", handler).search("x")
    assert [i.key for i in issues] == ["PROJ-1", "PROJ-2"]
    assert seen[0].url.path == "/rest/api/2/search"
    assert seen[0].headers["Authorization"] == f"Bearer {TOKEN}"


def test_adapter_maps_fields_and_assignee_per_deployment() -> None:
    bodies = []

    def handler(req):
        if req.method == "POST":
            bodies.append(json.loads(req.content))
            return httpx.Response(201, json={"key": "PROJ-7"})
        if req.url.path.endswith("/project/PROJ"):
            return httpx.Response(200, json={"issueTypes": [{"id": "10", "name": "Story"}]})
        return httpx.Response(200, json=_raw(
            "PROJ-7", description="d", parent={"key": "PROJ-1"}, priority={"name": "Low"},
            assignee={"accountId": "acc-1", "displayName": "Alice", "emailAddress": "x@example.com"}))

    cloud = _adapter("cloud", handler)
    key = cloud.create("story", IssueFields("T", "d", True, "acc-1", "PROJ-1"))
    assert key == "PROJ-7"
    sent = bodies[-1]["fields"]
    assert sent["assignee"] == {"accountId": "acc-1"} and sent["parent"] == {"key": "PROJ-1"}
    assert sent["issuetype"] == {"id": "10"} and sent["project"] == {"key": "PROJ"}
    issue = cloud.get("PROJ-7")
    assert (issue.parent_key, issue.priority, issue.assignee_name) == ("PROJ-1", "Low", "Alice")
    assert "x@example.com" not in repr(issue)  # emails are never kept (FR-21)
    _adapter("server", handler).create("story", IssueFields("T", "", True, "alice", None))
    assert bodies[-1]["fields"]["assignee"] == {"name": "alice"}


def test_adapter_error_carries_jira_message_not_token() -> None:
    def handler(req):
        return httpx.Response(400, json={"errorMessages": [], "errors": {"assignee": "User 'x' does not exist."}})

    with pytest.raises(JiraError) as exc:
        _adapter("cloud", handler).update("PROJ-1", IssueFields("T"))
    assert "User 'x' does not exist." in exc.value.message
    assert TOKEN not in exc.value.message


def test_adapter_get_returns_none_on_404() -> None:
    assert _adapter("cloud", lambda req: httpx.Response(404, json={})).get("PROJ-404") is None


# --- extension, not core --------------------------------------------------------------
def test_core_app_is_untouched_by_the_extension() -> None:
    # The core app (app.main) has no Jira route and no extension field; the
    # extension only adds them on its own app.
    from app.domain.models import Initiative, Story, Task
    from app.main import create_app as create_core_app

    core = create_core_app().openapi()
    assert not [p for p in core["paths"] if "jira" in p]
    for model in (Initiative, Story, Task):
        assert not {"jira_key", "jira_url"} & set(model.model_fields)
    ext = create_app().openapi()
    assert "/api/v1/jira/sync" in ext["paths"]
    # one operation per replaced path + method (core route removed, not shadowed)
    assert sorted(ext["paths"]["/api/v1/stories/{story_id}"]) == ["delete", "patch"]
    # the core's module-level routers are not mutated by install()
    from app.api.routers import boards, stories
    assert {"/stories/{story_id}", "/stories", "/stories/{story_id}/tasks"} <= \
        {r.path for r in stories.router.routes}
    assert "/initiatives/{initiative_id}/board" in {r.path for r in boards.router.routes}
    assert not [p for p in create_core_app().openapi()["paths"] if "jira" in p]


def test_extension_swaps_in_a_control_center_subclass(client) -> None:
    from app.application.service import ControlCenter
    from app.extensions.jira.control_center import JiraControlCenter

    ext = cc(client)
    assert isinstance(ext, JiraControlCenter) and isinstance(ext, ControlCenter)
    assert ext.schedules is not None and ext.schedules.tick  # core services shared
    s = story(client)
    assert {"assignee", "jiraKey", "jiraUrl"} <= set(s)


# --- amendment 2026-12-27: import, optional project key ----------------------------------
def test_import_needs_no_credentials_and_acts_like_a_pull_ac25(client) -> None:
    # spec 005 AC-25
    from tests.test_workspaces import issue

    assert "JIRA_BASE_URL" in client.post(
        f"{BASE}/jira/import", json={"issues": []}).json()["detail"]
    cc(client).configure_jira(JiraConfig(base_url="https://jira.example.com"))
    status = client.get(f"{BASE}/jira/status").json()
    assert status["importEnabled"] and not status["syncEnabled"]

    def send(*issues, **extra) -> dict:
        r = client.post(f"{BASE}/jira/import", json={"issues": list(issues), **extra})
        assert r.status_code == 200, r.text
        return r.json()

    epic, first, second = issue("PROJ-1", "Epic"), issue("PROJ-2", parent="PROJ-1"), issue("PROJ-4")
    planned = send(second, first, epic, dryRun=True)
    assert "PROJ-1" not in cc(client).store.epics
    created = send(second, first, epic)
    assert planned["counts"] == created["counts"] == {"created-local": 4}
    assert cc(client).store.stories["PROJ-2"].epic_id == "PROJ-1"

    changed = issue("PROJ-2", parent="PROJ-1", summary="Renamed",
                    updated="2026-12-27T10:00:00.000+0000")
    report = send(changed)  # PROJ-1 and PROJ-4 are linked but not handed over
    assert actions(report) == [("updated-local", "PROJ-2")]
    assert cc(client).store.stories["PROJ-2"].title == "Renamed"
    assert actions(send(changed)) == [("unchanged", "PROJ-2")]

    before = dict(cc(client).store.stories)
    for bad, word in ((issue("PROJ-9", updated=None), "updated"), (issue("proj9"), "proj9"),
                      ({"fields": {}}, "issues[1]")):
        r = client.post(f"{BASE}/jira/import", json={"issues": [issue("PROJ-8"), bad]})
        assert r.status_code == 422 and word in r.json()["detail"]
    assert cc(client).store.stories == before


def test_project_key_is_optional_ac26(client) -> None:
    # spec 005 AC-26
    fake = FakeJira()
    cc(client).configure_jira(replace(SYNC, project_key=""), fake)
    assert client.get(f"{BASE}/jira/status").json()["syncEnabled"]
    refused = client.post(f"{BASE}/jira/pull", json={})
    assert refused.status_code == 422 and "projectKey" in refused.json()["detail"]
    assert client.post(f"{BASE}/jira/pull", json={"projectKey": 'P" OR 1=1'}).status_code == 422
    assert fake.calls == []

    fake.add("ABC-1", "Epic")
    client.post(f"{BASE}/jira/pull", json={"key": "ABC-1"}).raise_for_status()
    client.post(f"{BASE}/jira/pull", json={"projectKey": "ABC"}).raise_for_status()
    assert ("search", 'project = "ABC"') in fake.calls

    def push(parent: str) -> dict:
        made = client.post(f"{BASE}/stories", json={"epicId": parent, "title": "New"}).json()
        return client.post(f"{BASE}/jira/push/stories/{made['id']}", json={}).json()["items"][-1]

    for parent in ("ABC-1", "ABC"):  # under the Epic, or directly under its project
        assert push(parent)["action"] == "created-remote"
        assert fake.writes()[-1][2].project_key == "ABC"
    lost = push(INITIATIVE)
    assert lost["action"] == "error" and "JIRA_PROJECT_KEY" in lost["detail"]
