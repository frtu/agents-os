#!/usr/bin/env python3
"""
pm_lib — atomic utils for the project-management skill.

Pure functions with no I/O side effects beyond reading/writing the files
they are given:

- SCHEMA          — the note property schema (machine contract)
- project_page()  — render one project note from the page template
- base_yaml()     — render the dashboard .base file from the base template
- scan_vault()    — find existing notes that carry a `kind` property
- validate_base() — check a rendered .base file against the schema rules

Run tests: python3 test_pm_lib.py
"""
from __future__ import annotations

import re
from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "references" / "templates"

SCHEMA: dict[str, str] = {
    "Kind": "project",
    "Status": "unstarted",
    "Priority": "medium",
    "Tags": "[]",
    "Description": '""',
    "Due-date": "",
    "Parent": "",
    "Project": "",
}

STATUS_VALUES = ["backlog", "unstarted", "in progress", "completed"]
PRIORITY_VALUES = ["high", "medium", "low"]
KIND_VALUES = ["project", "epic", "story", "task", "idea", "bug"]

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


def project_page(name: str, base_name: str = "project management",
                 embed_view: str = "Project Embed") -> str:
    """Render one project note: schema frontmatter + body skeleton.

    'a/b' -> the note text with frontmatter, Goal/Scope/Tasks/Links sections,
    and the per-project base embed line in Tasks.
    """
    body = _strip_template_prose(load_template("project-page.md"), "## Body skeleton (fenced)")
    body = body.replace("```markdown\n", "").rsplit("```", 1)[0]
    body = body.replace("{Project Name}", name)
    body = body.replace("{base-name}.base#{project-view}", f"{base_name}.base#{embed_view}")
    return f"{frontmatter_block()}\n\n{body}\n"


def base_yaml(base_name: str, notes_dir: str, filter_extra: str = "") -> str:
    """Render the dashboard .base YAML from the base template.

    'pm', 'projects' -> YAML text whose filters gather every note with
    kind = project across the whole vault.
    """
    template = load_template("project-base.md")
    start = template.find("```yaml")
    end = template.rfind("```")
    yaml_text = template[start + len("```yaml\n"):end].rstrip()
    return (yaml_text
            .replace("{{BASE_NAME}}", base_name)
            .replace("{{NOTES_DIR}}", notes_dir)
            .replace("{{FILTER_EXTRA}}", filter_extra))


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


def validate_base(yaml_text: str) -> list[str]:
    """Check rendered base YAML against the schema rules; return problems ([] = valid).

    Flags a missing kind filter, folder scoping (paths in filters) and
    a missing per-project embed view.
    """
    problems = []
    if 'kind.contains' not in yaml_text.lower():
        problems.append("no kind filter: the base would list every note in the vault")
    if re.search(r"folders?\s*[:=]", yaml_text):
        problems.append("folder scoping found: the dashboard must filter by property, not location")
    if "project.contains" not in yaml_text.lower():
        problems.append("no per-project embed view: project notes get no dynamic ecosystem")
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
