"""Jira extension models (spec 005). Wire types extend the core models by
subclassing, so core responses stay unchanged when the extension is not loaded."""
from __future__ import annotations

from app.domain.enums import BoardColumn, Progress, StrEnum
from app.domain.models import (  # noqa: F401  (Assignee/KEEP re-exported)
    KEEP,
    Assignee,
    Epic,
    Initiative,
    InitiativeBoardView,
    InitiativeSummary,
    Schema,
    Story,
    StoryCardView,
    Task,
)


# --- enums ------------------------------------------------------------------------
class SyncDirection(StrEnum):
    PULL = "pull"
    PUSH = "push"
    BOTH = "both"


class SyncPreference(StrEnum):
    LOCAL = "local"
    REMOTE = "remote"


class SyncAction(StrEnum):
    CREATED_LOCAL = "created-local"
    UPDATED_LOCAL = "updated-local"
    CREATED_REMOTE = "created-remote"
    UPDATED_REMOTE = "updated-remote"
    UNCHANGED = "unchanged"
    CONFLICT = "conflict"
    SKIPPED = "skipped"
    ERROR = "error"


# --- link record: a view of the item's `external_link` (spec 007 FR-4) ---------------
class JiraLink(Schema):
    """One planning item (collection + id) <-> one Jira key, plus the sync
    baseline (FR-17): Jira's `updated` and the item's version at the last sync."""

    id: str  # "{collection}:{item_id}"
    collection: str
    item_id: str
    key: str
    linked_at: str
    remote_updated: str | None = None
    local_version: int | None = None
    synced_at: str | None = None


# --- extended read models (subclasses of the core wire types) -------------------------
class JiraFields(Schema):
    jira_key: str | None = None
    jira_url: str | None = None


class JiraInitiative(Initiative, JiraFields):  # assignee is core (spec 006)
    pass


class JiraEpic(Epic, JiraFields):
    pass


class JiraStory(Story, JiraFields):
    pass


class JiraTask(Task, JiraFields):
    pass


class JiraInitiativeSummary(InitiativeSummary):
    initiative: JiraInitiative
    epics: list[JiraEpic] = []


class JiraStoryCardView(StoryCardView):
    story: JiraStory


class JiraInitiativeBoardView(InitiativeBoardView):
    initiative: JiraInitiative
    epics: list[JiraEpic] = []
    columns: dict[BoardColumn, list[JiraStoryCardView]]


# --- extension endpoints -----------------------------------------------------------------
class JiraLinkBody(Schema):
    key: str


class JiraImportBody(Schema):
    """spec 005 FR-24: issues as Jira's REST API returns them."""

    issues: list[dict]
    product: str | None = None  # spec 011 FR-7; default: the Jira project's name
    dry_run: bool = False
    prefer: SyncPreference | None = None


class ScopeFields(Schema):
    """spec 013 FR-1: narrows what a pull reads from Jira."""

    epic: str | None = None  # an Epic key: it, its children and their sub-tasks
    sprint: str | None = None  # open | future | closed | an id | a name
    updated_since: str | None = None  # YYYY-MM-DD or -Nm/-Nh/-Nd/-Nw
    updated_until: str | None = None

    def scope(self):
        from app.extensions.jira.scope import ScopeFilter
        return ScopeFilter(self.epic, self.sprint, self.updated_since, self.updated_until)


class JiraPullBody(ScopeFields):
    key: str | None = None
    project_key: str | None = None  # spec 005 FR-25
    product: str | None = None
    dry_run: bool = False
    prefer: SyncPreference | None = None


class JiraJql(Schema):
    """spec 013 FR-5: the JQL a pull with the same filters runs."""

    jql: str


class JiraPushBody(Schema):
    children: bool = False  # spec 012 FR-13: an Epic with its unlinked Stories and Tasks
    dry_run: bool = False
    prefer: SyncPreference | None = None


class JiraSyncBody(ScopeFields):
    direction: SyncDirection = SyncDirection.BOTH
    dry_run: bool = False
    prefer: SyncPreference | None = None
    push_new: bool = False
    initiative_id: str | None = None
    project_key: str | None = None  # spec 005 FR-25
    product: str | None = None  # spec 011 FR-7


class JiraLinkView(Schema):
    collection: str
    item_id: str
    title: str | None = None
    key: str
    url: str | None = None


class JiraStatus(Schema):
    links_enabled: bool
    import_enabled: bool = False  # spec 005 FR-24
    sync_enabled: bool
    host: str | None = None
    deployment: str
    project_key: str | None = None
    missing: list[str] = []


class SyncItem(Schema):
    collection: str
    item_id: str | None = None
    key: str | None = None
    title: str | None = None
    action: SyncAction
    detail: str | None = None


class SyncReport(Schema):
    direction: SyncDirection
    dry_run: bool
    items: list[SyncItem] = []
    counts: dict[str, int] = {}


class ExportItem(Schema):
    """spec 012 FR-11: one issue to create, with the type names to try, best first."""

    collection: str
    item_id: str
    kind: str
    issue_types: list[str]
    subtask: bool = False
    parent_item_id: str | None = None
    parent_key: str | None = None  # None: created earlier in the same export
    summary: str
    description: str = ""
    assignee: Assignee | None = None
    due_date: str | None = None
    priority: str | None = None
    progress: Progress | None = None
    status_will_differ: bool = False  # the status is not sent


class JiraExport(Schema):
    epic_id: str
    project_key: str | None = None
    items: list[ExportItem] = []
    skipped: list[SyncItem] = []
