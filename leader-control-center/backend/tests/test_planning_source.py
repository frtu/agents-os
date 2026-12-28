"""Spec 007 — planning source fields (_specs_/features/007-planning-source-fields/spec.md):
Jira keys as ids, links on the item, sub-tasks as Tasks. Offline, against the
FakeJira of test_jira. AC-1 is live Postgres (test_pg_storage.py); AC-5 is
test_jira.py::test_links_survive_restart_*."""
from __future__ import annotations

import json

import pytest

from app.domain.models import Epic, Initiative, Story, Task
from app.extensions.jira.http import HttpJira
from tests.test_jira import BASE, INITIATIVE, SYNC, actions, cc, client, jira  # noqa: F401


def pull(client, **body) -> dict:  # noqa: F811
    r = client.post(f"{BASE}/jira/pull", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_pulled_items_use_jira_key_source_and_due_date_ac2(client, jira) -> None:  # noqa: F811
    # spec 007 AC-2
    jira.add("PROJ-1", "Epic", summary="Garden", due_date="2027-01-06")
    jira.add("PROJ-2", summary="Seeds", parent_key="PROJ-1", due_date="2027-01-05")
    pull(client)
    store = cc(client).store
    epic, story = store.epics["PROJ-1"], store.stories["PROJ-2"]
    assert (epic.source, epic.eta) == ("jira", "2027-01-06")
    assert (story.source, story.eta) == ("jira", "2027-01-05")
    card = next(c for cards in client.get(f"{BASE}/initiatives/PROJ/board").json()
                ["columns"].values() for c in cards)["story"]
    assert (card["id"], card["source"], card["eta"], card["jiraKey"]) == \
        ("PROJ-2", "jira", "2027-01-05", "PROJ-2")


def test_http_adapter_reads_due_date_ac2() -> None:
    # spec 007 AC-2 (FR-7)
    port = HttpJira(SYNC)
    issue = port._issue({"key": "PROJ-1", "fields": {"summary": "A", "duedate": "2027-01-06"}})
    assert issue.due_date == "2027-01-06" and "duedate" in port._fields_wanted()
    port.close()


def test_subtask_becomes_task_of_parent_story_ac3(client, jira) -> None:  # noqa: F811
    # spec 007 AC-3
    jira.add("PROJ-1", "Epic", summary="Garden")
    jira.add("PROJ-2", summary="Seeds", parent_key="PROJ-1")
    jira.add("PROJ-3", "Sub-task", summary="Dig", description="Deep", priority="Low",
             is_subtask=True, parent_key="PROJ-2", assignee_id="a1", assignee_name="Alice")
    jira.add("PROJ-4", "Sub-task", summary="Lost", is_subtask=True)
    jira.add("PROJ-5", "Sub-task", summary="On epic", is_subtask=True, parent_key="PROJ-1")
    assert pull(client, key="PROJ-3", dryRun=True)["counts"] == {"created-local": 4}
    assert "PROJ-2" not in cc(client).store.stories
    r = pull(client, key="PROJ-3")
    assert actions(r) == [("created-local", k) for k in ("PROJ", "PROJ-1", "PROJ-2", "PROJ-3")]
    [task] = client.get(f"{BASE}/stories/PROJ-2/tasks").json()
    assert (task["id"], task["name"], task["description"], task["priority"],
            task["assignee"]["displayName"], task["source"], task["jiraKey"]) == \
        ("PROJ-3", "Dig", "Deep", "P3", "Alice", "jira", "PROJ-3")
    for key, reason in (("PROJ-4", "no parent"), ("PROJ-5", "not a story")):
        item = pull(client, key=key)["items"][0]
        assert item["action"] == "skipped" and reason in item["detail"]


def test_tasks_are_pulled_never_pushed_ac4(client, jira) -> None:  # noqa: F811
    # spec 007 AC-4
    jira.add("PROJ-2", summary="Seeds")
    jira.add("PROJ-3", "Sub-task", summary="Dig", is_subtask=True, parent_key="PROJ-2")
    sync = lambda: client.post(f"{BASE}/jira/sync", json={}).json()  # noqa: E731
    sync()
    assert sync()["counts"] == {"unchanged": 2}
    jira.edit("PROJ-3", summary="Dig deeper")
    assert ("updated-local", "PROJ-3") in actions(sync())
    store = cc(client).store
    assert store.tasks["PROJ-3"].name == "Dig deeper"
    t = store.tasks["PROJ-3"]
    store.tasks["PROJ-3"] = t.model_copy(update={"name": "Local", "version": t.version + 1})
    assert sync()["counts"] == {"unchanged": 2}
    assert client.post(f"{BASE}/jira/push/tasks/PROJ-3", json={}).status_code == 422
    assert jira.writes() == []


@pytest.mark.parametrize("model, attr", [(Initiative, "initiatives"), (Story, "stories"),
                                         (Task, "tasks"), (Epic, "epics")])
def test_old_documents_load_ac6(client, model, attr) -> None:  # noqa: F811
    # spec 007 AC-6
    doc = json.loads(next(iter(getattr(cc(client).store, attr).values())).model_dump_json())
    for name in ("source", "eta", "external_link"):
        doc.pop(name)
    if model is Task:
        for name in ("description", "priority", "assignee"):
            doc.pop(name)
    item = model.model_validate(doc)
    assert (item.source, item.eta, item.external_link) == (None,) * 3


def test_parentless_issue_goes_to_project_initiative_ac7(client, jira) -> None:  # noqa: F811
    # spec 007 AC-7
    store = cc(client).store
    store.create_initiative("Project", "", id="PROJ", source="jira")
    jira.add("PROJ-2", summary="Seeds")
    pull(client)
    assert store.initiative_for_story("PROJ-2").id == "PROJ"
    assert client.post(f"{BASE}/jira/push/initiatives/PROJ", json={}).status_code == 422
    local = store.create_story("PROJ", "Local story")
    r = client.post(f"{BASE}/jira/sync", json={"pushNew": True}).json()
    created = {i["itemId"] for i in r["items"] if i["action"] == "created-remote"}
    assert local.id in created and f"epic_{INITIATIVE}" in created
    assert not created & {"PROJ", INITIATIVE}


def test_detached_import_is_not_overwritten_ac8(client, jira) -> None:  # noqa: F811
    # spec 007 AC-8
    jira.add("PROJ-2", summary="Seeds")
    pull(client)
    client.patch(f"{BASE}/stories/PROJ-2", json={"title": "Mine"})
    client.delete(f"{BASE}/jira-links/stories/PROJ-2")
    r = pull(client)
    assert actions(r) == [("skipped", "PROJ-2")]
    assert cc(client).store.stories["PROJ-2"].title == "Mine"


def test_eta_name_description_and_old_documents_ac10(client) -> None:  # noqa: F811
    # spec 007 AC-10
    store = cc(client).store
    store.create_initiative("Garden", "", id="PROJ-1", source="jira", eta="2027-01-06")
    ini = next(i["initiative"] for i in client.get(f"{BASE}/initiatives").json()
               if i["initiative"]["id"] == "PROJ-1")
    assert ini["eta"] == "2027-01-06" and "estimatedTimeOfArrival" not in ini
    old = json.loads(store.initiatives["PROJ-1"].model_dump_json())
    old["estimated_time_of_arrival"] = old.pop("eta")
    loaded = Initiative.model_validate_json(json.dumps(old))
    assert loaded.eta == "2027-01-06"
    assert "estimated_time_of_arrival" not in json.loads(loaded.model_dump_json())
    for model in (Initiative, Story, Task):
        assert model.model_json_schema(mode="serialization")["properties"]["eta"][
            "description"] == "Estimated time of arrival"


def test_epic_of_imported_project_has_source_ac11(client, jira) -> None:  # noqa: F811
    # spec 007 AC-11, through spec 008: the epic carries its own source
    jira.add("PROJ-1", "Epic", summary="Garden")
    pull(client)
    store = cc(client).store
    assert store.epics["PROJ-1"].source == "jira"
    assert store.epics[f"epic_{INITIATIVE}"].source is None
