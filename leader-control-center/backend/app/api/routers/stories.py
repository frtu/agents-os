from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_control_center
from app.api.schemas import CreateStoryBody, DraftStoryBody, UpdateStoryBody, sent
from app.application.service import ControlCenter
from app.domain.models import Artifact, Story, StoryCardView, StoryDraft, StoryExecution, Task

router = APIRouter(tags=["stories"])


@router.get("/stories", response_model=list[StoryCardView])
async def list_stories(
    initiative_id: Annotated[str | None, Query(alias="initiativeId")] = None,
    initiative: Annotated[str | None, Query(description="Synonym of initiativeId")] = None,
    epic_id: Annotated[str | None, Query(alias="epicId")] = None,  # spec 012 FR-10
    cc: ControlCenter = Depends(get_control_center),
):
    return cc.get_stories(initiative_id or initiative, epic_id)  # spec 010 FR-1


@router.post("/stories", response_model=Story, status_code=201)
async def create_story(body: CreateStoryBody, cc: ControlCenter = Depends(get_control_center)):
    return cc.create_story(
        body.epic_id, body.title, body.description,
        body.priority, body.acceptance_criteria,
        body.workflow_definition_id, body.template_input, body.assignee,
        products=body.products,
    )


@router.patch("/stories/{story_id}", response_model=Story)
async def update_story(
    story_id: str, body: UpdateStoryBody,
    cc: ControlCenter = Depends(get_control_center),
):
    return cc.update_story(
        story_id, body.title, body.description,
        body.priority, body.acceptance_criteria, sent(body, "assignee"),
        products=sent(body, "products"),
    )


@router.delete("/stories/{story_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_story(story_id: str, cc: ControlCenter = Depends(get_control_center)):
    cc.delete_story(story_id)


@router.post("/stories/draft", response_model=StoryDraft)
async def draft_story(body: DraftStoryBody, cc: ControlCenter = Depends(get_control_center)):
    return cc.draft_story(body.initiative_id, body.message)


@router.get("/stories/{story_id}/tasks", response_model=list[Task])
async def get_story_tasks(story_id: str, cc: ControlCenter = Depends(get_control_center)):
    return cc.get_story_tasks(story_id)


@router.get("/stories/{story_id}/artifacts", response_model=list[Artifact])
async def get_story_artifacts(story_id: str, cc: ControlCenter = Depends(get_control_center)):
    return cc.get_artifacts(story_id)


@router.post("/stories/{story_id}/start", response_model=StoryExecution)
async def start_story(story_id: str, cc: ControlCenter = Depends(get_control_center)):
    return cc.start_story(story_id)
