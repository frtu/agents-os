#!/usr/bin/env python3
"""
pm_lib — atomic utils for the project-management skill.

Pure functions with no I/O side effects beyond reading/writing the files
they are given:

- SCHEMA          — the note property schema (machine contract)
- page()          — render one note of any kind from its page template
- set_properties() — change frontmatter properties, leaving the rest of the note as is
- owner_value()   — the Owner of a note: a link to the member page when there is one
- product_value() — the Product list of a note, linked to the product pages; products_of() reads it
- find_page()     — locate one existing note by name
- base_yaml()     — render the dashboard .base file from the base template
- scan_vault()    — find existing notes that carry a `kind` property
- validate_base() — check a rendered .base file against the schema rules

Run tests: python3 test_pm_lib.py
"""
from __future__ import annotations

import json
import re
import unicodedata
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
# What --set may change. Plain values are written as is; the others are quoted text.
# Kind, Parent, Project and the dates are managed by the script, lists by hand.
PLAIN_PROPERTIES = ["Priority", "Effort", "Status", "Due-date"]
TEXT_PROPERTIES = ["Owner", "Ref link", "Doc link", "Description"]
LIST_PROPERTIES = ["Product"]  # one --set per value
# Soft delete: `Deleted: true`. Absent means not deleted, so SCHEMA does not list it.
DELETED = "Deleted"
# Member pages of a wiki: one per person, named in kebab case.
MEMBERS = Path("people") / "members"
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
# Kind -> file/folder prefix of the placement convention. A wiki `projects/`
# folder holds `initiative-{name}/initiative-{name}.md`, an epic of it in its
# own `epic-{name}/` subfolder, and leaves next to their parent. When the note
# belongs to a Product line, a project goes to `product-{line}/` instead.
KIND_PREFIXES = {
    "project": "initiative",
    "epic": "epic",
    "story": "story",
    "bug": "bug",
    "task": "task",
}
# Kinds that get their own subfolder named after their prefixed stem.
CONTAINER_KINDS = ["project", "epic"]
# Tracker -> (section template, headings it goes before; empty: the first one)
TRACKERS = {
    "portfolio": ("portfolio-page.md", ["Product area", "Projects", "Dependencies"]),
    "product": ("product-page.md", []),
}
TRACKER_START = "<!-- project-management:tracker:start -->"
TRACKER_END = "<!-- project-management:tracker:end -->"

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


def prefixed_stem(kind: str, name: str) -> str:
    """Note stem of `name` per the placement convention: the kebab-case slug
    with the kind's prefix (`Garden Bed` epic → `epic-garden-bed`)."""
    return f"{KIND_PREFIXES[kind]}-{_safe_name(name).lower().replace(' ', '-')}"


def stem_candidates(kind: str, name: str) -> list[str]:
    """Stems that may denote `name` of `kind`: the prefixed form first, then the
    plain one (pages written before the convention)."""
    safe = _safe_name(name)
    prefixed = prefixed_stem(kind, name)
    return [prefixed] if prefixed == safe else [prefixed, safe]


def placement(notes_dir: Path, kind: str, stem: str, parent_path: Path | None = None,
              product: str = "") -> Path:
    """Folder of one note per the placement convention.

    A container (project, epic) gets its own subfolder named after its prefixed
    stem. A leaf sits next to its parent note when there is one, else at the top
    of notes_dir. A project with a Product line goes to `product-{line}/`.
    """
    if kind in CONTAINER_KINDS and not product:
        return notes_dir / stem
    if kind == "project" and product:
        return notes_dir / f"product-{slug(product)}"
    if parent_path is not None:
        return parent_path.parent
    return notes_dir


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
         base_name: str = "project management", owner: str = "", title: str = "",
         products: list[str] | None = None, product: str = "") -> str:
    """Render one note: schema frontmatter + the body skeleton of its kind.

    `name` is the note stem (prefixed per the convention); `parent` and
    `project` are the stems to link. The body title stays the human name
    (`title`, default the stem): the prefix is for the file and the ids, not
    the reader. A project links to itself in Project. Created and Last Updated
    are set to today. Owner stays empty when not given. `products` are the
    product line names, for the tags; `product` is their rendered `Product`
    value. The bug-only block of the story template is kept for a bug only.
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
    body = body.replace("{Page Name}", title.strip() or name).replace("{base-name}", base_name)
    today = date.today().isoformat()
    schema = {**SCHEMA, "Kind": kind, "Parent": link(parent),
              "Project": link(name if kind == "project" else project),
              "Created": today, "Last Updated": today}
    if owner.strip():
        schema["Owner"] = property_line("Owner", owner)[0]
    if products:
        schema["Product"] = product or product_value(products)
        schema["Tags"] = "[" + ", ".join(f"project/active/{slug(p)}" for p in products) + "]"
    return f"{frontmatter_block(schema)}\n\n{body}"


def base_yaml(template: str = "project-base.md") -> str:
    """Return the .base YAML held by a base template (dashboard by default)."""
    match = re.search(r"```yaml\n(.*?)```", load_template(template), re.S)
    if not match:
        raise ValueError(f"no yaml block in {template}")
    return match.group(1).rstrip()


def view_names(yaml_text: str) -> list[str]:
    """List the view names of a .base file."""
    return re.findall(r"^    name: (.+)$", yaml_text, re.M)


def add_tracker(text: str, tracker: str, base_name: str = "project management") -> str | None:
    """Return the page with its tracker section added or refreshed.

    Only the marked block changes on a refresh. None when the page already has
    a hand-written section with the same heading, or an unclosed marker.
    """
    template, before = TRACKERS[tracker]
    match = re.search(r"```markdown\n(.*?)```", load_template(template), re.S)
    if not match:
        raise ValueError(f"no section in {template}")
    section = match.group(1).replace("{base-name}", base_name)
    if TRACKER_START in text:
        if TRACKER_END not in text.split(TRACKER_START, 1)[1]:
            return None
        head, rest = text.split(TRACKER_START, 1)
        block = section[section.index(TRACKER_START):section.index(TRACKER_END)]
        return head + block + TRACKER_END + rest.split(TRACKER_END, 1)[1]
    if section.splitlines()[0] in text.splitlines():
        return None
    # Blank out code fences, keeping offsets, so a "## " inside one is no heading.
    plain = re.sub(r"^```.*?^```", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text,
                   flags=re.M | re.S)
    patterns = [rf"^## {re.escape(h)}[ \t]*$" for h in before] or [r"^## "]
    for pattern in patterns:
        found = re.search(pattern, plain, re.M)
        if found:
            return text[:found.start()] + section + "\n" + text[found.start():]
    return text.rstrip("\n") + "\n\n" + section


# --------------------------------------------------------------------------- #
# Changing an existing note
# --------------------------------------------------------------------------- #

def property_line(key: str, value: str) -> tuple[str, str]:
    """Return (rendered value, problem) for one settable property; '' clears it."""
    settable = PLAIN_PROPERTIES + TEXT_PROPERTIES + LIST_PROPERTIES
    if key not in settable:
        return "", f"cannot set {key!r}: one of {', '.join(settable)}"
    value = value.strip()
    if key in LIST_PROPERTIES:
        return product_value([value]), ""
    if key in TEXT_PROPERTIES:
        # A JSON string is a valid YAML double-quoted one: any text stays on one line.
        return json.dumps(value, ensure_ascii=False), ""
    if key == "Priority" and value and value not in PRIORITY_VALUES:
        return "", f"Priority must be one of {', '.join(PRIORITY_VALUES)}, not {value!r}"
    if key == "Due-date" and value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            return "", f"Due-date must be YYYY-MM-DD, not {value!r}"
    if value and not re.fullmatch(r"\w[\w -]*", value):
        return "", f"{key} takes letters, digits, spaces and hyphens, not {value!r}"
    return value, ""


def set_properties(text: str, values: dict[str, str]) -> str:
    """Return the note with these frontmatter properties set to rendered values.

    Only their lines change (a multi-line value is replaced whole; an absent
    property is added at the end). Line endings are kept.
    """
    match = re.match(r"---\r?\n(.*?\r?\n)---[ \t]*(?:\r?\n|\Z)", text, re.S)
    if not match:
        raise ValueError("no frontmatter")
    block = match.group(1)
    crlf = "\r\n" in block
    block = block.replace("\r\n", "\n")
    for key, value in values.items():
        line = f"{key}: {value}".rstrip() + "\n"
        # The property's line, then its indented or "- " continuation lines.
        pattern = re.compile(rf"^{re.escape(key)}[ \t]*:.*\n"
                             r"(?:(?:[ \t]*\n)*(?:[ \t]+\S.*|-(?:[ \t].*)?)\n)*", re.M | re.I)
        block, count = pattern.subn(lambda _: line, block, count=1)
        if not count:
            block += line
    if crlf:
        block = block.replace("\n", "\r\n")
    return text[:match.start(1)] + block + text[match.end(1):]


def is_deleted(text: str) -> bool:
    """True only when the note says `Deleted: true` (absent = not deleted)."""
    return property_of(text, DELETED).lower() == "true"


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


def find_page(vault: Path, name: str, kind: str = "") -> tuple[Path | None, str]:
    """Return (path, problem) of the one work-item note with this name.

    Looks in the whole vault, hidden folders (the trash) excepted. Both the
    prefixed stem (`epic-raised-beds`) and the plain name (`Raised Beds`) denote
    the page. `kind` narrows the search when given.
    """
    kinds = [kind] if kind else KIND_VALUES
    if kind:
        stems = set(stem_candidates(kind, name))
    else:  # any kind may denote it: every prefix plus the plain name
        stems = parent_candidates(name)

    def matches(path: Path) -> bool:
        if path.stem not in stems or any(
                part.startswith(".") for part in path.relative_to(vault).parts[:-1]):
            return False
        return property_of(path.read_text(encoding="utf-8"), "Kind").lower() in kinds

    found = [p for p in sorted(vault.rglob("*.md")) if matches(p)]
    if len(found) == 1:
        return found[0], ""
    if not found:
        return None, f"no {kind or 'work-item'} page named {name!r} in the vault"
    return None, f"{len(found)} pages are named {name!r}: " + ", ".join(
        str(p.relative_to(vault)) for p in found)


def frontmatter_block_of(text: str) -> str | None:
    """Return the frontmatter block of a note, or None when it has none."""
    match = FRONTMATTER_RE.match(text)
    return match.group(1) if match else None


def property_of(text: str, key: str) -> str:
    """Return a scalar frontmatter value without quotes or [[ ]], '' when absent."""
    match = re.search(rf"^{re.escape(key)}:[ \t]*(.*)$", frontmatter_block_of(text) or "",
                      re.M | re.I)
    value = match.group(1).strip() if match else ""
    try:
        value = json.loads(value) if value.startswith('"') else value.strip("'")
    except ValueError:
        value = value.strip("\"'")
    return re.sub(r"^\[\[(.*?)(?:\|.*)?\]\]$", r"\1", value)


def label_of(text: str, key: str) -> str:
    """Return a frontmatter value as displayed: a link gives its label, else its note name."""
    match = re.search(rf"^{re.escape(key)}:[ \t]*[\"']?\[\[[^\]|]*\|([^\]]*)\]\][\"']?[ \t]*$",
                      frontmatter_block_of(text) or "", re.M | re.I)
    if match and match.group(1).strip():
        return match.group(1).replace('\\"', '"').replace("\\\\", "\\").strip()
    value = property_of(text, key)
    linked = re.search(rf"^{re.escape(key)}:[ \t]*[\"']?\[\[", frontmatter_block_of(text) or "",
                       re.M | re.I)
    return value.rsplit("/", 1)[-1].removesuffix(".md") if linked else value


# --------------------------------------------------------------------------- #
# Owner -> member page
# --------------------------------------------------------------------------- #

def slug(name: str) -> str:
    """Kebab-case page name of a person: accents dropped, lower case."""
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).casefold()
    return re.sub(r"[\W_]+", "-", plain).strip("-")


def members_dir(folder: Path) -> Path | None:
    """Nearest `people/members` going up from a folder, within its repository or vault."""
    for up in (folder.resolve(), *folder.resolve().parents):
        if (up / MEMBERS).is_dir():
            return up / MEMBERS
        if (up / ".git").exists() or (up / ".obsidian").exists():
            return None
    return None


def aliases_of(text: str) -> list[str]:
    """Aliases of a note, from an inline (`[a, b]`) or a block (`- a`) list."""
    block = frontmatter_block_of(text) or ""
    match = re.search(r"^alias(?:es)?:[ \t]*(.*)((?:\n[ \t]*-[ \t].*)*)", block, re.M | re.I)
    if not match:
        return []
    items = match.group(1).strip().strip("[]").split(",")
    items += [line.strip()[1:] for line in match.group(2).splitlines() if line.strip()]
    return [i.strip().strip("\"'") for i in items if i.strip()]


def owner_value(name: str, folder: Path) -> str:
    """Owner of a note kept in `folder`: `[[page|name]]` when the wiki has one
    member page for that name, else the name as given (a link is kept as is).

    Best match first: page name, alias, then a scoped `{name}-ref-{topic}` page.
    Several pages at the same level are ambiguous: no link.
    """
    name = name.strip()
    key = slug(name)
    members = members_dir(folder) if key and not re.search(r"[\[\]|\r\n]", name) else None
    if not members:
        return name
    pages = sorted(members.rglob("*.md"))
    levels = (
        lambda p: slug(p.stem) == key,
        lambda p: key in map(slug, aliases_of(p.read_text(encoding="utf-8", errors="replace"))),
        lambda p: slug(p.stem).startswith(f"{key}-ref-"),
    )
    for matches in levels:
        found = [p.stem for p in pages if matches(p)]
        if found:
            return f"[[{found[0]}|{name}]]" if len(found) == 1 else name
    return name


# --------------------------------------------------------------------------- #
# Product line
# --------------------------------------------------------------------------- #

def products_of(text: str) -> list[str]:
    """Product line names of a note, from an inline or a block list, or one
    value. A link gives its label, else its note name; `Product - ` is dropped."""
    match = re.search(r"^Product:[ \t]*(.*)((?:\n[ \t]*-[ \t].*)*)",
                      frontmatter_block_of(text) or "", re.M | re.I)
    if not match:
        return []
    lines = [re.sub(r"(^|\])\s*#.*$", r"\1", match.group(1))]
    lines += [line.strip()[1:] for line in match.group(2).splitlines() if line.strip()]
    names: list[str] = []
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|\'[^\']*\'|\[\[[^\]]*\]\]|[^,\[\]"\']+',
                            "\n".join(lines)):
        for value in ([token] if token[0] in "\"'[" else token.splitlines()):
            value = value.strip()
            if value.startswith('"'):
                try:
                    value = json.loads(value)
                except ValueError:
                    value = value.strip('"')
            value = value.strip("'").strip()
            linked = re.fullmatch(r"\[\[([^\]|]*)(?:\|([^\]]*))?\]\]", value)
            if linked:
                page_name = linked.group(1).rsplit("/", 1)[-1].removesuffix(".md")
                value = (linked.group(2) or page_name).strip()
            value = re.sub(r"^Product - ", "", value)
            if value and value not in names:
                names.append(value)
    return names


def product_value(names: list[str], folder: Path | None = None) -> str:
    """Rendered `Product` list. A name becomes `[[page|name]]` when the vault
    around `folder` has one page for it: `{name}` or `Product - {name}`, not a
    work item. The product tracker lists the notes that link to its page."""
    names = [n.strip() for n in names if n.strip()]
    root = None
    if folder is not None and names:
        root = next((up for up in (folder.resolve(), *folder.resolve().parents)
                     if (up / ".git").exists() or (up / ".obsidian").exists()), None)
    pages = [] if root is None else [
        p for p in sorted(root.rglob("*.md"))
        if not any(part.startswith(".") for part in p.relative_to(root).parts)]

    def value(name: str) -> str:
        keys = {slug(name), f"product-{slug(name)}"} - {"", "product-"}
        found = [] if re.search(r"[\[\]|\r\n]", name) else [
            p.stem for p in pages if slug(p.stem) in keys
            and not property_of(p.read_text(encoding="utf-8", errors="replace"), "Kind")]
        return f"[[{found[0]}|{name}]]" if len(found) == 1 else name

    return json.dumps([value(n) for n in names], ensure_ascii=False)


def parent_candidates(name: str) -> set[str]:
    """Stems that may denote a parent note: the plain name and every kind's
    prefixed form of it (`Plan a Garden` → also `initiative-plan-a-garden`),
    since the caller need not know the parent's kind."""
    safe = _safe_name(name)
    key = safe.lower().replace(" ", "-")
    return {safe, *(f"{prefix}-{key}" for prefix in set(KIND_PREFIXES.values()))}


def resolve_parent(vault: Path, kind: str, parent: str,
                   ) -> tuple[str, str, Path | None, str]:
    """Check a parent note and return (project, parent stem, parent path, problem);
    problem '' = valid.

    The parent must exist in the vault with a kind allowed for the child. The
    project is the parent itself, or the one the parent belongs to. The parent's
    stem and path place the child next to it (placement()).
    """
    stems = parent_candidates(parent)
    found: dict[str, tuple[str, Path]] = {}
    deleted = False
    for path in sorted(vault.rglob("*.md")):
        if path.stem in stems:
            text = path.read_text(encoding="utf-8")
            parent_kind = property_of(text, "Kind").lower()
            if parent_kind and is_deleted(text):
                deleted = True
            elif parent_kind:
                found[parent_kind] = (text, path)
    if not found and deleted:
        return "", "", None, f"parent {parent!r} is deleted: remove its Deleted property first"
    if not found:
        return "", "", None, f"parent {parent!r} not found in the vault: create it first"
    allowed = ALLOWED_PARENTS[kind]
    for parent_kind in allowed:
        if parent_kind in found:
            text, path = found[parent_kind]
            if parent_kind == "project":
                return path.stem, path.stem, path, ""
            return property_of(text, "Project"), path.stem, path, ""
    return "", "", None, f"a {kind} needs a parent of kind {' or '.join(allowed)}, not {', '.join(found)}"


def validate_base(yaml_text: str) -> list[str]:
    """Check rendered base YAML against the schema rules; return problems ([] = valid).

    Flags a missing kind filter, folder scoping (paths in filters),
    a page-dependent view (it belongs to the embed base) and a view that
    ignores the Deleted flag.
    """
    problems = []
    if 'kind.contains' not in yaml_text.lower():
        problems.append("no kind filter: the base would list every note in the vault")
    if re.search(r"folders?\s*[:=]", yaml_text):
        problems.append("folder scoping found: the dashboard must filter by property, not location")
    if "this.file" in yaml_text:
        problems.append("page-dependent view found: it belongs to the embed base")
    for view in re.split(r"^  - type: ", yaml_text, flags=re.M)[1:]:
        if DELETED not in view:
            problems.append(f"view ignores the Deleted flag: {view_names(view)[0]}")
    return problems


def validate_embed_base(yaml_text: str) -> list[str]:
    """Check the embed base: every view must depend on the page holding it."""
    problems = []
    if "!Kind.isEmpty()" not in yaml_text:
        problems.append("no kind filter: the base would list every note in the vault")
    if f"{DELETED} != true" not in yaml_text:
        problems.append("no Deleted filter: soft-deleted notes would show")
    views = re.split(r"^  - type: ", yaml_text, flags=re.M)[1:]
    for view in views:
        if "this.file" not in view:
            problems.append(f"view does not depend on this.file: {view_names(view)[0]}")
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
