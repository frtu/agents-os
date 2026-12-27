"""Story list and API description addresses (spec 010)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

BASE = "/api/v1"


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


def board_cards(client, initiative_id: str) -> list[dict]:
    columns = client.get(f"{BASE}/initiatives/{initiative_id}/board").json()["columns"]
    return [card for cards in columns.values() for card in cards]


def test_list_equals_the_boards_ac1(client) -> None:
    # spec 010 AC-1
    ids = [s["initiative"]["id"] for s in client.get(f"{BASE}/initiatives").json()]
    boards = {i: board_cards(client, i) for i in ids}
    assert len([i for i in ids if boards[i]]) > 1  # the filter has something to exclude
    assert client.get(f"{BASE}/stories").json() == [c for i in ids for c in boards[i]]
    for i in ids:
        for name in ("initiativeId", "initiative"):
            assert client.get(f"{BASE}/stories", params={name: i}).json() == boards[i]


def test_unknown_initiative_is_not_found_ac2(client) -> None:
    # spec 010 AC-2
    r = client.get(f"{BASE}/stories", params={"initiativeId": "nope"})
    assert r.status_code == 404 and "nope" in r.json()["detail"]


def test_lists_equal_their_source_and_narrow_ac7(client) -> None:
    # spec 010 AC-7
    def get(path: str, code: int = 200, **params):
        r = client.get(BASE + path, params=params)
        assert r.status_code == code, r.text
        return r.json()

    store = client.app.state.control_center.store
    summaries = get("/initiatives")
    ini = summaries[0]["initiative"]["id"]
    assert get("/epics") == [e for s in summaries for e in s["epics"]]
    assert get("/epics", initiativeId=ini) == summaries[0]["epics"]

    cards = get("/stories")
    per_story = {c["story"]["id"]: get(f"/stories/{c['story']['id']}/tasks") for c in cards}
    assert get("/tasks") == [t for tasks in per_story.values() for t in tasks] != []
    story = next(i for i, tasks in per_story.items() if tasks)
    assert get("/tasks", storyId=story) == per_story[story]
    mine = [c["story"]["id"] for c in get("/stories", initiativeId=ini)]
    assert get("/tasks", initiativeId=ini) == [t for i in mine for t in per_story[i]]

    executions = get("/executions")
    assert {e["id"] for e in executions} == set(store.executions) != set()
    assert executions == sorted(executions, key=lambda e: e["startedAt"] or "", reverse=True)
    one = executions[0]
    assert one in get("/executions", storyId=one["storyId"])
    assert {e["status"] for e in get("/executions", status=one["status"])} == {one["status"]}
    get("/executions", 422, status="bogus")

    artifacts = get("/artifacts")
    assert len(artifacts) == sum(map(len, store.artifacts_by_story.values())) > 0
    holder = artifacts[0]["storyId"]
    assert get("/artifacts", storyId=holder) == [a for a in artifacts if a["storyId"] == holder]

    request = get("/attention")[0]
    client.post(f"{BASE}/executions/{request['executionId']}/decisions/{request['id']}/clarify",
                json={"message": "why?"}).raise_for_status()
    decisions = get("/decisions")
    assert {d["id"] for d in decisions} == set(store.decisions)
    assert request["id"] in {d["humanRequestId"] for d in get("/decisions", storyId=request["storyId"])}
    assert get("/decisions", storyId="nope") == []

    for path, params in (("/epics", {"initiativeId": "nope"}), ("/tasks", {"storyId": "nope"}),
                         ("/tasks", {"initiativeId": "nope"})):
        assert "nope" in get(path, 404, **params)["detail"]


def test_jira_list_carries_key_and_link_ac3(monkeypatch) -> None:
    # spec 010 AC-3
    from app.extensions.jira.main import create_app as create_jira_app

    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.example.com")
    with TestClient(create_jira_app()) as c:
        story_id = c.get(f"{BASE}/stories").json()[0]["story"]["id"]
        c.put(f"{BASE}/jira-links/stories/{story_id}", json={"key": "PROJ-1"}).raise_for_status()
        story = next(r["story"] for r in c.get(f"{BASE}/stories").json()
                     if r["story"]["id"] == story_id)
        assert (story["jiraKey"], story["jiraUrl"]) == (
            "PROJ-1", "https://jira.example.com/browse/PROJ-1")


@pytest.mark.parametrize(("path", "target"), [
    ("/docs", "/api"),
    ("/api/openapi.json", "/openapi.json"),
    (f"{BASE}/openapi.json", "/openapi.json"),
])
def test_usual_docs_addresses_redirect_ac6(client, path: str, target: str) -> None:
    # spec 010 AC-6
    r = client.get(path, follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (307, target)
    assert client.get(path).status_code == 200
    assert path not in client.get("/openapi.json").json()["paths"]
