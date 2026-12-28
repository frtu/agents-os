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
    stem = SKILL_STEM(props.get("Kind", ""), name) if props.get("Kind") else name
    path = base / workspace / NOTES / f"{stem}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + "\n".join(lines) + f"\n---\n\n# {name}\n", encoding="utf-8")


def SKILL_STEM(kind: str, name: str) -> str:
    """The note stem the skill's placement convention gives this item:
    ids are note names, so tests read them through the same mapping."""
    import re
    slug = re.sub(r"\s+", "-", name.lower())
    return {"project": f"initiative-{slug}", "epic": f"epic-{slug}",
            "story": f"story-{slug}", "bug": f"bug-{slug}", "task": f"task-{slug}",
            "idea": slug}[kind]


def files(base: Path) -> dict[str, bytes]:
    return {str(p.relative_to(base)): p.read_bytes() for p in base.rglob("*") if p.is_file()}


def post(client, path: str, body: dict, code: int = 201, **params) -> dict:
    r = client.post(BASE + path, json=body, params=params)
    assert r.status_code == code, r.text
    return r.json()


def tree(client) -> None:
    post(client, "/initiatives", {"title": "Plan a Garden"})
    post(client, "/obsidian/epics", {"initiativeId": GARDEN, "title": "Raised Beds"})
    post(client, "/stories", {"epicId": BEDS, "title": "Build the First Bed"})
    post(client, "/obsidian/tasks", {"storyId": BED, "name": "Buy Planks"})


# ids are the notes' stems (spec 009: id and title = the note's name), so with
# the skill's placement convention they carry the kind prefix.
GARDEN = "initiative-plan-a-garden"
BEDS = "epic-raised-beds"
BED = "story-build-the-first-bed"
PLANKS = "task-buy-planks"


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
    here = post(client, "/initiatives", {"title": "Here"})
    there = post(client, "/initiatives", {"title": "There"}, workspace="house")
    post(client, "/obsidian/epics", {"initiativeId": there["id"], "title": "Roof"},
         workspace="house")
    titles = [s["initiative"]["title"] for s in client.get(f"{BASE}/initiatives").json()]
    assert titles == ["Here"]
    other = client.get(f"{BASE}/initiatives", params={"workspace": "house"}).json()
    assert [(s["initiative"]["title"], s["initiative"]["portfolioId"]) for s in other] == [
        ("There", "house")]
    assert (base / "house" / NOTES / SKILL_STEM("epic", "Roof") / f"{SKILL_STEM('epic', 'Roof')}.md").is_file()


def test_workspace_from_constructor_or_parameter_ac2(base):
    # spec 009 AC-2
    config = ObsidianConfig(workspaces_path=base)
    planning = ObsidianPlanning(config, workspace="house")
    planning.create("initiatives", "In the House")
    planning.create("initiatives", "In the Garden", workspace="garden")
    assert [i.id for i in planning.list("initiatives")] == ["initiative-in-the-house"]
    assert [i.id for i in planning.list("initiatives", workspace="garden")] == [
        "initiative-in-the-garden"]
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
    assert (ini["id"], ini["portfolioId"], ini["source"]) == (GARDEN, "garden", "obsidian")
    epic = post(client, "/obsidian/epics", {"initiativeId": ini["id"], "title": "Raised Beds"})
    assert epic["initiativeId"] == ini["id"]
    story = post(client, "/stories", {"epicId": epic["id"], "title": "Build: the First Bed?"})
    assert (story["id"], story["epicId"]) == (BED, epic["id"])
    direct = post(client, "/stories", {"epicId": ini["id"], "title": "Pick a Site", "priority": "P2"})
    assert direct["epicId"] == ini["id"]
    task = post(client, "/obsidian/tasks", {"storyId": story["id"], "name": "Buy Planks"})
    assert (task["storyId"], task["name"]) == (story["id"], "Buy Planks")


def test_a_title_is_never_an_option_ac4(client, base):
    # spec 009 AC-4
    post(client, "/initiatives", {"title": "Keep"})
    (base / "garden" / NOTES / "initiative-keep.md").write_text("---\nKind: project\n---\nmine\n")
    assert post(client, "/initiatives", {"title": "--force"})["id"] == "initiative-force"
    assert "mine" in (base / "garden" / NOTES / "initiative-keep.md").read_text()


# --- AC-5 retrieve ------------------------------------------------------------------------
def test_retrieve_each_kind_ac5(client, base):
    # spec 009 AC-5
    tree(client)
    note(base, "Fix the Gate", Kind="bug", Parent=f'"[[{GARDEN}]]"')
    note(base, "Someday", Kind="idea")

    def ids(collection, **params):
        r = client.get(f"{BASE}/obsidian/{collection}", params=params)
        assert r.status_code == 200, r.text
        return [i["id"] for i in r.json()]

    assert ids("initiatives") == [GARDEN]
    assert ids("epics", parentId=GARDEN) == [BEDS]
    assert ids("stories") == [SKILL_STEM("bug", "Fix the Gate"), BED]
    assert ids("stories", parentId=BEDS) == [BED]
    assert ids("tasks", parentId="nothing") == []
    task = client.get(f"{BASE}/obsidian/tasks/{PLANKS}").json()
    assert (task["name"], task["storyId"]) == ("Buy Planks", BED)
    assert [t["id"] for t in client.get(f"{BASE}/stories/{BED}/tasks").json()] == [PLANKS]
    summary = client.get(f"{BASE}/initiatives").json()[0]
    assert (summary["storyCount"], [e["id"] for e in summary["epics"]]) == (2, [BEDS])
    assert client.get(f"{BASE}/obsidian/epics/Nope").status_code == 404
    assert client.get(f"{BASE}/obsidian/ideas").status_code == 422


# --- AC-6 not available ----------------------------------------------------------------------
@pytest.mark.parametrize("method, path, body", [
    ("PATCH", f"/stories/{BED}",
     {"title": "Build the First Bed", "acceptanceCriteria": ["done"]}),
    ("POST", "/initiatives/reorder", {"initiativeIds": [GARDEN]}),
    ("POST", "/stories/draft", {"initiativeId": GARDEN, "message": "A shed"}),
    ("POST", f"/stories/{BED}/start", None),
    ("POST", f"/tasks/{PLANKS}/start", None),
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
    fields = {"description": 'Say "hi": #1\nnow', "priority": "P0", "assignee": sam, "eta": "2027-01-31"}
    for path, body, stems in (
        (f"/initiatives/{GARDEN}", {"title": "A Garden", "description": "Food", "assignee": sam},
         [f"{GARDEN}/{GARDEN}"]),
        (f"/obsidian/epics/{BEDS}", fields, [f"{BEDS}/{BEDS}"]),
        (f"/stories/{BED}", {"title": "First Bed", "description": "x", "priority": "P4", "assignee": sam},
         [f"{BEDS}/{BED}"]),
        (f"/obsidian/tasks/{PLANKS}", {"name": "Planks", **fields}, [f"{BEDS}/{PLANKS}"]),
    ):
        before = files(base)
        r = client.patch(BASE + path, json=body)
        assert r.status_code == 200, r.text
        assert {k: r.json()[k] for k in body} == body
        after = files(base)
        own = {f"garden/{NOTES}/{stem}.md" for stem in stems}
        changed = {k for k in after if after[k] != before[k]}
        assert own <= changed
        for k in changed - own:  # only the label of a link to it (spec 012 FR-14)
            lines = zip(before[k].splitlines(), after[k].splitlines(), strict=True)
            for old, new in ((a, b) for a, b in lines if a != b):
                assert {"title", "name"} & set(body) and new.startswith((b"Parent:", b"Project:"))
                assert old.split(b"|")[0] == new.split(b"|")[0]
        assert client.patch(BASE + path, json=body).status_code == 200
        assert files(base) == after  # same values: nothing is written
    # omitted = unchanged, null = cleared
    epic = client.patch(f"{BASE}/obsidian/epics/{BEDS}", json={"eta": None, "assignee": None}).json()
    assert (epic["eta"], epic["assignee"], epic["priority"]) == (None, None, "P0")
    note(base, "Draft Task", Kind="task", Status="0-Idea", Parent=f'"[[{BED}]]"')
    draft = SKILL_STEM("task", "Draft Task")
    assert client.post(f"{BASE}/tasks/{draft}/ready").status_code == 204
    assert client.get(f"{BASE}/obsidian/tasks/{draft}").json()["status"] == "Ready"
    note(base, "A Bug", Kind="bug", Parent=f'"[[{GARDEN}]]"')
    bug = SKILL_STEM("bug", "A Bug")
    assert client.patch(f"{BASE}/stories/{bug}", json={"title": bug, "priority": "P1"}).status_code == 200


def test_names_and_link_labels_follow_the_wiki_spec012_ac14(client, base):
    # spec 012 AC-14
    title = "(Example) Été: Q1 & Q2"
    top = post(client, "/initiatives", {"title": title})
    assert (top["id"], top["title"]) == ("initiative-example-ete-q1-q2", title)
    epic = post(client, "/obsidian/epics", {"initiativeId": top["id"], "title": "Beds [new]"})
    assert (epic["id"], epic["initiativeId"]) == ("epic-beds-new", top["id"])
    story = post(client, "/stories", {"epicId": epic["id"], "title": "Dig"})
    path = base / "garden" / NOTES / "epic-beds-new" / "story-dig.md"
    text = path.read_text(encoding="utf-8")
    assert '\nParent: "[[epic-beds-new|Beds (new)]]"\n' in text
    assert f'\nProject: "[[initiative-example-ete-q1-q2|{title}]]"\n' in text
    assert "[[{" not in text
    client.patch(f"{BASE}/obsidian/epics/{epic['id']}", json={"title": "Raised"})
    assert '\nParent: "[[epic-beds-new|Raised]]"\n' in path.read_text(encoding="utf-8")
    assert client.get(f"{BASE}/obsidian/stories/{story['id']}").json()["epicId"] == epic["id"]
    assert client.post(f"{BASE}/initiatives", json={"title": "(!)"}).status_code == 422


def test_a_title_is_the_heading_not_the_id_spec012_ac8(client, base):
    # spec 012 AC-8
    tree(client)
    body = {"title": "Vegetables", "description": ""}
    renamed = client.patch(f"{BASE}/initiatives/{GARDEN}", json=body).json()
    assert (renamed["id"], renamed["title"]) == (GARDEN, "Vegetables")
    before = files(base)
    client.patch(f"{BASE}/initiatives/{GARDEN}", json={**body, "title": GARDEN}).raise_for_status()
    assert files(base) == before  # a client that still sends the id renames nothing


def test_modify_refusals_ac12(client, base):
    # spec 009 AC-12
    tree(client)
    before = files(base)
    url = f"{BASE}/obsidian/epics/{BEDS}"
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

    def owner(path: str) -> str:
        text = (base / "garden" / NOTES / f"{path}.md").read_text(encoding="utf-8")
        return next(line for line in text.splitlines() if line.startswith("Owner:"))

    for create, body, item, patch_path, required in (
        ("/initiatives", {"title": "Plan a Garden"}, f"{GARDEN}/{GARDEN}",
         f"/initiatives/{GARDEN}", {"title": GARDEN, "description": ""}),
        ("/obsidian/epics", {"initiativeId": GARDEN, "title": "Raised Beds"},
         f"{BEDS}/{BEDS}", f"/obsidian/epics/{BEDS}", {}),
        ("/stories", {"epicId": BEDS, "title": "Build the First Bed"},
         f"{BEDS}/{BED}", f"/stories/{BED}", {"title": BED}),
        ("/obsidian/tasks", {"storyId": BED, "name": "Buy Planks"},
         f"{BEDS}/{PLANKS}", f"/obsidian/tasks/{PLANKS}", {}),
    ):
        made = post(client, create, {**body, "assignee": alice})
        assert made["assignee"] == {**alice, "accountId": None}  # the id is not kept
        assert owner(item) == 'Owner: "Alice \\"Al\\" O\'Neil"'

        def patch(assignee, patch_path=patch_path, required=required):
            r = client.patch(BASE + patch_path, json={**required, "assignee": assignee})
            assert r.status_code == 200, r.text
            return r.json()["assignee"]

        before = files(base)
        assert patch(alice) == {**alice, "accountId": None}
        assert files(base) == before  # same name: nothing is written
        assert patch(bob) == {**bob, "accountId": None}
        assert owner(item) == 'Owner: "Bob"'
        assert patch(None) is None
        assert owner(item) == 'Owner: ""'


def test_a_linked_owner_is_kept_ac14(client, base):
    # spec 009 AC-14: a link to a person's note is the same name, so it is not rewritten.
    note(base, "Raised Beds", Kind="epic", Owner='"[[people/Alice]]"')
    before = files(base)
    r = client.patch(f"{BASE}/obsidian/epics/{BEDS}",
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
    path = base / "garden" / NOTES / GARDEN / f"{GARDEN}.md"

    assert post(client, "/initiatives", {"title": "Plan a Garden", "assignee": alice})["assignee"] == read
    assert '\nOwner: "[[alice-martin|Alice Martin]]"\n' in path.read_text(encoding="utf-8")

    def patch(assignee):
        r = client.patch(f"{BASE}/initiatives/{GARDEN}", json={
            "title": GARDEN, "description": "", "assignee": assignee})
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
    note(base, "Kept", Kind="epic", Parent=f'"[[{GARDEN}]]"', Deleted="false")
    folder = base / "garden" / NOTES
    count = len(files(base))
    assert client.delete(f"{BASE}/obsidian/epics/{BEDS}").status_code == 204
    text = (folder / BEDS / f"{BEDS}.md").read_text()
    assert "\nDeleted: true\n" in text and "# Raised Beds" in text
    board = client.get(f"{BASE}/initiatives/{GARDEN}/board").json()
    assert [e["id"] for e in board["epics"]] == [SKILL_STEM("epic", "Kept")]
    # its Stories are not deleted with it: still on the board
    assert "Deleted" not in (folder / BEDS / f"{BED}.md").read_text()
    assert [c["story"]["id"] for c in board["columns"]["Ready"]] == [BED]
    # gone for every call, and its name stays taken
    assert client.get(f"{BASE}/obsidian/epics/{BEDS}").status_code == 404
    assert client.delete(f"{BASE}/obsidian/epics/{BEDS}").status_code == 404
    post(client, "/stories", {"epicId": BEDS, "title": "A"}, 404)
    # the deleted epic's name stays taken; an initiative of the same title is a
    # different stem under the placement convention, so it is free
    post(client, "/obsidian/epics", {"initiativeId": GARDEN, "title": "Raised Beds"}, 409)
    post(client, "/initiatives", {"title": "Raised Beds"}, 201)
    assert client.delete(f"{BASE}/obsidian/tasks/{PLANKS}").status_code == 204
    assert client.delete(f"{BASE}/stories/{BED}").status_code == 204
    assert client.get(f"{BASE}/obsidian/tasks").json() == []
    assert client.post(f"{BASE}/initiatives/{GARDEN}/delete").json() == [
        client.get(f"{BASE}/initiatives").json()[0]]  # only the raised-beds one is left
    assert len(files(base)) == count + 1  # plus the raised-beds initiative
    # removing the property restores the item
    (folder / BEDS / f"{BEDS}.md").write_text(text.replace("Deleted: true\n", ""))
    assert client.get(f"{BASE}/obsidian/epics/{BEDS}").status_code == 200


def test_unrelated_binary_file_does_not_block_a_child_ac4(client, base):
    # spec 009 AC-4: only notes are read, not every .md of the workspace.
    post(client, "/initiatives", {"title": "Plan a Garden"})
    (base / "garden" / ".DS_Store.md").write_bytes(b"\x80\x00")
    (base / "garden" / "raw.md").write_bytes(b"\x80\x00")
    post(client, "/obsidian/epics", {"initiativeId": GARDEN, "title": "Raised Beds"})


# --- AC-7 unrecordable fields --------------------------------------------------------------------
def test_unrecordable_fields_are_named_ac7(client, base):
    # spec 009 AC-7
    tree(client)
    before = files(base)
    detail = post(client, "/stories", {"epicId": BEDS, "title": "A", "priority": "P1",
                                       "acceptanceCriteria": ["done"]}, code=501)["detail"]
    assert "acceptance_criteria" in detail and "priority" not in detail
    assert files(base) == before


def test_a_note_is_created_complete_spec012_ac8(client, base):
    # spec 012 AC-8
    tree(client)
    full = {"description": "Say \"hi\"\n- twice", "priority": "P0", "eta": "2027-01-31",
            "assignee": {"displayName": "Sam", "accountId": None}, "products": ["Seeds"]}
    epic = post(client, "/obsidian/epics", {"initiativeId": GARDEN, "title": "Paths: and gates?", **full})
    assert (epic["id"], epic["title"]) == ("epic-paths-and-gates", "Paths: and gates?")
    assert {k: epic[k] for k in full} == full
    assert post(client, "/initiatives", {"title": "A", "description": "why"})["description"] == "why"
    r = client.post(f"{BASE}/obsidian/tasks", json={"storyId": BED, "name": "X", "eta": "soon"})
    assert r.status_code == 422


def test_children_are_filed_with_their_epic_spec012_ac9(client, base):
    # spec 012 AC-9: the Epic's note lies in the notes folder itself.
    post(client, "/initiatives", {"title": "Plan a Garden"})
    note(base, "Raised Beds", Kind="epic", Parent=f'"[[{GARDEN}]]"')
    post(client, "/stories", {"epicId": BEDS, "title": "Build the First Bed"})
    post(client, "/obsidian/tasks", {"storyId": BED, "name": "Buy Planks"})
    root = base / "garden" / NOTES
    assert sorted(p.name for p in (root / BEDS).iterdir()) == [f"{BED}.md", f"{PLANKS}.md"]
    assert [p.name for p in root.glob("*.md")] == [f"{BEDS}.md"]


# --- AC-8 mapping -------------------------------------------------------------------------------------
def test_fields_status_and_column_follow_the_dictionary_ac8(client, base):
    # spec 009 AC-8
    note(base, "Plan a Garden", Kind="project", Owner="Sam", Due_date="ignored",
         Description='"Grow food"', Created="2026-12-01", Last_Updated="2026-12-20")
    # an epic note in a hand-made subfolder (the convention says epic-*, but any
    # folder works: the bases and the reads are property-scoped, not path-scoped)
    epic_file = (base / "garden" / NOTES / "hand-made" / f"{BEDS}.md")
    epic_file.parent.mkdir(parents=True, exist_ok=True)
    epic_file.write_text("---\nKind: epic\n"
                         f"Parent: \"[[projects/{GARDEN}|Garden]]\"\n"
                         "Due-date: 2027-01-31\nPriority: high\n---\n\n# body\n",
                         encoding="utf-8")
    # spec 012 AC-3: older labels, then the numbered ones
    expected = {"backlog": ("Ready", "Ready"), "someday": ("Draft", "Todo"),
                "unstarted": ("Ready", "Ready"), "in progress": ("Ready", "Running"),
                "blocked": ("Ready", "Blocked"), "completed": ("Ready", "Completed"),
                "0-idea": ("Draft", "Todo"), "1-not started": ("Ready", "Ready"),
                "2-blocked": ("Ready", "Blocked"), "3-in progress": ("Ready", "Running"),
                "4-staging for test": ("Ready", "Running"), "5-done": ("Ready", "Running"),
                "6-paused": ("Ready", "Blocked"), "7-to be reviewed": ("Ready", "Blocked"),
                "8-release to prod": ("Ready", "Running"), "9-approved": ("Ready", "Completed")}
    for status in expected:
        note(base, f"S {status}", Kind="story", Status=status, Priority="low",
             Parent=f'"[[{BEDS}]]"')
    board = client.get(f"{BASE}/initiatives/{GARDEN}/board").json()
    seen = {c["story"]["id"].removeprefix("story-s-").replace("-", " "):
            (c["story"]["status"], column)
            for column, cards in board["columns"].items() for c in cards}
    assert seen == {k.replace("-", " "): v for k, v in expected.items()}
    ini = board["initiative"]
    assert (ini["description"], ini["assignee"]["displayName"]) == ("Grow food", "Sam")
    assert (ini["createdAt"], ini["updatedAt"]) == ("2026-12-01", "2026-12-20")
    epic = board["epics"][0]
    assert (epic["eta"], epic["priority"], epic["initiativeId"]) == (
        "2027-01-31", "P1", GARDEN)
    story = client.get(f"{BASE}/obsidian/stories/{SKILL_STEM('story', 'S blocked')}").json()
    assert (story["priority"], story["eta"], story["assignee"]) == ("P3", None, None)


def test_story_list_reads_the_named_workspace_spec010_ac3(client):
    # spec 010 AC-3
    tree(client)
    columns = client.get(f"{BASE}/initiatives/{GARDEN}/board").json()["columns"]
    cards = [c for cs in columns.values() for c in cs]
    assert cards and client.get(f"{BASE}/stories").json() == cards
    assert client.get(f"{BASE}/stories", params={"initiative": GARDEN}).json() == cards
    assert client.get(f"{BASE}/stories", params={"workspace": "house"}).json() == []


def test_products_live_in_the_note_spec011_ac7(client, base):
    # spec 011 AC-7
    def text(stem):
        return next(base.rglob(f"{stem}.md")).read_text(encoding="utf-8")

    ini = post(client, "/initiatives", {"title": "Plan a Garden", "products": ["Seeds", "A, B"]})
    assert ini["products"] == ["Seeds", "A, B"]
    assert 'Product: ["Seeds", "A, B"]\n' in text(GARDEN)
    epic = post(client, "/obsidian/epics", {"initiativeId": GARDEN, "title": "Raised Beds"})
    assert epic["products"] == ["Seeds", "A, B"]  # its parent's
    story = post(client, "/stories", {"epicId": BEDS, "title": "Build the First Bed",
                                      "products": ["Paths"]})
    assert story["products"] == ["Paths"]
    url = f"{BASE}/stories/{BED}"
    r = client.patch(url, json={"title": BED, "products": ["house", "Tools"]}).json()
    assert r["products"] == ["house", "Tools"] and 'Product: ["house", "Tools"]\n' in text(BED)
    before = files(base)
    client.patch(url, json={"title": BED, "products": ["house", "Tools"]}).raise_for_status()
    assert files(base) == before  # the same products write nothing

    def stories(**params):
        return [c["story"]["id"] for c in client.get(f"{BASE}/stories", params=params).json()]

    assert stories(workspace="tools") == [BED]
    assert stories(workspace="house") == []  # the folder wins over the product
    assert stories(workspace="seeds") == []
    listed = client.get(f"{BASE}/obsidian/epics", params={"workspace": "seeds"}).json()
    assert [e["id"] for e in listed] == [BEDS]
    made = post(client, "/obsidian/tasks", {"storyId": BED, "name": "Saw"}, workspace="tools")
    assert made["products"] == ["tools"]
    names = client.get(f"{BASE}/workspaces").json()
    assert [n["name"] for n in names if n["type"] == "folder"] == ["garden", "house"]
    assert {"name": "Seeds", "type": "product"} in names
    assert client.patch(url, json={"title": BED, "products": None}).json()["products"] == []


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
    note(base, "Nested", Kind="project")  # a note of another kind-shape: same plain stem
    before = files(base)
    assert "Nope" in post(client, "/stories", {"epicId": "Nope", "title": "A"}, 404)["detail"]
    for title in ("Plan a Garden", "Nested"):
        assert "already exists" in post(client, "/initiatives", {"title": title}, 409)["detail"]
    wrong = post(client, "/obsidian/tasks", {"storyId": BEDS, "name": "A"}, 422)
    assert "needs a parent of kind story" in wrong["detail"]
    for title in ("", "  ", "???", "a\x00b"):
        post(client, "/initiatives", {"title": title}, 422)
    assert files(base) == before


def test_broken_skill_is_an_upstream_failure_ac10(base, tmp_path, monkeypatch):
    # spec 009 AC-10
    broken = tmp_path / "skill"
    shutil.copytree(DEFAULT_SKILL_PATH / "scripts", broken / "scripts")
    shutil.copytree(DEFAULT_SKILL_PATH / "config", broken / "config")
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
