#!/usr/bin/env python3
"""
bootstrap_lib — util library for bootstrap-python.

Atomic, side-effect-free helpers; the orchestrator (bootstrap_python.py) decides what to write.

    Naming   : validate_project_name, package_from_name, title_from_name
    Paths    : map_template_path   (dot-gitignore -> .gitignore, __PACKAGE__ -> app, …)
    Render   : render_text, render_sections, find_placeholders, find_sections
    Discover : list_templates
    Write    : write_atomic
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
# A conditional block marker alone on its line: {{#FLAG}} keep-if-true, {{^FLAG}} keep-if-false, {{/FLAG}} end.
SECTION_LINE_RE = re.compile(r"^[ \t]*\{\{([#^/])([A-Z][A-Z0-9_]*)\}\}[ \t]*\r?\n?$")
SECTION_RE = re.compile(r"\{\{[#^/]([A-Z][A-Z0-9_]*)\}\}")
PROJECT_NAME_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
PACKAGE_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
DOT_PREFIX = "dot-"


class TemplateError(ValueError):
    """Raised when a template uses a placeholder that has no value."""


# --------------------------------------------------------------------------- #
# Naming
# --------------------------------------------------------------------------- #

def validate_project_name(name: str) -> str:
    """Return name if it is kebab-case (`my-tool`), else raise ValueError."""
    if not PROJECT_NAME_RE.match(name):
        raise ValueError(f"project name must be kebab-case (e.g. my-tool), got {name!r}")
    return name


def validate_package(package: str) -> str:
    """Return package if it is a valid lowercase Python identifier, else raise ValueError."""
    if not PACKAGE_RE.match(package):
        raise ValueError(f"package must be a lowercase identifier (e.g. app), got {package!r}")
    return package


def package_from_name(name: str) -> str:
    """Derive an import name from a project name: `my-tool` -> `my_tool`."""
    return name.replace("-", "_")


def title_from_name(name: str) -> str:
    """Derive a human title from a project name: `my-tool` -> `My Tool`."""
    return " ".join(part.capitalize() for part in name.split("-"))


# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #

def map_template_path(rel: Path, values: dict[str, str]) -> Path:
    """Map a template-relative path to its output path.

    `dot-gitignore` -> `.gitignore`; `__PACKAGE__/x.py` -> `app/x.py`;
    `specs/001-__PROJECT__/spec.md` -> `specs/001-my-tool/spec.md`.
    """
    parts = []
    for part in rel.parts:
        if part.startswith(DOT_PREFIX):
            part = "." + part[len(DOT_PREFIX):]
        part = part.replace("__PACKAGE__", values["PACKAGE"])
        part = part.replace("__PROJECT__", values["PROJECT_NAME"])
        parts.append(part)
    return Path(*parts)


# --------------------------------------------------------------------------- #
# Render
# --------------------------------------------------------------------------- #

def find_placeholders(text: str) -> set[str]:
    """Return the set of `{{NAME}}` placeholder names used in text."""
    return set(PLACEHOLDER_RE.findall(text))


def find_sections(text: str) -> set[str]:
    """Return the set of flag names used in `{{#FLAG}}` / `{{^FLAG}}` / `{{/FLAG}}` markers."""
    return set(SECTION_RE.findall(text))


def render_sections(text: str, flags: dict[str, bool]) -> str:
    """Keep or drop the lines between conditional markers (each marker alone on its line).

    `{{#API}}` … `{{/API}}` is kept when flags["API"] is true, `{{^API}}` … `{{/API}}` when it is
    false; the marker lines themselves are removed. Blocks may nest. Raises TemplateError on an
    unknown flag or unbalanced markers.
    """
    out: list[str] = []
    stack: list[tuple[str, bool]] = []
    for line in text.splitlines(keepends=True):
        m = SECTION_LINE_RE.match(line)
        if m:
            kind, name = m.groups()
            if name not in flags:
                raise TemplateError(f"no flag for section {{{{{kind}{name}}}}}")
            if kind == "/":
                if not stack or stack[-1][0] != name:
                    raise TemplateError(f"unbalanced section end {{{{/{name}}}}}")
                stack.pop()
            else:
                stack.append((name, flags[name] if kind == "#" else not flags[name]))
            continue
        if SECTION_RE.search(line):
            raise TemplateError(f"section marker must be alone on its line: {line.strip()!r}")
        if all(keep for _, keep in stack):
            out.append(line)
    if stack:
        raise TemplateError(f"unclosed section {{{{#{stack[-1][0]}}}}}")
    return "".join(out)


def render_text(text: str, values: dict[str, str], flags: dict[str, bool] | None = None) -> str:
    """Resolve conditional sections, then replace every `{{NAME}}` with values[NAME].

    Raises TemplateError on an unknown placeholder or flag.
    """
    text = render_sections(text, flags or {})
    missing = sorted(find_placeholders(text) - values.keys())
    if missing:
        raise TemplateError(f"no value for placeholder(s): {', '.join(missing)}")
    return PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], text)


# --------------------------------------------------------------------------- #
# Discover / write
# --------------------------------------------------------------------------- #

def list_templates(root: Path) -> list[Path]:
    """Return every template file under root, relative to it, sorted (skips caches/.DS_Store)."""
    out = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == ".DS_Store" or "__pycache__" in path.parts:
            continue
        out.append(path.relative_to(root))
    return out


def write_atomic(path: Path, text: str, executable: bool = False) -> None:
    """Write text to path via a temp file in the same folder + os.replace (chmod +x if asked)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o755 if executable else 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
