"""Jira links (spec 005 FR-1…FR-13). Sidecar state kept
beside the core store: the core's planning objects are never modified by a
link (FR-7). Reads are decorated into the extension's subclassed wire types."""
from __future__ import annotations

import re

from app.application.errors import InvariantError, NotFoundError
from app.domain.enums import PlanningStatus
from app.domain.events import MessageType
from app.domain.models import Initiative, Story, Task
from app.extensions.jira.config import JiraConfig
from app.extensions.jira.models import (
    JiraInitiative,
    JiraLink,
    JiraLinkView,
    JiraStatus,
    JiraStory,
    JiraTask,
)
from app.infra.store import Store, now

# FR-5: uppercase project key (letter, then letters/digits/_), "-", issue number.
KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]+-[0-9]+$")
KEY_FORM = "a Jira issue key like PROJ-123 (uppercase project key, '-', issue number)"

# Epics are 1:1 with their initiative: an epic link is stored on its initiative.
LINKABLE = ("initiatives", "epics", "stories", "tasks")
SYNCED = ("initiatives", "stories")
_SINGULAR = {"initiatives": "Initiative", "stories": "Story", "tasks": "Task"}


def link_id(collection: str, item_id: str) -> str:
    return f"{collection}:{item_id}"


class JiraLinks:
    def __init__(self, store: Store, config: JiraConfig, sidecar) -> None:
        self.store = store
        self.config = config
        self.sidecar = sidecar
        self.links: dict[str, JiraLink] = {}
        for collection, id_, data in sidecar.load():
            if collection == "links":
                self.links[id_] = JiraLink.model_validate_json(data)

    # -- status ---------------------------------------------------------------
    def status(self) -> JiraStatus:
        return JiraStatus(
            links_enabled=bool(self.config.base_url),
            sync_enabled=not self.config.missing_for_sync(),
            host=self.config.host, deployment=self.config.deployment,
            project_key=self.config.project_key or None,
            missing=self.config.missing_for_sync(),
        )

    # -- resolution -------------------------------------------------------------
    def resolve(self, collection: str, item_id: str) -> tuple[str, str, str]:
        """(collection, item_id, title) of a live item; epics resolve to their
        initiative (FR-6: NotFoundError names kind and id)."""
        if collection not in LINKABLE:
            raise InvariantError(f"Cannot link a {collection!r}: one of {', '.join(LINKABLE)}")
        if collection == "epics":
            epic = self.store.epics.get(item_id)
            if not epic:
                raise NotFoundError(f"Epic not found: {item_id}")
            collection, item_id = "initiatives", epic.initiative_id
        item = getattr(self.store, collection).get(item_id)
        if item is None or getattr(item, "status", None) == PlanningStatus.DELETED:
            raise NotFoundError(f"{_SINGULAR[collection]} not found: {item_id}")
        return collection, item_id, getattr(item, "title", None) or getattr(item, "name", None)

    def get(self, collection: str, item_id: str) -> JiraLink | None:
        return self.links.get(link_id(collection, item_id))

    # -- link commands (FR-3, FR-4, FR-5, FR-7, FR-11) ------------------------------
    def attach(self, collection: str, item_id: str, key: str) -> JiraLinkView:
        key = (key or "").strip()
        if not KEY_RE.match(key):
            raise InvariantError(f"Invalid Jira key {key!r}: expected {KEY_FORM}")
        collection, item_id, title = self.resolve(collection, item_id)
        existing = self.get(collection, item_id)
        if existing and existing.key == key:
            return self._view(existing, title)
        link = JiraLink(id=link_id(collection, item_id), collection=collection,
                        item_id=item_id, key=key, linked_at=now())
        self.put_link(link, old_key=existing.key if existing else None, by="api")
        return self._view(link, title)

    def detach(self, collection: str, item_id: str) -> None:
        collection, item_id, _ = self.resolve(collection, item_id)
        existing = self.links.pop(link_id(collection, item_id), None)
        if existing:
            self.sidecar.delete("links", existing.id)
            self._emit(collection, item_id, existing.key, None, "api")

    def put_link(self, link: JiraLink, old_key: str | None, by: str) -> None:
        self.links[link.id] = link
        self.sidecar.put("links", link.id, link.model_dump_json())
        if old_key != link.key:
            self._emit(link.collection, link.item_id, old_key, link.key, by)

    def _emit(self, collection, item_id, old_key, new_key, by) -> None:
        # FR-11: on the core bus, as a StoryUpdated for the item (clients refresh);
        # the payload names the extension and the key change.
        self.store.bus.emit(MessageType.STORY_UPDATED, item_id, {
            "extension": "jira", "collection": collection, "itemId": item_id,
            "oldKey": old_key, "newKey": new_key, "by": by,
        })

    # -- queries / decoration (FR-8, FR-9) ------------------------------------------------
    def find(self, key: str) -> list[JiraLinkView]:
        key = (key or "").strip()
        views = []
        for link in self.links.values():
            if link.key != key:
                continue
            item = getattr(self.store, link.collection, {}).get(link.item_id)
            if item is None or getattr(item, "status", None) == PlanningStatus.DELETED:
                continue
            views.append(self._view(link, getattr(item, "title", None) or getattr(item, "name", None)))
        return views

    def _jira(self, collection: str, item_id: str) -> dict:
        link = self.get(collection, item_id)
        key = link.key if link else None
        return {"jira_key": key, "jira_url": self.config.url_for(key)}

    def initiative(self, item: Initiative) -> JiraInitiative:
        return JiraInitiative(**item.model_dump(), **self._jira("initiatives", item.id))

    def story(self, item: Story) -> JiraStory:
        return JiraStory(**item.model_dump(), **self._jira("stories", item.id))

    def task(self, item: Task) -> JiraTask:
        return JiraTask(**item.model_dump(), **self._jira("tasks", item.id))

    def _view(self, link: JiraLink, title: str | None) -> JiraLinkView:
        return JiraLinkView(collection=link.collection, item_id=link.item_id, title=title,
                            key=link.key, url=self.config.url_for(link.key))


def patch_planning(store: Store, collection: str, item_id: str, **updates):
    """Apply fields pulled from Jira (FR-23), assignee included (core field,
    spec 006): bumps version like any edit, never touches status or acceptance
    criteria; keeps the epic title in step."""
    items = getattr(store, collection)
    current = items[item_id]
    updated = current.model_copy(update={
        **updates, "version": current.version + 1, "updated_at": now()})
    items[item_id] = updated
    if collection == "initiatives" and "title" in updates:
        for epic in store.epics.values():
            if epic.initiative_id == item_id:
                epic.title = updates["title"]
    store.bus.emit(MessageType.STORY_UPDATED, item_id)
    return updated
