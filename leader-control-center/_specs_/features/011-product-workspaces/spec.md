# Feature Specification: 011 — Product Workspaces

**Feature ID:** `011-product-workspaces`
**Status:** Implemented
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

**Amends:** [api/rest-api.md](../../api/rest-api.md) (`products`, `?workspace=`) ·
[domain/domain-model.md](../../domain/domain-model.md) (Product) ·
[005](../005-jira-links/spec.md) (import, project key) ·
[009](../009-obsidian-workspaces/spec.md) (FR-2, FR-16).

## Summary

A leader works on one product at a time, but its work is spread over Initiatives,
trackers and notes. Items now say which product they belong to, and any call can be
limited to one product by naming it as the workspace.

## Goals

- One way to narrow every planning view to a product, whatever holds the items.
- Products recorded when items are created or imported, not afterwards.

## Non-Goals

- A product catalogue: a product exists because an item names it.
- Access control: a workspace is a filter, not a permission.
- Changing products on items imported before this feature.

## User Scenarios

- **Scenario 1 — One product:** As a leader, when I name the workspace "Seeds", I see
  only the Initiatives, Epics, Stories and Tasks of the product Seeds.
- **Scenario 2 — Import:** When items come from an external tracker, each one arrives
  with its product.
- **Scenario 3 — Typo:** When I name a workspace nobody uses, I am told so instead of
  seeing everything or an empty board.

## Functional Requirements

- **FR-1:** Initiatives, Epics, Stories and Tasks MUST carry zero or more products,
  settable when creating and modifying them, and returned on every read.
- **FR-2:** An item that names no product MUST count as belonging to its parent's.
- **FR-3:** A call naming a workspace MUST be limited to it. A workspace folder of that
  name wins (spec 009 FR-2); otherwise it is the product of that name, compared
  without regard to case.
- **FR-4:** In a product workspace, an Initiative or Epic MUST appear when it, or an item
  under it, belongs to the product. Only matching Stories and Tasks appear. Executions,
  open Human Requests, Decisions, Artifacts and Schedules MUST follow their Story or
  Initiative. Counts MUST match what is shown.
- **FR-5:** A name that is neither a folder nor a product in use MUST be *not found*.
- **FR-6:** An item created in a product workspace without products MUST get that one.
- **FR-7:** Import from a tracker MUST record the product on new items: the one given with
  the request, else the tracker project's name.
- **FR-8:** On notes, products MUST be kept in `Product`, written by the skill. A note
  created under a parent gets the parent's when none is given.
- **FR-9:** The usable workspace names MUST be listable.

## Key Entities & Concepts

**Product** (dictionary: *Product line*): what an item belongs to; it outlives any
Initiative. **Workspace:** a notes folder, or a product used as a filter.

## Commands, Queries & Events

Query: workspace list. Existing queries and create commands take a workspace.

## Constraints & Assumptions

- Catalog, definitions and notifications are shared: a workspace does not narrow them.
- Reading one item by id is not narrowed.

## Acceptance Criteria

- [x] AC-1: Products given on create or modify are returned; clearing them works.
- [x] AC-2: A child without products is found through its parent; one with its own is not.
- [x] AC-3: Every planning and runtime list is limited to the product, counts included.
- [x] AC-4: An unknown name is not found; case does not matter.
- [x] AC-5: An item created in a product workspace gets the product.
- [x] AC-6: Imported items carry the given product, else the tracker project's name.
- [x] AC-7: Notes keep products in `Product`; children get their parent's; a workspace
  folder wins over a product of the same name.
- [x] AC-8: The workspace list names folders and products.

## Open Questions

None.
