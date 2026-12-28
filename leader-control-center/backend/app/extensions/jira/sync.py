"""Bidirectional Jira sync (spec 005, amendment 2026-12-25: FR-14…FR-23).

Mapping (spec 008): Jira project -> Initiative; Epic <-> Epic; any other
non-sub-task issue <-> Story, under its Epic or directly under the Initiative;
sub-task -> Task, pull only (spec 007).
Fields: title <-> summary, description <-> description, assignee <-> assignee;
priority, due date and status are pulled only (a due date is also sent on creation). Change detection compares each side with the baseline
kept on the JiraLink at the last sync: Jira's `updated`, the item's version.

Jira is reached only through `JiraPort` (adapter: http.py); tests use an
in-memory fake. Local writes go through the core Store's public commands plus
the item's external link (spec 007); the assignee is the core field (spec 006)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol

from app.application.errors import InvariantError, NotFoundError
from app.domain.enums import PlanningStatus, Progress
from app.domain.models import Epic, Story, Task
from app.extensions.jira import mapping
from app.extensions.jira.config import JiraConfig, project_jql
from app.extensions.jira.scope import PROJECT_RE, ScopeFilter, build_jql, keys_jql
from app.extensions.jira.links import (
    KEY_RE,
    PUSHED,
    SOURCE,
    SYNCED,
    JiraLinks,
    link_id,
)
from app.extensions.jira.models import (
    Assignee,
    ExportItem,
    JiraExport,
    JiraLink,
    SyncAction,
    SyncDirection,
    SyncItem,
    SyncPreference,
    SyncReport,
)
from app.infra.store import MISC_INITIATIVE_ID, Store, now

_HIDDEN = (PlanningStatus.DELETED, PlanningStatus.ARCHIVED)


def _title(item) -> str:
    return item.name if isinstance(item, Task) else item.title


def _project(issue: "JiraIssue") -> str:
    return issue.key.rsplit("-", 1)[0]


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
    due_date: str | None = None  # YYYY-MM-DD
    project_name: str | None = None
    status: str | None = None  # spec 012 FR-4: name, and category key
    status_category: str | None = None
    sprint: str | None = None  # spec 013 FR-9: name of the current sprint


BULK = 100  # spec 013 FR-7: keys per `key in (…)` search


@dataclass
class IssueFields:
    """What a push writes. `set_assignee=False` leaves Jira's assignee alone."""

    summary: str
    description: str = ""
    set_assignee: bool = False
    assignee_id: str | None = None
    parent_key: str | None = None
    project_key: str | None = None  # where to create it (FR-25)
    due_date: str | None = None  # on creation only (spec 012 FR-13)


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

    def create(self, kind: str, fields: IssueFields) -> str: ...  # kind: mapping.json issueType

    def update(self, key: str, fields: IssueFields) -> None: ...


class _Given:
    """JiraPort over issues the caller has read (FR-24): nothing to call, nothing to write."""

    def __init__(self, issues: list[JiraIssue]) -> None:
        self._issues = {i.key: i for i in issues}

    def search(self, jql: str) -> list[JiraIssue]:
        return list(self._issues.values())

    def get(self, key: str) -> JiraIssue | None:
        return self._issues.get(key)


# --- run state --------------------------------------------------------------------
@dataclass
class _Run:
    direction: SyncDirection
    dry_run: bool
    prefer: SyncPreference | None
    product: str | None = None  # spec 011 FR-7
    items: list[SyncItem] = field(default_factory=list)
    issues: dict[str, JiraIssue] = field(default_factory=dict)  # fetched this run
    planned: set[str] = field(default_factory=set)  # keys a dry run would import
    done: set[str] = field(default_factory=set)  # "{collection}:{id}" handled

    def add(self, collection: str, action: SyncAction, item_id: str | None = None,
            key: str | None = None, title: str | None = None,
            detail: str | None = None) -> None:
        issue = self.issues.get(key or "")
        if issue and action in (SyncAction.CREATED_LOCAL, SyncAction.UPDATED_LOCAL):
            unknown = mapping.progress(issue.status, issue.status_category)[1]  # spec 012 FR-4
            detail = "; ".join(filter(None, (detail, unknown))) or None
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
    def import_issues(self, issues: list[JiraIssue], dry_run: bool = False,
                      prefer: SyncPreference | None = None,
                      product: str | None = None) -> SyncReport:
        """FR-24: reconcile issues read by the caller. Only the base URL is needed."""
        if not self.config.base_url:
            raise InvariantError("Jira import is not configured: set JIRA_BASE_URL")
        for issue in issues:
            lacking = [name for name, value in (
                ("summary", issue.summary), ("updated", issue.updated),
                ("issuetype", issue.issue_type)) if not value]
            if not KEY_RE.match(issue.key) or lacking:
                raise InvariantError(f"Issue {issue.key!r} cannot be imported: "
                                     f"{'missing ' + ', '.join(lacking) if lacking else 'invalid key'}")
        given = JiraSyncService(self.store, self.links, self.config, _Given(issues))
        run = _Run(SyncDirection.PULL, dry_run, prefer, product)
        run.issues = {i.key: i for i in issues}
        for issue in sorted(run.issues.values(), key=given._import_order):
            linked = given._links_for_key(issue.key)
            if len(linked) > 1:
                given._ambiguous(run, linked)
            elif linked and linked[0].id not in run.done:
                given._pair(run, linked[0], issue)
            elif not linked and issue.key not in run.planned:
                given._create_local(run, issue)
        return run.report()

    def pull(self, key: str | None = None, dry_run: bool = False,
             prefer: SyncPreference | None = None, project_key: str | None = None,
             product: str | None = None, scope: ScopeFilter | None = None) -> SyncReport:
        """FR-15: one issue by key, or every issue in the JQL scope (spec 013 FR-1)."""
        self._require()
        if not key:
            return self.sync(SyncDirection.PULL, dry_run, prefer, project_key=project_key,
                             product=product, scope=scope)
        run = _Run(SyncDirection.PULL, dry_run, prefer, product)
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
        """FR-16: create or update the Jira issue of one Epic or Story."""
        self._require()
        collection, item_id, _title = self.links.resolve(collection, item_id)
        if collection not in PUSHED:
            raise InvariantError("Only epics and stories are pushed to Jira; an initiative is a "
                                 "Jira project, and tasks are pull-only")
        run = _Run(SyncDirection.PUSH, dry_run, prefer)
        link = self.links.get(collection, item_id)
        if link is None and getattr(self.store, collection)[item_id].source == SOURCE:
            raise InvariantError(  # spec 007 FR-11
                f"{item_id} was imported from Jira and has no linked issue; attach a key to push it")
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
             initiative_id: str | None = None, project_key: str | None = None,
             product: str | None = None, scope: ScopeFilter | None = None) -> SyncReport:
        """FR-17: reconcile linked pairs, import new issues in scope, and push new
        local items when asked. spec 013: `scope` narrows what is read (FR-6)."""
        self._require()
        if initiative_id and initiative_id not in self.store.initiatives:
            raise NotFoundError(f"Initiative not found: {initiative_id}")
        scope = scope or ScopeFilter()
        narrow = scope.narrow and direction != SyncDirection.PUSH
        run = _Run(direction, dry_run, prefer, product)
        found: list[str] = []  # keys the search returned, in its order
        if direction != SyncDirection.PUSH:
            jql = self.jql(project_key, scope)
            try:
                found = self._search(run, jql)
                if scope.epic:  # spec 013 FR-4: sub-tasks of the epic's children
                    children = [run.issues[k].key for k in found
                                if not run.issues[k].is_subtask and not self._is_epic(run.issues[k])]
                    for i in range(0, len(children), BULK):
                        found += [k for k in self._search(
                            run, f"parent in ({', '.join(children[i:i + BULK])})") if k not in found]
            except JiraError as exc:
                raise UpstreamError(f"Jira search failed: {exc.message}") from exc
        returned = set(found)

        # 1. linked pairs (epics before stories)
        synced = [l for l in self.links.links.values() if l.collection in SYNCED]
        per_key = Counter(l.key for l in synced)
        pairs = [l for l in sorted(synced, key=lambda l: (SYNCED.index(l.collection), l.item_id))
                 if self._in_scope(l.collection, l.item_id, initiative_id)
                 and (not narrow or l.key in returned)]  # spec 013 FR-6
        self._prefetch(run, [l.key for l in pairs if per_key[l.key] == 1])  # spec 013 FR-7
        for link in pairs:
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
            linked_keys = {l.key for l in synced}
            fresh = [run.issues[k] for k in found
                     if k not in linked_keys and k not in run.planned]
            fresh.sort(key=self._import_order)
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
            for collection in PUSHED:
                for item in list(getattr(self.store, collection).values()):
                    if item.status in _HIDDEN:
                        continue
                    if item.source == SOURCE and not self.links.get(collection, item.id):
                        continue  # spec 007 FR-11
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
        can_push = run.direction != SyncDirection.PULL and link.collection in PUSHED
        progress = mapping.progress(issue.status, issue.status_category)[0]
        never = link.remote_updated is None or link.local_version is None
        remote_changed = never or link.remote_updated != issue.updated
        local_changed = never or link.local_version != item.version
        if item.progress is None and progress and not local_changed:
            remote_changed = True  # imported before statuses were read (spec 012 FR-5)
        if (link.collection == "stories" and issue.sprint and not getattr(item, "sprint", None)
                and not local_changed):
            remote_changed = True  # imported before sprints were read (spec 013 FR-10)

        def choose(reason: str) -> None:
            if run.prefer == SyncPreference.REMOTE and can_pull:
                self._apply_remote(run, link, item, issue)
            elif run.prefer == SyncPreference.LOCAL and can_push:
                self._apply_local(run, link, item)
            else:
                run.add(link.collection, SyncAction.CONFLICT, item.id, link.key, _title(item),
                        detail=f"{reason}: pass prefer=local or prefer=remote to choose the winner")

        if never:
            choose("never synced")
        elif remote_changed and local_changed:
            choose("changed on both sides since the last sync")
        elif remote_changed:
            if can_pull:
                self._apply_remote(run, link, item, issue)
            else:
                run.add(link.collection, SyncAction.UNCHANGED, item.id, link.key, _title(item),
                        detail="Jira has newer changes; pull to get them")
        elif local_changed:
            if can_push:
                self._apply_local(run, link, item)
            else:
                run.add(link.collection, SyncAction.UNCHANGED, item.id, link.key, _title(item),
                        detail="local changes not pushed (pull only)")
        else:
            run.add(link.collection, SyncAction.UNCHANGED, item.id, link.key, _title(item))

    def _apply_remote(self, run: _Run, link: JiraLink, item, issue: JiraIssue) -> None:
        updates = {k: v for k, v in self._fields_from_issue(link.collection, issue).items()
                   if not self.links.same(item, k, v)}
        note = None
        if link.collection == "stories":
            moved = self._moved(run, item, issue)
            if moved and not getattr(self.store, "can_move", True):
                moved, note = {}, "its parent changed in Jira: move the note by hand"
            updates.update(moved)
        if not updates:
            if not run.dry_run:
                self._baseline(link.collection, item.id, issue.key, issue.updated, item.version)
            run.add(link.collection, SyncAction.UNCHANGED, item.id, issue.key, _title(item),
                    detail=note or "Jira changed fields that are not synced")
            return
        detail = "fields: " + ", ".join(sorted(updates)) + (f"; {note}" if note else "")
        if run.dry_run:
            run.add(link.collection, SyncAction.UPDATED_LOCAL, item.id, issue.key, _title(item), detail)
            return
        updated = self.links.patch(link.collection, item.id, **updates)
        self._baseline(link.collection, item.id, issue.key, issue.updated, updated.version)
        run.add(link.collection, SyncAction.UPDATED_LOCAL, item.id, issue.key, _title(updated), detail)

    def _apply_local(self, run: _Run, link: JiraLink, item) -> None:
        fields, note = self._fields_from_item(link.collection, item)
        if run.dry_run:
            run.add(link.collection, SyncAction.UPDATED_REMOTE, item.id, link.key, _title(item), note)
            return
        self.port.update(link.key, fields)
        issue = self.port.get(link.key)
        self._baseline(link.collection, item.id, link.key,
                       issue.updated if issue else None, item.version)
        run.add(link.collection, SyncAction.UPDATED_REMOTE, item.id, link.key, _title(item), note)

    # -- create on either side ---------------------------------------------------------
    def _create_local(self, run: _Run, issue: JiraIssue) -> None:
        """FR-15: import one unlinked issue."""
        notes = self.links.elsewhere(issue.key) if self.links.prefer_elsewhere else []
        if notes:  # spec 010 FR-9
            run.add(notes[0].collection, SyncAction.SKIPPED, notes[0].item_id, issue.key,
                    issue.summary, detail=f"already planned as the note {notes[0].item_id}")
            return
        if issue.is_subtask:
            self._create_task(run, issue)
            return
        collection = "epics" if self._is_epic(issue) else "stories"
        if self._id_taken(run, collection, issue):
            return
        if self._is_epic(issue):
            initiative_id = self._project_initiative(run, issue)
            if run.dry_run:
                run.planned.add(issue.key)
                run.add("epics", SyncAction.CREATED_LOCAL, key=issue.key, title=issue.summary)
                return
            epic = self.store.create_epic(
                initiative_id, id=issue.key, source=SOURCE, products=self._products(run, issue),
                **self._fields_from_issue("epics", issue))
            self._baseline("epics", epic.id, issue.key, issue.updated, epic.version)
            run.add("epics", SyncAction.CREATED_LOCAL, epic.id, issue.key, epic.title)
            return
        parent_id, note = self._story_parent(run, issue)
        fields = self._fields_from_issue("stories", issue)
        if run.dry_run:
            run.planned.add(issue.key)
            run.add("stories", SyncAction.CREATED_LOCAL, key=issue.key, title=issue.summary,
                    detail=note)
            return
        story = self.store.create_story(
            parent_id, id=issue.key, source=SOURCE, products=self._products(run, issue),
            **({"kind": "bug"} if getattr(self.store, "has_bugs", False)
               and mapping.is_bug(issue.issue_type) else {}), **fields)
        self._baseline("stories", story.id, issue.key, issue.updated, story.version)
        run.add("stories", SyncAction.CREATED_LOCAL, story.id, issue.key, story.title, note)

    def _create_task(self, run: _Run, issue: JiraIssue) -> None:
        """spec 007 FR-5: a sub-task becomes a Task of its parent's Story."""
        def skip(reason: str) -> None:
            run.add("tasks", SyncAction.SKIPPED, key=issue.key, title=issue.summary, detail=reason)

        if self._id_taken(run, "tasks", issue):
            return
        if not issue.parent_key:
            return skip("sub-task has no parent issue")
        story = self._story_for_key(issue.parent_key)
        if story is None and issue.parent_key not in run.planned:
            parent = self._fetch(run, issue.parent_key)
            if parent is None or parent.is_subtask or self._is_epic(parent):
                return skip(f"parent {issue.parent_key} "
                            + ("not found" if parent is None else "is not a story"))
            self._create_local(run, parent)
            story = self._story_for_key(issue.parent_key)
        if run.dry_run and (story or issue.parent_key in run.planned):
            run.planned.add(issue.key)
            run.add("tasks", SyncAction.CREATED_LOCAL, key=issue.key, title=issue.summary)
            return
        if story is None or story.status == PlanningStatus.DELETED:
            return skip(f"parent {issue.parent_key} has no live local story")
        fields = self._fields_from_issue("tasks", issue)
        task = self.store.create_task(story.id, id=issue.key, source=SOURCE,
                                      products=self._products(run, issue), **fields)
        self._baseline("tasks", task.id, issue.key, issue.updated, task.version)
        run.add("tasks", SyncAction.CREATED_LOCAL, task.id, issue.key, task.name)

    def _story_for_key(self, key: str) -> Story | None:
        return next((self.store.stories[l.item_id] for l in self._links_for_key(key)
                     if l.collection == "stories"), None)

    def _id_taken(self, run: _Run, collection: str, issue: JiraIssue) -> bool:
        """spec 007 FR-9: never overwrite an unlinked local item."""
        if issue.key not in getattr(self.store, collection):
            return False
        run.add(collection, SyncAction.SKIPPED, issue.key, issue.key, issue.summary,
                detail=f"local item {issue.key} exists but is not linked to it; "
                       "attach the key to resume syncing")
        return True

    def _story_parent(self, run: _Run, issue: JiraIssue) -> tuple[str | None, str | None]:
        """spec 008 FR-8: (parent id, note) for a Story: its Epic, imported when
        needed, else its project's Initiative. The id is None in a dry run when
        the parent does not exist yet."""
        key, reason = issue.parent_key, "no parent epic"
        if key:
            epic = self._epic_for_key(key)
            if epic is None and key not in run.planned:
                parent = self._fetch(run, key)
                if parent is not None and self._is_epic(parent):
                    self._create_local(run, parent)
                    epic = self._epic_for_key(key)
                    reason = f"epic {key} is not available locally"
                else:
                    reason = f"parent {key} " + ("is not an epic" if parent else "not found")
            if epic is not None and epic.status != PlanningStatus.DELETED:
                return epic.id, None
            if key in run.planned:
                return None, f"under {key} (imported in this run)"
        initiative_id = self._project_initiative(run, issue)
        return initiative_id, f"{reason}: directly under {initiative_id or _project(issue)}"

    def _project_initiative(self, run: _Run, issue: JiraIssue) -> str | None:
        """spec 008 FR-7: the Initiative of the issue's Jira project, created when
        missing; Misc when it was deleted here. None in a dry run until it exists."""
        key = _project(issue)
        initiative = self.links.initiative_of(key)
        if initiative and initiative.status not in _HIDDEN:
            return initiative.id
        if initiative:
            return MISC_INITIATIVE_ID if run.dry_run else self.store.ensure_misc_initiative().id
        title = issue.project_name or key
        if run.dry_run:
            if key not in run.planned:
                run.planned.add(key)
                run.add("initiatives", SyncAction.CREATED_LOCAL, key=key, title=title)
            return None
        created = self.store.create_initiative(title, f"Imported from Jira project {key}.",
                                               id=key, source=SOURCE,
                                               products=self._products(run, issue))
        run.add("initiatives", SyncAction.CREATED_LOCAL, created.id, key, title)
        return created.id

    def _moved(self, run: _Run, story: Story, issue: JiraIssue) -> dict:
        """spec 008 FR-9: the parent change a Jira edit implies, if any. A Story
        with no Jira epic only moves when it leaves a linked one, so a pushed
        local Story keeps its own Initiative."""
        if issue.parent_key:
            parent_id, note = self._story_parent(run, issue)
            if self._epic_for_key(issue.parent_key) is None and issue.parent_key not in run.planned:
                return {}  # not an epic, or not found: keep the current parent
            return {} if parent_id == story.epic_id else {"epic_id": parent_id}
        if self.links.get("epics", story.epic_id):
            return {"epic_id": self.store.initiative_id_of(story.epic_id)}
        return {}

    def _epic_for_key(self, key: str) -> Epic | None:
        return next((self.store.epics[l.item_id] for l in self._links_for_key(key)
                     if l.collection == "epics"), None)

    def _push_new(self, run: _Run, collection: str, item_id: str) -> str | None:
        """FR-16: create the Jira issue of an unlinked item (story: parent epic
        first). Returns the new key (None in a dry run)."""
        item = getattr(self.store, collection)[item_id]
        run.done.add(link_id(collection, item_id))
        fields, note = self._fields_from_item(collection, item)
        kind = self._kind(collection, item)
        if collection == "tasks":
            parent = self.links.get("stories", item.story_id)
            fields.parent_key = parent.key if parent else self._under(item.story_id)
        elif collection == "stories":
            epic = self.store.epics.get(item.epic_id)  # None: directly under its Initiative
            link = self.links.get("epics", epic.id) if epic else None
            if link:
                fields.parent_key = link.key
            elif (epic and epic.source != SOURCE and epic.status not in _HIDDEN
                  and link_id("epics", epic.id) not in run.done):
                fields.parent_key = self._push_new(run, "epics", epic.id)
        fields.project_key = self._target_project(collection, item, fields)
        if not fields.project_key:
            raise JiraError("no Jira project to create the issue in: set JIRA_PROJECT_KEY, or "
                            "put the item under an Epic or Initiative that is in Jira")
        if run.dry_run:
            run.add(collection, SyncAction.CREATED_REMOTE, item_id, title=_title(item), detail=note)
            return None
        key = self.port.create(kind, fields)
        # Recorded before anything else can fail: it would be created twice (spec 012 FR-13).
        self._baseline(collection, item_id, key, None, item.version)
        issue = self.port.get(key)
        item = getattr(self.store, collection)[item_id]
        self._baseline(collection, item_id, key, issue.updated if issue else None, item.version)
        run.add(collection, SyncAction.CREATED_REMOTE, item_id, key, _title(item), note)
        return key

    def _kind(self, collection: str, item) -> str:
        """spec 012 FR-11: which of mapping.json's issue types an item is created as."""
        if collection == "tasks":
            return "subtask" if item.story_id in self.store.stories else "task"
        if collection == "stories":
            return "bug" if item.id in getattr(self.store, "bugs", ()) else "story"
        return "epic"

    def _under(self, parent_id: str) -> str | None:
        link = self.links.get("epics", parent_id)
        return link.key if link else None

    # -- an Epic and what is under it (spec 012 FR-11, FR-13) --------------------------------
    def _family(self, epic_id: str) -> list[tuple[str, object]]:
        """Live (collection, item): the Epic, its Stories, their Tasks."""
        epic = self.store.epics.get(epic_id)
        if epic is None or epic.status in _HIDDEN:
            raise NotFoundError(f"Epic not found: {epic_id}")
        stories = [s for s in self.store.stories.values()
                   if s.epic_id == epic_id and s.status not in _HIDDEN]
        parents = {epic_id, *(s.id for s in stories)}
        tasks = [t for t in self.store.tasks.values()
                 if t.story_id in parents and t.status not in (*_HIDDEN, "Cancelled")]
        return [("epics", epic), *(("stories", s) for s in stories), *(("tasks", t) for t in tasks)]

    def export(self, epic_id: str, project_key: str | None = None) -> JiraExport:
        """FR-11: what the tracker lacks, as issues to create. Reads only."""
        family = self._family(epic_id)
        items, skipped = [], []
        for collection, item in family:
            if self.links.get(collection, item.id):
                continue
            if item.source == SOURCE:
                skipped.append(SyncItem(
                    collection=collection, item_id=item.id, title=_title(item),
                    action=SyncAction.SKIPPED, detail="imported from Jira, link removed: attach its key"))
                continue
            kind = self._kind(collection, item)
            parent_id = {"stories": lambda: item.epic_id, "tasks": lambda: item.story_id,
                         "epics": lambda: None}[collection]()
            parent = (self.links.get("stories", parent_id) or self.links.get("epics", parent_id)
                      ) if parent_id else None
            items.append(ExportItem(
                collection=collection, item_id=item.id, kind=kind, issue_types=self._types(kind),
                subtask=kind == "subtask", parent_item_id=parent_id,
                parent_key=parent.key if parent else None, summary=_title(item),
                description=item.description or "", assignee=item.assignee, due_date=item.eta,
                priority=mapping.priority_name(item.priority), progress=item.progress,
                status_will_differ=item.progress not in (None, Progress.IDEA, Progress.NOT_STARTED)))
        epic = family[0][1]
        link = self.links.get("epics", epic_id)
        fields = IssueFields(summary="", parent_key=link.key if link else None)
        return JiraExport(epic_id=epic_id, items=items, skipped=skipped,
                          project_key=project_key or self._target_project("epics", epic, fields))

    def _types(self, kind: str) -> list[str]:
        first = {"epic": self.config.epic_issue_type, "story": self.config.story_issue_type}
        return mapping.issue_types(kind, first.get(kind, ""))

    def push_children(self, epic_id: str, dry_run: bool = False) -> SyncReport:
        """FR-13: create the unlinked items of an Epic, parents first. One that fails
        leaves its own children aside; the next run takes them up."""
        self._require()
        run = _Run(SyncDirection.PUSH, dry_run, None)
        failed: set[str] = set()
        skipped = {i.item_id: i for i in self.export(epic_id).skipped}
        for collection, item in self._family(epic_id):
            parent = getattr(item, "epic_id", None) or getattr(item, "story_id", None)
            if self.links.get(collection, item.id):
                continue
            if item.id in skipped:
                run.items.append(skipped[item.id])
                failed.add(item.id)
            elif parent in failed:
                failed.add(item.id)
                run.add(collection, SyncAction.SKIPPED, item.id, title=_title(item),
                        detail=f"its parent {parent} is not in Jira")
            else:
                try:
                    self._push_new(run, collection, item.id)
                except JiraError as exc:
                    linked = self.links.get(collection, item.id)
                    if linked is None:
                        failed.add(item.id)
                    run.add(collection, SyncAction.ERROR, item.id, linked.key if linked else None,
                            _title(item), exc.message)
        return run.report()

    # -- mapping ------------------------------------------------------------------------
    def _fields_from_issue(self, collection: str, issue: JiraIssue) -> dict:
        assignee = None
        if issue.assignee_id or issue.assignee_name:
            assignee = Assignee(display_name=issue.assignee_name or issue.assignee_id,
                                account_id=issue.assignee_id)
        fields = {"name" if collection == "tasks" else "title": issue.summary,
                  "description": issue.description or "", "assignee": assignee,
                  "eta": issue.due_date}
        level = mapping.priority(issue.priority)
        if level:
            fields["priority"] = level
        progress, _ = mapping.progress(issue.status, issue.status_category)
        if progress:
            fields["progress"] = progress  # spec 012 FR-5
        if collection == "stories":
            fields["sprint"] = issue.sprint  # spec 013 FR-10: pulled only
        return fields

    def _fields_from_item(self, collection: str,
                          item: Epic | Story | Task) -> tuple[IssueFields, str | None]:
        """FR-21: push the assignee only when its Jira account id is known."""
        fields = IssueFields(summary=_title(item), description=item.description or "",
                             due_date=item.eta)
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
    def _import_order(self, issue: JiraIssue) -> tuple:
        """Epics, then stories, then sub-tasks: parents come first."""
        return (2 if issue.is_subtask else int(not self._is_epic(issue)), issue.key)

    def jql(self, project_key: str | None = None, scope: ScopeFilter | None = None) -> str:
        """FR-25, spec 013 FR-1/FR-5: what a whole pull covers: the project given, else
        the configured scope, AND the filters."""
        if project_key and not PROJECT_RE.fullmatch(project_key):
            raise InvariantError(f"Invalid Jira project key: {project_key!r}")
        scope = scope or ScopeFilter()
        base = project_jql(project_key) if project_key else self.config.scope_jql
        if not base and not scope.narrow:
            raise InvariantError("Nothing says what to pull: give projectKey or one issue key, "
                                 "or set JIRA_PROJECT_KEY or JIRA_JQL")
        return build_jql(base, scope, self.config.epic_link_field)

    def scope_jql(self, project_key: str | None = None, scope: ScopeFilter | None = None) -> str:
        """spec 013 FR-5: the JQL of a pull, for a caller that reads Jira itself."""
        if not self.config.base_url:
            raise InvariantError("Jira import is not configured: set JIRA_BASE_URL")
        return self.jql(project_key, scope)

    def _search(self, run: _Run, jql: str) -> list[str]:
        """Keys returned by one search; the issues are kept for the run."""
        keys = []
        for issue in self.port.search(jql):
            run.issues[issue.key] = issue
            keys.append(issue.key)
        return keys

    def _prefetch(self, run: _Run, keys: list[str]) -> None:
        """spec 013 FR-7: read the issues the run lacks by `key in (…)`, 100 at a time.
        A failed batch is left to the single reads of `_fetch`, which report each error."""
        missing = list(dict.fromkeys(k for k in keys if k not in run.issues))
        for i in range(0, len(missing), BULK):
            batch = set(missing[i:i + BULK])
            try:
                issues = self.port.search(keys_jql(missing[i:i + BULK]))
            except JiraError:
                continue  # e.g. a deleted key makes Jira refuse the whole query
            run.issues.update({issue.key: issue for issue in issues if issue.key in batch})

    def _target_project(self, collection: str, item, fields: IssueFields) -> str | None:
        """FR-25: the parent's Jira project, else the configured one."""
        if fields.parent_key:
            return fields.parent_key.rsplit("-", 1)[0]
        if collection == "tasks":
            story = self.store.stories.get(item.story_id)
            parent = story.epic_id if story else item.story_id
        else:
            parent = item.initiative_id if collection == "epics" else item.epic_id
        initiative = self.store.initiatives.get(self.store.initiative_id_of(parent))
        if self.config.project_key:
            return self.config.project_key
        return self.links.project_of(initiative) if initiative else None  # spec 008

    @staticmethod
    def _products(run: _Run, issue: JiraIssue) -> list[str]:
        return [run.product or issue.project_name or _project(issue)]  # spec 011 FR-7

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

    def _in_scope(self, collection: str, item_id: str, initiative_id: str | None) -> bool:
        if not initiative_id:
            return True
        if collection == "epics":
            return self.store.initiative_id_of(item_id) == initiative_id
        if collection == "tasks":
            item_id = self.store.tasks[item_id].story_id
        initiative = self.store.initiative_for_story(item_id)
        return initiative is not None and initiative.id == initiative_id

    def _parent_in_scope(self, issue: JiraIssue, initiative_id: str) -> bool:
        if issue.is_subtask and issue.parent_key:
            story = self._story_for_key(issue.parent_key)
            return story is not None and self._in_scope("stories", story.id, initiative_id)
        epic = self._epic_for_key(issue.parent_key) if issue.parent_key else None
        if epic:
            return epic.initiative_id == initiative_id
        initiative = self.links.initiative_of(_project(issue))
        return (initiative.id if initiative else _project(issue)) == initiative_id
