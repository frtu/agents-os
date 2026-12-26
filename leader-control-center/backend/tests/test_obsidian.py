"""Spec 009 — Obsidian workspaces
(_specs_/features/009-obsidian-workspaces/spec.md). Offline: the real
project-management skill of this repository, on temporary workspaces (P8)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.errors import InvariantError, NotFoundError
from app.extensions.obsidian.config import (
    DEFAULT_SKILL_PATH,
    ObsidianConfig,
    ObsidianConfigError,
)
from app.extensions.obsidian.main import create_app
from app.extensions.obsidian.planning import ObsidianPlanning
from app.main import create_app as create_core_app

BASE = "/api/v1"
NOTES = "vault/wiki/projects"

pytestmark = pytest.mark.skipif(
    not DEFAULT_SKILL_PATH.is_dir(), reason="skills/project-management is not checked out")


@pytest.fixture
def base(tmp_path, monkeypatch) -> Path:
    for name in ("garden", "house"):
        (tmp_path / "ws" / name / NOTES).mkdir(parents=True)
    for name in ("NOTES_DIR", "SKILL_PATH", "TIMEOUT_SECONDS"):
        monkeypatch.delenv(f"OBSIDIAN_{name}", raising=False)
    monkeypatch.setenv("OBSIDIAN_WORKSPACES_PATH", str(tmp_path / "ws"))
    monkeypatch.setenv("OBSIDIAN_WORKSPACE_DEFAULT", "garden")
    return tmp_path / "ws"


@pytest.fixture
def client(base):
    with TestClient(create_app()) as c:
        yield c


def note(base: Path, name: str, workspace: str = "garden", **props) -> None:
    lines = [f"{k.replace('_', ' ')}: {v}" for k, v in props.items()]
    path = base / workspace / NOTES / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + "\n".join(lines) + "\n---\n\n# body\n", encoding="utf-8")


def files(base: Path) -> dict[str, bytes]:
    return {str(p.relative_to(base)): p.read_bytes() for p in base.rglob("*") if p.is_file()}


def post(client, path: str, body: dict, code: int = 201, **params) -> dict:
    r = client.post(BASE + path, json=body, params=params)
    assert r.status_code == code, r.text
    return r.json()


def tree(client) -> None:
    post(client, "/initiatives", {"title": "Plan a Garden"})
    post(client, "/obsidian/epics", {"initiativeId": "Plan a Garden", "title": "Raised Beds"})
    post(client, "/stories", {"epicId": "Raised Beds", "title": "Build the First Bed"})
    post(client, "/obsidian/tasks", {"storyId": "Build the First Bed", "name": "Buy Planks"})


# --- AC-1 configuration -----------------------------------------------------------
def test_missing_base_path_is_named_ac1(base, monkeypatch):
    # spec 009 AC-1
    monkeypatch.delenv("OBSIDIAN_WORKSPACES_PATH")
    with TestClient(create_app()) as c:
        r = c.get(f"{BASE}/initiatives")
        assert r.status_code == 422 and "OBSIDIAN_WORKSPACES_PATH" in r.json()["detail"]
        assert c.get(f"{BASE}/obsidian/status").json()["missing"] == ["OBSIDIAN_WORKSPACES_PATH"]


@pytest.mark.parametrize("name, value", [
    ("OBSIDIAN_WORKSPACES_PATH", "/no/such/folder"),
    ("OBSIDIAN_WORKSPACES_PATH", "relative"),
    ("OBSIDIAN_SKILL_PATH", "/no/such/skill"),
    ("OBSIDIAN_NOTES_DIR", "../elsewhere"),
    ("OBSIDIAN_WORKSPACE_DEFAULT", "nowhere"),
])
def test_invalid_setting_stops_startup_ac1(base, monkeypatch, name, value):
    # spec 009 AC-1
    monkeypatch.setenv(name, value)
    with pytest.raises(ObsidianConfigError, match=name):
        with TestClient(create_app()):
            pass


# --- AC-2 workspace ----------------------------------------------------------------
def test_workspace_from_call_or_default_ac2(client, base):
    # spec 009 AC-2
    post(client, "/initiatives", {"title": "Here"})
    post(client, "/initiatives", {"title": "There"}, workspace="house")
    post(client, "/obsidian/epics", {"initiativeId": "There", "title": "Roof"}, workspace="house")
    titles = [s["initiative"]["title"] for s in client.get(f"{BASE}/initiatives").json()]
    assert titles == ["Here"]
    other = client.get(f"{BASE}/initiatives", params={"workspace": "house"}).json()
    assert [(s["initiative"]["title"], s["initiative"]["portfolioId"]) for s in other] == [
        ("There", "house")]
    assert (base / "house" / NOTES / "Roof.md").is_file()


def test_workspace_from_constructor_or_parameter_ac2(base):
    # spec 009 AC-2
    config = ObsidianConfig(workspaces_path=base)
    planning = ObsidianPlanning(config, workspace="house")
    planning.create("initiatives", "In the House")
    planning.create("initiatives", "In the Garden", workspace="garden")
    assert [i.id for i in planning.list("initiatives")] == ["In the House"]
    assert [i.id for i in planning.list("initiatives", workspace="garden")] == ["In the Garden"]
    with pytest.raises(InvariantError, match="workspace"):
        ObsidianPlanning(config).list("initiatives")


@pytest.mark.parametrize("name", ["unknown", "..", ".", "../ws/house", "garden/vault", "/tmp"])
def test_workspace_never_leaves_the_base_path_ac2(client, name):
    # spec 009 AC-2
    assert client.get(f"{BASE}/initiatives", params={"workspace": name}).status_code == 404
    with pytest.raises(NotFoundError):
        client.app.state.control_center.planning.create("initiatives", "X", workspace=name)


# --- AC-3, AC-4 create ----------------------------------------------------------------
def test_created_notes_are_the_skills_own_ac3(client, base, tmp_path):
    # spec 009 AC-3: byte-identical to a direct run of the skill.
    tree(client)
    direct = tmp_path / "direct"
    direct.mkdir()
    for name, kind, parent in (("Plan a Garden", "project", None),
                               ("Raised Beds", "epic", "Plan a Garden"),
                               ("Build the First Bed", "story", "Raised Beds"),
                               ("Buy Planks", "task", "Build the First Bed")):
        subprocess.run([str(DEFAULT_SKILL_PATH / "scripts" / "project-management.sh"), name,
                        "--kind", kind, *(["--parent", parent] if parent else []),
                        "--vault", str(direct), "--notes-dir", NOTES],
                       check=True, capture_output=True)
    assert files(base / "garden") == files(direct)


def test_create_each_kind_ac4(client):
    # spec 009 AC-4
    ini = post(client, "/initiatives", {"title": "Plan a Garden"})
    assert (ini["id"], ini["portfolioId"], ini["source"]) == ("Plan a Garden", "garden", "obsidian")
    epic = post(client, "/obsidian/epics", {"initiativeId": ini["id"], "title": "Raised Beds"})
    assert epic["initiativeId"] == ini["id"]
    story = post(client, "/stories", {"epicId": epic["id"], "title": "Build: the First Bed?"})
    assert (story["id"], story["epicId"]) == ("Build the First Bed", epic["id"])
    direct = post(client, "/stories", {"epicId": ini["id"], "title": "Pick a Site", "priority": 1})
    assert direct["epicId"] == ini["id"]
    task = post(client, "/obsidian/tasks", {"storyId": story["id"], "name": "Buy Planks"})
    assert (task["storyId"], task["name"]) == (story["id"], "Buy Planks")


def test_a_title_is_never_an_option_ac4(client, base):
    # spec 009 AC-4
    post(client, "/initiatives", {"title": "Keep"})
    (base / "garden" / NOTES / "Keep.md").write_text("---\nKind: project\n---\nmine\n")
    assert post(client, "/initiatives", {"title": "--force"})["id"] == "--force"
    assert "mine" in (base / "garden" / NOTES / "Keep.md").read_text()


# --- AC-5 retrieve ------------------------------------------------------------------------
def test_retrieve_each_kind_ac5(client, base):
    # spec 009 AC-5
    tree(client)
    note(base, "Fix the Gate", Kind="bug", Parent='"[[Plan a Garden]]"')
    note(base, ".trash/Gone", Kind="project")
    note(base, "Someday", Kind="idea")

    def ids(collection, **params):
        r = client.get(f"{BASE}/obsidian/{collection}", params=params)
        assert r.status_code == 200, r.text
        return [i["id"] for i in r.json()]

    assert ids("initiatives") == ["Plan a Garden"]
    assert ids("epics", parentId="Plan a Garden") == ["Raised Beds"]
    assert ids("stories") == ["Build the First Bed", "Fix the Gate"]
    assert ids("stories", parentId="Raised Beds") == ["Build the First Bed"]
    assert ids("tasks", parentId="nothing") == []
    task = client.get(f"{BASE}/obsidian/tasks/Buy Planks").json()
    assert (task["name"], task["storyId"]) == ("Buy Planks", "Build the First Bed")
    assert [t["id"] for t in client.get(f"{BASE}/stories/Build the First Bed/tasks").json()] == [
        "Buy Planks"]
    summary = client.get(f"{BASE}/initiatives").json()[0]
    assert (summary["storyCount"], [e["id"] for e in summary["epics"]]) == (2, ["Raised Beds"])
    assert client.get(f"{BASE}/obsidian/epics/Nope").status_code == 404
    assert client.get(f"{BASE}/obsidian/ideas").status_code == 422


# --- AC-6 not available ----------------------------------------------------------------------
@pytest.mark.parametrize("method, path, body", [
    # a title is the note's name: the skill does not rename
    ("PATCH", "/initiatives/Plan a Garden", {"title": "New"}),
    ("PATCH", "/obsidian/epics/Raised Beds", {"title": "New", "description": "x"}),
    ("PATCH", "/stories/Build the First Bed",
     {"title": "Build the First Bed", "acceptanceCriteria": ["done"]}),
    ("POST", "/initiatives/reorder", {"initiativeIds": ["Plan a Garden"]}),
    ("POST", "/stories/draft", {"initiativeId": "Plan a Garden", "message": "A shed"}),
    ("POST", "/stories/Build the First Bed/start", None),
    ("POST", "/tasks/Buy Planks/start", None),
])
def test_what_the_skill_lacks_is_not_available_ac6(client, base, method, path, body):
    # spec 009 AC-6
    tree(client)
    before = files(base)
    r = client.request(method, BASE + path, json=body)
    assert r.status_code == 501, r.text
    assert r.headers["content-type"] == "application/problem+json"
    assert r.json()["title"] == "Not Available"
    assert r.json()["detail"].startswith("Not available")
    assert files(base) == before


# --- AC-12 modify -----------------------------------------------------------------------------
def test_modify_each_kind_ac12(client, base):
    # spec 009 AC-12
    tree(client)
    sam = {"displayName": "Sam", "accountId": None}
    fields = {"description": 'Say "hi": #1\nnow', "priority": 0, "assignee": sam, "eta": "2027-01-31"}
    for path, body in (
        ("/initiatives/Plan a Garden", {"title": "Plan a Garden", "description": "Food", "assignee": sam}),
        ("/obsidian/epics/Raised Beds", fields),
        ("/stories/Build the First Bed", {"title": "Build the First Bed", "description": "x",
                                          "priority": 2, "assignee": sam}),
        ("/obsidian/tasks/Buy Planks", {"name": "Buy Planks", **fields}),
    ):
        before = files(base)
        r = client.patch(BASE + path, json=body)
        assert r.status_code == 200, r.text
        assert {k: r.json()[k] for k in body} == body
        after = files(base)
        assert [k for k in after if after[k] != before[k]] == [
            f"garden/{NOTES}/{path.rsplit('/', 1)[1]}.md"]
        assert client.patch(BASE + path, json=body).status_code == 200
        assert files(base) == after  # same values: nothing is written
    # omitted = unchanged, null = cleared
    epic = client.patch(f"{BASE}/obsidian/epics/Raised Beds", json={"eta": None, "assignee": None}).json()
    assert (epic["eta"], epic["assignee"], epic["priority"]) == (None, None, 0)
    note(base, "Draft Task", Kind="task", Status="backlog", Parent='"[[Build the First Bed]]"')
    assert client.post(f"{BASE}/tasks/Draft Task/ready").status_code == 204
    assert client.get(f"{BASE}/obsidian/tasks/Draft Task").json()["status"] == "Ready"
    note(base, "A Bug", Kind="bug", Parent='"[[Plan a Garden]]"')
    assert client.patch(f"{BASE}/stories/A Bug", json={"title": "A Bug", "priority": 0}).status_code == 200


def test_modify_refusals_ac12(client, base):
    # spec 009 AC-12
    tree(client)
    before = files(base)
    url = f"{BASE}/obsidian/epics/Raised Beds"
    r = client.patch(url, json={"eta": "2027-02-30"})
    assert r.status_code == 422 and "Due-date must be" in r.json()["detail"]
    assert client.patch(url, json={"priority": 7}).status_code == 422
    assert client.patch(f"{BASE}/obsidian/epics/Nope", json={}).status_code == 404
    assert files(base) == before


# --- AC-14 assignee <-> Owner ----------------------------------------------------------------
@pytest.mark.parametrize("account_id", [None, "account-1"])
def test_assignee_is_the_owner_of_the_note_ac14(client, base, account_id):
    # spec 009 AC-14
    alice = {"displayName": 'Alice "Al" O\'Neil', "accountId": account_id}
    bob = {"displayName": "Bob", "accountId": account_id}

    def owner(name: str) -> str:
        text = (base / "garden" / NOTES / f"{name}.md").read_text(encoding="utf-8")
        return next(line for line in text.splitlines() if line.startswith("Owner:"))

    for create, body, item, required in (
        ("/initiatives", {"title": "Plan a Garden"}, "/initiatives/Plan a Garden",
         {"title": "Plan a Garden", "description": ""}),
        ("/obsidian/epics", {"initiativeId": "Plan a Garden", "title": "Raised Beds"},
         "/obsidian/epics/Raised Beds", {}),
        ("/stories", {"epicId": "Raised Beds", "title": "Build the First Bed"},
         "/stories/Build the First Bed", {"title": "Build the First Bed"}),
        ("/obsidian/tasks", {"storyId": "Build the First Bed", "name": "Buy Planks"},
         "/obsidian/tasks/Buy Planks", {}),
    ):
        name = item.rsplit("/", 1)[1]
        made = post(client, create, {**body, "assignee": alice})
        assert made["assignee"] == {**alice, "accountId": None}  # the id is not kept
        assert owner(name) == 'Owner: "Alice \\"Al\\" O\'Neil"'

        def patch(assignee):
            r = client.patch(BASE + item, json={**required, "assignee": assignee})
            assert r.status_code == 200, r.text
            return r.json()["assignee"]

        before = files(base)
        assert patch(alice) == {**alice, "accountId": None}
        assert files(base) == before  # same name: nothing is written
        assert patch(bob) == {**bob, "accountId": None}
        assert owner(name) == 'Owner: "Bob"'
        assert patch(None) is None
        assert owner(name) == 'Owner: ""'


def test_a_linked_owner_is_kept_ac14(client, base):
    # spec 009 AC-14: a link to a person's note is the same name, so it is not rewritten.
    note(base, "Raised Beds", Kind="epic", Owner='"[[people/Alice]]"')
    before = files(base)
    r = client.patch(f"{BASE}/obsidian/epics/Raised Beds",
                     json={"assignee": {"displayName": "Alice", "accountId": "account-1"}})
    assert r.status_code == 200 and r.json()["assignee"]["displayName"] == "Alice"
    assert files(base) == before


# --- AC-15 Owner links to the member page ------------------------------------------------------
def test_owner_links_to_the_member_page_ac15(client, base):
    # spec 009 AC-15: page from the wiki, label from the request.
    members = base / "garden" / "vault/wiki/people/members"
    members.mkdir(parents=True)
    for name in ("alice-martin", "bob-ref-garden", "bob-ref-house"):
        (members / f"{name}.md").write_text("---\nCategory: wiki\n---\n", encoding="utf-8")
    alice = {"displayName": "Alice Martin", "accountId": "account-1"}
    read = {"displayName": "Alice Martin", "accountId": None}
    path = base / "garden" / NOTES / "Plan a Garden.md"

    assert post(client, "/initiatives", {"title": "Plan a Garden", "assignee": alice})["assignee"] == read
    assert '\nOwner: "[[alice-martin|Alice Martin]]"\n' in path.read_text(encoding="utf-8")

    def patch(assignee):
        r = client.patch(f"{BASE}/initiatives/Plan a Garden", json={
            "title": "Plan a Garden", "description": "", "assignee": assignee})
        assert r.status_code == 200, r.text
        return r.json()["assignee"], path.read_text(encoding="utf-8")

    before = files(base)
    assert patch(alice)[0] == read
    assert files(base) == before
    seen, text = patch({"displayName": "Bob"})  # two pages match: ambiguous
    assert seen["displayName"] == "Bob" and '\nOwner: "Bob"\n' in text
    seen, text = patch(alice)
    assert seen == read and '\nOwner: "[[alice-martin|Alice Martin]]"\n' in text


# --- AC-13 soft delete ----------------------------------------------------------------------------
def test_soft_delete_flags_the_note_ac13(client, base):
    # spec 009 AC-13
    tree(client)
    note(base, "Kept", Kind="epic", Parent='"[[Plan a Garden]]"', Deleted="false")
    folder = base / "garden" / NOTES
    count = len(files(base))
    assert client.delete(f"{BASE}/obsidian/epics/Raised Beds").status_code == 204
    text = (folder / "Raised Beds.md").read_text()
    assert "\nDeleted: true\n" in text and "# Raised Beds" in text
    board = client.get(f"{BASE}/initiatives/Plan a Garden/board").json()
    assert [e["id"] for e in board["epics"]] == ["Kept"]
    # its Stories are not deleted with it: still on the board
    assert "Deleted" not in (folder / "Build the First Bed.md").read_text()
    assert [c["story"]["id"] for c in board["columns"]["Ready"]] == ["Build the First Bed"]
    # gone for every call, and its name stays taken
    assert client.get(f"{BASE}/obsidian/epics/Raised Beds").status_code == 404
    assert client.delete(f"{BASE}/obsidian/epics/Raised Beds").status_code == 404
    post(client, "/stories", {"epicId": "Raised Beds", "title": "A"}, 404)
    post(client, "/initiatives", {"title": "Raised Beds"}, 409)
    assert client.delete(f"{BASE}/obsidian/tasks/Buy Planks").status_code == 204
    assert client.delete(f"{BASE}/stories/Build the First Bed").status_code == 204
    assert client.get(f"{BASE}/obsidian/tasks").json() == []
    assert client.post(f"{BASE}/initiatives/Plan a Garden/delete").json() == []
    assert len(files(base)) == count
    # removing the property restores the item
    (folder / "Raised Beds.md").write_text(text.replace("Deleted: true\n", ""))
    assert client.get(f"{BASE}/obsidian/epics/Raised Beds").status_code == 200


def test_unrelated_binary_file_does_not_block_a_child_ac4(client, base):
    # spec 009 AC-4: only notes are read, not every .md of the workspace.
    post(client, "/initiatives", {"title": "Plan a Garden"})
    (base / "garden" / ".DS_Store.md").write_bytes(b"\x80\x00")
    (base / "garden" / "raw.md").write_bytes(b"\x80\x00")
    post(client, "/obsidian/epics", {"initiativeId": "Plan a Garden", "title": "Raised Beds"})


# --- AC-7 unrecordable fields --------------------------------------------------------------------
def test_unrecordable_fields_are_named_ac7(client, base):
    # spec 009 AC-7
    tree(client)
    before = files(base)
    cases = [
        ("/initiatives", {"title": "A", "description": "why"}, ["description"]),
        ("/stories", {"epicId": "Raised Beds", "title": "A", "priority": 0,
                      "acceptanceCriteria": ["done"]},
         ["priority", "acceptance_criteria"]),
        ("/obsidian/epics", {"initiativeId": "Plan a Garden", "title": "A",
                             "eta": "2027-01-01"}, ["eta"]),
        ("/obsidian/tasks", {"storyId": "Build the First Bed", "name": "A", "priority": 0},
         ["priority"]),
    ]
    for path, body, names in cases:
        detail = post(client, path, body, code=501)["detail"]
        assert all(n in detail for n in names), detail
    assert files(base) == before


# --- AC-8 mapping -------------------------------------------------------------------------------------
def test_fields_status_and_column_follow_the_dictionary_ac8(client, base):
    # spec 009 AC-8
    note(base, "Plan a Garden", Kind="project", Owner="Sam", Due_date="ignored",
         Description='"Grow food"', Created="2026-12-01", Last_Updated="2026-12-20")
    note(base, "sub/Raised Beds", Kind="epic", Parent='"[[projects/Plan a Garden|Garden]]"')
    text = (base / "garden" / NOTES / "sub/Raised Beds.md")
    text.write_text(text.read_text().replace("Kind", "Due-date: 2027-01-31\nPriority: high\nKind"))
    expected = {"backlog": ("Draft", "Todo"), "someday": ("Draft", "Todo"),
                "unstarted": ("Ready", "Ready"), "in progress": ("Ready", "Running"),
                "blocked": ("Ready", "Blocked"), "completed": ("Ready", "Completed")}
    for status in expected:
        note(base, f"S {status}", Kind="story", Status=status, Priority="low",
             Parent='"[[Raised Beds]]"')
    board = client.get(f"{BASE}/initiatives/Plan a Garden/board").json()
    seen = {c["story"]["id"][2:]: (c["story"]["status"], column)
            for column, cards in board["columns"].items() for c in cards}
    assert seen == expected
    ini = board["initiative"]
    assert (ini["description"], ini["assignee"]["displayName"]) == ("Grow food", "Sam")
    assert (ini["createdAt"], ini["updatedAt"]) == ("2026-12-01", "2026-12-20")
    epic = board["epics"][0]
    assert (epic["eta"], epic["priority"], epic["initiativeId"]) == (
        "2027-01-31", 0, "Plan a Garden")
    story = client.get(f"{BASE}/obsidian/stories/S blocked").json()
    assert (story["priority"], story["eta"], story["assignee"]) == (2, None, None)


# --- AC-9 interface --------------------------------------------------------------------------------------
def test_core_interface_is_unchanged_ac9(client):
    # spec 009 AC-9
    core = create_core_app().openapi()
    extended = client.app.openapi()
    assert {p: extended["paths"].get(p) for p in core["paths"]} == core["paths"]
    added = set(extended["paths"]) - set(core["paths"])
    assert added and all(p.startswith(f"{BASE}/obsidian/") for p in added)


# --- AC-10 errors ---------------------------------------------------------------------------------------------
def test_errors_keep_their_cause_ac10(client, base):
    # spec 009 AC-10
    tree(client)
    note(base, "sub/Nested", Kind="project")
    before = files(base)
    assert "Nope" in post(client, "/stories", {"epicId": "Nope", "title": "A"}, 404)["detail"]
    for title in ("Plan a Garden", "nested"):
        assert "already exists" in post(client, "/initiatives", {"title": title}, 409)["detail"]
    wrong = post(client, "/obsidian/tasks", {"storyId": "Raised Beds", "name": "A"}, 422)
    assert "needs a parent of kind story" in wrong["detail"]
    for title in ("", "  ", "???", ".hidden", "a\x00b"):
        post(client, "/initiatives", {"title": title}, 422)
    assert files(base) == before


def test_broken_skill_is_an_upstream_failure_ac10(base, tmp_path, monkeypatch):
    # spec 009 AC-10
    broken = tmp_path / "skill"
    shutil.copytree(DEFAULT_SKILL_PATH / "scripts", broken / "scripts")
    (broken / "scripts" / "scaffold_pm.py").write_text("raise SystemExit('no templates')\n")
    monkeypatch.setenv("OBSIDIAN_SKILL_PATH", str(broken))
    with TestClient(create_app()) as c:
        r = c.post(f"{BASE}/initiatives", json={"title": "A"})
        assert r.status_code == 502 and "no templates" in r.json()["detail"]


# --- AC-11 status -----------------------------------------------------------------------------------------------
def test_status_ac11(client):
    # spec 009 AC-11
    assert client.get(f"{BASE}/obsidian/status").json() == {
        "enabled": True, "missing": [], "workspace": "garden", "workspaces": ["garden", "house"],
        "operations": {"create": True, "retrieve": True, "modify": True, "softDelete": True}}
