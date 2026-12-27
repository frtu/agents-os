"""Planning items kept as notes in one workspace (spec 009). Maps the skill's
notes to the core models by its dictionary (FR-8). The workspace is given at
construction or per call; the call wins (FR-2)."""
from __future__ import annotations

import re

from app.application.errors import ConflictError, InvariantError, NotFoundError
from app.domain.enums import BoardColumn, PlanningMode, PlanningStatus, TaskPlanningStatus
from app.domain.models import KEEP, Assignee, Epic, ExternalLink, Initiative, Story, Task
from app.extensions.obsidian.config import ObsidianConfig
from app.extensions.obsidian.skill import NotAvailableError, ProjectManagementSkill
from app.infra.store import clean_products

SOURCE = "obsidian"
DEFAULT_PRIORITY = 1  # the skill writes `Priority: medium`
_PRIORITY = {"high": 0, "medium": 1, "low": 2}
_PRIORITY_NAME = {rank: name for name, rank in _PRIORITY.items()}
_KINDS = {"initiatives": ("project",), "epics": ("epic",),
          "stories": ("story", "bug"), "tasks": ("task",)}
_SINGULAR = {"initiatives": "Initiative", "epics": "Epic", "stories": "Story", "tasks": "Task"}
_COLUMN = {"unstarted": BoardColumn.READY, "in progress": BoardColumn.RUNNING,
           "blocked": BoardColumn.BLOCKED, "completed": BoardColumn.COMPLETED}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# A tracker link to one Jira issue (spec 010 FR-9).
_JIRA_ISSUE = re.compile(r"^https?://\S+/browse/([A-Z][A-Z0-9_]+-[0-9]+)/?$")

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
                 if n["Kind"].lower() in _KINDS[collection] and (deleted or not n["deleted"])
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
               workspace: str | None = None, **fields) -> Item:
        """`fields`: whatever else the request carries. The skill creates a note
        from a name, a kind, a parent, an owner (FR-14) and products (FR-16), so any
        other value is refused, not dropped."""
        folder = self.config.workspace_dir(workspace or self.workspace)
        owner = _owner(fields.pop("assignee", None))
        products = clean_products(fields.pop("products", None))
        if fields.get("priority") == DEFAULT_PRIORITY:
            fields.pop("priority")
        unsupported = sorted(k for k, v in fields.items() if v not in (None, "", [], {}))
        if unsupported:
            raise NotAvailableError(f"cannot record {', '.join(unsupported)} when creating a note")
        notes = self.skill.read(folder)
        if collection != "initiatives" and parent_id not in {
                n["name"] for n in notes if not n["deleted"]}:
            raise NotFoundError(f"Parent not found: {parent_id}")
        name = self.skill.create(folder, _KINDS[collection][0], title, parent_id,
                                 {n["name"] for n in notes},  # a deleted note keeps its name
                                 owner, products)
        return self.get(collection, name, workspace)

    # -- modify (FR-12) -----------------------------------------------------------------
    def modify(self, collection: str, item_id: str, title=KEEP,
               workspace: str | None = None, **fields) -> Item:
        """Change the fields that differ from the note; KEEP = unchanged. A field
        the skill cannot change is refused before anything is written."""
        item, note = self._find(collection, item_id, workspace)
        changes: dict[str, str | list[str]] = {}
        unsupported = [] if title is KEEP or title == item_id else ["title (the note's name)"]
        for field, value in fields.items():
            if value is KEEP or value == getattr(item, field, None):
                continue
            if field == "description":
                changes["Description"] = value or ""
            elif field == "eta":
                changes["Due-date"] = value or ""
            elif field == "priority":
                if value is not None and value not in _PRIORITY_NAME:
                    raise InvariantError("priority must be 0 (high), 1 (medium) or 2 (low)")
                changes["Priority"] = _PRIORITY_NAME.get(value, "")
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

    def mark_ready(self, collection: str, item_id: str, workspace: str | None = None) -> None:
        """Draft → Ready is `Status: unstarted` in the skill's dictionary."""
        _, note = self._find(collection, item_id, workspace)
        if self._column(note) == BoardColumn.TODO:
            self._change(note, workspace, {"Status": "unstarted"})

    def _change(self, note: Note, workspace: str | None, changes: dict[str, str | list[str]]) -> None:
        self.skill.modify(self.config.workspace_dir(workspace or self.workspace),
                          note["Kind"].lower(), note["name"], changes)

    # -- soft delete (FR-13) --------------------------------------------------------------
    def soft_delete(self, collection: str, item_id: str, workspace: str | None = None) -> None:
        """Flag the note. Its children are kept, not deleted with it."""
        _, note = self._find(collection, item_id, workspace)
        self.skill.soft_delete(self.config.workspace_dir(workspace or self.workspace),
                               note["Kind"].lower(), note["name"])

    # -- mapping (FR-8) -----------------------------------------------------------------
    @staticmethod
    def _column(note: Note) -> BoardColumn:
        return _COLUMN.get(note["Status"].lower(), BoardColumn.TODO)

    def _item(self, collection: str, workspace: str, note: Note, order: int) -> Item:
        ready = self._column(note) != BoardColumn.TODO
        priority = _PRIORITY.get(note["Priority"].lower())
        issue = _JIRA_ISSUE.match(note["Ref link"])
        owner = note["Owner"]  # the label of a link (FR-15)
        common = {
            "id": note["name"], "description": note["Description"], "source": SOURCE,
            "status": PlanningStatus.READY if ready else PlanningStatus.DRAFT,
            "assignee": Assignee(display_name=owner) if owner else None,
            "eta": note["Due-date"] if _DATE.match(note["Due-date"]) else None,
            "products": note["Products"],
            "external_link": ExternalLink(source="jira", key=issue.group(1),
                                          linked_at=note["Created"]) if issue else None,
            "created_at": note["Created"],
            "updated_at": note["Last Updated"] or note["Created"],
        }
        if collection == "initiatives":
            return Initiative(**common, title=note["name"], portfolio_id=workspace, order=order)
        if collection == "epics":
            return Epic(**common, title=note["name"], initiative_id=_parent(note),
                        priority=priority)
        if collection == "stories":
            return Story(**common, title=note["name"], epic_id=_parent(note),
                         priority=DEFAULT_PRIORITY if priority is None else priority)
        common["status"] = TaskPlanningStatus.READY if ready else TaskPlanningStatus.DRAFT
        return Task(**common, name=note["name"], goal=note["name"], story_id=_parent(note),
                    planning_mode=PlanningMode.GOAL_ORIENTED, order=order, priority=priority)
