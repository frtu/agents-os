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
- workspace_page(), named_workspace() — the workspace page, parent of a project
- base_yaml()     — render the dashboard .base file from the base template
- read_labels(), code_of() — Kind, Status and Priority labels of config/labels.json
- title_of(), set_title() — the page heading; relabel() — links that show it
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
LABELS_FILE = Path(__file__).resolve().parent.parent / "config" / "labels.json"


def read_labels(path: Path = LABELS_FILE) -> tuple[dict, dict]:
    """The label file as ({property: {code: label}}, {property: {accepted value: code}}).
    A value is accepted as label, code or alias, whatever its case. ValueError names a
    value that stands for two codes."""
    labels: dict[str, dict[str, str]] = {}
    codes: dict[str, dict[str, str]] = {}
    for key, entries in json.loads(path.read_text(encoding="utf-8")).items():
        labels[key] = {code: entry["label"] for code, entry in entries.items()}
        codes[key] = {}
        for code, entry in entries.items():
            for value in (code, entry["label"], *entry.get("aliases", [])):
                if codes[key].setdefault(value.casefold(), code) != code:
                    raise ValueError(f"{path.name}: {key} {value!r} stands for both "
                                     f"{codes[key][value.casefold()]!r} and {code!r}")
    return labels, codes


LABELS, CODES = read_labels()


def code_of(key: str, value: str) -> str:
    """Code of a Kind, Status or Priority value, '' when it is not a known one."""
    return CODES[key].get(value.strip().casefold(), "")

SCHEMA: dict[str, str] = {
    "Category": "project",
    "Kind": LABELS["Kind"]["project"],
    "Tags": "[project/active/product-name]",
    "Product": "[]",
    "Domain": "[]",
    "Project": "",
    "Parent": "",
    "Priority": LABELS["Priority"]["p2"],
    "Effort": "",
    "Status": LABELS["Status"]["not-started"],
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

# What --set may change. Plain values are written as is; the others are quoted text.
# Kind, Parent, Project and the dates are managed by the script, lists by hand.
PLAIN_PROPERTIES = ["Priority", "Effort", "Status", "Due-date"]
TEXT_PROPERTIES = ["Owner", "Ref link", "Doc link", "Description", "Sprint"]
# Kind -> properties its pages add to SCHEMA, after `Due-date`. A story or bug is
# planned in a sprint (an external tracker's current one, by name).
KIND_PROPERTIES = {"story": {"Sprint": ""}, "bug": {"Sprint": ""}}
LIST_PROPERTIES = ["Product"]  # one --set per value
TITLE = "Title"  # not a property: the page's heading
# Soft delete: `Deleted: true`. Absent means not deleted, so SCHEMA does not list it.
DELETED = "Deleted"
MAX_SLUG = 80  # characters of a page name after its prefix
# Member pages of a wiki: one per person, named in kebab case.
MEMBERS = Path("people") / "members"
# Kinds are handled by code (config/labels.json); notes hold the label.
KIND_ALIASES = {"initiative": "project"}
# Kind -> page template. Kinds absent here have no page template.
PAGE_TEMPLATES = {
    "project": "project-page.md",
    "epic": "epic-page.md",
    "story": "story-page.md",
    "bug": "story-page.md",
    "task": "task-page.md",
}
# Kind -> kinds allowed as Parent (empty: a workspace page, which has no Kind).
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
    "portfolio": ("portfolio-page.md", ["Projects", "Dependencies"]),
    "product": ("product-page.md", []),
}
TRACKER_START = "<!-- project-management:tracker:start -->"
TRACKER_END = "<!-- project-management:tracker:end -->"

# Workspace (Portfolio) page: `workspace-{slug}.md` with this Category.
WORKSPACE = "workspace"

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
    with the kind's prefix (`Garden Bed (new)` epic → `epic-garden-bed-new`)."""
    return f"{KIND_PREFIXES[kind]}-{_page_slug(name)}"


def _page_slug(name: str) -> str:
    """Slug of a page name, cut at a word to MAX_SLUG characters."""
    key = slug(name)
    if len(key) <= MAX_SLUG:
        return key
    return key[:MAX_SLUG + 1].rpartition("-")[0] or key[:MAX_SLUG]


def _former_slug(name: str) -> str:
    """Slug of a page name before 0.10.0, which kept characters like ( ) or accents."""
    return _safe_name(name).lower().replace(" ", "-")


def stem_candidates(kind: str, name: str) -> list[str]:
    """Stems that may denote `name` of `kind`: the prefixed form first, then the
    ones of older pages (former slug, plain name)."""
    former = f"{KIND_PREFIXES[kind]}-{_former_slug(name)}"
    return list(dict.fromkeys([prefixed_stem(kind, name), former, _safe_name(name)]))


def placement(notes_dir: Path, kind: str, stem: str, parent_path: Path | None = None,
              product: str = "") -> Path:
    """Folder of one note per the placement convention.

    A container (project, epic) gets its own subfolder named after its prefixed
    stem. A leaf sits next to its parent note when there is one, else at the top
    of notes_dir; `leaf_folder()` gives the folder of a story, bug or task. A project
    with a Product line goes to `product-{line}/`.
    """
    if kind in CONTAINER_KINDS and not product:
        return notes_dir / stem
    if kind == "project" and product:
        return notes_dir / f"product-{slug(product)}"
    if parent_path is not None:
        return parent_path.parent
    return notes_dir


def leaf_folder(notes_dir: Path, vault: Path, parent_path: Path) -> Path:
    """Folder of a story, bug or task: its epic's, else its project's. Climbs from
    the parent note to that container, which may lie anywhere. A container without
    its own folder (a page from before the convention) gets one for its children."""
    path, seen = parent_path, set()
    while path not in seen:
        seen.add(path)
        text = path.read_text(encoding="utf-8")
        kind = kind_of(text)
        if kind in CONTAINER_KINDS:
            shared = path.parent.resolve() == notes_dir.resolve() or (
                kind == "epic" and path.parent.name.startswith(("initiative-", "product-")))
            return notes_dir / own_stem(kind, path.stem) if shared else path.parent
        above = property_of(text, "Parent").rsplit("/", 1)[-1].removesuffix(".md")
        found = [p for p in sorted(vault.rglob("*.md")) if p.stem == above
                 and kind_of(p.read_text(encoding="utf-8", errors="replace"))] if above else []
        if not found:
            break
        path = found[0]
    return parent_path.parent


def own_stem(kind: str, stem: str) -> str:
    """Folder name of a container: its stem, prefixed when it is not yet."""
    return stem if stem.startswith(f"{KIND_PREFIXES[kind]}-") else prefixed_stem(kind, stem)


def schema_of(kind: str) -> dict[str, str]:
    """SCHEMA with the properties of that kind (KIND_PROPERTIES) after `Due-date`."""
    extra = KIND_PROPERTIES.get(KIND_ALIASES.get(kind, kind), {})
    schema: dict[str, str] = {}
    for key, default in SCHEMA.items():
        schema[key] = default
        if key == "Due-date":
            schema.update(extra)
    return schema


def frontmatter_block(schema: dict[str, str] | None = None) -> str:
    """Render the YAML frontmatter block with every schema property present."""
    schema = schema or SCHEMA
    lines = ["---"]
    for key, default in schema.items():
        lines.append(f"{key}: {default}".rstrip())
    lines.append("---")
    return "\n".join(lines)


def link(name: str, label: str = "") -> str:
    """Return a quoted frontmatter wikilink showing `label`, or '' for an empty name."""
    label = " ".join(label.translate(str.maketrans("[]|", "()-")).split())  # would end the link
    target = f"{name}|{label}" if label and label != name else name
    return json.dumps(f"[[{target}]]", ensure_ascii=False) if name else ""


def relabel(text: str, titles: dict[str, str]) -> str:
    """The note with its Parent and Project links labelled with the title of the page
    they lead to; `titles` maps a page name to its title. Other pages are left alone."""
    values = {}
    for key in ("Parent", "Project"):
        if not re.search(rf"^{key}:[ \t]*[\"']?\[\[", frontmatter_block_of(text) or "", re.M | re.I):
            continue
        target = property_of(text, key)
        title = titles.get(target.rsplit("/", 1)[-1].removesuffix(".md"))
        # compared as read: a link already right keeps its line as written
        if title and label_of(text, key) != label_of(f"---\n{key}: {link(target, title)}\n---\n", key):
            values[key] = link(target, title)
    return set_properties(text, values) if values else text


def title_at(vault: Path, stem: str) -> str:
    """Title of the work-item page of that name, '' when there is none."""
    stem = stem.rsplit("/", 1)[-1].removesuffix(".md")
    for path in sorted(vault.rglob("*.md")) if stem else []:
        if path.stem == stem:
            text = path.read_text(encoding="utf-8", errors="replace")
            if kind_of(text):
                return title_of(text)
    return ""


def page(name: str, kind: str = "project", parent: str = "", project: str = "",
         base_name: str = "project management", owner: str = "", title: str = "",
         products: list[str] | None = None, product: str = "",
         parent_title: str = "", project_title: str = "") -> str:
    """Render one note: schema frontmatter + the body skeleton of its kind.

    `name` is the note stem (prefixed per the convention); `parent` and
    `project` are the stems to link, shown as `parent_title` and `project_title`.
    The body title stays the human name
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
    schema = {**schema_of(kind), "Kind": LABELS["Kind"][kind], "Parent": link(parent, parent_title),
              "Project": link(name, title) if kind == "project" else link(project, project_title),
              "Created": today, "Last Updated": today}
    if owner.strip():
        schema["Owner"] = property_line("Owner", owner)[0]
    if products:
        schema["Product"] = product or product_value(products)
        schema["Tags"] = "[" + ", ".join(f"project/active/{slug(p)}" for p in products) + "]"
    return f"{frontmatter_block(schema)}\n\n{body}"


_FILTER = re.compile(r'\b(Kind|Status)\.contains\("([^"]*)"\)')


def label_filters(yaml_text: str) -> str:
    """Kind and Status filters of a base, on the current labels. The templates use
    codes; a base from before the labels holds older values. Others are kept."""
    def current(match: re.Match) -> str:
        code = code_of(match.group(1), match.group(2))
        label = LABELS[match.group(1)].get(code, match.group(2))
        return f'{match.group(1)}.contains("{label}")'
    return _FILTER.sub(current, yaml_text)


def base_yaml(template: str = "project-base.md") -> str:
    """Return the .base YAML held by a base template (dashboard by default)."""
    match = re.search(r"```yaml\n(.*?)```", load_template(template), re.S)
    if not match:
        raise ValueError(f"no yaml block in {template}")
    return label_filters(match.group(1).rstrip())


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
    settable = PLAIN_PROPERTIES + TEXT_PROPERTIES + LIST_PROPERTIES + [TITLE]
    if key not in settable:
        return "", f"cannot set {key!r}: one of {', '.join(settable)}"
    value = value.strip()
    if key in LIST_PROPERTIES:
        return product_value([value]), ""
    if key == TITLE:
        return (" ".join(value.split()), "") if value else ("", "Title cannot be empty")
    if key in TEXT_PROPERTIES:
        # A JSON string is a valid YAML double-quoted one: any text stays on one line.
        return json.dumps(value, ensure_ascii=False), ""
    if key in LABELS and value:
        code = code_of(key, value)
        if not code:
            return "", f"{key} must be one of {', '.join(LABELS[key].values())}, not {value!r}"
        return LABELS[key][code], ""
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


_HEADING = re.compile(r"^# +(.*?)[ \t]*$", re.M)


def _body_start(text: str) -> int:
    match = re.match(r"---\r?\n.*?\r?\n---[ \t]*(?:\r?\n|\Z)", text, re.S)
    return match.end() if match else 0


def title_of(text: str) -> str:
    """The page's title: its first level-1 heading, '' when it has none."""
    match = _HEADING.search(text, _body_start(text))
    return match.group(1).strip() if match else ""


def set_title(text: str, title: str) -> str:
    """The page with that heading; the note's name does not change."""
    start = _body_start(text)
    match = _HEADING.search(text, start)
    if match:
        return text[:match.start(1)] + title + text[match.end(1):]
    return f"{text[:start]}\n# {title}\n{text[start:]}"


def convert_labels(text: str) -> tuple[str, list[str]]:
    """The note with current Kind, Status and Priority labels, and the values it
    could not recognise (left as they are)."""
    values, unknown = {}, []
    for key in LABELS:
        value = property_of(text, key)
        code = code_of(key, value)
        if code and value != LABELS[key][code]:
            values[key] = LABELS[key][code]
        elif value and not code:
            unknown.append(f"{key}: {value}")
    return (set_properties(text, values) if values else text), unknown


def kind_of(text: str) -> str:
    """Code of the note's Kind, '' when it has none or an unknown one."""
    return code_of("Kind", property_of(text, "Kind"))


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
    kinds = [kind] if kind else list(LABELS["Kind"])
    if kind:
        stems = set(stem_candidates(kind, name))
    else:  # any kind may denote it: every prefix plus the plain name
        stems = parent_candidates(name)

    def matches(path: Path) -> bool:
        if path.stem not in stems or any(
                part.startswith(".") for part in path.relative_to(vault).parts[:-1]):
            return False
        return kind_of(path.read_text(encoding="utf-8")) in kinds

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
    """Kebab-case page name: accents and special characters dropped, lower case."""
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
    return {safe, *(f"{prefix}-{key}" for prefix in set(KIND_PREFIXES.values())
                    for key in (_page_slug(name), _former_slug(name)))}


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
            parent_kind = kind_of(text)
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


def is_workspace_page(path: Path) -> bool:
    """True for `workspace-{slug}.md` with `Category: workspace` (portfolio-page.md)."""
    return path.stem.startswith(f"{WORKSPACE}-") and property_of(
        path.read_text(encoding="utf-8", errors="replace"), "Category").casefold() == WORKSPACE


def workspace_page(folder: Path) -> Path | None:
    """Nearest workspace page going up from a folder: to its repository root, or to
    the folder holding its vault. None when there is none, or several side by side."""
    in_vault = False
    for up in (folder.resolve(), *folder.resolve().parents):
        found = [p for p in sorted(up.glob(f"{WORKSPACE}-*.md")) if is_workspace_page(p)]
        if found:
            return found[0] if len(found) == 1 else None
        if in_vault or (up / ".git").exists():
            return None
        in_vault = (up / ".obsidian").exists()
    return None


def named_workspace(vault: Path, name: str) -> tuple[Path | None, str]:
    """Return (path, problem) of the workspace page of that name, with or without its prefix."""
    stems = {name.strip(), f"{WORKSPACE}-{slug(name)}"}
    found = [p for p in sorted(vault.rglob(f"{WORKSPACE}-*.md")) if p.stem in stems
             and not any(part.startswith(".") for part in p.relative_to(vault).parts)
             and is_workspace_page(p)]
    if len(found) == 1:
        return found[0], ""
    return None, f"{len(found) or 'no'} workspace page{'s' * (len(found) != 1)} named {name!r} in the vault"


def workspace_link(path: Path) -> str:
    """Rendered link to a workspace page, showing its title."""
    return link(path.stem, title_of(path.read_text(encoding="utf-8", errors="replace")))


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
