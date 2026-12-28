"""Obsidian extension wire models (spec 009). Planning items use the core models."""
from __future__ import annotations

from app.domain.enums import PlanningPriority
from app.domain.models import Assignee, Eta, Schema


class CreateEpicBody(Schema):
    initiative_id: str
    title: str
    description: str = ""
    priority: PlanningPriority | None = None
    assignee: Assignee | None = None
    eta: Eta = None
    products: list[str] = []  # spec 011 FR-1


class CreateTaskBody(Schema):
    story_id: str
    name: str
    description: str = ""
    priority: PlanningPriority | None = None
    assignee: Assignee | None = None
    eta: Eta = None
    products: list[str] = []  # spec 011 FR-1


class UpdateEpicBody(Schema):
    """Every field is optional: omitted = unchanged, null = cleared."""

    title: str | None = None
    description: str | None = None
    priority: PlanningPriority | None = None
    assignee: Assignee | None = None
    eta: Eta = None
    products: list[str] | None = None


class UpdateTaskBody(Schema):
    """Same rules as UpdateEpicBody."""

    name: str | None = None
    description: str | None = None
    priority: PlanningPriority | None = None
    assignee: Assignee | None = None
    eta: Eta = None
    products: list[str] | None = None


class ObsidianStatus(Schema):
    enabled: bool
    missing: list[str] = []
    workspace: str | None = None  # the one calls use when they name none
    workspaces: list[str] = []
    operations: dict[str, bool]  # what the skill can do
