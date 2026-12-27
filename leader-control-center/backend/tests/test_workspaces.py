"""Spec 011 — Product workspaces: `products` on planning items and `?workspace=`."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

BASE = "/api/v1"
SEEDS = {"workspace": "Seeds"}


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


def get(client, path: str, code: int = 200, **params):
    r = client.get(BASE + path, params=params)
    assert r.status_code == code, r.text
    return r.json()


def post(client, path: str, body: dict, **params) -> dict:
    r = client.post(BASE + path, json=body, params=params)
    assert r.status_code == 201, r.text
    return r.json()


def test_products_are_kept_changed_and_cleared_ac1(client) -> None:
    # spec 011 AC-1
    ini = post(client, "/initiatives", {"title": "Garden", "products": [" Seeds ", "Seeds", "", "A, B"]})
    assert ini["products"] == ["Seeds", "A, B"]
    url = f"{BASE}/initiatives/{ini['id']}"
    assert client.patch(url, json={"title": "Garden 2"}).json()["products"] == ["Seeds", "A, B"]
    assert client.patch(url, json={"title": "G", "products": None}).json()["products"] == []
    story = post(client, "/stories", {"epicId": ini["id"], "title": "Dig", "products": ["Seeds"]})
    url = f"{BASE}/stories/{story['id']}"
    assert client.patch(url, json={"title": "Dig", "products": ["Paths"]}).json()["products"] == ["Paths"]


def test_a_child_belongs_to_its_parents_product_ac2(client) -> None:
    # spec 011 AC-2
    ini = post(client, "/initiatives", {"title": "Garden", "products": ["Seeds"]})
    plain = post(client, "/stories", {"epicId": ini["id"], "title": "Dig"})
    other = post(client, "/stories", {"epicId": ini["id"], "title": "Pave", "products": ["Paths"]})
    assert [c["story"]["id"] for c in get(client, "/stories", **SEEDS)] == [plain["id"]]
    # the Initiative shows in the other workspace because of its Story
    assert [s["initiative"]["id"] for s in get(client, "/initiatives", workspace="Paths")] == [ini["id"]]
    assert [c["story"]["id"] for c in get(client, "/stories", workspace="Paths")] == [other["id"]]


def test_every_list_is_limited_counts_included_ac3(client) -> None:
    # spec 011 AC-3: move one seeded Initiative, with its runtime, into a product.
    store = client.app.state.control_center.store
    request = next(iter(store.human_requests.values()))
    ini = request.initiative_id
    store.initiatives[ini] = store.initiatives[ini].model_copy(update={"products": ["Seeds"]})
    stories = {c["story"]["id"] for c in get(client, "/stories", initiativeId=ini)}

    (row,) = get(client, "/initiatives", **SEEDS)
    everything = next(s for s in get(client, "/initiatives") if s["initiative"]["id"] == ini)
    assert row == everything
    assert get(client, f"/initiatives/{ini}/board", **SEEDS) == get(client, f"/initiatives/{ini}/board")
    assert {c["story"]["id"] for c in get(client, "/stories", **SEEDS)} == stories
    assert {e["initiativeId"] for e in get(client, "/epics", **SEEDS)} <= {ini}
    assert {t["storyId"] for t in get(client, "/tasks", **SEEDS)} <= stories
    for path in ("/attention", "/executions", "/artifacts"):
        mine, whole = get(client, path, **SEEDS), get(client, path)
        assert mine == [x for x in whole if x["storyId"] in stories]
    assert get(client, "/attention", **SEEDS)
    assert len(get(client, "/executions", **SEEDS)) < len(get(client, "/executions"))
    assert get(client, "/schedules", **SEEDS) == [
        s for s in get(client, "/schedules") if s["schedule"]["initiativeId"] == ini]
    execution = request.execution_id
    decision = get(client, f"/executions/{execution}/decisions")[0]
    client.post(f"{BASE}/executions/{execution}/decisions/{decision['id']}/clarify",
                json={"message": "why?"}).raise_for_status()
    assert len(get(client, "/decisions", **SEEDS)) >= 1
    post(client, "/initiatives", {"title": "Empty", "products": ["Paths"]})
    assert get(client, "/decisions", workspace="Paths") == []

    outside = next(s["initiative"]["id"] for s in get(client, "/initiatives")
                   if s["initiative"]["id"] != ini)
    assert outside in get(client, f"/initiatives/{outside}/board", 404, **SEEDS)["detail"]


def test_unknown_name_is_not_found_and_case_is_ignored_ac4(client) -> None:
    # spec 011 AC-4
    for path in ("/initiatives", "/stories", "/attention", "/executions"):
        assert "Nope" in get(client, path, 404, workspace="Nope")["detail"]
    assert client.post(f"{BASE}/initiatives", json={"title": "A"},
                       params={"workspace": "Nope"}).status_code == 404
    ini = post(client, "/initiatives", {"title": "Garden", "products": ["Garden Seeds"]})
    assert get(client, "/initiatives", workspace="garden  SEEDS")[0]["initiative"]["id"] == ini["id"]
    assert client.get("/ready", params={"workspace": "Nope"}).status_code == 200  # a probe


def test_created_in_a_workspace_gets_its_product_ac5(client) -> None:
    # spec 011 AC-5
    ini = post(client, "/initiatives", {"title": "Garden", "products": ["Seeds"]})
    assert post(client, "/initiatives", {"title": "Two"}, **SEEDS)["products"] == ["Seeds"]
    story = post(client, "/stories", {"epicId": ini["id"], "title": "Dig"}, **SEEDS)
    assert story["products"] == ["Seeds"]
    kept = post(client, "/stories", {"epicId": ini["id"], "title": "P", "products": ["Paths"]}, **SEEDS)
    assert kept["products"] == ["Paths"]


def issue(key: str, kind: str = "Story", parent: str | None = None, **fields) -> dict:
    return {"key": key, "fields": {
        "summary": f"Issue {key}", "updated": "2026-12-26T10:00:00.000+0000",
        "issuetype": {"name": kind, "subtask": kind == "Sub-task"},
        "project": {"name": "Garden Club"}, **({"parent": {"key": parent}} if parent else {}),
        **fields}}


ISSUES = [issue("PROJ-3", "Sub-task", "PROJ-2"), issue("PROJ-2", parent="PROJ-1"),
          issue("PROJ-1", "Epic")]


@pytest.mark.parametrize(("extra", "product"), [({}, "Garden Club"), ({"product": "Seeds"}, "Seeds")])
def test_imported_items_carry_their_product_ac6(monkeypatch, extra: dict, product: str) -> None:
    # spec 011 AC-6
    from app.extensions.jira.main import create_app as create_jira_app

    monkeypatch.setenv("JIRA_BASE_URL", "https://jira.example.com")
    with TestClient(create_jira_app()) as c:
        r = c.post(f"{BASE}/jira/import", json={"issues": ISSUES, **extra})
        assert r.status_code == 200 and r.json()["counts"] == {"created-local": 4}, r.text
        scope = {"workspace": product.lower()}
        rows = [s["initiative"] for s in get(c, "/initiatives", **scope)]
        rows += get(c, "/epics", **scope) + get(c, "/tasks", **scope)
        rows += [s["story"] for s in get(c, "/stories", **scope)]
        assert {r["id"]: r["products"] for r in rows} == {
            i: [product] for i in ("PROJ", "PROJ-1", "PROJ-2", "PROJ-3")}


def test_workspaces_are_listed_ac8(client) -> None:
    # spec 011 AC-8 (folders: test_obsidian.py)
    assert get(client, "/workspaces") == []
    ini = post(client, "/initiatives", {"title": "Garden", "products": ["Seeds"]})
    post(client, "/stories", {"epicId": ini["id"], "title": "Dig", "products": ["seeds", "Paths"]})
    assert get(client, "/workspaces") == [
        {"name": "Paths", "type": "product"}, {"name": "Seeds", "type": "product"}]
