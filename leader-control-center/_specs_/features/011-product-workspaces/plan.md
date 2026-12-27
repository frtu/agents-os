# Implementation Plan: Product Workspaces

**Feature ID:** `011-product-workspaces` · **Spec:** [`spec.md`](spec.md)
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

## Constitution Check

- [x] P1 Human first — the Attention Queue can be read per product.
- [x] P2 Planning/Runtime/History — runtime is filtered through its Story, never tagged.
- [x] P3 Thin routers — `get_control_center` resolves the workspace once, for all routes.
- [x] P4 / P5 Engine and provider independence — not affected.
- [x] P6 Contract lockstep — `products` in `domain/models.py` and `types/domain.ts`.
- [x] P7 Spec first · P8 Tested — offline, one test per AC.
- [x] P9 Error transparency — unknown workspace is 404 naming it.
- [x] P10 Simplest thing — one filter over the existing projections, no new storage.
- [x] P11 Ubiquitous language — Product, Workspace.

## Components

- **domain/models.py** — `products: list[str]` on the four planning items (JSON document,
  no migration: absent reads as empty).
- **application/workspaces.py** — `ProductWorkspace` wraps a ControlCenter and filters its
  projections (FR-2 … FR-6). It works on any subclass, so extensions need no filter.
- **application/service.py** — `in_workspace(name)`, `get_workspaces()`.
- **api/deps.py** — `?workspace=` on every route except the probes.
- **extensions/obsidian** — a folder name first, else the core rule; `Product` ↔ products.
- **extensions/jira/sync.py** — product on created items (FR-7).
- **skills/project-management** — `--product-line` on every kind writes `Product`;
  `--set Product=`; children inherit.

## Interfaces / Contracts

| Method | Path | Returns | FR |
| ------ | ---- | ------- | -- |
| any | `?workspace=NAME` | narrowed · `404` | FR-3 … FR-6 |
| `GET` | `/workspaces` | `[{ name, type: "folder" \| "product" }]` | FR-9 |

## Test Plan

`tests/test_workspaces.py` (AC-1 … AC-6, AC-8), `tests/test_obsidian.py` (AC-7), and the
skill's own unit tests and evals.
