"""Product workspaces (spec 011): any ControlCenter, limited to one product.

Filters the projections of the wrapped control center, so it works the same on the
store, on notes and on both. What it does not define (commands by id, reads by id,
catalog, definitions, notifications) goes straight through."""
from __future__ import annotations

from app.application.errors import NotFoundError
from app.application.service import ControlCenter
from app.domain.models import InitiativeBoardView, InitiativeSummary


def product_key(name: str) -> str:
    return " ".join(name.split()).casefold()


class ProductWorkspace:
    def __init__(self, cc: ControlCenter, product: str) -> None:
        self._cc = cc
        self._product = " ".join(product.split())
        self._key = product_key(product)

    def __getattr__(self, name: str):
        return getattr(self._cc, name)

    def _has(self, products: list[str]) -> bool:
        return self._key in map(product_key, products)

    def _board(self, initiative_id: str) -> InitiativeBoardView | None:
        """The board reduced to the product; None when nothing on it belongs (FR-4).
        An item without products belongs to its parent's (FR-2)."""
        board = self._cc.get_board(initiative_id)
        root = board.initiative.products
        epics = {e.id: e.products or root for e in board.epics}
        columns = {
            column: [c for c in cards
                     if self._has(c.story.products or epics.get(c.story.epic_id, root))]
            for column, cards in board.columns.items()
        }
        cards = [c for kept in columns.values() for c in kept]
        parents = {c.story.epic_id for c in cards}
        shown = [e for e in board.epics if self._has(epics[e.id]) or e.id in parents]
        if not (self._has(root) or shown or cards):
            return None
        return board.model_copy(update={
            "epics": shown, "columns": columns,
            "open_human_requests": sum(c.open_human_requests for c in cards)})

    # -- planning projections ---------------------------------------------------
    def get_board(self, initiative_id: str) -> InitiativeBoardView:
        board = self._board(initiative_id)
        if board is None:
            raise NotFoundError(f"Initiative {initiative_id} is not in workspace {self._product}")
        return board

    def get_initiatives(self) -> list[InitiativeSummary]:
        rows = []
        for summary in self._cc.get_initiatives():
            board = self._board(summary.initiative.id)
            if board is not None:
                rows.append(summary.model_copy(update={
                    "epics": board.epics,
                    "story_count": sum(len(cards) for cards in board.columns.values()),
                    "open_human_requests": board.open_human_requests}))
        return rows

    # Built on the two above, exactly as in the core.
    get_stories = ControlCenter.get_stories
    get_epics = ControlCenter.get_epics
    get_tasks = ControlCenter.get_tasks

    def tasks_of(self, story_ids: list[str]) -> list:
        return [t for t in self._cc.tasks_of(story_ids) if not t.products or self._has(t.products)]

    def list_items(self, collection: str, parent_id: str | None = None) -> list:
        """The Obsidian extension's list by collection, limited the same way."""
        items = self._cc.list_items(collection, parent_id)
        kept = {
            "initiatives": lambda: [s.initiative for s in self.get_initiatives()],
            "epics": self.get_epics,
            "stories": lambda: [c.story for c in self.get_stories()],
            "tasks": self.get_tasks,
        }[collection]()
        ids = {i.id for i in kept}
        return [i for i in items if i.id in ids]

    # -- runtime, through the Story or Initiative (FR-4) --------------------------
    def _story_ids(self) -> set[str]:
        return {c.story.id for c in self.get_stories()}

    def get_executions(self, *args, **kwargs) -> list:
        ids = self._story_ids()
        return [e for e in self._cc.get_executions(*args, **kwargs) if e.story_id in ids]

    def get_all_artifacts(self, *args, **kwargs) -> list:
        ids = self._story_ids()
        return [a for a in self._cc.get_all_artifacts(*args, **kwargs) if a.story_id in ids]

    def get_decisions(self, *args, **kwargs) -> list:
        ids = self._story_ids()
        return [d for d in self._cc.get_decisions(*args, **kwargs)
                if self._cc.story_of_decision(d) in ids]

    def get_attention(self) -> list:
        ids = self._story_ids()
        return [r for r in self._cc.get_attention() if r.story_id in ids]

    def get_schedules(self, *args, **kwargs) -> list:
        ids = {s.initiative.id for s in self.get_initiatives()}
        return [s for s in self._cc.get_schedules(*args, **kwargs)
                if s.schedule.initiative_id in ids]

    # -- creates record the product (FR-6) ------------------------------------------
    def _create(self, command: str, args: tuple, kwargs: dict):
        kwargs["products"] = kwargs.get("products") or [self._product]
        return getattr(self._cc, command)(*args, **kwargs)

    def create_initiative(self, *args, **kwargs):
        return self._create("create_initiative", args, kwargs)

    def create_epic(self, *args, **kwargs):
        return self._create("create_epic", args, kwargs)

    def create_story(self, *args, **kwargs):
        return self._create("create_story", args, kwargs)

    def create_task(self, *args, **kwargs):
        return self._create("create_task", args, kwargs)

    # -- commands answering with the list -------------------------------------------
    def delete_initiative(self, initiative_id: str) -> list[InitiativeSummary]:
        self._cc.delete_initiative(initiative_id)
        return self.get_initiatives()

    def reorder_initiatives(self, ids: list[str]) -> list[InitiativeSummary]:
        self._cc.reorder_initiatives(ids)
        return self.get_initiatives()
