"""Spec 012 — planning storage and exchange
(_specs_/features/012-planning-storage-and-exchange/spec.md). Offline: the real
project-management skill on temporary workspaces, a fake Jira."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.domain.board import column_for
from app.domain.enums import PlanningPriority, Progress
from app.domain.models import Story, StoryExecution
from app.extensions.jira import mapping
from app.extensions.jira.http import HttpJira
from app.extensions.jira.sync import IssueFields, JiraError
from app.extensions.obsidian.config import ObsidianConfigError
from app.extensions.obsidian.main import create_app as create_obsidian_app
from app.extensions.together.main import create_app
from app.main import create_app as create_core_app
from tests.test_jira import SYNC, FakeJira
from tests.test_obsidian import (  # noqa: F401  (base: fixture)
    BASE,
    BED,
    BEDS,
    GARDEN,
    NOTES,
    PLANKS,
    base,
    files,
    note,
    post,
    pytestmark,
    tree,
)
from tests.test_workspaces import get, issue

JIRA = "https://jira.example.com"


@pytest.fixture
def client(base, monkeypatch):  # noqa: F811
    monkeypatch.setenv("JIRA_BASE_URL", JIRA)
    monkeypatch.setenv("LCC_EXTENSION", "obsidian,jira")
    monkeypatch.delenv("LCC_STORAGE", raising=False)
    with TestClient(create_app()) as c:
        yield c


class TypedJira(FakeJira):
    """Keeps the kind each issue was created with; `refuse`: summaries that fail."""

    refuse: tuple = ()

    def create(self, kind, fields):
        if fields.summary in self.refuse:
            raise JiraError("no", 400)
        key = super().create(kind, fields)
        self.issues[key].issue_type = kind
        return key

    def made(self) -> list[tuple]:
        return [(c[1], c[2].summary, c[2].parent_key) for c in self.calls if c[0] == "create"]


@pytest.fixture
def jira(client):
    fake = TypedJira()
    client.app.state.control_center.configure_jira(SYNC, fake)
    return fake


def state(name: str, category: str) -> dict:
    return {"status": {"name": name, "statusCategory": {"key": category}}}


def import_(client, *issues, **extra) -> dict:
    r = client.post(f"{BASE}/jira/import", json={"issues": list(issues), **extra})
    assert r.status_code == 200, r.text
    return {i["key"]: i for i in r.json()["items"]}


def acts(items: dict) -> dict:
    return {key: item["action"] for key, item in items.items()}


def text_of(base, stem: str) -> str:  # noqa: F811
    return next(base.rglob(f"{stem}.md")).read_text(encoding="utf-8")


def cards(client, **params) -> dict:
    return {c["story"]["id"]: c for c in get(client, "/stories", **params)}


ISSUES = [
    issue("PROJ-1", "Epic", summary="Beds", **state("In Progress", "indeterminate")),
    issue("PROJ-2", parent="PROJ-1", summary="Dig", description="Deep\n- twice",
          priority={"name": "Highest"}, duedate="2027-01-31", assignee={
              "accountId": "a1", "displayName": "Alice"}, **state("Done", "done")),
    issue("PROJ-3", "Sub-task", "PROJ-2", summary="Buy", **state("Idea", "new")),
    issue("PROJ-4", "Bug", "PROJ-1", summary="Leak", **state("Backlog", "new")),
]


# --- AC-1 progress ---------------------------------------------------------------------
def test_progress_gives_the_column_ac1() -> None:
    # spec 012 AC-1
    def story(progress, status="Ready"):
        return Story(id="s", epic_id="e", title="t", description="", status=status, priority="P2",
                     progress=progress, created_at="", updated_at="", acceptance_criteria=[])

    seen = {p.value: column_for(story(p), None, 0).value for p in Progress}
    assert seen == {
        "Idea": "Todo", "NotStarted": "Ready", "InProgress": "Running", "DevDone": "Running",
        "Staging": "Running", "Releasing": "Running", "Blocked": "Blocked", "Paused": "Blocked",
        "InReview": "Blocked", "Approved": "Completed"}
    assert column_for(story(None), None, 0).value == "Ready"
    assert column_for(story(None, "Draft"), None, 0).value == "Todo"
    run = StoryExecution.model_construct(status="Running")
    assert column_for(story(Progress.APPROVED), run, 0) == column_for(story(None), run, 0)


# --- AC-2 priority ----------------------------------------------------------------------
def test_priority_levels_ac2(client) -> None:
    # spec 012 AC-2
    stored = {"id": "s", "epic_id": "e", "title": "t", "description": "", "status": "Draft",
              "created_at": "", "updated_at": "", "acceptance_criteria": []}
    read = [Story.model_validate({**stored, "priority": n}).priority for n in (0, 1, 2, 3, 9)]
    assert read == ["P1", "P2", "P3", "P4", "P4"]
    for level in PlanningPriority:
        made = post(client, "/stories", {"epicId": "init_promo", "title": "S", "priority": level})
        assert made["priority"] == level
    assert post(client, "/stories", {"epicId": "init_promo", "title": "S"})["priority"] == "P2"
    for wrong in (1, "high", "P5"):
        post(client, "/stories", {"epicId": "init_promo", "title": "S", "priority": wrong}, 422)


# --- AC-4 tracker names ------------------------------------------------------------------
@pytest.mark.parametrize("name, category, expected", [
    ("Done", "done", "Approved"), ("Termin\u00e9(e)", "done", "Approved"),
    ("\u00c0 faire", "indeterminate", "NotStarted"),  # the name wins over a wrong category
    ("A FAIRE", None, "NotStarted"), ("En cours", "indeterminate", "InProgress"),
    ("Test", "indeterminate", "Staging"), ("Idea", "new", "Idea"),
    ("on  hold", "indeterminate", "Paused"),
])
def test_known_statuses_ac4(name, category, expected) -> None:
    # spec 012 AC-4
    assert mapping.progress(name, category) == (expected, None)


def test_unknown_status_uses_its_category_and_is_reported_ac4(client) -> None:
    # spec 012 AC-4
    assert mapping.progress(None, None) == (None, None)
    items = import_(client, issue("PROJ-1", "Epic", **state("Cooking", "indeterminate")))
    assert "'Cooking'" in items["PROJ-1"]["detail"] and "InProgress" in items["PROJ-1"]["detail"]
    assert get(client, "/epics")[0]["progress"] == "InProgress"
    with pytest.raises(ValueError, match="'b' stands for both"):
        mapping.by_name("status", {"Idea": ["B"], "Approved": ["b"]}, Progress)


# --- AC-5 status from the tracker, both storages --------------------------------------------
@pytest.mark.parametrize("storage", ["core", "obsidian"])
def test_import_sets_progress_and_status_ac5(base, monkeypatch, storage) -> None:  # noqa: F811
    # spec 012 AC-5
    monkeypatch.setenv("JIRA_BASE_URL", JIRA)
    monkeypatch.setenv("LCC_EXTENSION", "obsidian,jira")
    monkeypatch.setenv("LCC_STORAGE", storage)
    with TestClient(create_app()) as c:
        import_(c, *ISSUES)
        story = next(x for x in get(c, "/stories") if x["story"]["jiraKey"] == "PROJ-2")
        assert (story["column"], story["story"]["status"], story["story"]["progress"]) == (
            "Completed", "Ready", "Approved")
        task = next(t for t in get(c, "/tasks") if t["jiraKey"] == "PROJ-3")
        assert (task["status"], task["progress"]) == ("Draft", "Idea")
        later = {"updated": "2026-12-27T10:00:00.000+0000"}
        moved = issue("PROJ-2", parent="PROJ-1", summary="Dig", description="Deep\n- twice",
                      priority={"name": "Highest"}, duedate="2027-01-31",
                      assignee={"accountId": "a1", "displayName": "Alice"},
                      **state("In Review", "indeterminate"), **later)
        assert import_(c, moved)["PROJ-2"]["detail"] == "fields: progress"
        story = next(x for x in get(c, "/stories") if x["story"]["jiraKey"] == "PROJ-2")
        assert (story["column"], story["story"]["progress"]) == ("Blocked", "InReview")


def test_an_item_imported_before_gets_its_status_and_archived_stays_ac5(base, monkeypatch) -> None:  # noqa: F811
    # spec 012 AC-5
    monkeypatch.setenv("JIRA_BASE_URL", JIRA)
    monkeypatch.setenv("LCC_STORAGE", "core")
    with TestClient(create_app()) as c:
        store = c.app.state.control_center.store
        plain = issue("PROJ-2", summary="Dig")
        import_(c, plain)
        assert store.stories["PROJ-2"].progress is None
        done = issue("PROJ-2", summary="Dig", **state("Done", "done"))  # same `updated`
        assert acts(import_(c, done)) == {"PROJ-2": "updated-local"}
        assert acts(import_(c, done)) == {"PROJ-2": "unchanged"}
        store.stories["PROJ-2"] = store.stories["PROJ-2"].model_copy(update={"status": "Archived"})
        import_(c, issue("PROJ-2", summary="Dig", updated="2026-12-27", **state("Idea", "new")))
        assert (store.stories["PROJ-2"].status, store.stories["PROJ-2"].progress) == ("Archived", "Idea")


# --- AC-6 storage setting ---------------------------------------------------------------------
@pytest.mark.parametrize("extensions, storage, in_notes", [
    ("obsidian,jira", "", True), ("jira,obsidian", "", False),
    ("obsidian,jira", "core", False), ("jira,obsidian", "obsidian", True),
])
def test_storage_setting_ac6(base, monkeypatch, extensions, storage, in_notes) -> None:  # noqa: F811
    # spec 012 AC-6
    monkeypatch.setenv("JIRA_BASE_URL", JIRA)
    monkeypatch.setenv("LCC_EXTENSION", extensions)
    monkeypatch.setenv("LCC_STORAGE", storage)
    with TestClient(create_app()) as c:
        made = post(c, "/initiatives", {"title": "New"})
        import_(c, issue("PROJ-1", "Epic"))
        assert (made["source"] == "obsidian") == in_notes
        assert bool(list(base.rglob("epic-issue-proj-1.md"))) == in_notes
        assert ("PROJ-1" in c.app.state.control_center.store.epics) != in_notes


def test_unusable_storage_stops_startup_ac6(base, monkeypatch) -> None:  # noqa: F811
    # spec 012 AC-6
    def start(create, value):
        monkeypatch.setenv("LCC_STORAGE", value)
        with TestClient(create()):
            pass

    for create, value in ((create_core_app, "obsidian"), (create_obsidian_app, "core"),
                          (create_core_app, "files")):
        with pytest.raises(ValueError, match="LCC_STORAGE"):
            start(create, value)
    start(create_core_app, "core")
    monkeypatch.delenv("OBSIDIAN_WORKSPACES_PATH")
    monkeypatch.delenv("OBSIDIAN_WORKSPACE_DEFAULT")
    with pytest.raises(ObsidianConfigError, match="LCC_STORAGE"):
        start(create_app, "obsidian")
    start(create_app, "")  # the default falls back to the database


# --- AC-7 import into notes ---------------------------------------------------------------------
def test_import_creates_complete_notes_once_ac7(client, base) -> None:  # noqa: F811
    # spec 012 AC-7
    before = files(base)
    planned = import_(client, *ISSUES, dryRun=True)
    assert set(acts(planned).values()) == {"created-local"} and files(base) == before
    assert acts(import_(client, *ISSUES)) == acts(planned)
    root = base / "garden" / NOTES
    assert sorted(str(p.relative_to(root)) for p in root.rglob("*.md")) == [
        "epic-beds/bug-leak.md", "epic-beds/epic-beds.md", "epic-beds/story-dig.md",
        "epic-beds/task-buy.md", "product-garden-club/initiative-garden-club.md"]
    dig = text_of(base, "story-dig")
    for line in ("Kind: 11-Story", "Status: 9-Approved", "Priority: P0-Critical",
                 "Due-date: 2027-01-31", 'Owner: "Alice"', 'Product: ["Garden Club"]',
                 'Description: "Deep\\n- twice"', f'Ref link: "{JIRA}/browse/PROJ-2"', "# Dig"):
        assert f"\n{line}\n" in dig, line
    leak = text_of(base, "bug-leak")
    assert "\nPriority:\n" in leak and "\nKind: 13-Bug\n" in leak  # none in Jira: none here
    assert not client.app.state.control_center.store.initiatives.get("PROJ")
    after = files(base)
    assert set(acts(import_(client, *ISSUES)).values()) == {"unchanged"}
    assert files(base) == after
    # the project's note is found by its link, whatever its title
    assert "PROJ" not in import_(client, issue("PROJ-9", summary="Later"))
    assert cards(client)["story-later"]["story"]["epicId"] == "initiative-garden-club"


def test_changes_conflicts_and_deleted_notes_ac7(client, base) -> None:  # noqa: F811
    # spec 012 AC-7
    import_(client, *ISSUES)

    def dig(hour: int, **fields):
        return import_(client, issue("PROJ-2", parent="PROJ-1", **{
            "summary": "Dig", "description": "Deep\n- twice", "priority": {"name": "Highest"},
            "duedate": "2027-01-31", "assignee": {"accountId": "a1", "displayName": "Alice"},
            "updated": f"2026-12-27T{hour}:00", **state("Done", "done"), **fields}))["PROJ-2"]

    r = dig(10, summary="Dig deep", assignee=None)
    assert (r["action"], r["detail"]) == ("updated-local", "fields: assignee, title")
    story = cards(client)["story-dig"]["story"]
    assert (story["title"], story["assignee"]) == ("Dig deep", None)
    # only the note changed: left alone; both changed: a conflict
    path = next(base.rglob("story-dig.md"))
    path.write_text(text_of(base, "story-dig").replace("9-Approved", "2-Blocked"), encoding="utf-8")
    assert dig(10, summary="Dig deep", assignee=None)["action"] == "unchanged"
    mine = files(base)
    assert dig(11, summary="Dig deeper", assignee=None)["action"] == "conflict"
    assert files(base) == mine
    # the parent changes in Jira: reported, the note stays where it is
    import_(client, issue("PROJ-5", "Epic", summary="Other"))
    r = client.post(f"{BASE}/jira/import", json={"prefer": "remote", "issues": [
        issue("PROJ-2", parent="PROJ-5", summary="Dig deeper", updated="2026-12-27T11:00",
              **state("Done", "done"))]}).json()["items"][0]
    assert r["action"] == "updated-local" and "move the note by hand" in r["detail"]
    assert cards(client)["story-dig"]["column"] == "Completed"
    client.delete(f"{BASE}/stories/story-dig").raise_for_status()
    mine = files(base)
    assert dig(12)["action"] == "skipped" and files(base) == mine


def test_a_note_linked_by_hand_or_a_lost_database_is_a_conflict_ac7(client, base) -> None:  # noqa: F811
    # spec 012 AC-7
    import_(client, *ISSUES)
    client.app.state.control_center.store.note_links.clear()
    before = files(base)
    assert set(acts(import_(client, *ISSUES)).values()) == {"conflict"} and files(base) == before
    import_(client, *ISSUES, prefer="remote")
    assert set(acts(import_(client, *ISSUES)).values()) == {"unchanged"}


def test_pull_and_sync_reach_the_notes_ac7(client, jira, base) -> None:  # noqa: F811
    # spec 012 AC-7: with credentials
    jira.add("PROJ-1", "Epic", summary="Beds")
    jira.add("PROJ-2", summary="Dig", parent_key="PROJ-1", status="Done", status_category="done")
    r = client.post(f"{BASE}/jira/pull", json={"projectKey": "PROJ"}).json()
    assert r["counts"] == {"created-local": 3}
    path = next(base.rglob("story-dig.md"))
    path.write_text(text_of(base, "story-dig").replace("# Dig", "# Dig more"), encoding="utf-8")
    r = client.post(f"{BASE}/jira/sync", json={"direction": "both"}).json()
    assert r["counts"] == {"unchanged": 1, "updated-remote": 1}
    assert jira.issues["PROJ-2"].summary == "Dig more"
    assert not any(hasattr(c[-1], "status") for c in jira.writes())  # AC-5: never sent
    r = client.post(f"{BASE}/jira/sync", json={"direction": "both"}).json()
    assert r["counts"] == {"unchanged": 2}


# --- AC-8 titles ---------------------------------------------------------------------------------
def test_same_titles_give_two_notes_ac8(client, base) -> None:  # noqa: F811
    # spec 012 AC-8
    import_(client, issue("PROJ-6", summary="Review"), issue("PROJ-7", summary="Review"),
            issue("PROJ-8", summary="???"))
    titles = {i: c["story"]["title"] for i, c in cards(client).items() if c["story"]["jiraKey"]}
    assert titles == {"story-review": "Review", "story-review-proj-7": "Review",
                      "story-proj-8": "???"}


# --- AC-10 lists by Epic ----------------------------------------------------------------------------
def test_stories_and_tasks_by_epic_ac10(client, base) -> None:  # noqa: F811
    # spec 012 AC-10
    tree(client)
    note(base, "Water", Kind="task", Parent=f'"[[{BEDS}]]"')  # directly under the Epic
    post(client, "/stories", {"epicId": GARDEN, "title": "Elsewhere"})
    assert list(cards(client, epicId=BEDS)) == [BED]
    assert {t["id"] for t in get(client, "/tasks", epicId=BEDS)} == {PLANKS, "task-water"}
    stored = next(e for e in get(client, "/epics") if e["source"] != "obsidian")
    expected = {c["story"]["id"] for c in get(client, "/stories") if c["story"]["epicId"] == stored["id"]}
    assert set(cards(client, epicId=stored["id"])) == expected
    assert {t["storyId"] for t in get(client, "/tasks", epicId=stored["id"])} <= expected
    get(client, "/stories", 404, epicId="nope")
    get(client, "/tasks", 404, epicId="nope")


# --- AC-11, AC-12 export and keys --------------------------------------------------------------------
def test_export_lists_what_is_not_linked_ac11(client, base) -> None:  # noqa: F811
    # spec 012 AC-11
    tree(client)
    note(base, "Leak", Kind="bug", Parent=f'"[[{BEDS}]]"', Status="9-Approved", Priority="P0-Critical")
    note(base, "Water", Kind="task", Parent=f'"[[{BEDS}]]"')
    note(base, "Gone", Kind="story", Parent=f'"[[{BEDS}]]"', Deleted="true")
    before = files(base)
    out = get(client, "/jira/export", epicId=BEDS, projectKey="PROJ")
    assert out["projectKey"] == "PROJ" and files(base) == before
    items = {i["itemId"]: i for i in out["items"]}
    assert [i["collection"] for i in out["items"]] == ["epics", "stories", "stories", "tasks", "tasks"]
    assert {k: i["kind"] for k, i in items.items()} == {
        BEDS: "epic", BED: "story", "bug-leak": "bug", PLANKS: "subtask", "task-water": "task"}
    names = items[BED]["issueTypes"]
    assert names[0] == "Story" and names.index("Story") < names.index("Feature")
    assert items["bug-leak"]["issueTypes"][0] == "Bug" and "Feature" in items["bug-leak"]["issueTypes"]
    assert (items["bug-leak"]["priority"], items["bug-leak"]["statusWillDiffer"]) == ("Highest", True)
    assert (items[PLANKS]["subtask"], items[PLANKS]["parentItemId"]) == (True, BED)
    assert (items["task-water"]["subtask"], items["task-water"]["issueTypes"][0]) == (False, "Task")
    assert items[BED]["statusWillDiffer"] is False and items[BED]["summary"] == "Build the First Bed"
    client.put(f"{BASE}/jira-links/epics/{BEDS}", json={"key": "PROJ-1"}).raise_for_status()
    items = {i["itemId"]: i for i in get(client, "/jira/export", epicId=BEDS)["items"]}
    assert BEDS not in items and items[BED]["parentKey"] == "PROJ-1"
    get(client, "/jira/export", 404, epicId="nope")


def test_keys_are_recorded_on_notes_ac12(client, base) -> None:  # noqa: F811
    # spec 012 AC-12
    tree(client)
    before = text_of(base, BED).splitlines()
    url = f"{BASE}/jira-links/stories/{BED}"
    r = client.put(url, json={"key": "PROJ-2"})
    assert r.status_code == 200 and r.json()["url"] == f"{JIRA}/browse/PROJ-2"
    changed = [b for a, b in zip(before, text_of(base, BED).splitlines(), strict=True) if a != b]
    assert changed == [f'Ref link: "{JIRA}/browse/PROJ-2"']
    assert get(client, "/jira-links", key="PROJ-2")[0]["itemId"] == BED
    assert client.put(url, json={"key": "nope"}).status_code == 422
    assert client.delete(url).status_code == 204
    assert 'Ref link: ""' in text_of(base, BED) and get(client, "/jira-links", key="PROJ-2") == []
    assert client.put(f"{BASE}/jira-links/stories/nope", json={"key": "PROJ-2"}).status_code == 404


# --- AC-13 create in the tracker ------------------------------------------------------------------------
def test_push_an_epic_with_its_children_ac13(client, jira, base) -> None:  # noqa: F811
    # spec 012 AC-13
    tree(client)
    note(base, "Leak", Kind="bug", Parent=f'"[[{BEDS}]]"')
    note(base, "Water", Kind="task", Parent=f'"[[{BEDS}]]"')
    url = f"{BASE}/jira/push/epics/{BEDS}"
    before = files(base)
    r = client.post(url, json={"children": True, "dryRun": True}).json()
    assert r["counts"] == {"created-remote": 5} and files(base) == before and not jira.writes()

    jira.refuse = ("Build the First Bed",)
    r = client.post(url, json={"children": True}).json()
    assert r["counts"] == {"created-remote": 3, "error": 1, "skipped": 1}
    jira.refuse = ()
    r = client.post(url, json={"children": True}).json()
    assert r["counts"] == {"created-remote": 2}
    epic, bed = (next(k for k, i in jira.issues.items() if i.summary == s)
                 for s in ("Raised Beds", "Build the First Bed"))
    assert set(jira.made()) == {
        ("epic", "Raised Beds", None), ("bug", "Leak", epic), ("task", "Water", epic),
        ("story", "Build the First Bed", epic), ("subtask", "Buy Planks", bed)}
    assert f"/browse/{bed}" in text_of(base, BED)
    assert client.post(url, json={"children": True}).json()["items"] == []
    assert client.post(f"{BASE}/jira/push/stories/{BED}", json={"children": True}).status_code == 422


def test_a_key_survives_a_failure_right_after_creation_ac13(client, jira, base) -> None:  # noqa: F811
    # spec 012 AC-13: the issue exists, reading it back fails
    tree(client)
    jira.fail["PROJ-101"] = "gone"
    r = client.post(f"{BASE}/jira/push/epics/{BEDS}", json={"children": True}).json()
    assert r["items"][0]["action"] == "error" and r["items"][0]["key"] == "PROJ-101"
    assert "/browse/PROJ-101" in text_of(base, BEDS)
    client.post(f"{BASE}/jira/push/epics/{BEDS}", json={"children": True}).raise_for_status()
    assert [m for m in jira.made() if m[0] == "epic"] == [("epic", "Raised Beds", None)]


def test_push_children_of_a_stored_epic_ac13(client, jira) -> None:
    # spec 012 AC-13: the other storage
    store = client.app.state.control_center.store
    epic = store.create_epic("init_promo", "Stored")
    story = store.create_story(epic.id, "One", eta="2027-01-31")
    store.create_task(story.id, "Two")
    r = client.post(f"{BASE}/jira/push/epics/{epic.id}", json={"children": True}).json()
    assert r["counts"] == {"created-remote": 3}
    assert [m[0] for m in jira.made()] == ["epic", "story", "subtask"]
    assert store.stories[story.id].external_link.key in jira.issues


def test_issue_type_is_chosen_among_the_projects_ac13() -> None:
    # spec 012 AC-13, FR-11
    types = [{"id": "1", "name": "Epic"}, {"id": "2", "name": "Fonctionnalit\u00e9"},
             {"id": "3", "name": "T\u00e2che"}, {"id": "4", "name": "Autre", "subtask": True}]
    sent = []

    def handler(req):
        if req.method == "GET":
            return httpx.Response(200, json={"issueTypes": types})
        sent.append(json.loads(req.content)["fields"])
        return httpx.Response(201, json={"key": "PROJ-1"})

    port = HttpJira(SYNC, transport=httpx.MockTransport(handler))
    fields = IssueFields("T", parent_key="PROJ-9", project_key="PROJ", due_date="2027-01-31")
    for kind in ("epic", "story", "bug", "task", "subtask"):
        port.create(kind, fields)
    assert [s["issuetype"]["id"] for s in sent] == ["1", "2", "2", "3", "4"]
    assert sent[-1]["parent"] == {"key": "PROJ-9"} and sent[0]["duedate"] == "2027-01-31"
    types[:] = types[2:]
    port = HttpJira(SYNC, transport=httpx.MockTransport(handler))
    with pytest.raises(JiraError, match="it has: T\u00e2che, Autre"):
        port.create("story", fields)
