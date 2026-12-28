"""Application layer: the use-case facade the API depends on. Queries read
projections from the store; commands validate intent and delegate runtime effects
to the WorkflowEngine port. No HTTP or persistence details leak in here."""
from __future__ import annotations

from app.domain.board import column_for, empty_columns
from app.domain.decisions import actions_for
from app.domain.enums import (
    PlanningPriority,
    DecisionKind,
    NotificationStatus,
    PlanningStatus,
    ScheduleStatus,
    StoryExecutionStatus,
)
from app.domain.events import MessageType
from app.domain.models import (
    DEFAULT_PRIORITY,
    Artifact,
    Capability,
    Decision,
    Epic,
    HumanRequest,
    Initiative,
    InitiativeBoardView,
    InitiativeSummary,
    Notification,
    Provider,
    Story,
    StoryCardView,
    StoryDraft,
    ScheduleView,
    StoryExecution,
    Task,
    TimelineEvent,
    WorkflowDefinition,
    WorkspaceRef,
)
from typing import TYPE_CHECKING

from app.application.activities import ActivityDefinitionService
from app.application.errors import ConflictError, InvariantError, NotFoundError
from app.domain.models import KEEP, Assignee
from app.infra.store import Store
if TYPE_CHECKING:
    from app.application.schedules import ScheduleService

from app.workflow.simulation import (
    ExecutionNotFound,
    HumanRequestNotFound,
    SimulationEngine,
)

# Archived (e.g. auto-archived scheduled Stories) and deleted Stories stay out of
# the board; their history remains reachable by id.
_HIDDEN_STORY_STATUSES = (PlanningStatus.ARCHIVED, PlanningStatus.DELETED)

_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}

_BULLET_MARKERS = ("-", "*", "•")


def _draft_from_message(message: str) -> StoryDraft:
    """Heuristic stand-in for an LLM: split a free-text brief into story fields.
    Bullet lines become acceptance criteria; the first sentence becomes a title."""
    text = message.strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    bullets = [ln[1:].strip() for ln in lines if ln[:1] in _BULLET_MARKERS and ln[1:].strip()]
    prose = [ln for ln in lines if ln[:1] not in _BULLET_MARKERS]
    first = prose[0] if prose else (lines[0] if lines else "")
    title = first.split(". ")[0][:80].strip()
    description = "\n".join(prose).strip() or text
    lower = text.lower()
    if any(k in lower for k in ("urgent", "critical", "asap", "high priority")):
        priority = PlanningPriority.P1
    elif "low priority" in lower or "nice to have" in lower:
        priority = PlanningPriority.P3
    else:
        priority = DEFAULT_PRIORITY
    return StoryDraft(
        title=title, description=description, priority=priority,
        acceptance_criteria=bullets,
    )


# Open notification states in display order; CLOSED is terminal (excluded).
_NOTIFICATION_ORDER = {
    NotificationStatus.UNREAD: 0,
    NotificationStatus.READ: 1,
    NotificationStatus.ACKED: 2,
}


class ControlCenter:
    def __init__(self, store: Store, engine: SimulationEngine) -> None:
        self.store = store
        self.engine = engine
        # Set by build_control_center (needs the SchedulerPort adapter).
        self.schedules: "ScheduleService | None" = None
        self.activities = ActivityDefinitionService(store)

    # -- operational probes (spec 003) ---------------------------------------
    def readiness(self) -> list[tuple[str, bool, str]]:
        """Dependency checks as (name, ok, detail). Each check catches its own
        failure and reports the actual cause, so a broken dependency never
        raises out of the probe (spec 003 FR-3, FR-4; P9)."""
        checks: list[tuple[str, bool, str]] = []
        db = self.store.db
        if db is None:
            checks.append(("storage", True, "in-memory (not durable)"))
        else:
            try:
                db.ping()
                checks.append(("storage", True, db.describe()))
            except Exception as exc:  # noqa: BLE001 - reported, not swallowed
                checks.append(("storage", False, f"{type(exc).__name__}: {exc}"))
        # The in-process simulation engine is reachable whenever this process
        # is; a remote engine adapter adds a real connectivity check here.
        checks.append(("engine", True, "in-process simulation"))
        return checks

    # -- queries -----------------------------------------------------------
    def get_initiatives(self) -> list[InitiativeSummary]:
        """Lightweight board-list rows (no columns), sorted by initiative order."""
        summaries: list[InitiativeSummary] = []
        for initiative in sorted(self.store.initiatives.values(), key=lambda i: i.order):
            if initiative.status == PlanningStatus.DELETED:
                continue
            stories = [  # spec 008 FR-3
                s for s in self.store.stories_of(initiative.id)
                if s.status not in _HIDDEN_STORY_STATUSES
            ]
            open_total = sum(self.store.open_requests_for_story(s.id) for s in stories)
            summaries.append(
                InitiativeSummary(
                    initiative=initiative, epic_id=initiative.id,
                    epics=self.store.epics_of(initiative.id),
                    story_count=len(stories), open_human_requests=open_total,
                )
            )
        return summaries

    def get_board(self, initiative_id: str) -> InitiativeBoardView:
        """Full Kanban projection for a single initiative."""
        initiative = self.store.initiatives.get(initiative_id)
        if not initiative or initiative.status == PlanningStatus.DELETED:
            raise NotFoundError(f"Initiative not found: {initiative_id}")
        columns = empty_columns()
        open_total = 0
        stories = sorted(
            (
                s for s in self.store.stories_of(initiative_id)
                if s.status not in _HIDDEN_STORY_STATUSES
            ),
            key=lambda s: s.priority,
        )
        for story in stories:
            exec_id = self.store.execution_by_story.get(story.id)
            execution = self.store.executions.get(exec_id) if exec_id else None
            open_reqs = self.store.open_requests_for_story(story.id)
            open_total += open_reqs
            column = column_for(story, execution, open_reqs)
            columns[column].append(
                StoryCardView(
                    story=story, column=column, execution=execution,
                    open_human_requests=open_reqs,
                )
            )
        return InitiativeBoardView(
            initiative=initiative, epic_id=initiative.id,
            epics=self.store.epics_of(initiative.id), columns=columns,
            open_human_requests=open_total,
        )

    def get_stories(self, initiative_id: str | None = None,
                    epic_id: str | None = None) -> list[StoryCardView]:
        """The boards' cards as one list (spec 010 FR-1, FR-2). Built on get_board,
        so an extension that overrides the board gets the matching list (FR-3)."""
        if epic_id:  # spec 012 FR-10
            epic = next((e for e in self.get_epics(initiative_id) if e.id == epic_id), None)
            if epic is None:
                raise NotFoundError(f"Epic not found: {epic_id}")
            return [c for c in self.get_stories(epic.initiative_id) if c.story.epic_id == epic_id]
        ids = [initiative_id] if initiative_id else [
            s.initiative.id for s in self.get_initiatives()]
        return [card for i in ids for cards in self.get_board(i).columns.values()
                for card in cards]

    def get_epics(self, initiative_id: str | None = None) -> list[Epic]:
        """spec 010 FR-7."""
        if initiative_id:
            return list(self.get_board(initiative_id).epics)
        return [e for s in self.get_initiatives() for e in s.epics]

    def get_tasks(self, story_id: str | None = None,
                  initiative_id: str | None = None,
                  epic_id: str | None = None) -> list[Task]:
        """Tasks of the boards' Stories (spec 010 FR-7)."""
        ids = [c.story.id for c in self.get_stories(initiative_id, epic_id)]
        if epic_id:
            ids.append(epic_id)  # a note may put a Task directly under its Epic
        if story_id:
            if story_id not in ids:
                raise NotFoundError(f"Story not found: {story_id}")
            ids = [story_id]
        return self.tasks_of(ids)

    def tasks_of(self, story_ids: list[str]) -> list[Task]:
        return [t for i in story_ids for t in self.get_story_tasks(i)]

    def get_executions(self, story_id: str | None = None,
                       status: StoryExecutionStatus | None = None) -> list[StoryExecution]:
        """Newest first, history included (spec 010 FR-7)."""
        found = [e for e in self.store.executions.values()
                 if (story_id is None or e.story_id == story_id)
                 and (status is None or e.status == status)]
        return sorted(found, key=lambda e: e.started_at or "", reverse=True)

    def get_all_artifacts(self, story_id: str | None = None) -> list[Artifact]:
        """Newest first (spec 010 FR-7)."""
        found = [a for key, items in self.store.artifacts_by_story.items()
                 if story_id in (None, key) for a in items]
        return sorted(found, key=lambda a: a.created_at, reverse=True)

    def get_decisions(self, story_id: str | None = None) -> list[Decision]:
        """Recorded Decisions, newest first (spec 010 FR-7)."""
        found = [d for d in self.store.decisions.values()
                 if story_id in (None, self.story_of_decision(d))]
        return sorted(found, key=lambda d: d.created_at, reverse=True)

    def story_of_decision(self, decision: Decision) -> str | None:
        request = self.store.human_requests.get(decision.human_request_id)
        return request.story_id if request else None

    def get_schedules(self, initiative_id: str | None = None,
                      include_archived: bool = False) -> list[ScheduleView]:
        assert self.schedules is not None, "ScheduleService not wired"
        return self.schedules.list_schedules(initiative_id, include_archived)

    # -- workspaces (spec 011) ------------------------------------------------
    def in_workspace(self, name: str | None) -> "ControlCenter":
        """This control center limited to one product; itself when none is named."""
        from app.application.workspaces import ProductWorkspace

        if not name:
            return self
        view = ProductWorkspace(self, name)
        if not view.get_initiatives():  # FR-5
            raise NotFoundError(f"Workspace not found: {name}")
        return view  # type: ignore[return-value]  # same interface, by delegation

    def get_workspaces(self) -> list[WorkspaceRef]:
        """Products in use, under their first spelling (FR-9)."""
        from app.application.workspaces import product_key

        names: dict[str, str] = {}
        items = [i for s in self.get_initiatives() for i in (s.initiative, *s.epics)]
        items += [c.story for c in self.get_stories()]
        items += self.tasks_of([c.story.id for c in self.get_stories()])
        for item in items:
            for product in item.products:
                names.setdefault(product_key(product), product)
        return [WorkspaceRef(name=names[k], type="product") for k in sorted(names)]

    def create_initiative(
        self, title: str, description: str,
        workflow_definition_id: str | None = None,
        assignee: Assignee | None = None,
        products: list[str] | None = None,
    ) -> Initiative:
        if (
            workflow_definition_id is not None
            and workflow_definition_id not in self.store.workflow_definitions
        ):
            raise NotFoundError(
                f"Workflow definition not found: {workflow_definition_id}"
            )
        return self.store.create_initiative(
            title, description, workflow_definition_id, assignee, products=products
        )

    def update_initiative(
        self, initiative_id: str, title: str, description: str,
        workflow_definition_id: str | None = None,
        assignee=KEEP, products=KEEP,
    ) -> Initiative:
        from app.infra.store import MISC_INITIATIVE_ID

        initiative = self.store.initiatives.get(initiative_id)
        if not initiative or initiative.status == PlanningStatus.DELETED:
            raise NotFoundError(f"Initiative not found: {initiative_id}")
        if initiative_id == MISC_INITIATIVE_ID:
            raise InvariantError("The Misc initiative cannot be edited")
        if (
            workflow_definition_id is not None
            and workflow_definition_id not in self.store.workflow_definitions
        ):
            raise NotFoundError(
                f"Workflow definition not found: {workflow_definition_id}"
            )
        return self.store.update_initiative(
            initiative_id, title, description, workflow_definition_id, assignee, products
        )

    def delete_initiative(self, initiative_id: str) -> list[InitiativeSummary]:
        """Soft-delete an initiative (status -> DELETED) and reparent its stories
        onto the default `Misc` initiative. Returns the refreshed summary list."""
        from app.infra.store import MISC_INITIATIVE_ID

        initiative = self.store.initiatives.get(initiative_id)
        if not initiative or initiative.status == PlanningStatus.DELETED:
            raise NotFoundError(f"Initiative not found: {initiative_id}")
        if initiative_id == MISC_INITIATIVE_ID:
            raise InvariantError("The Misc initiative cannot be deleted")
        self.store.soft_delete_initiative(initiative_id)
        if self.schedules is not None:
            self.schedules.archive_for_initiative(initiative_id)
        return self.get_initiatives()

    def create_story(
        self, epic_id: str, title: str, description: str = "",
        priority: PlanningPriority = DEFAULT_PRIORITY, acceptance_criteria: list[str] | None = None,
        workflow_definition_id: str | None = None,
        template_input: dict | None = None,
        assignee: Assignee | None = None,
        products: list[str] | None = None,
    ) -> Story:
        # spec 008 FR-2: the parent is an Epic or an Initiative.
        parent = self.store.epics.get(epic_id) or self.store.initiatives.get(epic_id)
        if not parent or parent.status == PlanningStatus.DELETED:
            raise NotFoundError(f"Epic or Initiative not found: {epic_id}")
        if workflow_definition_id is not None:
            wd = self.store.workflow_definitions.get(workflow_definition_id)
            if not wd:
                raise NotFoundError(
                    f"Workflow definition not found: {workflow_definition_id}"
                )
            self._validate_template_input(wd, template_input or {})
        return self.store.create_story(
            epic_id, title, description, priority, acceptance_criteria,
            workflow_definition_id, template_input, assignee=assignee, products=products,
        )

    def update_story(
        self, story_id: str, title: str, description: str = "",
        priority: PlanningPriority = DEFAULT_PRIORITY, acceptance_criteria: list[str] | None = None,
        assignee=KEEP, products=KEEP,
    ) -> Story:
        story = self.store.stories.get(story_id)
        if not story or story.status == PlanningStatus.DELETED:
            raise NotFoundError(f"Story not found: {story_id}")
        return self.store.update_story(
            story_id, title, description, priority, acceptance_criteria, assignee, products
        )

    def delete_story(self, story_id: str) -> None:
        story = self.store.stories.get(story_id)
        if not story or story.status == PlanningStatus.DELETED:
            raise NotFoundError(f"Story not found: {story_id}")
        self.store.soft_delete_story(story_id)

    @staticmethod
    def _validate_template_input(wd: WorkflowDefinition, values: dict) -> None:
        """Lightweight JSON Schema check: ensure declared `required` keys are
        present. Full validation is done client-side by react-jsonschema-form."""
        required = wd.input.get("required", []) if isinstance(wd.input, dict) else []
        missing = [key for key in required if key not in values]
        if missing:
            raise InvariantError(
                f"Missing required template input: {', '.join(missing)}"
            )

    def draft_story(self, initiative_id: str, message: str) -> StoryDraft:
        """LLM-assisted prefill for the create-story form. Until an LLM provider
        is wired, this is a deterministic heuristic over the free-text message."""
        if initiative_id not in self.store.initiatives:
            raise NotFoundError(f"Initiative not found: {initiative_id}")
        return _draft_from_message(message)

    def reorder_initiatives(self, ids: list[str]) -> list[InitiativeSummary]:
        self.store.reorder_initiatives(ids)
        return self.get_initiatives()

    # -- workflow definitions ---------------------------------------------
    def get_workflow_definitions(self) -> list[WorkflowDefinition]:
        return sorted(self.store.workflow_definitions.values(), key=lambda w: w.name)

    def get_workflow_definition(self, wd_id: str) -> WorkflowDefinition:
        wd = self.store.workflow_definitions.get(wd_id)
        if not wd:
            raise NotFoundError(f"Workflow definition not found: {wd_id}")
        return wd

    def create_workflow_definition(
        self, name: str, input: dict, definition: str,
    ) -> WorkflowDefinition:
        return self.store.create_workflow_definition(name, input, definition)

    def update_workflow_definition(
        self, wd_id: str,
        name: str | None = None, input: dict | None = None,
        definition: str | None = None,
    ) -> WorkflowDefinition:
        if wd_id not in self.store.workflow_definitions:
            raise NotFoundError(f"Workflow definition not found: {wd_id}")
        return self.store.update_workflow_definition(wd_id, name, input, definition)

    def delete_workflow_definition(self, wd_id: str) -> None:
        if wd_id not in self.store.workflow_definitions:
            raise NotFoundError(f"Workflow definition not found: {wd_id}")
        referencing = [
            i.title for i in self.store.initiatives.values()
            if i.workflow_definition_id == wd_id
        ] + [
            s.title for s in self.store.stories.values()
            if s.workflow_definition_id == wd_id
        ] + [
            f"schedule '{s.name}'" for s in self.store.schedules.values()
            if s.workflow_definition_id == wd_id and s.status != ScheduleStatus.ARCHIVED
        ]
        if referencing:
            raise ConflictError(
                f"Workflow definition is still referenced by: {', '.join(referencing)}"
            )
        self.store.delete_workflow_definition(wd_id)

    def get_story_tasks(self, story_id: str) -> list[Task]:
        return self.engine._story_tasks(story_id)

    def get_execution(self, execution_id: str) -> StoryExecution:
        exec = self.store.executions.get(execution_id)
        if not exec:
            raise NotFoundError(f"Execution not found: {execution_id}")
        return exec

    def get_timeline(self, execution_id: str) -> list[TimelineEvent]:
        return list(reversed(self.store.timelines.get(execution_id, [])))

    def get_artifacts(self, story_id: str) -> list[Artifact]:
        return list(self.store.artifacts_by_story.get(story_id, []))

    def get_artifact(self, artifact_id: str) -> Artifact:
        for artifacts in self.store.artifacts_by_story.values():
            for a in artifacts:
                if a.id == artifact_id:
                    return a
        raise NotFoundError(f"Artifact not found: {artifact_id}")

    def get_attention(self) -> list[HumanRequest]:
        open_requests = [
            self._with_actions(r) for r in self.store.human_requests.values()
            if r.status not in ("Closed", "Resolved")
        ]
        return sorted(
            open_requests,
            key=lambda r: (_PRIORITY_RANK.get(str(r.priority), 1), r.created_at),
        )

    def get_open_decisions(self, execution_id: str) -> list[HumanRequest]:
        """Open decisions-to-make for an execution, each carrying its action enum."""
        return [
            self._with_actions(r) for r in self.store.human_requests.values()
            if r.execution_id == execution_id and r.status not in ("Closed", "Resolved")
        ]

    def get_decision_history(self, execution_id: str) -> list[Decision]:
        """Recorded, immutable decisions (audit trail) for an execution."""
        req_ids = {
            r.id for r in self.store.human_requests.values()
            if r.execution_id == execution_id
        }
        return [d for d in self.store.decisions.values() if d.human_request_id in req_ids]

    @staticmethod
    def _with_actions(request: HumanRequest) -> HumanRequest:
        return request.model_copy(update={"actions": actions_for(request.type)})

    def get_capabilities(self) -> list[Capability]:
        return list(self.store.capabilities.values())

    def get_providers(self) -> list[Provider]:
        return list(self.store.providers.values())

    def get_notifications(self) -> list[Notification]:
        """Open notifications only (excludes CLOSED), ordered by status
        (UNREAD, READ, ACKED) then ascending by time."""
        open_notifications = [
            n for n in self.store.notifications
            if n.status != NotificationStatus.CLOSED
        ]
        return sorted(
            open_notifications,
            key=lambda n: (_NOTIFICATION_ORDER[n.status], n.created_at),
        )

    # -- commands ----------------------------------------------------------
    def mark_task_ready(self, task_id: str) -> None:
        self.engine.mark_task_ready(task_id)

    def start_story(self, story_id: str) -> StoryExecution:
        try:
            return self.engine.start_story(story_id)
        except ExecutionNotFound as e:
            raise NotFoundError(f"Story not found: {e}") from e

    def start_task(self, task_id: str) -> None:
        self.engine.start_task(task_id)

    def cancel_execution(self, execution_id: str) -> None:
        self.engine.cancel(execution_id)

    def retry_execution(self, execution_id: str) -> None:
        self.engine.retry(execution_id)

    def submit_decision(
        self, human_request_id: str, decision: DecisionKind,
        comment: str | None = None, selected_option: str | None = None,
        action_name: str | None = None,
    ) -> Decision:
        try:
            return self.engine.apply_decision(
                human_request_id, decision, comment=comment,
                selected_option=selected_option, action_name=action_name,
            )
        except HumanRequestNotFound as e:
            raise NotFoundError(f"Human request not found: {e}") from e

    def open_notification(self, notification_id: str) -> None:
        self._transition_notification(
            notification_id, NotificationStatus.UNREAD, NotificationStatus.READ
        )

    def ack_notification(self, notification_id: str) -> None:
        self._transition_notification(
            notification_id, NotificationStatus.READ, NotificationStatus.ACKED
        )

    def close_notification(self, notification_id: str) -> None:
        self._transition_notification(
            notification_id, NotificationStatus.ACKED, NotificationStatus.CLOSED
        )

    def _transition_notification(
        self, notification_id: str,
        expected: NotificationStatus, target: NotificationStatus,
    ) -> None:
        n = next((x for x in self.store.notifications if x.id == notification_id), None)
        if not n:
            raise NotFoundError(f"Notification not found: {notification_id}")
        if n.status != expected:
            raise InvariantError(
                f"Notification {notification_id} is {n.status}; "
                f"{target} requires {expected}"
            )
        n.status = target
        self.store.bus.emit(MessageType.NOTIFICATION_CREATED, n.id, {"status": str(target)})


def build_control_center() -> ControlCenter:
    """Compose the object graph (store + engine + service), restore persisted
    state (PostgreSQL when DATABASE_URL is set, else SQLite — spec 004 FR-1;
    seed on first run), and wire write-through persistence: every state change
    signalled on the event bus flushes the store to the database."""
    import logging
    from pathlib import Path

    from app.config import settings
    from app.infra.seed import seed

    # Share uvicorn's logger so these lines appear with the same formatting/level
    # as the rest of the startup output (a bare app logger has no handler attached).
    log = logging.getLogger("uvicorn.error")

    store = Store()
    engine = SimulationEngine(store)

    # spec 004 FR-1: DATABASE_URL selects Postgres; without it, behavior is
    # unchanged (SQLite file at settings.sqlite_path).
    if settings.database_url:
        from app.infra.pg import PgDatabase, redact_dsn

        log.info("Using PostgreSQL store (%s)", redact_dsn(settings.database_url))
        db = PgDatabase(settings.database_url)
        db_label = "PostgreSQL"
    else:
        from app.infra.db import Database

        # Log the absolute path so it's obvious where state lives — the default
        # is relative to the process CWD, a common source of "why is my data
        # gone?".
        db_path = Path(settings.sqlite_path).resolve()
        log.info("Opening SQLite store at %s", db_path)
        db = Database(settings.sqlite_path)
        db_label = "SQLite"
    store.db = db
    if db.has_data():
        db.load_into(store)
        log.info(
            "Restored state from %s: %d initiatives, %d stories",
            db_label,
            len(store.initiatives),
            len(store.stories),
        )
    else:
        log.info("No existing data — seeding initial state")
        seed(store, engine)
        db.save(store)
        log.info(
            "Seeded and persisted to %s: %d initiatives, %d stories",
            db_label,
            len(store.initiatives),
            len(store.stories),
        )

    # Persist on every state change. Subscribed after seed so the initial load
    # is a single write, not one per seeded aggregate.
    store.bus.subscribe(lambda _message: db.save(store))

    cc = ControlCenter(store, engine)
    cc.schedules = build_schedule_service(cc)
    return cc


def build_schedule_service(cc: ControlCenter) -> "ScheduleService":
    """Schedules on the in-process SchedulerPort adapter (the default)."""
    from datetime import datetime, timezone

    from app.application.schedules import ScheduleService
    from app.workflow.in_process_scheduler import InProcessScheduler

    def clock() -> datetime:
        return datetime.now(timezone.utc)

    return ScheduleService(cc, InProcessScheduler(cc.store, clock), clock)
