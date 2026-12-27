from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_control_center
from app.application.service import ControlCenter
from app.domain.models import Artifact

router = APIRouter(tags=["artifacts"])


@router.get("/artifacts", response_model=list[Artifact])
async def list_artifacts(
    story_id: Annotated[str | None, Query(alias="storyId")] = None,
    cc: ControlCenter = Depends(get_control_center),
):
    return cc.get_all_artifacts(story_id)  # spec 010 FR-7


@router.get("/artifacts/{artifact_id}", response_model=Artifact)
async def get_artifact(artifact_id: str, cc: ControlCenter = Depends(get_control_center)):
    return cc.get_artifact(artifact_id)
