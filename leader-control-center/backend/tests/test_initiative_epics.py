"""Spec 008 — Initiative and Epic hierarchy
(_specs_/features/008-initiative-epic-hierarchy/spec.md). Offline, against the
FakeJira of test_jira. AC-8 is live Postgres (test_pg_storage.py)."""
from __future__ import annotations

import json
import sqlite3

from app.infra.db import Database
from app.infra.store import MISC_INITIATIVE_ID, Store
from tests.test_jira import BASE, INITIATIVE, STORY, actions, cc, client, jira  # noqa: F401
from tests.test_planning_source import pull


def board_ids(client, initiative: str) -> set[str]:  # noqa: F811
    board = client.get(f"{BASE}/initiatives/{initiative}/board").json()
    return {c["story"]["id"] for cards in board["columns"].values() for c in cards}


def summary(client, initiative: str) -> dict:  # noqa: F811
    return next(s for s in client.get(f"{BASE}/initiatives").json()
                if s["initiative"]["id"] == initiative)


def test_story_directly_under_new_initiative_ac1(client) -> None:  # noqa: F811
    # spec 008 AC-1
    ini = client.post(f"{BASE}/initiatives", json={"title": "Garden"}).json()["id"]
    row = summary(client, ini)
    assert (row["epics"], row["epicId"]) == ([], ini)
    s = client.post(f"{BASE}/stories", json={"epicId": row["epicId"], "title": "Seeds"}).json()
    assert s["epicId"] == ini and board_ids(client, ini) == {s["id"]}
    assert client.post(f"{BASE}/stories", json={"epicId": "nope", "title": "x"}).status_code == 404


def _two_epics(store) -> None:
    store.create_initiative("Garden", "", id="PROJ")
    for n, parent in ((1, store.create_epic("PROJ", "A").id),
                      (2, store.create_epic("PROJ", "B").id), (3, "PROJ")):
        store.create_story(parent, f"S{n}", id=f"s{n}")


def test_board_spans_epics_and_direct_stories_ac2(client) -> None:  # noqa: F811
    # spec 008 AC-2
    _two_epics(cc(client).store)
    assert board_ids(client, "PROJ") == {"s1", "s2", "s3"}
    row = summary(client, "PROJ")
    assert row["storyCount"] == 3 and [e["title"] for e in row["epics"]] == ["A", "B"]


def test_delete_initiative_moves_every_story_to_misc_ac3(client) -> None:  # noqa: F811
    # spec 008 AC-3
    store = cc(client).store
    _two_epics(store)
    client.post(f"{BASE}/initiatives/PROJ/delete")
    assert board_ids(client, MISC_INITIATIVE_ID) == {"s1", "s2", "s3"}
    assert {store.stories[s].epic_id for s in ("s1", "s2", "s3")} == {MISC_INITIATIVE_ID}
    assert store.epics_of("PROJ") == []


def test_project_epic_story_keep_plain_jira_ids_ac4(client, jira) -> None:  # noqa: F811
    # spec 008 AC-4
    jira.add("PROJ-1", "Epic", summary="Spring", project_name="Garden club", priority="High")
    jira.add("PROJ-2", summary="Seeds", parent_key="PROJ-1", project_name="Garden club")
    jira.add("PROJ-3", summary="Loose", project_name="Garden club")
    dry = pull(client, dryRun=True)
    assert "PROJ" not in cc(client).store.initiatives
    real = pull(client)
    assert actions(dry) == actions(real) == \
        [("created-local", k) for k in ("PROJ", "PROJ-1", "PROJ-2", "PROJ-3")]
    store = cc(client).store
    ini, epic = store.initiatives["PROJ"], store.epics["PROJ-1"]
    assert (ini.title, ini.source) == ("Garden club", "jira")
    assert (epic.initiative_id, epic.title, epic.priority, epic.source) == ("PROJ", "Spring", "P1", "jira")
    assert (store.stories["PROJ-2"].epic_id, store.stories["PROJ-3"].epic_id) == ("PROJ-1", "PROJ")
    assert not [e for e in store.epics if e.startswith("epic_PROJ")]
    assert [e["jiraKey"] for e in summary(client, "PROJ")["epics"]] == ["PROJ-1"]


def test_pull_follows_story_moves_ac5(client, jira) -> None:  # noqa: F811
    # spec 008 AC-5
    jira.add("PROJ-1", "Epic", summary="Spring")
    jira.add("PROJ-2", summary="Seeds", parent_key="PROJ-1")
    pull(client)
    store = cc(client).store
    jira.add("PROJ-3", "Epic", summary="Autumn")  # new epic, imported by the move
    jira.edit("PROJ-2", parent_key="PROJ-3")
    dry = pull(client, dryRun=True)
    assert ("updated-local", "PROJ-2") in actions(dry)
    assert store.stories["PROJ-2"].epic_id == "PROJ-1" and "PROJ-3" not in store.epics
    real = pull(client)
    assert sorted(actions(dry)) == sorted(actions(real))
    assert store.stories["PROJ-2"].epic_id == "PROJ-3"
    jira.edit("PROJ-2", parent_key=None)
    pull(client)
    assert store.stories["PROJ-2"].epic_id == "PROJ"
    # A pushed local story has no Jira epic: a Jira edit must not move it.
    store.create_initiative("Local", "", id="local")
    sid = store.create_story("local", "Mine").id
    key = client.post(f"{BASE}/jira/push/stories/{sid}", json={}).json()["items"][0]["key"]
    jira.edit(key, summary="Renamed")
    pull(client)
    assert (store.stories[sid].title, store.stories[sid].epic_id) == ("Renamed", "local")


def test_push_epics_not_initiatives_ac6(client, jira) -> None:  # noqa: F811
    # spec 008 AC-6
    r = client.post(f"{BASE}/jira/push/initiatives/{INITIATIVE}", json={})
    assert r.status_code == 422 and "epics and stories" in r.json()["detail"]
    client.post(f"{BASE}/jira/push/epics/epic_{INITIATIVE}", json={})
    loose = cc(client).store.create_story(INITIATIVE, "Loose").id
    client.post(f"{BASE}/jira/push/stories/{loose}", json={})
    client.post(f"{BASE}/jira/push/stories/{STORY}", json={})
    creates = [c for c in jira.calls if c[0] == "create"]
    epic_key = cc(client).jira_links.get("epics", f"epic_{INITIATIVE}").key
    assert [(c[1], c[2].parent_key) for c in creates] == \
        [("epic", None), ("story", None), ("story", epic_key)]


def test_epics_saved_before_spec_008_load_ac7(client, tmp_path) -> None:  # noqa: F811
    # spec 008 AC-7
    path = str(tmp_path / "lcc.db")
    db = Database(path)
    db.save(cc(client).store)
    db.close()
    epic_id = f"epic_{INITIATIVE}"
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE aggregates SET data = ? WHERE collection = 'epics' AND id = ?",
                     (json.dumps({"id": epic_id, "initiative_id": INITIATIVE, "title": "Old"}), epic_id))
    db, store = Database(path), Store()
    db.load_into(store)
    db.close()
    assert store.epics[epic_id].title == "Old"
    assert STORY in {s.id for s in store.stories_of(INITIATIVE)}
