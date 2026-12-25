"""Shared synthetic fixture: a small workspace with product areas and projects.
Illustrative values only (garden-club, Alice); no real data."""
import tempfile
from pathlib import Path

PAGE = """---
Category: wiki
Created: 2025-03-15
---

# {title}

{summary} More detail follows in a second sentence.

## Details

- a [[link|Linked]] item
"""

README = """# garden-club

> Knowledge base for **community gardening**.

## Layout

- `vault/wiki/` — the knowledge base

## Dependencies

- None yet.
"""


def page(path, title, summary):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PAGE.format(title=title, summary=summary), encoding="utf-8")


def make_workspace(base, name="garden-club", readme=True):
    ws = Path(base) / name
    wiki = ws / "vault" / "wiki"
    page(wiki / "product/entities/plot.md", "Plot", "A rented patch of soil, e.g. a raised bed.")
    page(wiki / "product/entities/seed-packet.md", "Seed Packet", "One variety of seeds held by a member.")
    (wiki / "product/persona").mkdir(parents=True)                     # empty area
    page(wiki / "product/features/watering/rota.md", "Watering Rota", "Who waters which plot each week.")
    (wiki / "product/features/watering/README.md").write_text(
        "# Watering\n\nEverything about keeping plots watered.\n", encoding="utf-8")
    page(wiki / "product/features/swap-day.md", "Swap Day", "A monthly seed exchange between members.")
    (wiki / "product/tools").mkdir(parents=True)
    (wiki / "product/tools/README.md").write_text(
        "# Tools\n\nHand-written index of the shed.\n", encoding="utf-8")
    page(wiki / "product/tools/spade.md", "Spade", "The shared digging spade.")
    page(wiki / "projects/initiative-dark-mode/dark-mode.md", "Dark Mode", "Switch the club site to a dark theme.")
    for i in range(1, 9):  # 8 nested folders → compact table
        page(wiki / f"projects/product-greenhouse/_visits_/visit-{i}/report-{i}.md",
             f"Visit {i}", "A visit report written by Alice.")
    page(wiki / "projects/product-greenhouse/greenhouse.md", "Greenhouse", "Build a shared greenhouse.")
    docs = ws / "vault" / "docs"
    docs.mkdir(parents=True)
    for d in ("wiki-schema.md", "wiki-schema-extension.md", "wiki-architecture.md",
              "wiki-architecture-extension.md", "other.md"):
        (docs / d).write_text(f"# {d}\n\nBody.\n", encoding="utf-8")
    if readme:
        (ws / "README.md").write_text(README, encoding="utf-8")
    return ws


class TempWorkspace:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ws = make_workspace(self.root)
        return self

    def __exit__(self, *a):
        self.tmp.cleanup()
