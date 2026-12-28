"""Board (Kanban) projection: pure functions mapping planning status + latest
execution to a column. Mirrors the frontend projection so both render identically."""
from __future__ import annotations

from app.domain.enums import BoardColumn, PlanningStatus, Progress, StoryExecutionStatus
from app.domain.models import StoryCardView, StoryExecution, Story


# spec 012 FR-1: only Approved is the end; what waits for someone is Blocked.
COLUMN_OF = {
    Progress.IDEA: BoardColumn.TODO,
    Progress.NOT_STARTED: BoardColumn.READY,
    Progress.IN_PROGRESS: BoardColumn.RUNNING,
    Progress.DEV_DONE: BoardColumn.RUNNING,
    Progress.STAGING: BoardColumn.RUNNING,
    Progress.RELEASING: BoardColumn.RUNNING,
    Progress.BLOCKED: BoardColumn.BLOCKED,
    Progress.PAUSED: BoardColumn.BLOCKED,
    Progress.IN_REVIEW: BoardColumn.BLOCKED,
    Progress.APPROVED: BoardColumn.COMPLETED,
}


def planning_status(progress: Progress | None) -> PlanningStatus:
    """spec 012 FR-5: an idea is a Draft; anything further is wanted, so Ready."""
    return PlanningStatus.DRAFT if progress in (None, Progress.IDEA) else PlanningStatus.READY


def column_for(
    story: Story, execution: StoryExecution | None, open_requests: int
) -> BoardColumn:
    if execution is None:
        if story.progress is not None:
            return COLUMN_OF[story.progress]
        return (
            BoardColumn.READY
            if story.status == PlanningStatus.READY
            else BoardColumn.TODO
        )
    if (
        open_requests > 0
        or execution.status in (StoryExecutionStatus.WAITING, StoryExecutionStatus.FAILED)
    ):
        return BoardColumn.BLOCKED
    if execution.status == StoryExecutionStatus.COMPLETED:
        return BoardColumn.COMPLETED
    if execution.status == StoryExecutionStatus.CANCELLED:
        return BoardColumn.TODO
    return BoardColumn.RUNNING


def empty_columns() -> dict[BoardColumn, list[StoryCardView]]:
    return {column: [] for column in BoardColumn}
