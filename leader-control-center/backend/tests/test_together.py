"""Spec 010 FR-8 … FR-11 — the Jira and Obsidian extensions in one service. Offline:
the real project-management skill on temporary workspaces."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.extensions.jira.main import create_app as create_jira_app
from app.extensions.obsidian.main import create_app as create_obsidian_app
from app.extensions.together.main import create_app
from tests.test_obsidian import (  # noqa: F401  (base: fixture)
    BASE,
    BED,
    BEDS,
    GARDEN,
    base,
    files,
    note,
    post,
    pytestmark,
    tree as notes_tree,
)
from tests.test_workspaces import get, issue

JIRA = "https://jira.example.com"


@pytest.fixture
def client(base, monkeypatch):  # noqa: F811
    monkeypatch.setenv("JIRA_BASE_URL", JIRA)
    monkeypatch.setenv("LCC_EXTENSION", "obsidian,jira")
    monkeypatch.setenv("LCC_STORAGE", "core")  # imports into notes: test_exchange.py
    with TestClient(create_app()) as c:
        yield c


def tree(client) -> None:
    """New Initiatives go to the database here, unless the call names a folder."""
    notes_tree(type("Garden", (), {"post": staticmethod(
        lambda url, json, params: client.post(url, json=json, params={"workspace": "garden"}))}))


def ids(rows: list[dict]) -> list[str]:
    return [r["initiative"]["id"] for r in rows]


def import_(client, *issues, **extra) -> list[tuple]:
    r = client.post(f"{BASE}/jira/import", json={"issues": list(issues), **extra})
    assert r.status_code == 200, r.text
    return [(i["action"], i["key"]) for i in r.json()["items"]]


def test_both_sets_of_routes_are_served_ac8(client) -> None:
    # spec 010 AC-8: exactly the routes of the two extensions
    paths = set(client.get("/openapi.json").json()["paths"])
    assert paths == (set(create_jira_app().openapi()["paths"])
                     | set(create_obsidian_app().openapi()["paths"]))
    assert get(client, "/jira/status")["linksEnabled"]
    assert get(client, "/obsidian/status")["workspace"] == "garden"


def test_lists_hold_notes_then_stored_items_ac8(client) -> None:
    # spec 010 AC-8
    tree(client)
    import_(client, issue("PROJ-2", parent="PROJ-1"), issue("PROJ-1", "Epic"))
    rows = ids(get(client, "/initiatives"))
    assert rows[0] == GARDEN and {"init_promo", "PROJ"} <= set(rows[1:])
    stories = [c["story"]["id"] for c in get(client, "/stories")]
    assert stories[0] == BED and "PROJ-2" in stories
    epics = [e["id"] for e in get(client, "/epics")]
    assert epics[0] == BEDS and "PROJ-1" in epics
    tasks = [t["storyId"] for t in get(client, "/tasks")]
    assert tasks[0] == BED and len(set(tasks)) > 1
    # a folder holds notes only; a product narrows both sides
    assert ids(get(client, "/initiatives", workspace="garden")) == [GARDEN]
    post(client, "/obsidian/epics", {"initiativeId": GARDEN, "title": "Club",
                                     "products": ["Garden Club"]})
    assert ids(get(client, "/initiatives", workspace="Garden Club")) == [GARDEN, "PROJ"]
    assert {"name": "house", "type": "folder"} in get(client, "/workspaces")
    assert {"name": "Garden Club", "type": "product"} in get(client, "/workspaces")


def test_commands_reach_the_side_that_holds_the_item_ac8(client, base) -> None:  # noqa: F811
    # spec 010 AC-8
    tree(client)
    before = files(base)
    stored = post(client, "/stories", {"epicId": "init_promo", "title": "Stored"})
    url = f"{BASE}/stories/{stored['id']}"
    assert client.patch(url, json={"title": "Renamed"}).json()["title"] == "Renamed"
    assert client.post(f"{url}/start").status_code == 200
    assert client.delete(f"{BASE}/stories/story_packet").status_code == 204
    order = ids(get(client, "/initiatives"))
    swapped = [order[0], *reversed(order[1:])]
    r = client.post(f"{BASE}/initiatives/reorder", json={"initiativeIds": swapped})
    assert ids(r.json()) == swapped
    assert files(base) == before  # nothing above touched a note

    r = client.post(f"{BASE}/initiatives/reorder", json={"initiativeIds": list(reversed(order))})
    assert r.status_code == 501
    assert client.post(f"{BASE}/stories/{BED}/start").status_code == 501
    assert client.patch(f"{BASE}/stories/{BED}", json={
        "title": BED, "description": "New"}).json()["description"] == "New"
    assert client.delete(f"{BASE}/stories/{BED}").status_code == 204
    assert BED not in [c["story"]["id"] for c in get(client, "/stories")]
    assert GARDEN not in ids(client.post(f"{BASE}/initiatives/{GARDEN}/delete").json())


def test_a_linked_note_is_found_and_not_imported_twice_ac9(client, base) -> None:  # noqa: F811
    # spec 010 AC-9
    tree(client)
    note(base, "Weave", Kind="story", Parent=f'"[[{BEDS}]]"', Ref_link=f'"{JIRA}/browse/PROJ-2"')
    story = next(c["story"] for c in get(client, "/stories") if c["story"]["id"] == "story-weave")
    assert (story["jiraKey"], story["jiraUrl"]) == ("PROJ-2", f"{JIRA}/browse/PROJ-2")
    (found,) = get(client, "/jira-links", key="PROJ-2")
    assert (found["collection"], found["itemId"]) == ("stories", "story-weave")
    r = client.post(f"{BASE}/jira/import", json={"issues": [issue("PROJ-2"), issue("PROJ-3")]})
    items = {i["key"]: i for i in r.json()["items"]}
    assert items["PROJ-2"]["action"] == "skipped" and "story-weave" in items["PROJ-2"]["detail"]
    assert items["PROJ-3"]["action"] == "created-local"


def test_missing_notes_settings_leave_stored_items_usable_ac10(monkeypatch) -> None:
    # spec 010 AC-10
    monkeypatch.delenv("OBSIDIAN_WORKSPACES_PATH", raising=False)
    monkeypatch.delenv("OBSIDIAN_WORKSPACE_DEFAULT", raising=False)
    with TestClient(create_app()) as c:
        assert "init_promo" in ids(get(c, "/initiatives"))
        ini = post(c, "/initiatives", {"title": "Stored", "products": ["Seeds"]})
        assert ids(get(c, "/initiatives", workspace="seeds")) == [ini["id"]]
        assert get(c, "/tasks") and get(c, "/workspaces") == [{"name": "Seeds", "type": "product"}]
        assert get(c, "/obsidian/status")["missing"] == ["OBSIDIAN_WORKSPACES_PATH"]


@pytest.mark.parametrize("order", ["obsidian,jira", "jira,obsidian"])
def test_first_extension_is_the_primary_ac8_ac11(base, monkeypatch, order: str) -> None:  # noqa: F811
    # spec 010 AC-8, AC-11: PROJ-1 (epic), PROJ-2 (story) and PROJ-3 (task) are on both
    # sides, PROJ-4 is stored only, "Dig" is a note only.
    monkeypatch.setenv("JIRA_BASE_URL", JIRA)
    issues = [issue("PROJ-1", "Epic"), issue("PROJ-2", parent="PROJ-1"),
              issue("PROJ-3", "Sub-task", "PROJ-2")]
    monkeypatch.setenv("LCC_EXTENSION", order)
    monkeypatch.setenv("LCC_STORAGE", "core")
    with TestClient(create_app()) as c:
        for ini in get(c, "/initiatives"):  # only what this test creates
            c.post(f"{BASE}/initiatives/{ini['initiative']['id']}/delete")
        for story in get(c, "/stories"):
            c.delete(f"{BASE}/stories/{story['story']['id']}")
        import_(c, *issues)

        def link(name: str) -> str:
            return f'"{JIRA}/browse/{name}"'

        note(base, "Club", Kind="project")
        note(base, "One", Kind="epic", Parent='"[[initiative-club]]"', Ref_link=link("PROJ-1"))
        note(base, "Two", Kind="story", Parent='"[[epic-one]]"', Ref_link=link("PROJ-2"))
        note(base, "Three", Kind="task", Parent='"[[story-two]]"', Ref_link=link("PROJ-3"))

        def shown() -> dict:
            rows = get(c, "/initiatives")
            return {"initiatives": [i for i in ids(rows) if i != "init_misc"],
                    "epics": [e["id"] for e in get(c, "/epics")],
                    "stories": [s["story"]["id"] for s in get(c, "/stories")],
                    "tasks": [t["id"] for t in get(c, "/tasks")],
                    "count": sum(r["storyCount"] for r in rows)}

        notes_first = order.startswith("obsidian")
        assert shown() == ({
            "initiatives": ["initiative-club"], "epics": ["epic-one"], "stories": ["story-two"],
            "tasks": ["task-three"], "count": 1,
        } if notes_first else {
            "initiatives": ["PROJ"], "epics": ["PROJ-1"], "stories": ["PROJ-2"],
            "tasks": ["PROJ-3"], "count": 1})
        (found,) = get(c, "/jira-links", key="PROJ-2")
        assert found["itemId"] == ("story-two" if notes_first else "PROJ-2")
        assert "PROJ-2" in c.app.state.control_center.store.stories  # hidden, not deleted
        assert [s["story"]["id"] for s in get(c, "/stories", workspace="garden")] == ["story-two"]

        # present on one side only: always shown, under its own Epic
        import_(c, issue("PROJ-4", parent="PROJ-1"))
        note(base, "Dig", Kind="story", Parent='"[[epic-one]]"')
        stories, epics = shown()["stories"], shown()["epics"]
        assert set(stories) == {"PROJ-4", "story-dig", "story-two" if notes_first else "PROJ-2"}
        assert epics == (["epic-one", "PROJ-1"] if notes_first else ["PROJ-1", "epic-one"])

        made = post(c, "/initiatives", {"title": "New"})
        assert made["source"] != "obsidian"  # spec 012 FR-6: LCC_STORAGE, not the primary
        # an issue that is a note: skipped when notes are primary, else stored
        note(base, "Five", Kind="story", Parent='"[[epic-one]]"', Ref_link=link("PROJ-5"))
        assert import_(c, issue("PROJ-5")) == [
            ("skipped" if notes_first else "created-local", "PROJ-5")]


def test_a_waiting_decision_is_never_hidden_ac11(client, base) -> None:  # noqa: F811
    # spec 010 AC-11: the stored Story is hidden behind its note, its request is not.
    request = get(client, "/attention")[0]
    client.put(f"{BASE}/jira-links/stories/{request['storyId']}",
               json={"key": "PROJ-2"}).raise_for_status()
    note(base, "Club", Kind="project")
    note(base, "Two", Kind="story", Parent='"[[initiative-club]]"',
         Ref_link=f'"{JIRA}/browse/PROJ-2"')
    assert request["storyId"] not in [c["story"]["id"] for c in get(client, "/stories")]
    assert request["id"] in [r["id"] for r in get(client, "/attention")]
    assert request["executionId"] in [e["id"] for e in get(client, "/executions")]
