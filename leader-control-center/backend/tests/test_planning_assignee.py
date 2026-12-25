"""Spec 006 — Planning assignee (_specs_/features/006-planning-assignee/spec.md):
the core Initiative and Story carry an optional assignee, on the core app."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.domain.models import Assignee, Story
from app.infra.db import Database
from app.infra.store import Store
from app.main import create_app

BASE = "/api/v1"
ALICE = {"displayName": "Alice", "accountId": "acc-1"}


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


def _new(client) -> tuple[dict, dict]:
    ini = client.post(f"{BASE}/initiatives", json={"title": "Garden club", "assignee": ALICE}).json()
    story = client.post(f"{BASE}/stories", json={
        "epicId": f"epic_{ini['id']}", "title": "Order seeds",
        "assignee": {"displayName": "Bob"}}).json()
    return ini, story


def test_assignee_on_create_and_reads_ac1(client) -> None:
    # spec 006 AC-1
    ini, story = _new(client)
    assert ini["assignee"] == ALICE
    assert story["assignee"] == {"displayName": "Bob", "accountId": None}
    row = next(r for r in client.get(f"{BASE}/initiatives").json()
               if r["initiative"]["id"] == ini["id"])
    assert row["initiative"]["assignee"] == ALICE
    board = client.get(f"{BASE}/initiatives/{ini['id']}/board").json()
    cards = [c for cards in board["columns"].values() for c in cards]
    assert cards[0]["story"]["assignee"]["displayName"] == "Bob"


def test_edit_keeps_replaces_or_clears_ac2(client) -> None:
    # spec 006 AC-2
    ini, story = _new(client)
    kept = client.patch(f"{BASE}/stories/{story['id']}", json={"title": "Order more seeds"}).json()
    assert kept["assignee"]["displayName"] == "Bob" and kept["version"] == story["version"] + 1
    replaced = client.patch(f"{BASE}/stories/{story['id']}",
                            json={"title": "Order more seeds", "assignee": ALICE}).json()
    assert replaced["assignee"] == ALICE and replaced["version"] == kept["version"] + 1
    cleared = client.patch(f"{BASE}/stories/{story['id']}",
                           json={"title": "Order more seeds", "assignee": None}).json()
    assert cleared["assignee"] is None
    ini2 = client.patch(f"{BASE}/initiatives/{ini['id']}",
                        json={"title": "Garden club", "assignee": None}).json()
    assert ini2["assignee"] is None and ini2["version"] == ini["version"] + 1
    ini3 = client.patch(f"{BASE}/initiatives/{ini['id']}", json={"title": "Garden"}).json()
    assert ini3["assignee"] is None


def test_unassigned_and_legacy_documents_read_null_ac3(client) -> None:
    # spec 006 AC-3
    s = client.post(f"{BASE}/stories", json={"epicId": "epic_init_promo", "title": "X"}).json()
    assert s["assignee"] is None
    legacy = ('{"id":"s1","createdAt":"t","updatedAt":"t","epicId":"e","title":"T",'
              '"description":"","priority":1,"status":"Draft"}')
    assert Story.model_validate_json(legacy).assignee is None


def test_assignee_survives_restart_sqlite_ac4(tmp_path) -> None:
    # spec 006 AC-4 (Postgres stores the same JSON document, spec 004)
    path = str(tmp_path / "lcc.db")
    store = Store()
    ini = store.create_initiative("Garden club", "", assignee=Assignee(display_name="Alice"))
    db = Database(path)
    db.save(store)
    db.close()
    restored = Store()
    db = Database(path)
    db.load_into(restored)
    db.close()
    assert restored.initiatives[ini.id].assignee.display_name == "Alice"


def test_empty_display_name_refused_ac5(client) -> None:
    # spec 006 AC-5
    r = client.post(f"{BASE}/stories", json={
        "epicId": "epic_init_promo", "title": "X", "assignee": {"displayName": ""}})
    assert r.status_code == 422
    assert "displayName" in r.text
