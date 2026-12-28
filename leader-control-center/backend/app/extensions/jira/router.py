"""Jira extension routes (spec 005). Two groups:

- `jira_router`: new endpoints (status, links, pull / push / sync);
- `planning_router`: the core planning routes whose response shape grows
  (jiraKey, jiraUrl); bodies are the core ones (assignee is core, spec 006). `install()` removes the core route for the same
  path + method and mounts these instead, so OpenAPI has one operation each.

Thin (P3): each handler is one JiraControlCenter call. Handlers are `async`
so sync's store mutations stay on the event loop (see plan.md Risks)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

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
    JiraEpic,
    JiraExport,
    JiraImportBody,
    JiraInitiative,
    JiraInitiativeBoardView,
    JiraInitiativeSummary,
    JiraJql,
    JiraLinkBody,
    JiraLinkView,
    JiraPullBody,
    JiraPushBody,
    JiraStatus,
    JiraStory,
    JiraStoryCardView,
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
    return cc.sync_for(item_id, collection).links.attach(collection, item_id, body.key)  # FR-3


@jira_router.delete("/jira-links/{collection}/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_jira_key(collection: str, item_id: str, cc: JiraControlCenter = CC):
    cc.sync_for(item_id, collection).links.detach(collection, item_id)  # FR-4


@jira_router.post("/jira/import", response_model=SyncReport)
async def import_from_jira(body: JiraImportBody, cc: JiraControlCenter = CC):
    return cc.import_issues(body.issues, body.dry_run, body.prefer, body.product)  # FR-24


@jira_router.post("/jira/pull", response_model=SyncReport)
async def pull_from_jira(body: JiraPullBody, cc: JiraControlCenter = CC):
    return cc.sync_for().pull(body.key, body.dry_run, body.prefer,  # FR-15
                              body.project_key, body.product, body.scope())  # spec 013 FR-1


@jira_router.get("/jira/jql", response_model=JiraJql)
async def jira_jql(
    project_key: Annotated[str | None, Query(alias="projectKey")] = None,
    epic: str | None = None,
    sprint: str | None = None,
    updated_since: Annotated[str | None, Query(alias="updatedSince")] = None,
    updated_until: Annotated[str | None, Query(alias="updatedUntil")] = None,
    cc: JiraControlCenter = CC,
):
    from app.extensions.jira.scope import ScopeFilter  # spec 013 FR-5
    return JiraJql(jql=cc.sync_for().scope_jql(
        project_key, ScopeFilter(epic, sprint, updated_since, updated_until)))


@jira_router.post("/jira/push/{collection}/{item_id}", response_model=SyncReport)
async def push_to_jira(collection: str, item_id: str, body: JiraPushBody | None = None,
                       cc: JiraControlCenter = CC):
    body = body or JiraPushBody()
    return cc.push_to_jira(collection, item_id, body.dry_run, body.prefer,  # FR-16
                           body.children)


@jira_router.get("/jira/export", response_model=JiraExport)
async def export_to_jira(
    epic_id: Annotated[str, Query(alias="epicId")],
    project_key: Annotated[str | None, Query(alias="projectKey")] = None,
    cc: JiraControlCenter = CC,
):
    return cc.sync_for(epic_id, "epics").export(epic_id, project_key)  # spec 012 FR-11


@jira_router.post("/jira/sync", response_model=SyncReport)
async def sync_with_jira(body: JiraSyncBody, cc: JiraControlCenter = CC):
    return cc.sync_for(body.initiative_id, "initiatives").sync(  # FR-17
        body.direction, body.dry_run, body.prefer, body.push_new, body.initiative_id,
        body.project_key, body.product, body.scope())  # spec 013 FR-1


# --- extended core planning routes (same paths, extended models) -------------------------
@planning_router.get("/initiatives", response_model=list[JiraInitiativeSummary])
async def list_initiatives(cc: JiraControlCenter = CC):
    return cc.get_initiatives()


@planning_router.post("/initiatives", response_model=JiraInitiative,
                      status_code=status.HTTP_201_CREATED)
async def create_initiative(body: CreateInitiativeBody, cc: JiraControlCenter = CC):
    return cc.create_initiative(body.title, body.description, body.workflow_definition_id,
                                body.assignee, products=body.products)


@planning_router.patch("/initiatives/{initiative_id}", response_model=JiraInitiative)
async def update_initiative(initiative_id: str, body: UpdateInitiativeBody,
                            cc: JiraControlCenter = CC):
    return cc.update_initiative(initiative_id, body.title, body.description,
                                body.workflow_definition_id, sent(body, "assignee"),
                                products=sent(body, "products"))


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


@planning_router.get("/epics", response_model=list[JiraEpic])
async def list_epics(
    initiative_id: Annotated[str | None, Query(alias="initiativeId")] = None,
    cc: JiraControlCenter = CC,
):
    return cc.get_epics(initiative_id)


@planning_router.get("/tasks", response_model=list[JiraTask])
async def list_tasks(
    story_id: Annotated[str | None, Query(alias="storyId")] = None,
    initiative_id: Annotated[str | None, Query(alias="initiativeId")] = None,
    epic_id: Annotated[str | None, Query(alias="epicId")] = None,
    cc: JiraControlCenter = CC,
):
    return cc.get_tasks(story_id, initiative_id, epic_id)


@planning_router.get("/stories", response_model=list[JiraStoryCardView])
async def list_stories(
    initiative_id: Annotated[str | None, Query(alias="initiativeId")] = None,
    initiative: Annotated[str | None, Query(description="Synonym of initiativeId")] = None,
    epic_id: Annotated[str | None, Query(alias="epicId")] = None,
    cc: JiraControlCenter = CC,
):
    return cc.get_stories(initiative_id or initiative, epic_id)  # spec 010 FR-3


@planning_router.post("/stories", response_model=JiraStory, status_code=201)
async def create_story(body: CreateStoryBody, cc: JiraControlCenter = CC):
    return cc.create_story(body.epic_id, body.title, body.description, body.priority,
                           body.acceptance_criteria, body.workflow_definition_id,
                           body.template_input, body.assignee, products=body.products)


@planning_router.patch("/stories/{story_id}", response_model=JiraStory)
async def update_story(story_id: str, body: UpdateStoryBody, cc: JiraControlCenter = CC):
    return cc.update_story(story_id, body.title, body.description, body.priority,
                           body.acceptance_criteria, sent(body, "assignee"),
                           products=sent(body, "products"))


@planning_router.get("/stories/{story_id}/tasks", response_model=list[JiraTask])
async def get_story_tasks(story_id: str, cc: JiraControlCenter = CC):
    return cc.get_story_tasks(story_id)
