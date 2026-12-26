"""Obsidian extension routes (spec 009): what the core planning API lacks, i.e.
reads by collection, epics, tasks and the extension's status. Initiatives and
Stories are written through the core routes, which `install()` leaves in place.

Thin (P3): each handler is one ObsidianControlCenter call."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.schemas import sent
from app.domain.models import Epic, Initiative, Story, Task
from app.extensions.obsidian.control_center import ObsidianControlCenter
from app.extensions.obsidian.models import (
    CreateEpicBody,
    CreateTaskBody,
    ObsidianStatus,
    UpdateEpicBody,
    UpdateTaskBody,
)

router = APIRouter(prefix="/obsidian", tags=["obsidian"])

Item = Initiative | Epic | Story | Task


def workspace_control_center(
    request: Request,
    workspace: Annotated[str | None, Query(
        description="Workspace of this call; default: OBSIDIAN_WORKSPACE_DEFAULT")] = None,
) -> ObsidianControlCenter:
    """The control center on the workspace named by the request (FR-2)."""
    return request.app.state.control_center.in_workspace(workspace)


CC = Depends(workspace_control_center)


@router.get("/status", response_model=ObsidianStatus)
async def obsidian_status(cc: ObsidianControlCenter = CC):
    return cc.obsidian_status()


@router.post("/epics", response_model=Epic, status_code=status.HTTP_201_CREATED)
async def create_epic(body: CreateEpicBody, cc: ObsidianControlCenter = CC):
    return cc.create_epic(body.initiative_id, body.title, body.description, body.priority,
                          body.assignee, body.eta)


@router.patch("/epics/{epic_id}", response_model=Epic)
async def update_epic(epic_id: str, body: UpdateEpicBody, cc: ObsidianControlCenter = CC):
    return cc.update_epic(epic_id, **{f: sent(body, f) for f in UpdateEpicBody.model_fields})


@router.delete("/epics/{epic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_epic(epic_id: str, cc: ObsidianControlCenter = CC):
    cc.delete_epic(epic_id)


@router.post("/tasks", response_model=Task, status_code=status.HTTP_201_CREATED)
async def create_task(body: CreateTaskBody, cc: ObsidianControlCenter = CC):
    return cc.create_task(body.story_id, body.name, body.description, body.priority,
                          body.assignee, body.eta)


@router.patch("/tasks/{task_id}", response_model=Task)
async def update_task(task_id: str, body: UpdateTaskBody, cc: ObsidianControlCenter = CC):
    fields = {f: sent(body, f) for f in UpdateTaskBody.model_fields}
    return cc.update_task(task_id, title=fields.pop("name"), **fields)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: str, cc: ObsidianControlCenter = CC):
    cc.delete_task(task_id)


@router.get("/{collection}", response_model=list[Item])
async def list_items(collection: str,
                     parent_id: Annotated[str | None, Query(alias="parentId")] = None,
                     cc: ObsidianControlCenter = CC):
    return cc.planning.list(collection, parent_id)


@router.get("/{collection}/{item_id}", response_model=Item)
async def get_item(collection: str, item_id: str, cc: ObsidianControlCenter = CC):
    return cc.planning.get(collection, item_id)
