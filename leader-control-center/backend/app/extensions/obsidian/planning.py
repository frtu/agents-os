"""Planning items kept as notes in one workspace (spec 009). Maps the skill's
notes to the core models by its dictionary (FR-8). The workspace is given at
construction or per call; the call wins (FR-2)."""
from __future__ import annotations

import re

from app.application.errors import ConflictError, InvariantError, NotFoundError
from app.domain.board import COLUMN_OF, planning_status
from app.domain.enums import BoardColumn, PlanningMode, PlanningPriority, Progress
from app.domain.models import DEFAULT_PRIORITY, KEEP, Assignee, Epic, ExternalLink, Initiative, Story, Task
from app.extensions.obsidian.config import ObsidianConfig
from app.extensions.obsidian.skill import NotAvailableError, ProjectManagementSkill
from app.infra.store import clean_products

SOURCE = "obsidian"
# spec 012 FR-3: the skill's Status codes. Its labels are its own business.
_PROGRESS = {
    "idea": Progress.IDEA, "not-started": Progress.NOT_STARTED, "blocked": Progress.BLOCKED,
    "in-progress": Progress.IN_PROGRESS, "staging": Progress.STAGING,
    "dev-done": Progress.DEV_DONE, "paused": Progress.PAUSED, "review": Progress.IN_REVIEW,
    "release": Progress.RELEASING, "approved": Progress.APPROVED,
}
_STATUS = {progress: code for code, progress in _PROGRESS.items()}
_KINDS = {"initiatives": ("project",), "epics": ("epic",),
          "stories": ("story", "bug"), "tasks": ("task",)}
_SINGULAR = {"initiatives": "Initiative", "epics": "Epic", "stories": "Story", "tasks": "Task"}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# A tracker link to one Jira issue (spec 010 FR-9).
_JIRA_ISSUE = re.compile(r"^https?://\S+/browse/([A-Z][A-Z0-9_]+-[0-9]+)/?$")
# ... or, for an Initiative, to its Jira project (spec 012 FR-7).
_JIRA_PROJECT = re.compile(r"^https?://\S+/browse/([A-Z][A-Z0-9_]+)/?$")

Note = dict  # name, deleted, and the skill's properties as text
Item = Initiative | Epic | Story | Task


def _target(value: str) -> str:
    """A link may hold a path (`folder/Note`): the note's name is its last part."""
    return value.rsplit("/", 1)[-1].removesuffix(".md")


def _owner(assignee: Assignee | None) -> str:
    """spec 009 FR-14: `Owner` is the display name; a note keeps no account id."""
    return assignee.display_name.strip() if assignee else ""


def _parent(note: Note) -> str:
    return _target(note["Parent"] or note["Project"])


def _recorded(fields: dict) -> dict[str, str]:
    """Takes out of `fields` the values a note has a property for, as the skill sets them."""
    values = {}
    for field, key in (("description", "Description"), ("eta", "Due-date"),
                       ("sprint", "Sprint")):  # spec 013 FR-11
        if field in fields:
            values[key] = fields.pop(field) or ""
    if "priority" in fields:
        values["Priority"] = (fields.pop("priority") or "").lower()
    if "progress" in fields:
        values["Status"] = _STATUS.get(fields.pop("progress"), "")
    return values


class ObsidianPlanning:
    def __init__(self, config: ObsidianConfig, skill: ProjectManagementSkill | None = None,
                 workspace: str | None = None) -> None:
        self.config = config
        self.skill = skill or ProjectManagementSkill(config)
        self.workspace = workspace or config.workspace or None

    # -- retrieve (FR-5) ------------------------------------------------------------
    def list(self, collection: str, parent_id: str | None = None,
             workspace: str | None = None) -> list[Item]:
        return [item for item, _ in self._read(collection, parent_id, workspace)]

    def entries(self, collection: str) -> list[tuple[Item, BoardColumn]]:
        """Items with the board column of their status."""
        return [(item, self._column(note)) for item, note in self._read(collection)]

    def records(self, collection: str) -> list[tuple[Item, str, bool]]:
        """(item, kind, deleted) of every note, deleted ones included (spec 012 FR-7)."""
        return [(item, note["Kind"], note["deleted"])
                for item, note in self._read(collection, deleted=True)]

    def family(self, initiative_id: str) -> set[str]:
        """The Initiative and its Epics, deleted ones included: Stories of a
        deleted Epic stay on the board (FR-13)."""
        epics = self._read("epics", initiative_id, deleted=True)
        return {initiative_id, *(epic.id for epic, _ in epics)}

    def _read(self, collection: str, parent_id: str | None = None, workspace: str | None = None,
              deleted: bool = False) -> list[tuple[Item, Note]]:
        if collection not in _KINDS:
            raise InvariantError(f"Unknown collection {collection!r}: one of {', '.join(_KINDS)}")
        name = workspace or self.workspace
        notes = [n for n in self.skill.read(self.config.workspace_dir(name))
                 if n["Kind"] in _KINDS[collection] and (deleted or not n["deleted"])
                 and (parent_id is None or _parent(n) == parent_id)]
        return [(self._item(collection, name, note, order), note)
                for order, note in enumerate(notes)]

    def get(self, collection: str, item_id: str, workspace: str | None = None) -> Item:
        return self._find(collection, item_id, workspace)[0]

    def _find(self, collection: str, item_id: str, workspace: str | None) -> tuple[Item, Note]:
        found = [e for e in self._read(collection, workspace=workspace) if e[0].id == item_id]
        if not found:
            raise NotFoundError(f"{_SINGULAR[collection]} not found: {item_id}")
        if len(found) > 1:
            raise ConflictError(f"{len(found)} notes are named {item_id!r}: rename one")
        return found[0]

    # -- create (FR-4, FR-7) ----------------------------------------------------------
    def create(self, collection: str, title: str, parent_id: str = "",
               workspace: str | None = None, name: str = "", link: str = "",
               kind: str = "", **fields) -> Item:
        """`fields`: whatever else the request carries. A value the note has no property
        for is refused, not dropped. `name`: the note's, when not made from the title;
        `link`: to its issue. A priority of None leaves the skill's default, '' none."""
        folder = self.config.workspace_dir(workspace or self.workspace)
        owner = _owner(fields.pop("assignee", None))
        products = clean_products(fields.pop("products", None))
        for field in ("priority", "progress"):
            if fields.get(field, "") is None:
                fields.pop(field)
        values = {**_recorded(fields), **({"Ref link": link} if link else {})}
        values = {k: v for k, v in values.items() if v or k == "Priority"}
        unsupported = sorted(k for k, v in fields.items() if v not in (None, "", [], {}))
        if unsupported:
            raise NotAvailableError(f"cannot record {', '.join(unsupported)} when creating a note")
        notes = self.skill.read(folder)
        if collection != "initiatives" and parent_id not in {
                n["name"] for n in notes if not n["deleted"]}:
            raise NotFoundError(f"Parent not found: {parent_id}")
        name = self.skill.create(folder, kind or _KINDS[collection][0], name or title, parent_id,
                                 {n["name"] for n in notes},  # a deleted note keeps its name
                                 owner, products, title, values)
        return self.get(collection, name, workspace)

    # -- modify (FR-12) -----------------------------------------------------------------
    def modify(self, collection: str, item_id: str, title=KEEP,
               workspace: str | None = None, **fields) -> Item:
        """Change the fields that differ from the note; KEEP = unchanged. A field
        the skill cannot change is refused before anything is written."""
        item, note = self._find(collection, item_id, workspace)
        changes: dict[str, str | list[str]] = {}
        unsupported = []
        if title is not KEEP and title not in (item.title if hasattr(item, "title") else item.name, item_id):
            changes["Title"] = title or ""  # the heading; the note keeps its name and id
        for field, value in fields.items():
            if value is KEEP or value == getattr(item, field, None):
                continue
            if field in ("description", "eta", "priority", "progress", "sprint"):
                changes.update(_recorded({field: value}))
            elif field == "assignee":  # FR-14: only the display name counts
                if _owner(value) != _owner(item.assignee):
                    changes["Owner"] = _owner(value)
            elif field == "products":  # spec 009 FR-16
                if clean_products(value) != item.products:
                    changes["Product"] = clean_products(value)
            elif value not in (None, "", [], {}):
                unsupported.append(field)
        if unsupported:
            raise NotAvailableError(f"cannot modify {', '.join(unsupported)}")
        if changes:
            self._change(note, workspace, changes)
        return self.get(collection, item_id, workspace)

    def set_link(self, collection: str, item_id: str, url: str) -> None:
        """spec 012 FR-12: `Ref link`, the only thing that changes."""
        _, note = self._find(collection, item_id, None)
        self._change(note, None, {"Ref link": url})

    def mark_ready(self, collection: str, item_id: str, workspace: str | None = None) -> None:
        """Draft → Ready: an idea, or a note without a status, becomes wanted work."""
        _, note = self._find(collection, item_id, workspace)
        if self._column(note) == BoardColumn.TODO:
            self._change(note, workspace, {"Status": _STATUS[Progress.NOT_STARTED]})

    def _change(self, note: Note, workspace: str | None, changes: dict[str, str | list[str]]) -> None:
        self.skill.modify(self.config.workspace_dir(workspace or self.workspace),
                          note["Kind"], note["name"], changes)

    # -- soft delete (FR-13) --------------------------------------------------------------
    def soft_delete(self, collection: str, item_id: str, workspace: str | None = None) -> None:
        """Flag the note. Its children are kept, not deleted with it."""
        _, note = self._find(collection, item_id, workspace)
        self.skill.soft_delete(self.config.workspace_dir(workspace or self.workspace),
                               note["Kind"], note["name"])

    # -- mapping (FR-8) -----------------------------------------------------------------
    @staticmethod
    def _column(note: Note) -> BoardColumn:
        progress = _PROGRESS.get(note["Status"])
        return COLUMN_OF[progress] if progress else BoardColumn.TODO

    def _item(self, collection: str, workspace: str, note: Note, order: int) -> Item:
        progress = _PROGRESS.get(note["Status"])
        priority = PlanningPriority(note["Priority"].upper()) if note["Priority"] else None
        issue = (_JIRA_PROJECT if collection == "initiatives" else _JIRA_ISSUE).match(note["Ref link"])
        owner = note["Owner"]  # the label of a link (FR-15)
        common = {
            "id": note["name"], "description": note["Description"], "source": SOURCE,
            "status": planning_status(progress), "progress": progress,
            "assignee": Assignee(display_name=owner) if owner else None,
            "eta": note["Due-date"] if _DATE.match(note["Due-date"]) else None,
            "products": note["Products"],
            "external_link": ExternalLink(source="jira", key=issue.group(1),
                                          linked_at=note["Created"]) if issue else None,
            "created_at": note["Created"],
            "updated_at": note["Last Updated"] or note["Created"],
        }
        if collection == "initiatives":
            return Initiative(**common, title=note["title"], portfolio_id=workspace, order=order)
        if collection == "epics":
            return Epic(**common, title=note["title"], initiative_id=_parent(note),
                        priority=priority)
        if collection == "stories":
            return Story(**common, title=note["title"], epic_id=_parent(note),
                         priority=priority or DEFAULT_PRIORITY,
                         sprint=note["Sprint"] or None)  # spec 013 FR-11
        common["status"] = common["status"].value
        return Task(**common, name=note["title"], goal=note["title"], story_id=_parent(note),
                    planning_mode=PlanningMode.GOAL_ORIENTED, order=order, priority=priority)
