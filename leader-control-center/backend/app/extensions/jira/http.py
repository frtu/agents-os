"""HTTP adapter for `JiraPort` (spec 005 FR-14), Jira REST API v2.

cloud  : POST /rest/api/2/search/jql (nextPageToken paging), Basic email:token,
         assignee by accountId.
server : POST /rest/api/2/search (startAt paging), Bearer personal access token,
         assignee by user name; optional Epic Link / Epic Name custom fields.
Errors carry Jira's own messages (P9) and never a credential (FR-14)."""
from __future__ import annotations

import base64
import re

import httpx

from app.extensions.jira import mapping
from app.extensions.jira.config import JiraConfig
from app.extensions.jira.sync import IssueFields, JiraError, JiraIssue

API = "/rest/api/2"
PAGE_SIZE = 100
MAX_PAGES = 50  # guards against a repeating Cloud page token


class HttpJira:
    def __init__(self, config: JiraConfig, transport: httpx.BaseTransport | None = None) -> None:
        self.config = config
        self._types: dict[str, list[dict]] = {}  # project key -> its issue types
        self._sprint_field: str | None = config.sprint_field or None  # spec 013 FR-9
        self._sprint_looked_up = bool(config.sprint_field)
        self._client = httpx.Client(
            base_url=config.browse_base, timeout=config.timeout_seconds,
            headers={"Accept": "application/json", **self._auth_header(config)},
            transport=transport,
        )

    @staticmethod
    def _auth_header(config: JiraConfig) -> dict[str, str]:
        if config.deployment == "server":
            return {"Authorization": f"Bearer {config.api_token}"}
        raw = f"{config.email}:{config.api_token}".encode()
        return {"Authorization": "Basic " + base64.b64encode(raw).decode()}

    def close(self) -> None:
        self._client.close()

    def _fields_wanted(self) -> list[str]:
        wanted = ["summary", "description", "issuetype", "parent", "assignee",
                  "priority", "updated", "duedate", "project", "status"]
        if self.config.epic_link_field:
            wanted.append(self.config.epic_link_field)
        sprint = self.sprint_field()
        if sprint:
            wanted.append(sprint)
        return wanted

    def sprint_field(self) -> str | None:
        """spec 013 FR-9: the configured field, else the one Jira declares as its sprint
        field, looked up once. None when there is none, or Jira would not say."""
        if not self._sprint_looked_up:
            self._sprint_looked_up = True
            try:
                resp = self._call("GET", "/field")
                fields = resp.json() if resp.status_code != 404 else []
            except (JiraError, ValueError):
                fields = []  # no sprint read; the pull goes on
            for f in fields if isinstance(fields, list) else []:
                if str((f.get("schema") or {}).get("custom", "")).endswith(":gh-sprint"):
                    self._sprint_field = f.get("id")
                    break
        return self._sprint_field

    # -- transport -------------------------------------------------------------------
    def _call(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            resp = self._client.request(method, API + path, **kwargs)
        except httpx.HTTPError as exc:
            # Auth travels in a header, so the error text holds no credential.
            raise JiraError(f"{type(exc).__name__} reaching {self.config.host}: {exc}") from exc
        if resp.status_code >= 400 and resp.status_code != 404:
            raise JiraError(f"Jira {method} {path} returned {resp.status_code}: "
                            f"{self._error_text(resp)}", resp.status_code)
        return resp

    @staticmethod
    def _error_text(resp: httpx.Response) -> str:
        try:
            body = resp.json()
        except ValueError:
            return (resp.text or resp.reason_phrase)[:300]
        parts = list(body.get("errorMessages") or [])
        parts += [f"{k}: {v}" for k, v in (body.get("errors") or {}).items()]
        return "; ".join(parts) or resp.reason_phrase

    # -- JiraPort ----------------------------------------------------------------------
    def search(self, jql: str) -> list[JiraIssue]:
        issues: list[JiraIssue] = []
        if self.config.deployment == "cloud":
            token, seen = None, set()
            for _ in range(MAX_PAGES):
                body = {"jql": jql, "fields": self._fields_wanted(), "maxResults": PAGE_SIZE}
                if token:
                    body["nextPageToken"] = token
                data = self._call("POST", "/search/jql", json=body).json()
                issues += [self._issue(i) for i in data.get("issues", [])]
                token = data.get("nextPageToken")
                if not token or data.get("isLast") or token in seen:
                    break
                seen.add(token)
        else:
            start = 0
            for _ in range(MAX_PAGES):
                data = self._call("POST", "/search", json={
                    "jql": jql, "fields": self._fields_wanted(),
                    "startAt": start, "maxResults": PAGE_SIZE}).json()
                page = data.get("issues", [])
                issues += [self._issue(i) for i in page]
                start += len(page)
                if not page or start >= data.get("total", 0):
                    break
        return issues

    def get(self, key: str) -> JiraIssue | None:
        resp = self._call("GET", f"/issue/{key}",
                          params={"fields": ",".join(self._fields_wanted())})
        if resp.status_code == 404:
            return None
        return self._issue(resp.json())

    def create(self, kind: str, fields: IssueFields) -> str:
        payload = self._payload(fields)
        project = fields.project_key or self.config.project_key
        payload.update({"project": {"key": project},
                        "issuetype": {"id": self._issue_type(project, kind)}})
        if fields.due_date:
            payload["duedate"] = fields.due_date
        if kind == "subtask":  # always `parent`, never the Epic Link
            payload.pop(self.config.epic_link_field or "parent", None)
            payload["parent"] = {"key": fields.parent_key}
        if kind == "epic" and self.config.epic_name_field:
            payload[self.config.epic_name_field] = fields.summary
        resp = self._call("POST", "/issue", json={"fields": payload})
        if resp.status_code == 404:
            raise JiraError("Jira create returned 404 (project or API path not found)", 404)
        return resp.json()["key"]

    def _issue_type(self, project: str, kind: str) -> str:
        """spec 012 FR-11: id of the project's first type accepted for the kind. Any
        sub-task type will do for a sub-task."""
        if project not in self._types:
            resp = self._call("GET", f"/project/{project}")
            if resp.status_code == 404:
                raise JiraError(f"Jira project not found: {project}", 404)
            self._types[project] = resp.json().get("issueTypes") or []
        types = [t for t in self._types[project] if bool(t.get("subtask")) == (kind == "subtask")]
        first = {"epic": self.config.epic_issue_type, "story": self.config.story_issue_type}
        wanted = mapping.issue_types(kind, first.get(kind, ""))
        for name in map(mapping.fold, wanted):
            for t in types:
                if name in (mapping.fold(t.get("name") or ""), mapping.fold(t.get("untranslatedName") or "")):
                    return t["id"]
        if kind == "subtask" and types:
            return types[0]["id"]
        names = ", ".join(t.get("name", "?") for t in self._types[project]) or "none"
        raise JiraError(f"Jira project {project} has no issue type for a {kind} "
                        f"({' or '.join(wanted)}); it has: {names}")

    def update(self, key: str, fields: IssueFields) -> None:
        payload = self._payload(fields)
        payload.pop("parent", None)  # re-parenting is not synced
        if self.config.epic_link_field:
            payload.pop(self.config.epic_link_field, None)
        resp = self._call("PUT", f"/issue/{key}", json={"fields": payload})
        if resp.status_code == 404:
            raise JiraError(f"Jira issue not found: {key}", 404)

    # -- mapping ----------------------------------------------------------------------
    def _payload(self, fields: IssueFields) -> dict:
        payload: dict = {"summary": fields.summary, "description": fields.description or ""}
        if fields.set_assignee:
            if fields.assignee_id is None:
                payload["assignee"] = None
            elif self.config.deployment == "cloud":
                payload["assignee"] = {"accountId": fields.assignee_id}
            else:
                payload["assignee"] = {"name": fields.assignee_id}
        if fields.parent_key:
            if self.config.epic_link_field:
                payload[self.config.epic_link_field] = fields.parent_key
            else:
                payload["parent"] = {"key": fields.parent_key}
        return payload

    def _issue(self, raw: dict) -> JiraIssue:
        return parse_issue(raw, self.config, self._sprint_field)


_SPRINT_TEXT = re.compile(r"com\.atlassian\.greenhopper\.service\.sprint\.Sprint@\w*\[(.*)\]")


def _sprint_of(value) -> tuple[str, str] | None:
    """(name, state) of one sprint: a Cloud object, or a Server string
    `…Sprint@1a[id=1,rapidViewId=2,state=ACTIVE,name=Sprint 1,…]`."""
    if isinstance(value, dict) and value.get("name") and "state" in value:
        return str(value["name"]), str(value.get("state") or "")
    if isinstance(value, str):
        match = _SPRINT_TEXT.search(value)
        if match:
            attrs = dict(re.findall(r"(\w+)=(.*?)(?=,\w+=|$)", match.group(1)))
            if attrs.get("name"):
                return attrs["name"], attrs.get("state", "")
    return None


def parse_sprint(fields: dict, field: str | None) -> str | None:
    """spec 013 FR-9: name of the current sprint: the active one, else the last listed.
    Without a known field, the first field holding sprints."""
    candidates = [fields.get(field)] if field else [
        v for k, v in fields.items() if k == "sprint" or k.startswith("customfield_")]
    for value in candidates:
        values = value if isinstance(value, list) else [value] if value else []
        sprints = [s for s in map(_sprint_of, values) if s]
        if sprints:
            active = [name for name, state in sprints if state.lower() == "active"]
            return active[-1] if active else sprints[-1][0]
    return None


def parse_issue(raw: dict, config: JiraConfig, sprint_field: str | None = None) -> JiraIssue:
    """One issue as Jira's REST API returns it."""
    f = raw.get("fields") or {}
    itype = f.get("issuetype") or {}
    assignee = f.get("assignee") or {}
    status = f.get("status") or {}
    parent = (f.get("parent") or {}).get("key")
    if not parent and config.epic_link_field:
        parent = f.get(config.epic_link_field)
    description = f.get("description") or ""
    if not isinstance(description, str):  # v3-style document: keep text nodes only
        description = _adf_text(description)
    return JiraIssue(  # emailAddress is deliberately not read (FR-21)
        key=raw["key"], issue_type=itype.get("name", ""),
        is_subtask=bool(itype.get("subtask")), summary=f.get("summary") or "",
        description=description, updated=f.get("updated") or "",
        assignee_id=assignee.get("accountId") or assignee.get("name"),
        assignee_name=assignee.get("displayName"),
        priority=(f.get("priority") or {}).get("name"), parent_key=parent,
        project_name=(f.get("project") or {}).get("name"),
        due_date=f.get("duedate") or None,  # spec 007 FR-7
        status=status.get("name"),  # spec 012 FR-4
        status_category=(status.get("statusCategory") or {}).get("key"),
        sprint=parse_sprint(f, sprint_field or config.sprint_field or None),  # spec 013 FR-9
    )


def _adf_text(node) -> str:
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        sep = "\n" if node.get("type") == "doc" else ""
        return sep.join(_adf_text(c) for c in node.get("content", []))
    if isinstance(node, list):
        return "".join(_adf_text(c) for c in node)
    return ""
