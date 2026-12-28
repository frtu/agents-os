#!/usr/bin/env python3
"""
lcc_query — read any Leader Control Center concept from the shell; prints JSON.

    python3 lcc_query.py [--url URL] [--fields a,b] [--limit N] <concept> [ID] [key=VALUE ...]

Read-only: every call is an HTTP GET on the control-plane API (/api/v1). Concepts:

  Planning     initiatives | initiative ID | board ID
               epics       | epic ID          (zero or more per Initiative)
               stories     | story ID         (from the boards; initiative=ID narrows)
               tasks STORY_ID | epic-tasks EPIC_ID
               workspaces       (names workspace=NAME accepts: notes folders and products)
  Runtime      executions (story=ID, status=Failed) | execution ID | timeline ID | decisions ID | decision-history ID
               artifacts STORY_ID | artifact ID
  Attention    attention | notifications
  Schedules    schedules | schedule ID | schedule-runs ID   (schedules: initiative=ID, archived=true)
  Catalog      capabilities | providers | workflows | workflow ID | activities | activity ID
  Jira         jira (link/sync status) | jira-links KEY (items linked to a Jira key)
               jira-export EPIC_ID (its items with no Jira issue yet)
  Service      health | ready
  Escape hatch get PATH          (any GET under /api/v1, e.g. get /initiatives/i-1/board)

workspace=NAME on any concept limits it to that workspace: a notes folder or a product.

key=VALUE on a list keeps the items whose field equals VALUE (case-insensitive; dotted
paths reach nested fields, e.g. story.status=Ready, execution.status=Failed; *VALUE*
matches a substring). --fields keeps only those (dotted) fields; --limit caps the list.

Output (stdout): {"ok": true, "data": ..., "count": N for lists}, or
{"ok": false, "status": <http|null>, "error": <code>, "message": ...}.
Base URL: --url, else $LCC_API_URL, else http://127.0.0.1:8010.

Exit code: 0 = OK, 1 = not found / refused (4xx), 2 = bad concept or arguments,
3 = service unreachable, 4 = server error (5xx).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

DEFAULT_URL = "http://127.0.0.1:8010"
API = "/api/v1"

Fetch = Callable[[str], Any]  # path (with query) -> parsed JSON; raises ApiError


class ApiError(Exception):
    def __init__(self, code: int, error: str, message: str, status: int | None = None):
        super().__init__(message)
        self.code, self.error, self.message, self.status = code, error, message, status


def http_fetch(base_url: str, timeout: float) -> Fetch:
    """GET base_url + path, parse JSON; map failures to ApiError (exit codes 1/3/4)."""
    def fetch(path: str) -> Any:
        url = base_url.rstrip("/") + path
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", "replace")
            try:
                detail = json.loads(raw).get("detail") or raw
            except (json.JSONDecodeError, AttributeError):
                detail = raw or err.reason
            code, kind = (4, "server_error") if err.code >= 500 else (
                1, "not_found" if err.code == 404 else "refused")
            raise ApiError(code, kind, f"GET {path}: {detail}", err.code) from err
        except (urllib.error.URLError, OSError) as err:
            reason = getattr(err, "reason", err)
            raise ApiError(3, "service_unreachable",
                           f"{base_url} unreachable ({reason}); start it with "
                           "./start.sh start in leader-control-center/") from err
        return json.loads(body) if body else None
    return fetch


def in_workspace(fetch: Fetch, name: str) -> Fetch:
    """Name the workspace on every API call; the service does the filtering."""
    query = urllib.parse.urlencode({"workspace": name})

    def scoped(path: str) -> Any:
        if not path.startswith(API):
            return fetch(path)
        return fetch(f"{path}{'&' if '?' in path else '?'}{query}")
    return scoped


# --- concept helpers -------------------------------------------------------------------
def _q(path: str, **params: Any) -> str:
    params = {k: v for k, v in params.items() if v not in (None, "", False)}
    return f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")


def _seg(value: str) -> str:
    return urllib.parse.quote(str(value), safe="")


def _boards(fetch: Fetch, initiative: str | None = None) -> list[dict]:
    ids = [initiative] if initiative else [r["initiative"]["id"]
                                          for r in fetch(_q("/initiatives"))]
    return [fetch(_q(f"/initiatives/{_seg(i)}/board")) for i in ids]


def _cards(board: dict) -> list[dict]:
    """Flatten a board into story rows: the story plus its column, epic and execution."""
    rows = []
    for column, cards in board.get("columns", {}).items():
        for card in cards:
            rows.append({**card["story"], "column": column,
                         "initiativeId": board["initiative"]["id"],
                         "openHumanRequests": card.get("openHumanRequests", 0),
                         "execution": card.get("execution")})
    return rows


def _epic_rows(summaries: list[dict]) -> list[dict]:
    """Every epic, with its initiative (an initiative has zero or more epics)."""
    return [{"id": e["id"], "title": e.get("title"), "initiativeId": s["initiative"]["id"],
             "initiativeTitle": s["initiative"]["title"],
             **{k: e.get(k) for k in ("status", "progress", "priority", "assignee", "source", "eta",
                                      "jiraKey", "jiraUrl")}}
            for s in summaries for e in s.get("epics") or []]


def _one(items: list[dict], ident: str, what: str) -> dict:
    for item in items:
        if str(item.get("id")) == ident:
            return item
    raise ApiError(1, "not_found", f"no {what} with id {ident!r}", 404)


def c_initiative(fetch: Fetch, ident: str) -> dict:
    board = fetch(_q(f"/initiatives/{_seg(ident)}/board"))
    stories = _cards(board)
    return {**board["initiative"], "epics": [e["id"] for e in board.get("epics") or []],
            "storyCount": len(stories),
            "openHumanRequests": board.get("openHumanRequests"),
            "storiesByColumn": {c: len(v) for c, v in board.get("columns", {}).items()}}


def c_epic(fetch: Fetch, ident: str) -> dict:
    row = _one(_epic_rows(fetch(_q("/initiatives"))), ident, "epic")
    board = fetch(_q(f"/initiatives/{_seg(row['initiativeId'])}/board"))
    stories = [s for s in _cards(board) if s.get("epicId") == ident]
    return {**row, "storyCount": len(stories), "stories": [{k: s.get(k) for k in ("id", "title", "status", "column",
                                                      "priority", "assignee", "jiraKey")}
                               for s in stories]}


def c_story(fetch: Fetch, ident: str, initiative: str | None) -> dict:
    stories = [s for b in _boards(fetch, initiative) for s in _cards(b)]
    story = _one(stories, ident, "story")
    return {**story, "tasks": fetch(_q(f"/stories/{_seg(ident)}/tasks"))}


# name: (needs_id, handler(fetch, id, opts) -> data, help)
def _concepts() -> dict[str, tuple[bool, Callable[[Fetch, str | None, dict], Any]]]:
    g = lambda path: (lambda f, i, o: f(_q(path.format(id=_seg(i or "")))))  # noqa: E731
    return {
        "initiatives": (False, lambda f, i, o: f(_q("/initiatives"))),
        "initiative": (True, lambda f, i, o: c_initiative(f, i)),
        "board": (True, g("/initiatives/{id}/board")),
        "epics": (False, lambda f, i, o: _epic_rows(f(_q("/initiatives")))),
        "epic": (True, lambda f, i, o: c_epic(f, i)),
        "stories": (False, lambda f, i, o: [s for b in _boards(f, o.pop("initiative", None))
                                            for s in _cards(b)]),
        "story": (True, lambda f, i, o: c_story(f, i, o.pop("initiative", None))),
        "tasks": (True, g("/stories/{id}/tasks")),
        "epic-tasks": (True, lambda f, i, o: f(_q("/tasks", epicId=i))),
        "workspaces": (False, lambda f, i, o: f(_q("/workspaces"))),
        "executions": (False, lambda f, i, o: f(_q("/executions", storyId=o.pop("story", None),
                                                   status=o.pop("status", None)))),
        "artifacts": (True, g("/stories/{id}/artifacts")),
        "artifact": (True, g("/artifacts/{id}")),
        "execution": (True, g("/executions/{id}")),
        "timeline": (True, g("/executions/{id}/timeline")),
        "decisions": (True, g("/executions/{id}/decisions")),
        "decision-history": (True, g("/executions/{id}/decisions/history")),
        "attention": (False, lambda f, i, o: f(_q("/attention"))),
        "notifications": (False, lambda f, i, o: f(_q("/notifications"))),
        "schedules": (False, lambda f, i, o: f(_q(
            # The route declares snake_case query names (OpenAPI); camelCase is ignored.
            "/schedules", initiative_id=o.pop("initiative", None),
            include_archived="true" if str(o.pop("archived", "")).lower() == "true" else None))),
        "schedule": (True, g("/schedules/{id}")),
        "schedule-runs": (True, g("/schedules/{id}/runs")),
        "capabilities": (False, lambda f, i, o: f(_q("/capabilities"))),
        "providers": (False, lambda f, i, o: f(_q("/providers"))),
        "workflows": (False, lambda f, i, o: f(_q("/workflow-definitions"))),
        "workflow": (True, g("/workflow-definitions/{id}")),
        "activities": (False, lambda f, i, o: f(_q("/activity-definitions"))),
        "activity": (True, g("/activity-definitions/{id}")),
        "jira": (False, lambda f, i, o: f(_q("/jira/status"))),
        "jira-links": (True, lambda f, i, o: f(_q("/jira-links", key=i))),
        "jira-export": (True, lambda f, i, o: f(_q("/jira/export", epicId=i,
                                                   projectKey=o.pop("project", None)))),
        "health": (False, lambda f, i, o: f("/health")),
        "ready": (False, lambda f, i, o: f("/ready")),
        "get": (True, lambda f, i, o: f(i if i.startswith(API) else API + "/" + i.lstrip("/"))),
    }


CONCEPTS = _concepts()
ALIASES = {"initiative-board": "board", "decision": "decisions",
           "workflow-definitions": "workflows", "activity-definitions": "activities",
           "human-requests": "attention", "runs": "schedule-runs"}


# --- filtering ---------------------------------------------------------------------------
def pick(item: Any, path: str) -> Any:
    for key in path.split("."):
        if not isinstance(item, dict):
            return None
        item = item.get(key)
    return item


def matches(item: Any, path: str, want: str) -> bool:
    got = pick(item, path)
    values = got if isinstance(got, list) else [got]
    w = want.lower()
    for v in values:
        s = json.dumps(v) if isinstance(v, (dict, bool)) or v is None else str(v)
        s = s.lower()
        if (w.startswith("*") and w.endswith("*") and len(w) > 1 and w[1:-1] in s) or s == w:
            return True
    return False


def project(item: Any, fields: list[str]) -> Any:
    if not fields or not isinstance(item, dict):
        return item
    out: dict[str, Any] = {}
    for f in fields:
        cur = out
        keys = f.split(".")
        for k in keys[:-1]:
            cur = cur.setdefault(k, {})
        cur[keys[-1]] = pick(item, f)
    return out


def split_filters(tokens: list[str]) -> tuple[list[str], dict[str, str]]:
    positional, filters = [], {}
    for t in tokens:
        key, sep, value = t.partition("=")
        if sep and key and not key.startswith("/"):
            filters[key] = value
        else:
            positional.append(t)
    return positional, filters


def run(concept: str, tokens: list[str], fetch: Fetch, fields: list[str] | None = None,
        limit: int | None = None) -> Any:
    """Resolve, fetch, filter. Raises ApiError (exit codes in the module doc)."""
    name = ALIASES.get(concept, concept)
    if name not in CONCEPTS:
        raise ApiError(2, "bad_arguments",
                       f"unknown concept {concept!r}; one of: {', '.join(CONCEPTS)}")
    needs_id, handler = CONCEPTS[name]
    positional, filters = split_filters(tokens)
    if needs_id and len(positional) != 1:
        raise ApiError(2, "bad_arguments", f"{name} takes exactly one ID")
    if not needs_id and positional:
        raise ApiError(2, "bad_arguments", f"{name} takes no ID (got {positional[0]!r})")
    workspace = filters.pop("workspace", None)
    if workspace:
        fetch = in_workspace(fetch, workspace)
    data = handler(fetch, positional[0] if positional else None, filters)
    if isinstance(data, list):
        data = [d for d in data if all(matches(d, k, v) for k, v in filters.items())]
        if limit is not None:
            data = data[:limit]
        return [project(d, fields or []) for d in data]
    if filters:
        raise ApiError(2, "bad_arguments",
                       f"{name} returns one object: filters {sorted(filters)} don't apply")
    return project(data, fields or [])


def emit(payload: dict[str, Any], code: int = 0) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return code


def main(argv: list[str] | None = None, fetch: Fetch | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lcc_query.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help=f"API base URL (default: $LCC_API_URL or {DEFAULT_URL})")
    ap.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in s (default 15)")
    ap.add_argument("--fields", help="comma-separated (dotted) fields to keep")
    ap.add_argument("--limit", type=int, help="keep the first N items of a list")
    ap.add_argument("concept", help="what to read, e.g. initiatives, epics, story, attention")
    ap.add_argument("values", nargs="*", help="ID and/or key=VALUE filters")
    a = ap.parse_args(argv)
    base = a.url or os.environ.get("LCC_API_URL") or DEFAULT_URL
    fetch = fetch or http_fetch(base, a.timeout)
    fields = [f.strip() for f in (a.fields or "").split(",") if f.strip()]
    try:
        data = run(a.concept, a.values, fetch, fields, a.limit)
    except ApiError as err:
        return emit({"ok": False, "status": err.status, "error": err.error,
                     "message": err.message}, err.code)
    payload: dict[str, Any] = {"ok": True, "data": data}
    if isinstance(data, list):
        payload["count"] = len(data)
    return emit(payload)


if __name__ == "__main__":
    sys.exit(main())
