"""`ObsidianControlCenter` — the core ControlCenter with its planning use cases
delegated to notes (spec 009). Same signatures as the core (FR-9); use cases that
are not planning (executions, catalog, schedules…) are inherited unchanged and
keep using the core store."""
from __future__ import annotations

from app.application.service import ControlCenter
from app.domain.board import empty_columns
from app.domain.events import MessageType
from app.domain.models import (
    KEEP,
    Assignee,
    Epic,
    Initiative,
    InitiativeBoardView,
    InitiativeSummary,
    Story,
    StoryCardView,
    StoryDraft,
    StoryExecution,
    Task,
)
from app.extensions.obsidian.models import ObsidianStatus
from app.extensions.obsidian.planning import ObsidianPlanning
from app.extensions.obsidian.skill import OPERATIONS, NotAvailableError


class ObsidianControlCenter(ControlCenter):
    def __init__(self, store, engine, planning: ObsidianPlanning) -> None:
        super().__init__(store, engine)
        self.planning = planning

    @classmethod
    def extend(cls, core: ControlCenter, planning: ObsidianPlanning) -> "ObsidianControlCenter":
        ext = cls(core.store, core.engine, planning)
        # Share the core's wired services (schedules needs the scheduler port).
        ext.schedules = core.schedules
        ext.activities = core.activities
        return ext

    def in_workspace(self, workspace: str | None) -> "ObsidianControlCenter":
        """This control center on another workspace (FR-2); itself when none is named."""
        if not workspace:
            return self
        return self.extend(self, ObsidianPlanning(
            self.planning.config, self.planning.skill, workspace))

    def _changed(self, item):
        self._emit(item.id)
        return item

    def _emit(self, item_id: str) -> None:
        self.store.bus.emit(MessageType.STORY_UPDATED, item_id, {"extension": "obsidian"})

    # -- extension queries and commands ------------------------------------------------
    def obsidian_status(self) -> ObsidianStatus:  # FR-11
        config = self.planning.config
        return ObsidianStatus(
            enabled=not config.missing(), missing=config.missing(),
            workspace=self.planning.workspace, workspaces=config.workspaces(),
            operations=OPERATIONS)

    def create_epic(self, initiative_id: str, title: str, description: str = "",
                    priority: int | None = None, assignee: Assignee | None = None,
                    eta: str | None = None) -> Epic:
        return self._changed(self.planning.create(
            "epics", title, initiative_id, description=description, priority=priority,
            assignee=assignee, eta=eta))

    def create_task(self, story_id: str, name: str, description: str = "",
                    priority: int | None = None, assignee: Assignee | None = None,
                    eta: str | None = None) -> Task:
        return self._changed(self.planning.create(
            "tasks", name, story_id, description=description, priority=priority,
            assignee=assignee, eta=eta))

    def update_epic(self, epic_id: str, **fields) -> Epic:
        return self._changed(self.planning.modify("epics", epic_id, **fields))

    def update_task(self, task_id: str, **fields) -> Task:
        return self._changed(self.planning.modify("tasks", task_id, **fields))

    # -- core reads (FR-5) ---------------------------------------------------------------
    def _stories(self, initiative_id: str, entries: list) -> list:
        parents = self.planning.family(initiative_id)
        return [(s, column) for s, column in entries if s.epic_id in parents]

    def get_initiatives(self) -> list[InitiativeSummary]:
        epics = self.planning.list("epics")
        entries = self.planning.entries("stories")
        summaries = []
        for initiative in self.planning.list("initiatives"):
            own = [e for e in epics if e.initiative_id == initiative.id]
            summaries.append(InitiativeSummary(
                initiative=initiative, epic_id=initiative.id, epics=own,
                story_count=len(self._stories(initiative.id, entries)),
                open_human_requests=0))
        return summaries

    def get_board(self, initiative_id: str) -> InitiativeBoardView:
        initiative = self.planning.get("initiatives", initiative_id)
        epics = self.planning.list("epics", initiative_id)
        columns = empty_columns()
        entries = self._stories(initiative_id, self.planning.entries("stories"))
        for story, column in sorted(entries, key=lambda e: e[0].priority):
            columns[column].append(StoryCardView(story=story, column=column,
                                                 open_human_requests=0))
        return InitiativeBoardView(initiative=initiative, epic_id=initiative.id, epics=epics,
                                   columns=columns, open_human_requests=0)

    def get_story_tasks(self, story_id: str) -> list[Task]:
        self.planning.get("stories", story_id)
        return self.planning.list("tasks", story_id)

    # -- core writes (FR-4, FR-12) ----------------------------------------------------------------
    def create_initiative(self, title: str, description: str,
                          workflow_definition_id: str | None = None,
                          assignee: Assignee | None = None) -> Initiative:
        return self._changed(self.planning.create(
            "initiatives", title, description=description,
            workflow_definition_id=workflow_definition_id, assignee=assignee))

    def create_story(self, epic_id: str, title: str, description: str = "",
                     priority: int = 1, acceptance_criteria: list[str] | None = None,
                     workflow_definition_id: str | None = None,
                     template_input: dict | None = None,
                     assignee: Assignee | None = None) -> Story:
        return self._changed(self.planning.create(
            "stories", title, epic_id, description=description, priority=priority,
            acceptance_criteria=acceptance_criteria,
            workflow_definition_id=workflow_definition_id,
            template_input=template_input, assignee=assignee))

    def update_initiative(self, initiative_id: str, title: str, description: str,
                          workflow_definition_id: str | None = None,
                          assignee=KEEP) -> Initiative:
        return self._changed(self.planning.modify(
            "initiatives", initiative_id, title, description=description,
            workflow_definition_id=workflow_definition_id, assignee=assignee))

    def update_story(self, story_id: str, title: str, description: str = "",
                     priority: int = 1, acceptance_criteria: list[str] | None = None,
                     assignee=KEEP) -> Story:
        return self._changed(self.planning.modify(
            "stories", story_id, title, description=description, priority=priority,
            acceptance_criteria=acceptance_criteria, assignee=assignee))

    def mark_task_ready(self, task_id: str) -> None:
        self.planning.mark_ready("tasks", task_id)
        self._emit(task_id)

    # -- soft delete (FR-13) -----------------------------------------------------------------
    def _delete(self, collection: str, item_id: str) -> None:
        self.planning.soft_delete(collection, item_id)
        self._emit(item_id)

    def delete_initiative(self, initiative_id: str) -> list[InitiativeSummary]:
        self._delete("initiatives", initiative_id)
        return self.get_initiatives()

    def delete_epic(self, epic_id: str) -> None:
        self._delete("epics", epic_id)

    def delete_story(self, story_id: str) -> None:
        self._delete("stories", story_id)

    def delete_task(self, task_id: str) -> None:
        self._delete("tasks", task_id)

    # -- not in the skill (FR-6) -------------------------------------------------------------
    def reorder_initiatives(self, ids: list[str]) -> list[InitiativeSummary]:
        raise NotAvailableError("has no order between initiatives")

    def draft_story(self, initiative_id: str, message: str) -> StoryDraft:
        raise NotAvailableError("does not draft stories")

    def start_story(self, story_id: str) -> StoryExecution:
        raise NotAvailableError("does not run stories")

    def start_task(self, task_id: str) -> None:
        raise NotAvailableError("does not run tasks")
