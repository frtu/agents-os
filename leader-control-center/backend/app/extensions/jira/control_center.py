"""`JiraControlCenter` — the core ControlCenter extended with Jira links and
sync (spec 005). It overrides only the planning reads and writes whose
wire shape grows (initiatives, board, stories, tasks); every other use case is
inherited unchanged. Built from a running core instance (same store, engine and
services), so the core's composition root is untouched."""
from __future__ import annotations

from app.application.service import ControlCenter
from app.extensions.jira.config import JiraConfig
from app.extensions.jira.links import JiraLinks
from app.extensions.jira.models import (
    KEEP,
    Assignee,
    JiraInitiative,
    JiraInitiativeBoardView,
    JiraInitiativeSummary,
    JiraStory,
    JiraStoryCardView,
    JiraTask,
)
from app.extensions.jira.sync import JiraPort, JiraSyncService


class JiraControlCenter(ControlCenter):
    def __init__(self, store, engine, links: JiraLinks, sync: JiraSyncService) -> None:
        super().__init__(store, engine)
        self.jira_links = links
        self.jira_sync = sync

    @classmethod
    def extend(cls, core: ControlCenter, config: JiraConfig,
               port: JiraPort | None) -> "JiraControlCenter":
        links = JiraLinks(core.store, config)
        ext = cls(core.store, core.engine, links,
                  JiraSyncService(core.store, links, config, port))
        # Share the core's wired services (schedules needs the scheduler port).
        ext.schedules = core.schedules
        ext.activities = core.activities
        return ext

    def configure_jira(self, config: JiraConfig, port: JiraPort | None = None) -> None:
        """Swap settings / adapter at runtime (tests inject a fake port)."""
        self.jira_links.config = config
        self.jira_sync = JiraSyncService(self.store, self.jira_links, config, port)

    # -- reads (FR-8) ------------------------------------------------------------------
    def get_initiatives(self) -> list[JiraInitiativeSummary]:
        return [
            JiraInitiativeSummary(
                initiative=self.jira_links.initiative(s.initiative), epic_id=s.epic_id,
                epics=[self.jira_links.epic(e) for e in s.epics],
                story_count=s.story_count, open_human_requests=s.open_human_requests,
            )
            for s in super().get_initiatives()
        ]

    def get_board(self, initiative_id: str) -> JiraInitiativeBoardView:
        board = super().get_board(initiative_id)
        return JiraInitiativeBoardView(
            initiative=self.jira_links.initiative(board.initiative), epic_id=board.epic_id,
            epics=[self.jira_links.epic(e) for e in board.epics],
            open_human_requests=board.open_human_requests,
            columns={
                column: [
                    JiraStoryCardView(
                        story=self.jira_links.story(card.story), column=card.column,
                        execution=card.execution, open_human_requests=card.open_human_requests,
                    )
                    for card in cards
                ]
                for column, cards in board.columns.items()
            },
        )

    def get_story_tasks(self, story_id: str) -> list[JiraTask]:
        return [self.jira_links.task(t) for t in super().get_story_tasks(story_id)]

    # -- writes: core commands (assignee is core, spec 006), extended responses ----------
    def create_initiative(self, title: str, description: str,
                          workflow_definition_id: str | None = None,
                          assignee: Assignee | None = None) -> JiraInitiative:
        return self.jira_links.initiative(
            super().create_initiative(title, description, workflow_definition_id, assignee))

    def update_initiative(self, initiative_id: str, title: str, description: str,
                          workflow_definition_id: str | None = None,
                          assignee=KEEP) -> JiraInitiative:
        return self.jira_links.initiative(super().update_initiative(
            initiative_id, title, description, workflow_definition_id, assignee))

    def create_story(self, epic_id: str, title: str, description: str = "",
                     priority: int = 1, acceptance_criteria: list[str] | None = None,
                     workflow_definition_id: str | None = None,
                     template_input: dict | None = None,
                     assignee: Assignee | None = None) -> JiraStory:
        return self.jira_links.story(super().create_story(
            epic_id, title, description, priority, acceptance_criteria,
            workflow_definition_id, template_input, assignee))

    def update_story(self, story_id: str, title: str, description: str = "",
                     priority: int = 1, acceptance_criteria: list[str] | None = None,
                     assignee=KEEP) -> JiraStory:
        return self.jira_links.story(super().update_story(
            story_id, title, description, priority, acceptance_criteria, assignee))
