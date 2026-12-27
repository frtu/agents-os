"""Operational probes (spec 003): liveness and readiness, mounted outside the
/api/v1 business path (FR-5). Thin: readiness comes from the ControlCenter."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import root_control_center
from app.api.schemas import DependencyCheck, Liveness, Readiness
from app.application.service import ControlCenter

router = APIRouter(tags=["ops"])


@router.get("/health", response_model=Liveness)
async def health() -> Liveness:
    # spec 003 FR-1, FR-4: never consults a dependency.
    return Liveness()


@router.get(
    "/ready",
    response_model=Readiness,
    responses={503: {"model": Readiness, "description": "A dependency check failed"}},
)
async def ready(response: Response, cc: ControlCenter = Depends(root_control_center)) -> Readiness:
    # spec 003 FR-2, FR-3: 503 when any check fails; each check names its cause.
    checks = [
        DependencyCheck(name=name, status="ok" if ok else "fail", detail=detail)
        for name, ok, detail in cc.readiness()
    ]
    is_ready = all(c.status == "ok" for c in checks)
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(status="ready" if is_ready else "not_ready", checks=checks)
