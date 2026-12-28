"""What a pull reads from Jira (spec 013 FR-1 … FR-5): a project, an Epic, a Sprint and
a time frame, combined into one JQL query."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.application.errors import InvariantError
from app.extensions.jira.links import KEY_RE

PROJECT_RE = re.compile(r"[A-Z][A-Z0-9_]+")
_PERIOD = re.compile(r"-\d+[mhdw]")  # FR-3: relative, as JQL writes it
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SPRINT_FUNCTIONS = {"open": "openSprints()", "active": "openSprints()",
                     "future": "futureSprints()", "closed": "closedSprints()"}
_ONE_PROJECT = re.compile(r'project = "[A-Z][A-Z0-9_]+"')  # as config.project_jql writes it
_ORDER_BY = re.compile(r"\s+ORDER\s+BY\s+.*$", re.I | re.S)


@dataclass(frozen=True)
class ScopeFilter:
    """spec 013 FR-1: narrows a pull. Empty values add nothing."""

    epic: str | None = None
    sprint: str | None = None
    updated_since: str | None = None
    updated_until: str | None = None

    @property
    def narrow(self) -> bool:
        """FR-6: a narrow run reconciles only what its search returned."""
        return bool(self.epic or self.sprint or self.updated_since or self.updated_until)

    def clauses(self, epic_link_field: str = "") -> list[str]:
        out = []
        if self.epic:  # FR-4
            epic = self.epic.strip()
            if not KEY_RE.match(epic):
                raise InvariantError(f"Invalid Jira epic key: {self.epic!r}")
            child = (f"cf[{epic_link_field.removeprefix('customfield_')}] = {epic}"
                     if epic_link_field.startswith("customfield_") else f"parent = {epic}")
            out.append(f"(key = {epic} OR {child})")
        if self.sprint and self.sprint.strip():  # FR-2
            out.append(sprint_clause(self.sprint.strip()))
        for value, op, end in ((self.updated_since, ">=", ""),
                               (self.updated_until, "<=", " 23:59")):
            if value and value.strip():  # FR-3
                out.append(f"updated {op} {time_value(value.strip(), end)}")
        return out


def sprint_clause(value: str) -> str:
    if value.lower() in _SPRINT_FUNCTIONS:
        return f"sprint in {_SPRINT_FUNCTIONS[value.lower()]}"
    if value.isdigit():
        return f"sprint = {value}"
    if any(c in value for c in '\n\r"\\') or len(value) > 120:
        raise InvariantError(f"Invalid sprint: {value!r} (open, future, closed, an id or a name)")
    return f'sprint = "{value}"'


def time_value(value: str, end_of_day: str = "") -> str:
    if _PERIOD.fullmatch(value):
        return value
    if _DATE.fullmatch(value):
        return f'"{value}{end_of_day}"'
    raise InvariantError(f"Invalid time frame: {value!r} (YYYY-MM-DD, or -N with m, h, d or w)")


def split_order_by(jql: str) -> tuple[str, str]:
    """(query, ' ORDER BY …' or '')."""
    match = _ORDER_BY.search(jql)
    return (jql[:match.start()], match.group(0)) if match else (jql, "")


def build_jql(base: str, scope: ScopeFilter, epic_link_field: str = "") -> str:
    """FR-1, FR-5: the base (project or configured JQL) AND the filters, ORDER BY last."""
    query, order = split_order_by(base.strip())
    clauses = scope.clauses(epic_link_field)
    if query and clauses and not _ONE_PROJECT.fullmatch(query):
        query = f"({query})"  # an OR in it must not swallow the filters
    parts = [p for p in (query, *clauses) if p]
    if not parts:
        raise InvariantError("Nothing says what to pull: give projectKey, epic, sprint, a time "
                             "frame or one issue key, or set JIRA_PROJECT_KEY or JIRA_JQL")
    return " AND ".join(parts) + order


def keys_jql(keys: list[str]) -> str:
    """FR-7: one bulk read."""
    return f"key in ({', '.join(keys)})"
