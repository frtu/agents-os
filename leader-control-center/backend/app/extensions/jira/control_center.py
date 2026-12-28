"""`JiraControlCenter` — the core ControlCenter extended with Jira links and
sync (spec 005). It overrides only the planning reads and writes whose
wire shape grows (initiatives, board, stories, tasks); every other use case is
inherited unchanged. Built from a running core instance (same store, engine and
services), so the core's composition root is untouched."""
from __future__ import annotations

from app.application.errors import InvariantError
from app.application.service import ControlCenter
from app.domain.enums import PlanningPriority
from app.domain.models import DEFAULT_PRIORITY, InitiativeBoardView, InitiativeSummary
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
    SyncReport,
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

    def sync_for(self, item_id: str | None = None, *collections: str) -> JiraSyncService:
        """The sync over the side that holds an item, or receives the new ones."""
        return self.jira_sync

    def push_to_jira(self, collection: str, item_id: str, dry_run: bool = False, prefer=None,
                     children: bool = False) -> SyncReport:
        sync = self.sync_for(item_id, collection)
        if not children:
            return sync.push(collection, item_id, dry_run, prefer)
        if collection != "epics":
            raise InvariantError("children applies to an epic: /jira/push/epics/{id}")
        return sync.push_children(item_id, dry_run)

    def configure_jira(self, config: JiraConfig, port: JiraPort | None = None) -> None:
        """Swap settings / adapter at runtime (tests inject a fake port)."""
        self.jira_links.config = config
        self.jira_sync = JiraSyncService(self.store, self.jira_links, config, port)

    def import_issues(self, raw: list[dict], dry_run: bool = False, prefer=None,
                      product: str | None = None) -> SyncReport:
        """spec 005 FR-24: `raw` as Jira's REST API returns issues."""
        from app.extensions.jira.http import parse_issue

        issues = []
        for index, item in enumerate(raw):
            try:
                issues.append(parse_issue(item, self.jira_links.config))
            except (KeyError, AttributeError, TypeError) as exc:
                raise InvariantError(f"issues[{index}] is not a Jira issue "
                                     f"({type(exc).__name__}: {exc})") from exc
        return self.sync_for().import_issues(issues, dry_run, prefer, product)

    # -- reads (FR-8) ------------------------------------------------------------------
    def get_initiatives(self) -> list[JiraInitiativeSummary]:
        return [self._summary(s) for s in super().get_initiatives()]

    def _summary(self, s: InitiativeSummary) -> JiraInitiativeSummary:
        return JiraInitiativeSummary(
            initiative=self.jira_links.initiative(s.initiative), epic_id=s.epic_id,
            epics=[self.jira_links.epic(e) for e in s.epics],
            story_count=s.story_count, open_human_requests=s.open_human_requests,
        )

    def get_board(self, initiative_id: str) -> JiraInitiativeBoardView:
        return self._board(super().get_board(initiative_id))

    def _board(self, board: InitiativeBoardView) -> JiraInitiativeBoardView:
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
                          assignee: Assignee | None = None,
                          products: list[str] | None = None) -> JiraInitiative:
        return self.jira_links.initiative(
            super().create_initiative(
                title, description, workflow_definition_id, assignee, products))

    def update_initiative(self, initiative_id: str, title: str, description: str,
                          workflow_definition_id: str | None = None,
                          assignee=KEEP, products=KEEP) -> JiraInitiative:
        return self.jira_links.initiative(super().update_initiative(
            initiative_id, title, description, workflow_definition_id, assignee, products))

    def create_story(self, epic_id: str, title: str, description: str = "",
                     priority: PlanningPriority = DEFAULT_PRIORITY, acceptance_criteria: list[str] | None = None,
                     workflow_definition_id: str | None = None,
                     template_input: dict | None = None,
                     assignee: Assignee | None = None,
                          products: list[str] | None = None) -> JiraStory:
        return self.jira_links.story(super().create_story(
            epic_id, title, description, priority, acceptance_criteria,
            workflow_definition_id, template_input, assignee, products))

    def update_story(self, story_id: str, title: str, description: str = "",
                     priority: PlanningPriority = DEFAULT_PRIORITY, acceptance_criteria: list[str] | None = None,
                     assignee=KEEP, products=KEEP) -> JiraStory:
        return self.jira_links.story(super().update_story(
            story_id, title, description, priority, acceptance_criteria, assignee, products))
