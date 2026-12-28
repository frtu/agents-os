"""Adapter to the `project-management` skill (spec 009 FR-3): the only module
that knows its scripts.

create      : scripts/project-management.sh NAME --kind --parent --owner --product-line
              --title --with KEY=VALUE   (spec 012 FR-8)
modify      : … NAME --set KEY=VALUE   (FR-12)
soft delete : … NAME --delete          (FR-13: `Deleted: true`, the file stays)
retrieve    : scripts/pm_lib.py, scan_vault(), property_of(), label_of(), title_of(),
              products_of(), is_deleted() and code_of(). Kind, Status and Priority are codes
              of the skill's label file here, never labels (spec 012 FR-3)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

from app.application.errors import ConflictError, InvariantError
from app.extensions.obsidian.config import ObsidianConfig

OPERATIONS = {"create": True, "retrieve": True, "modify": True, "softDelete": True}

PROPERTIES = ("Kind", "Project", "Parent", "Priority", "Status", "Due-date",
              "Owner", "Description", "Created", "Last Updated", "Ref link",
              "Sprint")  # spec 013 FR-11


CODED = ("Kind", "Status", "Priority")


class NotAvailableError(Exception):
    """The skill has no such concept or operation (maps to HTTP 501)."""

    def __init__(self, what: str) -> None:
        self.message = f"Not available: the project-management skill {what}"
        super().__init__(self.message)


class SkillError(Exception):
    """The skill could not run or answer (maps to HTTP 502)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ProjectManagementSkill:
    def __init__(self, config: ObsidianConfig) -> None:
        self.config = config
        self._lib = None

    # -- retrieve -----------------------------------------------------------------
    def read(self, workspace: Path) -> list[dict]:
        """Every note of the workspace: its name, title, PROPERTIES as text (CODED ones as
        codes, '' when unknown), and `deleted`."""
        lib = self._library()
        root = workspace / self.config.notes_dir
        notes = []
        try:
            for path in lib.scan_vault(root):
                if any(part.startswith(".") for part in path.relative_to(root).parts):
                    continue  # e.g. Obsidian's .trash
                text = path.read_text(encoding="utf-8")
                notes.append({"name": path.stem, "deleted": lib.is_deleted(text),
                              "title": lib.title_of(text) or path.stem,
                              **{key: lib.property_of(text, key) for key in PROPERTIES},
                              **{key: lib.code_of(key, lib.property_of(text, key)) for key in CODED},
                              "Owner": lib.label_of(text, "Owner"),  # spec 009 FR-15
                              "Products": lib.products_of(text)})  # spec 011 FR-8
        except (OSError, UnicodeDecodeError) as exc:
            raise SkillError(f"Cannot read the notes of {workspace.name}: "
                             f"{type(exc).__name__}: {exc}") from exc
        return notes

    def _library(self):
        if self._lib is None:
            path = self.config.skill_path / "scripts" / "pm_lib.py"
            try:
                spec = importlib.util.spec_from_file_location("obsidian_skill_pm_lib", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
            except Exception as exc:  # noqa: BLE001 - reported with its cause (P9)
                raise SkillError(f"Cannot load the project-management skill: "
                                 f"{type(exc).__name__}: {exc}") from exc
            if not hasattr(module, "code_of") or "Sprint" not in getattr(module, "TEXT_PROPERTIES", []):
                raise SkillError("The project-management skill is too old: 0.11.0 or later is needed")
            self._lib = module
        return self._lib

    # -- create -------------------------------------------------------------------
    def create(self, workspace: Path, kind: str, name: str, parent: str,
               taken: set[str], owner: str = "", products: list[str] | None = None,
               title: str = "", values: dict[str, str] | None = None) -> str:
        """Create one note and return its name, as cleaned by the skill. `taken`
        holds the names in use anywhere in the workspace: links are by name."""
        if not name.strip():
            raise InvariantError("A title is required")
        options = ["--vault=.", f"--notes-dir={self.config.notes_dir}", f"--kind={kind}",
                   *([f"--parent={parent}"] if parent else []),
                   *([f"--owner={owner}"] if owner else []),  # spec 009 FR-14
                   *(f"--product-line={p}" for p in products or []),  # spec 011 FR-8
                   *([f"--title={title}"] if title else []),
                   *(f"--with={k}={v}" for k, v in (values or {}).items())]
        clean = self._run(workspace, name, *options, "--dry-run")["name"]
        if not clean or clean.startswith("."):
            raise InvariantError(f"Not usable as a note name: {name!r}")
        if clean.casefold() in {t.casefold() for t in taken}:
            raise ConflictError(f"A note named {clean!r} already exists in {workspace.name}")
        self._run(workspace, name, *options)
        return clean

    # -- modify, soft delete ----------------------------------------------------------
    def modify(self, workspace: Path, kind: str, name: str, changes: dict[str, str | list[str]]) -> None:
        """A list is one --set per value; an empty one clears the property."""
        self._change(workspace, kind, name, *(
            f"--set={k}={v}" for k, value in changes.items()
            for v in (value or [""] if isinstance(value, list) else [value])))

    def soft_delete(self, workspace: Path, kind: str, name: str) -> None:
        self._change(workspace, kind, name, "--delete")

    def _change(self, workspace: Path, kind: str, name: str, *options: str) -> None:
        # Same folder as read(): the skill then finds the very note that was read.
        self._run(workspace, name, f"--vault={self.config.notes_dir}", f"--kind={kind}", *options)

    def _run(self, workspace: Path, name: str, *options: str) -> dict:
        """Run the skill for one note; return that note's result line."""
        command = ["bash", str(self.config.skill_path / "scripts" / "project-management.sh"),
                   "--json", *options, "--", name]  # after `--`, a name is never read as an option
        try:
            done = subprocess.run(command, cwd=workspace, capture_output=True, text=True,
                                  timeout=self.config.timeout_seconds)
        except ValueError as exc:  # NUL character
            raise InvariantError(f"Not usable in a note: {exc}") from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SkillError(f"The project-management skill did not run: {exc}") from exc
        try:
            results = json.loads(done.stdout)["results"]
        except (ValueError, KeyError) as exc:
            cause = (done.stderr.strip().splitlines() or ["no output"])[-1]
            if done.returncode == 2 and ": error: " in cause:  # refused argument
                raise InvariantError(cause.split(": error: ", 1)[1]) from exc
            raise SkillError(f"The project-management skill failed "
                             f"(exit {done.returncode}): {cause}") from exc
        failed = [r.get("detail", "unknown error") for r in results if r["status"] == "error"]
        if failed:
            raise InvariantError("; ".join(failed))
        for result in results:
            if result["status"] == "skipped-exists":
                raise ConflictError(f"A note named {result['name']!r} already exists "
                                    f"in {workspace.name}")
            if result["status"] in ("written", "dry-run", "modified", "deleted", "unchanged"):
                return result
        raise SkillError("The project-management skill reported no page")
