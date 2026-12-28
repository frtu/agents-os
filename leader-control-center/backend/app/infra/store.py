"""In-memory working set + event bus. Aggregates live in these dicts at runtime;
durability is provided by the SQLite `Database` (app/infra/db.py) wired in as a
write-through behind the event bus, so the application and domain layers are
untouched. A Postgres/normalized store can replace the seam later the same way."""
from __future__ import annotations

import itertools
import uuid
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from app.infra.db import Database
    from app.infra.pg import PgDatabase

from app.domain.board import planning_status
from app.domain.enums import NotificationStatus, PlanningPriority, PlanningStatus, Progress
from app.domain.events import MessageType, RealtimeMessage
from app.domain.models import (
    Epic,
    AcceptanceCriteria,
    ActivityDefinition,
    Artifact,
    Assignee,
    Capability,
    Decision,
    HumanRequest,
    Initiative,
    Notification,
    Provider,
    Schedule,
    ScheduleRun,
    Story,
    StoryExecution,
    Task,
    TimelineEvent,
    WorkflowDefinition,
)
from app.domain.models import DEFAULT_PRIORITY, KEEP, NoteLink

_counter = itertools.count(1)

# Stable id of the default initiative that hosts stories orphaned by a deletion.
MISC_INITIATIVE_ID = "init_misc"


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def clean_products(products: list[str] | None) -> list[str]:
    """Trimmed names, without blanks or repeats (spec 011 FR-1)."""
    return list(dict.fromkeys(" ".join(p.split()) for p in products or [] if p.strip()))


def now(offset_ms: int = 0) -> str:
    """ISO-8601 UTC timestamp with a trailing Z, matching the frontend mock."""
    dt = datetime.now(timezone.utc) + timedelta(milliseconds=offset_ms)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class EventBus:
    """Synchronous fan-out. Subscribers (WebSocket connections) receive every
    message; the sequence is monotonic and global (sufficient for the client,
    which uses messages only to invalidate cached queries)."""

    def __init__(self) -> None:
        self._subscribers: set[Callable[[RealtimeMessage], None]] = set()
        self._seq = itertools.count(1)

    def subscribe(self, callback: Callable[[RealtimeMessage], None]) -> Callable[[], None]:
        self._subscribers.add(callback)

        def unsubscribe() -> None:
            self._subscribers.discard(callback)

        return unsubscribe

    def emit(
        self, type: MessageType, aggregate_id: str, payload: dict | None = None
    ) -> None:
        msg = RealtimeMessage(
            type=type,
            aggregate_id=aggregate_id,
            sequence=next(self._seq),
            payload=payload,
        )
        for callback in list(self._subscribers):
            callback(msg)


class Store:
    """Holds every aggregate + projection in memory."""

    def __init__(self) -> None:
        self.initiatives: dict[str, Initiative] = {}
        self.epics: dict[str, Epic] = {}
        self.stories: dict[str, Story] = {}
        self.tasks: dict[str, Task] = {}
        self.note_links: dict[str, NoteLink] = {}  # spec 012 FR-7
        self.capabilities: dict[str, Capability] = {}
        self.providers: dict[str, Provider] = {}
        self.workflow_definitions: dict[str, WorkflowDefinition] = {}
        self.activity_definitions: dict[str, ActivityDefinition] = {}
        self.schedules: dict[str, Schedule] = {}
        self.schedule_runs: dict[str, ScheduleRun] = {}
        self.executions: dict[str, StoryExecution] = {}
        self.execution_by_story: dict[str, str] = {}
        self.human_requests: dict[str, HumanRequest] = {}
        self.decisions: dict[str, Decision] = {}
        self.artifacts_by_story: dict[str, list[Artifact]] = {}
        self.timelines: dict[str, list[TimelineEvent]] = {}
        self.notifications: list[Notification] = []
        self.bus = EventBus()
        self.seeded = False
        # spec 004 FR-5: SQLite Database or Postgres PgDatabase — both expose
        # the same seam; set by build_control_center.
        self.db: "Database | PgDatabase | None" = None

    # -- projections helpers used across layers ---------------------------
    def add_timeline(
        self, execution_id: str, type: str, category, detail: str | None = None
    ) -> None:
        entry = TimelineEvent(
            id=uid("tl"),
            execution_id=execution_id,
            type=type,
            category=category,
            detail=detail,
            occurred_at=now(),
        )
        self.timelines.setdefault(execution_id, []).append(entry)
        self.bus.emit(MessageType.TIMELINE_UPDATED, execution_id)

    def push_notification(self, type: str, message: str) -> None:
        n = Notification(
            id=uid("ntf"), type=type, message=message,
            status=NotificationStatus.UNREAD, created_at=now(),
        )
        self.notifications.insert(0, n)
        self.bus.emit(MessageType.NOTIFICATION_CREATED, n.id, {"message": message})

    def open_requests_for_story(self, story_id: str) -> int:
        return sum(
            1
            for r in self.human_requests.values()
            if r.story_id == story_id and r.status not in ("Closed", "Resolved")
        )

    def initiative_for_story(self, story_id: str) -> Initiative | None:
        story = self.stories.get(story_id)
        if not story:
            return None
        return self.initiatives.get(self.initiative_id_of(story.epic_id))

    def initiative_id_of(self, parent_id: str) -> str:
        """A Story's parent is an Epic or, without one, the Initiative itself
        (spec 008 FR-2): this resolves either to the Initiative's id."""
        epic = self.epics.get(parent_id)
        return epic.initiative_id if epic else parent_id

    def stories_of(self, initiative_id: str) -> list[Story]:
        """Stories of all its Epics plus those directly under it (spec 008 FR-3)."""
        return [s for s in self.stories.values()
                if self.initiative_id_of(s.epic_id) == initiative_id]

    def epics_of(self, initiative_id: str) -> list[Epic]:
        return [e for e in self.epics.values()
                if e.initiative_id == initiative_id and e.status != PlanningStatus.DELETED]

    # -- initiative commands ----------------------------------------------
    def create_initiative(
        self, title: str, description: str,
        workflow_definition_id: str | None = None,
        assignee: Assignee | None = None,
        id: str | None = None, source: str | None = None,
        eta: str | None = None, products: list[str] | None = None,
        progress: Progress | None = None,
    ) -> Initiative:
        """Create an initiative, with no epic (spec 008 FR-1).
        `id`/`source`: set for imported items (spec 007 FR-3)."""
        init_id = id or uid("init")
        initiative = Initiative(
            id=init_id, portfolio_id="portfolio_default",
            title=title, description=description, status=planning_status(progress), progress=progress,
            order=len(self.initiatives),
            workflow_definition_id=workflow_definition_id,
            assignee=assignee, source=source,
            eta=eta, products=clean_products(products),
            created_at=now(), updated_at=now(),
        )
        self.initiatives[init_id] = initiative
        self.bus.emit(MessageType.STORY_UPDATED, init_id)
        return initiative

    def create_epic(
        self, initiative_id: str, title: str, description: str = "",
        priority: PlanningPriority | None = None, assignee: Assignee | None = None,
        id: str | None = None, source: str | None = None,
        eta: str | None = None, products: list[str] | None = None,
        progress: Progress | None = None,
    ) -> Epic:
        """Add an epic to an initiative (spec 008 FR-4, FR-7)."""
        epic = Epic(
            id=id or uid("epic"), initiative_id=initiative_id, title=title,
            description=description, priority=priority, assignee=assignee,
            source=source, eta=eta, products=clean_products(products), progress=progress,
            status=planning_status(progress), created_at=now(), updated_at=now(),
        )
        self.epics[epic.id] = epic
        self.bus.emit(MessageType.STORY_UPDATED, initiative_id)
        return epic

    def update_initiative(
        self, initiative_id: str, title: str, description: str,
        workflow_definition_id: str | None = None,
        assignee=KEEP, products=KEEP,
    ) -> Initiative:
        """Update an initiative's editable planning fields. Bumps version; leaves runtime aggregates untouched.
        `assignee`: KEEP = unchanged, None = cleared (spec 006 FR-3)."""
        existing = self.initiatives[initiative_id]
        updates = {
            "title": title,
            "description": description,
            "workflow_definition_id": workflow_definition_id,
            "version": existing.version + 1,
            "updated_at": now(),
        }
        if assignee is not KEEP:
            updates["assignee"] = assignee
        if products is not KEEP:
            updates["products"] = clean_products(products)
        updated = existing.model_copy(update=updates)
        self.initiatives[initiative_id] = updated
        self.bus.emit(MessageType.STORY_UPDATED, initiative_id)
        return updated

    def ensure_misc_initiative(self) -> Initiative:
        """The `Misc` initiative is created lazily the first time a deletion
        orphans a story, so it never clutters a fresh install."""
        misc = self.initiatives.get(MISC_INITIATIVE_ID)
        if misc:
            return misc
        misc = Initiative(
            id=MISC_INITIATIVE_ID, portfolio_id="portfolio_default",
            title="Misc", description="Stories without a parent initiative.",
            status="Ready", order=len(self.initiatives),
            created_at=now(), updated_at=now(),
        )
        self.initiatives[MISC_INITIATIVE_ID] = misc
        return misc

    def soft_delete_initiative(self, initiative_id: str) -> None:
        """Mark an initiative DELETED and reparent its stories onto Misc so no
        planning work is lost. Runtime aggregates are left untouched."""
        initiative = self.initiatives[initiative_id]
        orphans = self.stories_of(initiative_id)
        if orphans:
            misc = self.ensure_misc_initiative()
            for story in orphans:
                self.stories[story.id] = story.model_copy(
                    update={"epic_id": misc.id, "updated_at": now()}
                )
        for epic in self.epics_of(initiative_id):  # spec 008 FR-6
            self.epics[epic.id] = epic.model_copy(
                update={"status": PlanningStatus.DELETED, "updated_at": now()}
            )
        self.initiatives[initiative_id] = initiative.model_copy(
            update={"status": PlanningStatus.DELETED, "updated_at": now()}
        )
        self.bus.emit(MessageType.STORY_UPDATED, initiative_id)

    def reorder_initiatives(self, ids: list[str]) -> None:
        """Assign order = position for each known id (unlisted ones keep theirs)."""
        for index, init_id in enumerate(ids):
            initiative = self.initiatives.get(init_id)
            if initiative:
                self.initiatives[init_id] = initiative.model_copy(
                    update={"order": index, "updated_at": now()}
                )
        self.bus.emit(MessageType.STORY_UPDATED, "initiatives")

    # -- story commands ---------------------------------------------------
    def create_story(
        self, epic_id: str, title: str, description: str = "",
        priority: PlanningPriority = DEFAULT_PRIORITY, acceptance_criteria: list[str] | None = None,
        workflow_definition_id: str | None = None,
        template_input: dict | None = None,
        schedule_id: str | None = None,
        scheduled_for: str | None = None,
        assignee: Assignee | None = None,
        id: str | None = None, source: str | None = None,
        eta: str | None = None, products: list[str] | None = None,
        progress: Progress | None = None, sprint: str | None = None,
    ) -> Story:
        """Create a Draft story on an epic (lands in the Todo column).
        `id`/`source`: set for imported items (spec 007 FR-3)."""
        story_id = id or uid("story")
        story = Story(
            id=story_id, epic_id=epic_id, title=title, description=description,
            priority=priority, status=planning_status(progress), progress=progress,
            acceptance_criteria=[
                AcceptanceCriteria(id=uid("ac"), description=d)
                for d in (acceptance_criteria or [])
                if d.strip()
            ],
            workflow_definition_id=workflow_definition_id,
            template_input=template_input,
            schedule_id=schedule_id,
            scheduled_for=scheduled_for,
            assignee=assignee, source=source,
            eta=eta, products=clean_products(products), sprint=sprint,
            created_at=now(), updated_at=now(),
        )
        self.stories[story_id] = story
        self.bus.emit(MessageType.STORY_UPDATED, story_id)
        return story

    def create_task(
        self, story_id: str, name: str, description: str = "",
        priority: PlanningPriority | None = None, assignee: Assignee | None = None,
        id: str | None = None, source: str | None = None,
        eta: str | None = None, products: list[str] | None = None,
        progress: Progress | None = None,
    ) -> Task:
        """Append a Draft goal-oriented task to a story (spec 007 FR-5)."""
        siblings = [t.order for t in self.tasks.values() if t.story_id == story_id]
        task = Task(
            id=id or uid("task"), story_id=story_id, name=name,
            planning_mode="GoalOriented", status=planning_status(progress).value,
            progress=progress, goal=name,
            order=max(siblings, default=-1) + 1, description=description,
            priority=priority, assignee=assignee, source=source,
            eta=eta, products=clean_products(products),
            created_at=now(), updated_at=now(),
        )
        self.tasks[task.id] = task
        self.bus.emit(MessageType.STORY_UPDATED, story_id)
        return task

    def update_story(
        self, story_id: str, title: str, description: str,
        priority: PlanningPriority, acceptance_criteria: list[str] | None = None,
        assignee=KEEP, products=KEEP,
    ) -> Story:
        """Update a story's editable planning fields. Acceptance criteria are
        replaced wholesale (re-issued fresh ids). Bumps version.
        `assignee`: KEEP = unchanged, None = cleared (spec 006 FR-3)."""
        existing = self.stories[story_id]
        updates = {
            "title": title,
            "description": description,
            "priority": priority,
            "acceptance_criteria": [
                AcceptanceCriteria(id=uid("ac"), description=d)
                for d in (acceptance_criteria or [])
                if d.strip()
            ],
            "version": existing.version + 1,
            "updated_at": now(),
        }
        if assignee is not KEEP:
            updates["assignee"] = assignee
        if products is not KEEP:
            updates["products"] = clean_products(products)
        updated = existing.model_copy(update=updates)
        self.stories[story_id] = updated
        self.bus.emit(MessageType.STORY_UPDATED, story_id)
        return updated

    def archive_story(self, story_id: str) -> None:
        """Planning state -> Archived: hidden from the board, history kept."""
        existing = self.stories[story_id]
        self.stories[story_id] = existing.model_copy(
            update={"status": PlanningStatus.ARCHIVED, "updated_at": now()}
        )
        self.bus.emit(MessageType.STORY_UPDATED, story_id)

    def soft_delete_story(self, story_id: str) -> None:
        """Mark a story DELETED so it drops out of every board projection.
        Runtime aggregates (executions/history) are left untouched."""
        existing = self.stories[story_id]
        self.stories[story_id] = existing.model_copy(
            update={"status": PlanningStatus.DELETED, "updated_at": now()}
        )
        self.bus.emit(MessageType.STORY_UPDATED, story_id)

    # -- workflow-definition commands -------------------------------------
    def create_workflow_definition(
        self, name: str, input: dict, definition: str,
    ) -> WorkflowDefinition:
        wd_id = uid("wfd")
        wd = WorkflowDefinition(
            id=wd_id, portfolio_id="portfolio_default",
            name=name, input=input, definition=definition,
            created_at=now(), updated_at=now(),
        )
        self.workflow_definitions[wd_id] = wd
        self.bus.emit(MessageType.WORKFLOW_DEFINITION_UPDATED, wd_id)
        return wd

    def update_workflow_definition(
        self, wd_id: str,
        name: str | None = None, input: dict | None = None,
        definition: str | None = None,
    ) -> WorkflowDefinition:
        existing = self.workflow_definitions[wd_id]
        updates: dict = {"updated_at": now(), "version": existing.version + 1}
        if name is not None:
            updates["name"] = name
        if input is not None:
            updates["input"] = input
        if definition is not None:
            updates["definition"] = definition
        updated = existing.model_copy(update=updates)
        self.workflow_definitions[wd_id] = updated
        self.bus.emit(MessageType.WORKFLOW_DEFINITION_UPDATED, wd_id)
        return updated

    def delete_workflow_definition(self, wd_id: str) -> None:
        del self.workflow_definitions[wd_id]
        self.bus.emit(MessageType.WORKFLOW_DEFINITION_UPDATED, wd_id)

    # -- schedules ----------------------------------------------------------
    def put_schedule(self, schedule: Schedule) -> Schedule:
        """Insert or replace a Schedule (callers bump version/updated_at)."""
        self.schedules[schedule.id] = schedule
        self.bus.emit(MessageType.SCHEDULE_UPDATED, schedule.id)
        return schedule

    def put_schedule_run(self, run: ScheduleRun) -> ScheduleRun:
        self.schedule_runs[run.id] = run
        self.bus.emit(
            MessageType.SCHEDULE_RUN_RECORDED, run.id, {"scheduleId": run.schedule_id}
        )
        return run

    # -- activity definitions ----------------------------------------------
    def put_activity_definition(self, definition: ActivityDefinition) -> ActivityDefinition:
        self.activity_definitions[definition.id] = definition
        self.bus.emit(MessageType.ACTIVITY_DEFINITION_UPDATED, definition.id)
        return definition

    def delete_activity_definition(self, definition_id: str) -> None:
        del self.activity_definitions[definition_id]
        self.bus.emit(MessageType.ACTIVITY_DEFINITION_UPDATED, definition_id)
