"""Atomic utils for the second-brain README index: summarise pages, render folder
READMEs, rewrite the workspace README sections and the docs blocks.

Pure where possible (text in, text out); no prompts, no decisions about which
files to touch — that belongs to refresh_readmes.py.
"""
import json
import os
import re
import tempfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = SKILL_DIR / "config" / "readme-index.json"
TEMPLATES = SKILL_DIR / "references" / "templates"

GENERATED_MARKER = ("<!-- second-brain:readme generated — refresh rewrites everything "
                    "but the title and intro -->")
BLOCK_START = "<!-- second-brain:readme-index:start -->"
BLOCK_END = "<!-- second-brain:readme-index:end -->"
CATEGORIES = ("product", "projects")


# ---------- config & templates ----------

def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_template(name, base=TEMPLATES):
    return (Path(base) / name).read_text(encoding="utf-8")


def fill(template, values):
    """Replace every {{KEY}}; raise if a placeholder is left unfilled."""
    out = template
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{([A-Z_]+)\}\}", out)
    if left:
        raise ValueError(f"unfilled placeholders: {sorted(set(left))}")
    return out


# ---------- filesystem helpers ----------

def md_files(d):
    return sorted(f for f in os.listdir(d) if f.endswith(".md") and f != "README.md")


def subdirs(d):
    return sorted(x for x in os.listdir(d)
                  if os.path.isdir(os.path.join(d, x)) and not x.startswith("."))


def count_md(d):
    """Markdown pages below d, READMEs excluded."""
    return sum(1 for _, _, fs in os.walk(d) for f in fs
               if f.endswith(".md") and f != "README.md")


def atomic_write(path, text):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def workspace_layout(d):
    """Locate README/wiki/docs for a workspace dir (with vault/) or a bare vault.
    Returns None when d holds no wiki/."""
    d = Path(d).resolve()
    for vault in (d / "vault", d):
        if (vault / "wiki").is_dir():
            return {"name": d.name, "root": d, "readme": d / "README.md",
                    "wiki": vault / "wiki", "docs": vault / "docs"}
    return None


# ---------- page summaries ----------

def _strip_frontmatter(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4:]
    return text


def _plain(p):
    p = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", p)
    p = re.sub(r"\[\[([^\]]+)\]\]", lambda m: m.group(1).split("/")[-1], p)
    p = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", p)
    return p.replace("**", "").replace("|", "/").strip()


def first_sentence(p, max_chars=200):
    m = re.match(r"(.+?(?<!e\.g)(?<!i\.e)(?<!vs)[.!?])(\s+(?=[A-Z])|$)", p)
    if m and len(m.group(1)) > 25:
        p = m.group(1)
    if len(p) > max_chars:
        p = p[:max_chars - 3].rsplit(" ", 1)[0] + "…"
    return p


def summarise_text(text, max_chars=200):
    """(title, one-line summary) of a markdown page: its H1 and the first
    sentence of the first paragraph below it."""
    body = _strip_frontmatter(text)
    title, para, seen_h1 = "", [], False
    for line in body.splitlines():
        s = line.strip()
        if not seen_h1:
            if s.startswith("# "):
                title, seen_h1 = s[2:].strip(), True
            continue
        if not s:
            if para:
                break
            continue
        if s.startswith(("#", "|", "!", "```", "<", "---")) or (s.startswith(">") and not para):
            if para:
                break
            continue
        if s.startswith("Part of the **"):
            break
        para.append(s.lstrip(">- ").strip())
    return title, first_sentence(_plain(" ".join(para)), max_chars)


def summarise_file(path, max_chars=200):
    try:
        return summarise_text(Path(path).read_text(encoding="utf-8"), max_chars)
    except (OSError, UnicodeDecodeError):
        return "", ""


# ---------- generated README handling ----------

def is_generated(text):
    return text.lstrip().startswith(GENERATED_MARKER)


def parse_generated(text):
    """(title, intro) kept from a generated README across refreshes."""
    title, intro, state = "", [], "pre"
    for line in text.splitlines():
        if state == "pre" and line.startswith("# "):
            title, state = line[2:].strip(), "intro"
        elif state == "intro":
            if line.startswith("Part of the **") or line.startswith("## "):
                break
            intro.append(line)
    return title, "\n".join(intro).strip()


# ---------- rendering ----------

def wikilink(slug, title):
    return f"[[{slug}\\|{title}]]" if title and title != slug else f"[[{slug}]]"


def render_pages_table(d, cfg):
    files = md_files(d)
    if not files:
        return ""
    t = cfg["pages_table"]
    rows = list(t["header"])
    for f in files:
        title, summary = summarise_file(os.path.join(d, f), cfg["summary_max_chars"])
        rows.append(t["row"].format(link=wikilink(f[:-3], title or f[:-3]), summary=summary))
    return "\n".join(rows) + "\n"


def render_subfolder(d, name, cfg, level=3):
    """Section for one subfolder: link its own README, or index its pages."""
    p = os.path.join(d, name)
    h = "#" * level
    if os.path.exists(os.path.join(p, "README.md")):
        title, s = summarise_file(os.path.join(p, "README.md"), cfg["summary_max_chars"])
        return f"{h} `{name}/`\n\nHas its own index: [{title or name}]({name}/README.md) — {s}\n\n"
    if count_md(p) == 0:
        return ""
    out = f"{h} `{name}/`\n\n"
    table = render_pages_table(p, cfg)
    if table:
        out += table + "\n"
    nested = [s for s in subdirs(p) if count_md(os.path.join(p, s))]
    ft = cfg["folders_table"]
    if nested and (level >= 4 or len(nested) > ft["compact_over"]):
        rows = list(ft["header"])
        for s in nested:
            pages = [f[:-3] for _, _, fs in sorted(os.walk(os.path.join(p, s)))
                     for f in sorted(fs) if f.endswith(".md") and f != "README.md"]
            rows.append(ft["row"].format(name=s, pages=" · ".join(f"[[{x}]]" for x in pages)))
        out += "\n".join(rows) + "\n\n"
    else:
        for s in nested:
            out += render_subfolder(p, s, cfg, level + 1)
    return out


def render_folder_readme(folder, category, workspace, readme_path, title, intro, cfg,
                         template=None):
    """Full generated README text for one product area / project folder."""
    cat = cfg["categories"][category]
    pages = render_pages_table(folder, cfg)
    subs = "".join(render_subfolder(folder, s, cfg) for s in subdirs(folder)
                   if count_md(os.path.join(folder, s)))
    body = fill(template or load_template("area-readme.md"), {
        "TITLE": title,
        "INTRO": intro,
        "WORKSPACE": workspace,
        "KIND": cat["kind"],
        "BACKLINK": os.path.relpath(readme_path, folder),
        "PAGES": ("## Pages\n\n" + pages + "\n") if pages else "",
        "SUBFOLDERS": ("## Subfolders\n\n" + subs) if subs else "",
        "NOT_HERE": "\n".join(f"- {x}" for x in cat["not_here"]),
    })
    return GENERATED_MARKER + "\n" + re.sub(r"\n{3,}", "\n\n", body).rstrip() + "\n"


def default_title(folder_name):
    return folder_name.replace("-", " ").replace("_", " ").strip().title()


def render_index_table(rows, cfg, empty):
    """rows: [(name, path, summary)] → markdown table, or the empty note."""
    if not rows:
        return empty
    t = cfg["index_table"]
    return "\n".join(list(t["header"]) + [t["row"].format(name=n, path=p, summary=s)
                                          for n, p, s in rows])


def render_index_sections(rows_by_cat, cfg, template=None):
    c = cfg["categories"]
    return fill(template or load_template("index-sections.md"), {
        "PRODUCT_HEADING": c["product"]["section"],
        "PRODUCT_TABLE": render_index_table(rows_by_cat["product"], cfg, c["product"]["empty"]),
        "PROJECTS_HEADING": c["projects"]["section"],
        "PROJECTS_TABLE": render_index_table(rows_by_cat["projects"], cfg, c["projects"]["empty"]),
    }).rstrip() + "\n"


def replace_sections(text, headings, block, insert_before):
    """Drop existing `## {heading}` sections, then insert block before the
    `insert_before` heading (or append at the end)."""
    for h in headings:
        text = re.sub(r"(?ms)^## " + re.escape(h) + r"[ \t]*\n.*?(?=^## |\Z)", "", text)
    text = text.rstrip() + "\n"
    marker = "\n" + insert_before
    if marker in text:
        text = text.replace(marker, "\n" + block + "\n" + insert_before, 1)
    else:
        text = text + "\n" + block
    return re.sub(r"\n{3,}", "\n\n", text).rstrip() + "\n"


def replace_marked_block(text, block):
    """Replace the managed block between markers, or append it."""
    wrapped = f"{BLOCK_START}\n{block.rstrip()}\n{BLOCK_END}"
    pattern = re.compile(re.escape(BLOCK_START) + r".*?" + re.escape(BLOCK_END), re.S)
    if pattern.search(text):
        return pattern.sub(lambda _: wrapped, text, count=1)
    return text.rstrip() + "\n\n" + wrapped + "\n"


def render_docs_list(rows, cfg, empty, docs_dir):
    """rows: [(category, folder_rel, summary, readme_abs)] → bullet list."""
    if not rows:
        return empty
    return "\n".join(cfg["docs_list_row"].format(
        path=f"wiki/{rel}/", summary=s or "—",
        link=os.path.relpath(readme, docs_dir)) for rel, s, readme in rows)
