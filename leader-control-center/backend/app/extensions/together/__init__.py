"""Jira and Obsidian together (spec 010 FR-8 … FR-11).

The notes keep to the Obsidian control center, everything else to the Jira one. One of
the two is the primary: reads hold its items first, and an issue on both sides shows as
its item only. A command goes to the side that holds the item; new Initiatives and
imported issues go to the storage side (spec 012 FR-6). Nothing is copied between the two."""
from __future__ import annotations

import logging

from app.application.service import ControlCenter
from app.domain.enums import PlanningStatus
from app.domain.models import WorkspaceRef
from app.extensions.jira.control_center import JiraControlCenter
from app.extensions.jira.links import SOURCE
from app.extensions.jira.models import JiraLinkView
from app.extensions.jira.sync import JiraSyncService
from app.extensions.obsidian.control_center import ObsidianControlCenter
from app.extensions.obsidian.skill import NotAvailableError
from app.extensions.together.notes import NoteLinks, NoteStore

log = logging.getLogger("uvicorn.error")

# What the /obsidian routes call: always about notes.
_NOTES_ONLY = ("obsidian_status", "list_items", "get_item", "create_epic", "update_epic",
               "delete_epic", "create_task", "update_task", "delete_task")


def _jira_key(item) -> str | None:
    link = item.external_link
    return link.key if link and link.source == SOURCE else None


class TogetherControlCenter(JiraControlCenter):
    notes: ObsidianControlCenter
    notes_first = True  # notes are the primary side (FR-8)
    store_in_notes = True  # spec 012 FR-6
    with_store = True  # False on a workspace folder, which holds notes only

    @classmethod
    def combine(cls, jira: JiraControlCenter, notes: ObsidianControlCenter,
                notes_first: bool = True, storage: str = "") -> "TogetherControlCenter":
        both = cls._of(jira, notes)
        both.notes_first = notes_first
        both.store_in_notes = storage == "obsidian" if storage else notes_first
        jira.jira_links.elsewhere = both._linked_notes  # FR-9
        jira.jira_links.prefer_elsewhere = notes_first
        log.info("Jira and Obsidian together; primary: %s; new items stored in %s",
                 "obsidian" if notes_first else "jira",
                 "obsidian" if both._to_notes else "core")
        return both

    @classmethod
    def _of(cls, jira: JiraControlCenter, notes: ObsidianControlCenter,
            ) -> "TogetherControlCenter":
        both = cls(jira.store, jira.engine, jira.jira_links, jira.jira_sync)
        both.schedules, both.activities, both.notes = jira.schedules, jira.activities, notes
        both.notes_first = getattr(jira, "notes_first", True)
        both.store_in_notes = getattr(jira, "store_in_notes", True)
        return both

    def __getattr__(self, name: str):
        if name in _NOTES_ONLY:
            return getattr(self.notes, name)
        raise AttributeError(name)

    def in_workspace(self, workspace: str | None):
        if workspace and workspace in self.notes.planning.config.workspaces():
            folder = self._of(self, self.notes.in_workspace(workspace))
            folder.with_store = False
            return folder
        return ControlCenter.in_workspace(self, workspace)

    # -- who holds an item -----------------------------------------------------------
    @property
    def _notes_on(self) -> bool:  # FR-10
        planning = self.notes.planning
        return bool(planning.workspace) and not planning.config.missing()

    @property
    def _to_notes(self) -> bool:
        """Do new items become notes? A workspace folder holds nothing else."""
        return self._notes_on and (self.store_in_notes or not self.with_store)

    def sync_for(self, item_id: str | None = None, *collections: str) -> JiraSyncService:
        """spec 012 FR-7, FR-12, FR-13."""
        known = [c for c in collections if c in ("initiatives", "epics", "stories", "tasks")]
        if item_id and known:
            to_notes = self._is_note(item_id, *known)
        else:
            to_notes = self._to_notes
        if not to_notes:
            return self.jira_sync
        store = NoteStore(self.store, self.notes.planning, self.jira_links.config)
        links = NoteLinks(store, self.jira_links.config)
        return JiraSyncService(store, links, self.jira_links.config, self.jira_sync.port)

    def _is_note(self, item_id: str, *collections: str) -> bool:
        return self._notes_on and any(
            item.id == item_id for c in collections for item in self.notes.list_items(c))

    def _side(self, item_id: str, *collections: str) -> ControlCenter:
        return self.notes if self._is_note(item_id, *collections) else super()

    def _linked_notes(self, key: str) -> list[JiraLinkView]:
        if not self._notes_on:
            return []
        return [
            JiraLinkView(collection=c, item_id=i.id, title=i.id, key=key,
                         url=self.jira_links.config.url_for(key))
            for c in ("initiatives", "epics", "stories", "tasks")
            for i in self.notes.list_items(c)
            if i.external_link and i.external_link.source == SOURCE and i.external_link.key == key
        ]

    # -- one copy per issue (FR-11) ---------------------------------------------------------
    def _primary_keys(self) -> set[str]:
        """Jira keys of the primary side's live items; empty when there is one side."""
        if not (self._notes_on and self.with_store):
            return set()
        if self.notes_first:
            items = [i for c in ("epics", "stories", "tasks") for i in self.notes.list_items(c)]
        else:
            items = [i for c in ("epics", "stories", "tasks")
                     for i in getattr(self.store, c).values()
                     if i.status not in (PlanningStatus.DELETED, PlanningStatus.ARCHIVED)]
        return {key for key in map(_jira_key, items) if key}

    def _without_copies(self, board, keys: set[str]):
        """A board of the other side without the primary's issues; None when that
        leaves nothing of it. An Epic stays while one of its Stories does."""
        columns = {column: [c for c in cards if _jira_key(c.story) not in keys]
                   for column, cards in board.columns.items()}
        cards = [c for kept in columns.values() for c in kept]
        parents = {c.story.epic_id for c in cards}
        epics = [e for e in board.epics if _jira_key(e) not in keys or e.id in parents]
        hidden = (len(epics) < len(board.epics)
                  or len(cards) < sum(map(len, board.columns.values())))
        if hidden and not epics and not cards:
            return None
        return board.model_copy(update={
            "epics": epics, "columns": columns,
            "open_human_requests": sum(c.open_human_requests for c in cards)})

    def _others(self, summaries: list, board_of, keys: set[str]) -> list:
        rows = []
        for summary in summaries:
            board = self._without_copies(board_of(summary.initiative.id), keys)
            if board is not None:
                rows.append(summary.model_copy(update={
                    "epics": board.epics,
                    "story_count": sum(map(len, board.columns.values())),
                    "open_human_requests": board.open_human_requests}))
        return rows

    # -- reads ---------------------------------------------------------------------------
    def get_initiatives(self) -> list:
        notes = [self._summary(s) for s in self.notes.get_initiatives()] if self._notes_on else []
        stored = super().get_initiatives() if self.with_store else []
        keys = self._primary_keys()
        if self.notes_first:
            return notes + (self._others(stored, super().get_board, keys) if keys else stored)
        return stored + (self._others(notes, self.notes.get_board, keys) if keys else notes)

    def get_board(self, initiative_id: str):
        is_note = self._is_note(initiative_id, "initiatives") or not self.with_store
        board = (self._board(self.notes.get_board(initiative_id)) if is_note
                 else super().get_board(initiative_id))
        if is_note == self.notes_first:
            return board
        kept = self._without_copies(board, self._primary_keys())
        return kept or board.model_copy(update={
            "epics": [], "columns": {c: [] for c in board.columns}, "open_human_requests": 0})

    def get_story_tasks(self, story_id: str) -> list:
        if self._is_note(story_id, "stories"):
            return [self.jira_links.task(t) for t in self.notes.get_story_tasks(story_id)]
        return super().get_story_tasks(story_id)

    def tasks_of(self, story_ids: list[str]) -> list:
        notes = self.notes.tasks_of(story_ids) if self._notes_on else []
        stored = [t for i in story_ids for t in super(TogetherControlCenter, self).get_story_tasks(i)]
        notes = [self.jira_links.task(t) for t in notes]
        first, other = (notes, stored) if self.notes_first else (stored, notes)
        keys = self._primary_keys() if other else set()
        return first + [t for t in other if _jira_key(t) not in keys]

    def get_workspaces(self) -> list[WorkspaceRef]:
        folders = [WorkspaceRef(name=n, type="folder")
                   for n in self.notes.planning.config.workspaces()]
        return folders + ControlCenter.get_workspaces(self)

    # -- commands ------------------------------------------------------------------------
    def create_initiative(self, *args, **kwargs):
        if not self._to_notes:
            return super().create_initiative(*args, **kwargs)
        return self.jira_links.initiative(self.notes.create_initiative(*args, **kwargs))

    def update_initiative(self, initiative_id: str, *args, **kwargs):
        if not self._is_note(initiative_id, "initiatives"):
            return super().update_initiative(initiative_id, *args, **kwargs)
        return self.jira_links.initiative(
            self.notes.update_initiative(initiative_id, *args, **kwargs))

    def delete_initiative(self, initiative_id: str) -> list:
        self._side(initiative_id, "initiatives").delete_initiative(initiative_id)
        return self.get_initiatives()

    def reorder_initiatives(self, ids: list[str]) -> list:
        """Stored Initiatives can be reordered; notes keep their order, and the primary
        side stays first."""
        notes = [i.id for i in self.notes.list_items("initiatives")] if self._notes_on else []
        moved = [i for i in ids if i in notes]
        there = ids[:len(moved)] if self.notes_first else ids[len(ids) - len(moved):]
        if moved and there != [n for n in notes if n in moved]:
            raise NotAvailableError("has no order between initiatives")
        super().reorder_initiatives([i for i in ids if i not in notes])
        return self.get_initiatives()

    def create_story(self, epic_id: str, *args, **kwargs):
        if not self._is_note(epic_id, "epics", "initiatives"):
            return super().create_story(epic_id, *args, **kwargs)
        return self.jira_links.story(self.notes.create_story(epic_id, *args, **kwargs))

    def update_story(self, story_id: str, *args, **kwargs):
        if not self._is_note(story_id, "stories"):
            return super().update_story(story_id, *args, **kwargs)
        return self.jira_links.story(self.notes.update_story(story_id, *args, **kwargs))

    def delete_story(self, story_id: str) -> None:
        self._side(story_id, "stories").delete_story(story_id)

    def draft_story(self, initiative_id: str, message: str):
        return self._side(initiative_id, "initiatives").draft_story(initiative_id, message)

    def mark_task_ready(self, task_id: str) -> None:
        self._side(task_id, "tasks").mark_task_ready(task_id)

    def start_story(self, story_id: str):
        return self._side(story_id, "stories").start_story(story_id)

    def start_task(self, task_id: str) -> None:
        self._side(task_id, "tasks").start_task(task_id)
