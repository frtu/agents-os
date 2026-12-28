"""Notes behind the interface the Jira sync uses (spec 012 FR-7): `NoteStore` for the
Store, `NoteLinks` for the links. Both live for one command.

A note holds its tracker link only. What the last sync saw (Jira's `updated`, a
fingerprint of the note) is a NoteLink row of the application store: without it, the next
sync reports a conflict instead of overwriting."""
from __future__ import annotations

import hashlib
import json

from app.application.errors import ConflictError, InvariantError
from app.domain.enums import PlanningStatus
from app.domain.models import ExternalLink, NoteLink
from app.extensions.jira.config import JiraConfig
from app.extensions.jira.links import SOURCE, JiraLinks
from app.extensions.obsidian.planning import ObsidianPlanning
from app.infra.store import MISC_INITIATIVE_ID, Store

COLLECTIONS = ("initiatives", "epics", "stories", "tasks")
_BASELINE = ("linked_at", "remote_updated", "local_version", "synced_at")


def fingerprint(item) -> int:
    """Stands for the version a note does not have: changes with any synced field."""
    fields = item.model_dump(mode="json", include={
        "title", "name", "description", "priority", "eta", "progress", "epic_id", "story_id"})
    fields["assignee"] = item.assignee.display_name if item.assignee else None
    text = json.dumps(fields, sort_keys=True, ensure_ascii=False)
    return int(hashlib.sha256(text.encode()).hexdigest()[:12], 16)


class NoteStore:
    has_bugs = True  # a note tells a bug from a story
    can_move = False  # the skill does not change a note's parent

    def __init__(self, store: Store, planning: ObsidianPlanning, config: JiraConfig) -> None:
        self.app_store, self.planning, self.config = store, planning, config
        self.bus, self.db = store.bus, store.db
        self._items: dict[str, dict] = {}
        self.bugs: set[str] = set()

    # -- reads ------------------------------------------------------------------------
    def _collection(self, collection: str) -> dict:
        if not self._items:
            for name in COLLECTIONS:
                rows = self.planning.records(name)
                self._items[name] = {i.id: self._known(name, i, deleted) for i, _, deleted in rows}
                self.bugs |= {i.id for i, kind, _ in rows if kind == "bug"}
        return self._items[collection]

    def _known(self, collection: str, item, deleted: bool):
        """The item with the baseline of its link, its version, and Deleted if it is."""
        updates: dict = {"version": fingerprint(item)}
        if deleted:
            updates["status"] = PlanningStatus.DELETED
        link, row = item.external_link, self.app_store.note_links.get(self.row_id(collection, item.id))
        if link and row and row.key == link.key:
            updates["external_link"] = link.model_copy(
                update={f: getattr(row, f) for f in _BASELINE})
        return item.model_copy(update=updates)

    def row_id(self, collection: str, item_id: str) -> str:
        return f"{self.planning.workspace}/{collection}/{item_id}"

    def changed(self) -> None:
        self._items = {}

    initiatives = property(lambda self: self._collection("initiatives"))
    epics = property(lambda self: self._collection("epics"))
    stories = property(lambda self: self._collection("stories"))
    tasks = property(lambda self: self._collection("tasks"))

    def initiative_id_of(self, parent_id: str) -> str:
        epic = self.epics.get(parent_id)
        return epic.initiative_id if epic else parent_id

    def initiative_for_story(self, story_id: str):
        story = self.stories.get(story_id)
        return self.initiatives.get(self.initiative_id_of(story.epic_id)) if story else None

    # -- commands: same arguments as the Store's, `id` being the Jira key ----------------
    def _create(self, collection: str, title: str, parent_id: str = "", id: str | None = None,
                source: str | None = None, **fields):
        link = self.config.url_for(id) or ""
        fields.setdefault("priority", "")  # none in Jira: none in the note

        def create(name: str):
            return self.planning.create(collection, title, parent_id, name=name, link=link, **fields)
        try:
            item = create("")
        except (ConflictError, InvariantError):  # name taken, or no usable name in the title
            if not id:
                raise
            # A long title plus the key can exceed the slug limit: the key must survive.
            item = create(f"{title[:70].rstrip()} {id}")
        self.changed()
        return self._collection(collection)[item.id]

    def create_initiative(self, title: str, description: str, **fields):
        return self._create("initiatives", title, description=description, **fields)

    def create_epic(self, initiative_id: str, title: str, **fields):
        return self._create("epics", title, initiative_id, **fields)

    def create_story(self, epic_id: str, title: str, **fields):
        return self._create("stories", title, epic_id, **fields)

    def create_task(self, story_id: str, name: str, **fields):
        return self._create("tasks", name, story_id, **fields)

    def ensure_misc_initiative(self):
        """Where the items of a deleted Initiative go, as in the Store."""
        live = [i for i in self.initiatives.values()
                if i.title == "Misc" and i.status != PlanningStatus.DELETED]
        return live[0] if live else self._create(
            "initiatives", "Misc", description="Stories without a parent initiative.",
            id=None if "initiative-misc" not in self.initiatives else MISC_INITIATIVE_ID)


class NoteLinks(JiraLinks):
    store: NoteStore

    def __init__(self, store: NoteStore, config: JiraConfig) -> None:
        super().__init__(store, config)

    def _set(self, collection: str, item_id: str, ext: ExternalLink | None) -> None:
        item = getattr(self.store, collection)[item_id]
        if (item.external_link.key if item.external_link else None) != (ext.key if ext else None):
            self.store.planning.set_link(
                collection, item_id, self.config.url_for(ext.key) if ext else "")
        rows, row_id = self.store.app_store.note_links, self.store.row_id(collection, item_id)
        if ext:
            rows[row_id] = NoteLink(id=row_id, **ext.model_dump())
        else:
            rows.pop(row_id, None)
        self.store.changed()

    def _save(self) -> None:
        if self.store.db is not None:
            self.store.db.save(self.store.app_store)

    def attach(self, collection: str, item_id: str, key: str):
        if not self.config.base_url:  # a note holds the link, not the key
            raise InvariantError("A key is linked to a note as a URL: set JIRA_BASE_URL")
        return super().attach(collection, item_id, key)

    def same(self, item, field: str, value) -> bool:
        """A note keeps the assignee's name, not the account, and trims its texts."""
        mine = getattr(item, field)
        if field == "assignee":
            return (mine.display_name if mine else "") == (value.display_name.strip() if value else "")
        if field in ("title", "name"):
            return mine == " ".join(value.split())
        return mine == (value.strip() if field == "description" else value)

    def patch(self, collection: str, item_id: str, **updates):
        updates.pop("status", None)  # a note's status is its progress
        title = {"title": updates.pop("name")} if "name" in updates else {}
        self.store.planning.modify(collection, item_id, **title, **updates)
        self.store.changed()
        self._emit(collection, item_id, None, None, "sync")
        return getattr(self.store, collection)[item_id]


__all__ = ["NoteLinks", "NoteStore", "SOURCE", "fingerprint"]
