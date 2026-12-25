"""Bidirectional Jira sync (spec 005, amendment 2026-12-25: FR-14…FR-23).

Mapping: Jira Epic <-> Initiative (and its single Epic); any other non-sub-task
issue <-> Story, under the Initiative its parent Epic is linked to (else Misc).
Fields: title <-> summary, description <-> description, assignee <-> assignee;
priority is pulled only. Change detection compares each side with the baseline
kept on the JiraLink at the last sync: Jira's `updated`, the item's version.

Jira is reached only through `JiraPort` (adapter: http.py); tests use an
in-memory fake. Local writes go through the core Store's public commands plus
the extension's sidecar (links); the assignee is the core field (spec 006)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol

from app.application.errors import InvariantError, NotFoundError
from app.domain.enums import PlanningStatus
from app.domain.models import Initiative, Story
from app.extensions.jira.config import JiraConfig
from app.extensions.jira.links import SYNCED, JiraLinks, link_id, patch_planning
from app.extensions.jira.models import (
    Assignee,
    JiraLink,
    SyncAction,
    SyncDirection,
    SyncItem,
    SyncPreference,
    SyncReport,
)
from app.infra.store import MISC_INITIATIVE_ID, Store, now

# spec 005 FR-22 (amendment): Jira priority names -> local priority (0 = high).
PRIORITY_FROM_JIRA = {"highest": 0, "high": 0, "medium": 1, "low": 2, "lowest": 2}

_HIDDEN = (PlanningStatus.DELETED, PlanningStatus.ARCHIVED)


# --- port -------------------------------------------------------------------------
@dataclass
class JiraIssue:
    """The slice of a Jira issue the sync uses (adapter-neutral)."""

    key: str
    issue_type: str
    summary: str
    updated: str
    description: str = ""
    is_subtask: bool = False
    assignee_id: str | None = None
    assignee_name: str | None = None
    priority: str | None = None
    parent_key: str | None = None


@dataclass
class IssueFields:
    """What a push writes. `set_assignee=False` leaves Jira's assignee alone."""

    summary: str
    description: str = ""
    set_assignee: bool = False
    assignee_id: str | None = None
    parent_key: str | None = None


class JiraError(Exception):
    """A Jira call failed; `message` carries Jira's own explanation (P9) and
    never a credential."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class UpstreamError(Exception):
    """The whole run could not reach Jira (maps to HTTP 502)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class JiraPort(Protocol):
    def search(self, jql: str) -> list[JiraIssue]: ...

    def get(self, key: str) -> JiraIssue | None: ...  # None when Jira says 404

    def create(self, kind: str, fields: IssueFields) -> str: ...  # kind: epic | story

    def update(self, key: str, fields: IssueFields) -> None: ...


# --- run state --------------------------------------------------------------------
@dataclass
class _Run:
    direction: SyncDirection
    dry_run: bool
    prefer: SyncPreference | None
    items: list[SyncItem] = field(default_factory=list)
    issues: dict[str, JiraIssue] = field(default_factory=dict)  # fetched this run
    planned: set[str] = field(default_factory=set)  # keys a dry run would import
    done: set[str] = field(default_factory=set)  # "{collection}:{id}" handled

    def add(self, collection: str, action: SyncAction, item_id: str | None = None,
            key: str | None = None, title: str | None = None,
            detail: str | None = None) -> None:
        self.items.append(SyncItem(collection=collection, item_id=item_id, key=key,
                                   title=title, action=action, detail=detail))

    def report(self) -> SyncReport:
        counts = Counter(str(i.action) for i in self.items)
        return SyncReport(direction=self.direction, dry_run=self.dry_run,
                          items=self.items, counts=dict(counts))


class JiraSyncService:
    def __init__(self, store: Store, links: JiraLinks, config: JiraConfig,
                 port: JiraPort | None) -> None:
        self.store = store
        self.links = links
        self.config = config
        self.port = port

    # -- commands ---------------------------------------------------------------------
    def pull(self, key: str | None = None, dry_run: bool = False,
             prefer: SyncPreference | None = None) -> SyncReport:
        """FR-15: one issue by key, or every issue in the JQL scope."""
        self._require()
        if not key:
            return self.sync(SyncDirection.PULL, dry_run, prefer)
        run = _Run(SyncDirection.PULL, dry_run, prefer)
        issue = self._fetch(run, key.strip(), whole_run=True)
        if issue is None:
            raise NotFoundError(f"Jira issue not found: {key}")
        linked = self._links_for_key(issue.key)
        if len(linked) > 1:
            self._ambiguous(run, linked)
        elif linked:
            self._pair(run, linked[0], issue)
        else:
            self._create_local(run, issue)
        return run.report()

    def push(self, collection: str, item_id: str, dry_run: bool = False,
             prefer: SyncPreference | None = None) -> SyncReport:
        """FR-16: create or update the Jira issue of one Initiative or Story."""
        self._require()
        collection, item_id, _title = self.links.resolve(collection, item_id)
        if collection not in SYNCED:
            raise InvariantError("Only initiatives and stories are synced with Jira; tasks are link-only")
        run = _Run(SyncDirection.PUSH, dry_run, prefer)
        link = self.links.get(collection, item_id)
        if link and len(self._links_for_key(link.key)) > 1:
            self._ambiguous(run, self._links_for_key(link.key))
            return run.report()
        try:
            if link:
                issue = self._fetch(run, link.key)
                if issue is None:
                    run.add(collection, SyncAction.ERROR, item_id, link.key,
                            detail="issue not found in Jira (deleted, moved, or no permission)")
                else:
                    self._pair(run, link, issue)
            else:
                self._push_new(run, collection, item_id)
        except JiraError as exc:
            run.add(collection, SyncAction.ERROR, item_id, link.key if link else None,
                    detail=exc.message)
        return run.report()

    def sync(self, direction: SyncDirection = SyncDirection.BOTH, dry_run: bool = False,
             prefer: SyncPreference | None = None, push_new: bool = False,
             initiative_id: str | None = None) -> SyncReport:
        """FR-17: reconcile linked pairs, import new issues in scope, and push new
        local items when asked."""
        self._require()
        if initiative_id and initiative_id not in self.store.initiatives:
            raise NotFoundError(f"Initiative not found: {initiative_id}")
        run = _Run(direction, dry_run, prefer)
        if direction != SyncDirection.PUSH:
            try:
                for issue in self.port.search(self.config.scope_jql):
                    run.issues[issue.key] = issue
            except JiraError as exc:
                raise UpstreamError(f"Jira search failed: {exc.message}") from exc

        # 1. linked pairs (initiatives before stories)
        synced = [l for l in self.links.links.values() if l.collection in SYNCED]
        per_key = Counter(l.key for l in synced)
        for link in sorted(synced, key=lambda l: (SYNCED.index(l.collection), l.item_id)):
            if not self._in_scope(link.collection, link.item_id, initiative_id):
                continue
            if link.id in run.done:
                continue
            if per_key[link.key] > 1:
                self._ambiguous(run, self._links_for_key(link.key))
                continue
            try:
                issue = self._fetch(run, link.key)
                if issue is None:
                    run.add(link.collection, SyncAction.ERROR, link.item_id, link.key,
                            detail="issue not found in Jira (deleted, moved, or no permission)")
                    run.done.add(link.id)
                    continue
                self._pair(run, link, issue)
            except JiraError as exc:
                run.add(link.collection, SyncAction.ERROR, link.item_id, link.key,
                        detail=exc.message)
                run.done.add(link.id)

        # 2. new remote issues -> local (epics first so stories find their parent)
        if direction != SyncDirection.PUSH:
            linked_keys = {l.key for l in self.links.links.values()}
            fresh = [i for i in run.issues.values()
                     if i.key not in linked_keys and i.key not in run.planned]
            fresh.sort(key=lambda i: (not self._is_epic(i), i.key))
            for issue in fresh:
                if issue.key in run.planned or self._links_for_key(issue.key):
                    continue  # imported meanwhile as a parent epic
                if initiative_id and not self._parent_in_scope(issue, initiative_id):
                    continue
                try:
                    self._create_local(run, issue)
                except JiraError as exc:
                    run.add("stories", SyncAction.ERROR, key=issue.key, title=issue.summary,
                            detail=exc.message)

        # 3. new local items -> Jira, only when asked (FR-17)
        if direction != SyncDirection.PULL and push_new:
            for collection in SYNCED:
                for item in list(getattr(self.store, collection).values()):
                    if item.status in _HIDDEN or item.id == MISC_INITIATIVE_ID:
                        continue
                    if self.links.get(collection, item.id) or link_id(collection, item.id) in run.done:
                        continue
                    if not self._in_scope(collection, item.id, initiative_id):
                        continue
                    try:
                        self._push_new(run, collection, item.id)
                    except JiraError as exc:
                        run.add(collection, SyncAction.ERROR, item.id, title=item.title,
                                detail=exc.message)
        return run.report()

    # -- reconciliation -----------------------------------------------------------------
    def _pair(self, run: _Run, link: JiraLink, issue: JiraIssue) -> None:
        """Decide and apply the action for one linked pair (FR-17, FR-23)."""
        run.done.add(link.id)
        item = getattr(self.store, link.collection).get(link.item_id)
        if item is None or item.status == PlanningStatus.DELETED:
            run.add(link.collection, SyncAction.SKIPPED, link.item_id, link.key,
                    detail="local item is deleted; not synced")
            return
        can_pull = run.direction != SyncDirection.PUSH
        can_push = run.direction != SyncDirection.PULL
        never = link.remote_updated is None or link.local_version is None
        remote_changed = never or link.remote_updated != issue.updated
        local_changed = never or link.local_version != item.version

        def choose(reason: str) -> None:
            if run.prefer == SyncPreference.REMOTE and can_pull:
                self._apply_remote(run, link, item, issue)
            elif run.prefer == SyncPreference.LOCAL and can_push:
                self._apply_local(run, link, item)
            else:
                run.add(link.collection, SyncAction.CONFLICT, item.id, link.key, item.title,
                        detail=f"{reason}: pass prefer=local or prefer=remote to choose the winner")

        if never:
            choose("never synced")
        elif remote_changed and local_changed:
            choose("changed on both sides since the last sync")
        elif remote_changed:
            if can_pull:
                self._apply_remote(run, link, item, issue)
            else:
                run.add(link.collection, SyncAction.UNCHANGED, item.id, link.key, item.title,
                        detail="Jira has newer changes; pull to get them")
        elif local_changed:
            if can_push:
                self._apply_local(run, link, item)
            else:
                run.add(link.collection, SyncAction.UNCHANGED, item.id, link.key, item.title,
                        detail="local changes not pushed (pull only)")
        else:
            run.add(link.collection, SyncAction.UNCHANGED, item.id, link.key, item.title)

    def _apply_remote(self, run: _Run, link: JiraLink, item, issue: JiraIssue) -> None:
        updates = {k: v for k, v in self._fields_from_issue(link.collection, issue).items()
                   if getattr(item, k) != v}
        if not updates:
            if not run.dry_run:
                self._baseline(link.collection, item.id, issue.key, issue.updated, item.version)
            run.add(link.collection, SyncAction.UNCHANGED, item.id, issue.key, item.title,
                    detail="Jira changed fields that are not synced")
            return
        detail = "fields: " + ", ".join(sorted(updates))
        if run.dry_run:
            run.add(link.collection, SyncAction.UPDATED_LOCAL, item.id, issue.key, item.title, detail)
            return
        updated = patch_planning(self.store, link.collection, item.id, **updates)
        self._baseline(link.collection, item.id, issue.key, issue.updated, updated.version)
        run.add(link.collection, SyncAction.UPDATED_LOCAL, item.id, issue.key, updated.title, detail)

    def _apply_local(self, run: _Run, link: JiraLink, item) -> None:
        fields, note = self._fields_from_item(link.collection, item)
        if run.dry_run:
            run.add(link.collection, SyncAction.UPDATED_REMOTE, item.id, link.key, item.title, note)
            return
        self.port.update(link.key, fields)
        issue = self.port.get(link.key)
        self._baseline(link.collection, item.id, link.key,
                       issue.updated if issue else None, item.version)
        run.add(link.collection, SyncAction.UPDATED_REMOTE, item.id, link.key, item.title, note)

    # -- create on either side ---------------------------------------------------------
    def _create_local(self, run: _Run, issue: JiraIssue) -> str | None:
        """FR-15: import one unlinked issue; returns the local epic id for epics."""
        if issue.is_subtask:
            run.add("tasks", SyncAction.SKIPPED, key=issue.key, title=issue.summary,
                    detail="Jira sub-task: tasks are not synced")
            return None
        if self._is_epic(issue):
            fields = self._fields_from_issue("initiatives", issue)
            if run.dry_run:
                run.planned.add(issue.key)
                run.add("initiatives", SyncAction.CREATED_LOCAL, key=issue.key, title=issue.summary)
                return None
            ini = self.store.create_initiative(
                fields["title"], fields["description"], assignee=fields["assignee"])
            self._baseline("initiatives", ini.id, issue.key, issue.updated, ini.version)
            run.add("initiatives", SyncAction.CREATED_LOCAL, ini.id, issue.key, ini.title)
            return self._epic_of(ini.id)
        epic_id, note = self._epic_for_parent(run, issue.parent_key)
        fields = self._fields_from_issue("stories", issue)
        if run.dry_run:
            run.planned.add(issue.key)
            run.add("stories", SyncAction.CREATED_LOCAL, key=issue.key, title=issue.summary,
                    detail=note)
            return None
        story = self.store.create_story(
            epic_id, fields["title"], fields["description"], fields.get("priority", 1),
            assignee=fields["assignee"])
        self._baseline("stories", story.id, issue.key, issue.updated, story.version)
        run.add("stories", SyncAction.CREATED_LOCAL, story.id, issue.key, story.title, note)
        return None

    def _epic_for_parent(self, run: _Run, parent_key: str | None) -> tuple[str | None, str | None]:
        """Local epic for a Jira parent: linked initiative, else import the parent
        epic, else Misc (FR-15)."""
        if parent_key:
            for link in self._links_for_key(parent_key):
                if link.collection == "initiatives":
                    return self._epic_of(link.item_id), None
            if parent_key in run.planned:
                return None, f"under {parent_key} (imported in this run)"
            parent = self._fetch(run, parent_key)
            if parent is not None and self._is_epic(parent):
                epic_id = self._create_local(run, parent)
                if run.dry_run:
                    return None, f"under {parent_key} (imported in this run)"
                return epic_id, None
            reason = f"parent {parent_key} is not an epic" if parent else f"parent {parent_key} not found"
        else:
            reason = "no parent epic"
        if run.dry_run:
            return None, f"{reason}: goes to Misc"
        misc = self.store.ensure_misc_initiative()
        return self._epic_of(misc.id), f"{reason}: placed in Misc"

    def _push_new(self, run: _Run, collection: str, item_id: str) -> str | None:
        """FR-16: create the Jira issue of an unlinked item (story: parent epic
        first). Returns the new key (None in a dry run)."""
        item = getattr(self.store, collection)[item_id]
        run.done.add(link_id(collection, item_id))
        fields, note = self._fields_from_item(collection, item)
        kind = "epic" if collection == "initiatives" else "story"
        if kind == "story":
            initiative = self.store.initiative_for_story(item_id)
            if initiative and initiative.id != MISC_INITIATIVE_ID:
                parent = self.links.get("initiatives", initiative.id)
                if parent:
                    fields.parent_key = parent.key
                elif link_id("initiatives", initiative.id) in run.done and run.dry_run:
                    fields.parent_key = None
                else:
                    fields.parent_key = self._push_new(run, "initiatives", initiative.id)
        if run.dry_run:
            run.add(collection, SyncAction.CREATED_REMOTE, item_id, title=item.title, detail=note)
            return None
        key = self.port.create(kind, fields)
        issue = self.port.get(key)
        self._baseline(collection, item_id, key, issue.updated if issue else None, item.version)
        run.add(collection, SyncAction.CREATED_REMOTE, item_id, key, item.title, note)
        return key

    # -- mapping ------------------------------------------------------------------------
    def _fields_from_issue(self, collection: str, issue: JiraIssue) -> dict:
        assignee = None
        if issue.assignee_id or issue.assignee_name:
            assignee = Assignee(display_name=issue.assignee_name or issue.assignee_id,
                                account_id=issue.assignee_id)
        fields = {"title": issue.summary, "description": issue.description or "",
                  "assignee": assignee}
        if collection == "stories" and issue.priority:
            rank = PRIORITY_FROM_JIRA.get(issue.priority.strip().lower())
            if rank is not None:
                fields["priority"] = rank
        return fields

    def _fields_from_item(self, collection: str,
                          item: Initiative | Story) -> tuple[IssueFields, str | None]:
        """FR-21: push the assignee only when its Jira account id is known."""
        fields = IssueFields(summary=item.title, description=item.description or "")
        note = None
        assignee = item.assignee  # core field (spec 006)
        if assignee is None:
            fields.set_assignee, fields.assignee_id = True, None
        elif assignee.account_id:
            fields.set_assignee, fields.assignee_id = True, assignee.account_id
        else:
            note = f"assignee not pushed: {assignee.display_name!r} has no Jira account id"
        return fields, note

    # -- helpers --------------------------------------------------------------------------
    def _require(self) -> None:
        missing = self.config.missing_for_sync()
        if missing:  # FR-20
            raise InvariantError(f"Jira sync is not configured: set {', '.join(missing)}")
        if self.port is None:
            raise InvariantError("Jira sync has no adapter configured")

    def _fetch(self, run: _Run, key: str, whole_run: bool = False) -> JiraIssue | None:
        if key in run.issues:
            return run.issues[key]
        try:
            issue = self.port.get(key)
        except JiraError as exc:
            if whole_run:
                raise UpstreamError(f"Jira request failed: {exc.message}") from exc
            raise
        if issue is not None:
            run.issues[key] = issue
        return issue

    def _baseline(self, collection: str, item_id: str, key: str,
                  remote_updated: str | None, local_version: int) -> None:
        existing = self.links.get(collection, item_id)
        link = JiraLink(
            id=link_id(collection, item_id), collection=collection, item_id=item_id,
            key=key, linked_at=existing.linked_at if existing and existing.key == key else now(),
            remote_updated=remote_updated, local_version=local_version, synced_at=now(),
        )
        self.links.put_link(link, old_key=existing.key if existing else None, by="sync")

    def _links_for_key(self, key: str) -> list[JiraLink]:
        return [l for l in self.links.links.values()
                if l.key == key and l.collection in SYNCED]

    def _ambiguous(self, run: _Run, links: list[JiraLink]) -> None:
        for link in links:  # FR-22
            if link.id in run.done:
                continue
            run.done.add(link.id)
            run.add(link.collection, SyncAction.CONFLICT, link.item_id, link.key,
                    detail=f"{link.key} is linked to {len(links)} items; keep one link to sync it")

    def _is_epic(self, issue: JiraIssue) -> bool:
        return issue.issue_type.strip().lower() == self.config.epic_issue_type.strip().lower()

    def _epic_of(self, initiative_id: str) -> str:
        return next(e.id for e in self.store.epics.values() if e.initiative_id == initiative_id)

    def _in_scope(self, collection: str, item_id: str, initiative_id: str | None) -> bool:
        if not initiative_id:
            return True
        if collection == "initiatives":
            return item_id == initiative_id
        initiative = self.store.initiative_for_story(item_id)
        return initiative is not None and initiative.id == initiative_id

    def _parent_in_scope(self, issue: JiraIssue, initiative_id: str) -> bool:
        link = self.links.get("initiatives", initiative_id)
        if link is None:
            return False
        return issue.key == link.key or issue.parent_key == link.key
