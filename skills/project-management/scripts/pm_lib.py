#!/usr/bin/env python3
"""
pm_lib — atomic utils for the project-management skill.

Pure functions with no I/O side effects beyond reading/writing the files
they are given:

- SCHEMA          — the note property schema (machine contract)
- page()          — render one note of any kind from its page template
- base_yaml()     — render the dashboard .base file from the base template
- scan_vault()    — find existing notes that carry a `kind` property
- validate_base() — check a rendered .base file against the schema rules

Run tests: python3 test_pm_lib.py
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "references" / "templates"

SCHEMA: dict[str, str] = {
    "Category": "project",
    "Kind": "project",
    "Tags": "[project/active/product-name]",
    "Product": "[]",
    "Domain": "[]",
    "Project": "",
    "Parent": "",
    "Priority": "medium",
    "Effort": "",
    "Status": "unstarted",
    "Due-date": "",
    "Owner": "",
    "Collaborators": "[]",
    "Ref link": "",
    "Doc link": "",
    "Source links": "[]",
    "Description": '""',
    "Created": "",
    "Last Updated": "",
}

STATUS_VALUES = ["backlog", "unstarted", "in progress", "completed"]
PRIORITY_VALUES = ["high", "medium", "low"]
KIND_VALUES = ["project", "epic", "story", "bug", "task", "idea"]

# Alias -> stored Kind. The dictionary (references/dictionary.md) explains the terms.
KIND_ALIASES = {"initiative": "project"}
# Kind -> page template. Kinds absent here have no page template.
PAGE_TEMPLATES = {
    "project": "project-page.md",
    "epic": "epic-page.md",
    "story": "story-page.md",
    "bug": "story-page.md",
    "task": "task-page.md",
}
# Kind -> kinds allowed as Parent (empty: top level).
ALLOWED_PARENTS = {
    "project": [],
    "epic": ["project"],
    "story": ["epic", "project"],
    "bug": ["epic", "project"],
    "task": ["story", "bug"],
}
EMBED_VIEW = "Project Embed"

FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
KIND_LINE_RE = re.compile(r"^kind:\s*(.+)$", re.M | re.I)


class ProjectPageExistsError(FileExistsError):
    """The target project page already exists and --force was not given."""


class BaseExistsError(FileExistsError):
    """The dashboard .base file already exists and --force was not given."""


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

def load_template(name: str) -> str:
    """Return a template body from references/templates/, e.g. 'project-page.md'."""
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def _strip_template_prose(text: str, marker: str) -> str:
    """Keep only the part of a template after the given markdown heading marker."""
    idx = text.find(marker)
    if idx < 0:
        raise ValueError(f"template marker {marker!r} not found")
    return text[idx + len(marker):].strip()


def _safe_name(name: str) -> str:
    """Turn a project name into an Obsidian-safe note name (no \\ / : * ? " < > | # ^ [ ] |)."""
    cleaned = re.sub(r'[\\/:*?"<>|#^\[\]]', "", name).strip()
    return re.sub(r"\s+", " ", cleaned)


def frontmatter_block(schema: dict[str, str] | None = None) -> str:
    """Render the YAML frontmatter block with every schema property present."""
    schema = schema or SCHEMA
    lines = ["---"]
    for key, default in schema.items():
        lines.append(f"{key}: {default}".rstrip())
    lines.append("---")
    return "\n".join(lines)


def link(name: str) -> str:
    """Return a quoted frontmatter wikilink, or '' for an empty name."""
    return f'"[[{name}]]"' if name else ""


def page(name: str, kind: str = "project", parent: str = "", project: str = "",
         base_name: str = "project management") -> str:
    """Render one note: schema frontmatter + the body skeleton of its kind.

    A project links to itself in Project. Created and Last Updated are set to
    today. The bug-only block of the story template is kept for a bug only.
    """
    section = _strip_template_prose(load_template(PAGE_TEMPLATES[kind]),
                                    "## Body skeleton (fenced)")
    match = re.search(r"```markdown\n(.*?)```", section, re.S)
    if not match:
        raise ValueError(f"no body skeleton in {PAGE_TEMPLATES[kind]}")
    body = match.group(1)
    if kind == "bug":
        body = re.sub(r"<!-- bug-only:(?:start|end) -->\n", "", body)
    else:
        body = re.sub(r"<!-- bug-only:start -->.*?<!-- bug-only:end -->\n", "", body, flags=re.S)
    body = (body.replace("{Page Name}", name)
            .replace("{base-name}", base_name)
            .replace("{embed-view}", EMBED_VIEW))
    today = date.today().isoformat()
    schema = {**SCHEMA, "Kind": kind, "Parent": link(parent),
              "Project": link(name if kind == "project" else project),
              "Created": today, "Last Updated": today}
    return f"{frontmatter_block(schema)}\n\n{body}"


def base_yaml() -> str:
    """Return the dashboard .base YAML held by the base template."""
    match = re.search(r"```yaml\n(.*?)```", load_template("project-base.md"), re.S)
    if not match:
        raise ValueError("no yaml block in project-base.md")
    return match.group(1).rstrip()


# --------------------------------------------------------------------------- #
# Vault scanning & validation
# --------------------------------------------------------------------------- #

def scan_vault(notes_dir: Path) -> list[Path]:
    """List .md notes under notes_dir whose frontmatter carries a kind property."""
    found = []
    if not notes_dir.is_dir():
        return found
    for path in sorted(notes_dir.rglob("*.md")):
        if KIND_LINE_RE.search(frontmatter_block_of(path.read_text(encoding="utf-8")) or ""):
            found.append(path)
    return found


def frontmatter_block_of(text: str) -> str | None:
    """Return the frontmatter block of a note, or None when it has none."""
    match = FRONTMATTER_RE.match(text)
    return match.group(1) if match else None


def property_of(text: str, key: str) -> str:
    """Return a scalar frontmatter value without quotes or [[ ]], '' when absent."""
    match = re.search(rf"^{re.escape(key)}:[ \t]*(.*)$", frontmatter_block_of(text) or "",
                      re.M | re.I)
    value = match.group(1).strip().strip("\"'") if match else ""
    return re.sub(r"^\[\[(.*?)(?:\|.*)?\]\]$", r"\1", value)


def resolve_parent(vault: Path, kind: str, parent: str) -> tuple[str, str]:
    """Check a parent note and return (project name, problem); problem '' = valid.

    The parent must exist in the vault with a kind allowed for the child. The
    project is the parent itself, or the one the parent belongs to.
    """
    found = {}
    for path in sorted(vault.rglob("*.md")):
        if path.stem == parent:
            text = path.read_text(encoding="utf-8")
            parent_kind = property_of(text, "Kind").lower()
            if parent_kind:
                found[parent_kind] = text
    if not found:
        return "", f"parent {parent!r} not found in the vault: create it first"
    allowed = ALLOWED_PARENTS[kind]
    for parent_kind in allowed:
        if parent_kind in found:
            if parent_kind == "project":
                return parent, ""
            return property_of(found[parent_kind], "Project"), ""
    return "", f"a {kind} needs a parent of kind {' or '.join(allowed)}, not {', '.join(found)}"


def validate_base(yaml_text: str) -> list[str]:
    """Check rendered base YAML against the schema rules; return problems ([] = valid).

    Flags a missing kind filter, folder scoping (paths in filters) and
    a missing embed view.
    """
    problems = []
    if 'kind.contains' not in yaml_text.lower():
        problems.append("no kind filter: the base would list every note in the vault")
    if re.search(r"folders?\s*[:=]", yaml_text):
        problems.append("folder scoping found: the dashboard must filter by property, not location")
    if f"name: {EMBED_VIEW}" not in yaml_text or "== this.file" not in yaml_text:
        problems.append("no embed view: notes get no list of their own items")
    return problems


def validate_page(text: str) -> list[str]:
    """Check a project note against the schema; return problems ([] = valid)."""
    problems = []
    fm = frontmatter_block_of(text)
    if fm is None:
        return ["no frontmatter: the note will never appear in the dashboard"]
    for key in SCHEMA:
        if not re.search(rf"^{re.escape(key)}\s*:", fm, re.M | re.I):
            problems.append(f"missing property: {key}")
    return problems
