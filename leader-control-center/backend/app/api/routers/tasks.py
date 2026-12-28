from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_control_center
from app.application.service import ControlCenter
from app.domain.models import Task

router = APIRouter(tags=["tasks"])


@router.get("/tasks", response_model=list[Task])
async def list_tasks(
    story_id: Annotated[str | None, Query(alias="storyId")] = None,
    initiative_id: Annotated[str | None, Query(alias="initiativeId")] = None,
    epic_id: Annotated[str | None, Query(alias="epicId")] = None,  # spec 012 FR-10
    cc: ControlCenter = Depends(get_control_center),
):
    return cc.get_tasks(story_id, initiative_id, epic_id)  # spec 010 FR-7


@router.post("/tasks/{task_id}/ready", status_code=status.HTTP_204_NO_CONTENT)
async def mark_task_ready(task_id: str, cc: ControlCenter = Depends(get_control_center)):
    cc.mark_task_ready(task_id)


@router.post("/tasks/{task_id}/start", status_code=status.HTTP_204_NO_CONTENT)
async def start_task(task_id: str, cc: ControlCenter = Depends(get_control_center)):
    cc.start_task(task_id)
