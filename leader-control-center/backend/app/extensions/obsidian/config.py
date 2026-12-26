"""Obsidian extension settings (spec 009 FR-1, FR-2), read from the environment
by the extension itself; the core Settings are not touched."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.application.errors import InvariantError, NotFoundError

# {repository}/skills/project-management, next to leader-control-center/.
DEFAULT_SKILL_PATH = Path(__file__).resolve().parents[5] / "skills" / "project-management"


class ObsidianConfigError(ValueError):
    """Invalid Obsidian settings: stops startup, naming the setting (FR-1, P9)."""


@dataclass(frozen=True)
class ObsidianConfig:
    workspaces_path: Path | None = None  # base path: one folder per workspace
    workspace: str = ""  # default workspace
    notes_dir: str = "vault/wiki/projects"  # inside a workspace
    skill_path: Path = DEFAULT_SKILL_PATH
    timeout_seconds: float = 15.0

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "ObsidianConfig":
        e = os.environ if env is None else env
        base = e.get("OBSIDIAN_WORKSPACES_PATH", "").strip()
        skill = e.get("OBSIDIAN_SKILL_PATH", "").strip()
        cfg = cls(
            workspaces_path=Path(base).expanduser() if base else None,
            workspace=e.get("OBSIDIAN_WORKSPACE_DEFAULT", "").strip(),
            notes_dir=e.get("OBSIDIAN_NOTES_DIR", "").strip() or cls.notes_dir,
            skill_path=Path(skill).expanduser() if skill else DEFAULT_SKILL_PATH,
            timeout_seconds=float(e.get("OBSIDIAN_TIMEOUT_SECONDS", "15")),
        )
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if self.workspaces_path is None:
            return  # extension loaded but off
        if not self.workspaces_path.is_absolute() or not self.workspaces_path.is_dir():
            raise ObsidianConfigError(
                f"OBSIDIAN_WORKSPACES_PATH must be an absolute path to an existing folder "
                f"(got {str(self.workspaces_path)!r})")
        if not (self.skill_path / "scripts" / "project-management.sh").is_file():
            raise ObsidianConfigError(
                f"OBSIDIAN_SKILL_PATH is not the project-management skill "
                f"(no scripts/project-management.sh in {str(self.skill_path)!r})")
        notes = Path(self.notes_dir)
        if notes.is_absolute() or ".." in notes.parts:
            raise ObsidianConfigError(
                f"OBSIDIAN_NOTES_DIR must be a path inside a workspace (got {self.notes_dir!r})")
        if self.workspace and self.workspace not in self.workspaces():
            raise ObsidianConfigError(
                f"OBSIDIAN_WORKSPACE_DEFAULT {self.workspace!r} is not a folder of OBSIDIAN_WORKSPACES_PATH")

    def missing(self) -> list[str]:
        return [] if self.workspaces_path else ["OBSIDIAN_WORKSPACES_PATH"]

    def workspaces(self) -> list[str]:
        if self.workspaces_path is None:
            return []
        return sorted(p.name for p in self.workspaces_path.iterdir()
                      if p.is_dir() and not p.name.startswith("."))

    def workspace_dir(self, name: str | None) -> Path:
        """FR-2: the folder of one workspace. Matching against the listed names
        means a separator or `..` can never leave the base path."""
        if self.workspaces_path is None:
            raise InvariantError("Obsidian is not configured: set OBSIDIAN_WORKSPACES_PATH")
        if not name:
            raise InvariantError(
                "No workspace: pass ?workspace=<name> or set OBSIDIAN_WORKSPACE_DEFAULT")
        if name not in self.workspaces():
            raise NotFoundError(f"Workspace not found: {name}")
        return self.workspaces_path / name
