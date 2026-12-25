"""Jira extension routes (spec 005). Two groups:

- `jira_router`: new endpoints (status, links, pull / push / sync);
- `planning_router`: the core planning routes whose response shape grows
  (jiraKey, jiraUrl); bodies are the core ones (assignee is core, spec 006). `install()` removes the core route for the same
  path + method and mounts these instead, so OpenAPI has one operation each.

Thin (P3): each handler is one JiraControlCenter call. Handlers are `async`
so sync's store mutations stay on the event loop (see plan.md Risks)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import get_control_center
from app.api.schemas import (
    CreateInitiativeBody,
    CreateStoryBody,
    ReorderInitiativesBody,
    UpdateInitiativeBody,
    UpdateStoryBody,
    sent,
)
from app.extensions.jira.control_center import JiraControlCenter
from app.extensions.jira.models import (
    JiraInitiative,
    JiraInitiativeBoardView,
    JiraInitiativeSummary,
    JiraLinkBody,
    JiraLinkView,
    JiraPullBody,
    JiraPushBody,
    JiraStatus,
    JiraStory,
    JiraSyncBody,
    JiraTask,
    SyncReport,
)

jira_router = APIRouter(tags=["jira"])
planning_router = APIRouter(tags=["planning (jira extension)"])

CC = Depends(get_control_center)  # the JiraControlCenter once installed


# --- new endpoints ---------------------------------------------------------------------
@jira_router.get("/jira/status", response_model=JiraStatus)
async def jira_status(cc: JiraControlCenter = CC):
    return cc.jira_links.status()


@jira_router.get("/jira-links", response_model=list[JiraLinkView])
async def find_jira_links(key: str, cc: JiraControlCenter = CC):
    return cc.jira_links.find(key)  # FR-9


@jira_router.put("/jira-links/{collection}/{item_id}", response_model=JiraLinkView)
async def attach_jira_key(collection: str, item_id: str, body: JiraLinkBody,
                          cc: JiraControlCenter = CC):
    return cc.jira_links.attach(collection, item_id, body.key)  # FR-3


@jira_router.delete("/jira-links/{collection}/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_jira_key(collection: str, item_id: str, cc: JiraControlCenter = CC):
    cc.jira_links.detach(collection, item_id)  # FR-4


@jira_router.post("/jira/pull", response_model=SyncReport)
async def pull_from_jira(body: JiraPullBody, cc: JiraControlCenter = CC):
    return cc.jira_sync.pull(body.key, body.dry_run, body.prefer)  # FR-15


@jira_router.post("/jira/push/{collection}/{item_id}", response_model=SyncReport)
async def push_to_jira(collection: str, item_id: str, body: JiraPushBody | None = None,
                       cc: JiraControlCenter = CC):
    body = body or JiraPushBody()
    return cc.jira_sync.push(collection, item_id, body.dry_run, body.prefer)  # FR-16


@jira_router.post("/jira/sync", response_model=SyncReport)
async def sync_with_jira(body: JiraSyncBody, cc: JiraControlCenter = CC):
    return cc.jira_sync.sync(body.direction, body.dry_run, body.prefer,  # FR-17
                             body.push_new, body.initiative_id)


# --- extended core planning routes (same paths, extended models) -------------------------
@planning_router.get("/initiatives", response_model=list[JiraInitiativeSummary])
async def list_initiatives(cc: JiraControlCenter = CC):
    return cc.get_initiatives()


@planning_router.post("/initiatives", response_model=JiraInitiative,
                      status_code=status.HTTP_201_CREATED)
async def create_initiative(body: CreateInitiativeBody, cc: JiraControlCenter = CC):
    return cc.create_initiative(body.title, body.description, body.workflow_definition_id,
                                body.assignee)


@planning_router.patch("/initiatives/{initiative_id}", response_model=JiraInitiative)
async def update_initiative(initiative_id: str, body: UpdateInitiativeBody,
                            cc: JiraControlCenter = CC):
    return cc.update_initiative(initiative_id, body.title, body.description,
                                body.workflow_definition_id, sent(body, "assignee"))


@planning_router.post("/initiatives/reorder", response_model=list[JiraInitiativeSummary])
async def reorder_initiatives(body: ReorderInitiativesBody, cc: JiraControlCenter = CC):
    return cc.reorder_initiatives(body.initiative_ids)


@planning_router.post("/initiatives/{initiative_id}/delete",
                      response_model=list[JiraInitiativeSummary])
async def delete_initiative(initiative_id: str, cc: JiraControlCenter = CC):
    return cc.delete_initiative(initiative_id)


@planning_router.get("/initiatives/{initiative_id}/board", response_model=JiraInitiativeBoardView)
async def get_board(initiative_id: str, cc: JiraControlCenter = CC):
    return cc.get_board(initiative_id)


@planning_router.post("/stories", response_model=JiraStory, status_code=201)
async def create_story(body: CreateStoryBody, cc: JiraControlCenter = CC):
    return cc.create_story(body.epic_id, body.title, body.description, body.priority,
                           body.acceptance_criteria, body.workflow_definition_id,
                           body.template_input, body.assignee)


@planning_router.patch("/stories/{story_id}", response_model=JiraStory)
async def update_story(story_id: str, body: UpdateStoryBody, cc: JiraControlCenter = CC):
    return cc.update_story(story_id, body.title, body.description, body.priority,
                           body.acceptance_criteria, sent(body, "assignee"))


@planning_router.get("/stories/{story_id}/tasks", response_model=list[JiraTask])
async def get_story_tasks(story_id: str, cc: JiraControlCenter = CC):
    return cc.get_story_tasks(story_id)
