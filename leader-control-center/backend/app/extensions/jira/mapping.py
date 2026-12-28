"""Jira's names -> the core's values (spec 012 FR-4, FR-11), read from mapping.json.
Names are compared without case nor accents; a name listed twice stops startup."""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from app.domain.enums import PlanningPriority, Progress

MAPPING_FILE = Path(__file__).with_name("mapping.json")


def fold(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name)
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).casefold().split())


def by_name(section: str, names: dict[str, list[str]], value) -> dict:
    found: dict = {}
    for code, aliases in names.items():
        for alias in aliases:
            if found.setdefault(fold(alias), value(code)) != value(code):
                raise ValueError(f"{MAPPING_FILE.name}: {section} {alias!r} stands for both "
                                 f"{found[fold(alias)]} and {code}")
    return found


_RAW = json.loads(MAPPING_FILE.read_text(encoding="utf-8"))
_STATUS = by_name("status", _RAW["status"], Progress)
_CATEGORY = {key: Progress(value) for key, value in _RAW["statusCategory"].items()}
_PRIORITY = by_name("priority", _RAW["priority"], PlanningPriority)


def progress(status: str | None, category: str | None) -> tuple[Progress | None, str | None]:
    """(value, note): by name, else by category, whose key Jira never translates.
    The note says a name is not in the mapping."""
    if not status and not category:
        return None, None
    known = _STATUS.get(fold(status or ""))
    if known:
        return known, None
    value = _CATEGORY.get(category or "")
    return value, (f"status {status!r} is not in mapping.json: "
                   + (f"read as {value} from its category" if value else "not read"))


def priority(name: str | None) -> PlanningPriority | None:
    return _PRIORITY.get(fold(name or ""))


def priority_name(level: PlanningPriority | None) -> str | None:
    return _RAW["priority"][level][0] if level else None


def issue_types(kind: str, first: str = "") -> list[str]:
    """Issue type names to try for a kind, best first. `first`: the configured one."""
    names = [first, *_RAW["issueType"][kind]]
    if kind == "bug":
        names += _RAW["issueType"]["story"]
    return list(dict.fromkeys(n for n in names if n))


def is_bug(issue_type: str) -> bool:
    return fold(issue_type) in map(fold, _RAW["issueType"]["bug"])
