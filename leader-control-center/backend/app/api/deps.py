"""FastAPI dependencies: expose the singleton ControlCenter built at startup."""
from __future__ import annotations

from typing import Annotated

from fastapi import Query, Request

from app.application.service import ControlCenter


def root_control_center(request: Request) -> ControlCenter:
    """The whole control center, for the probes."""
    return request.app.state.control_center


def get_control_center(
    request: Request,
    workspace: Annotated[str | None, Query(
        description="Limit the call to a workspace: a notes folder or a product")] = None,
) -> ControlCenter:
    """The control center, limited to the named workspace (spec 011 FR-3)."""
    return request.app.state.control_center.in_workspace(workspace)
