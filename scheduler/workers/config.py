"""Worker configuration, `.env` parsing, and agent-folder discovery (spec 007 FR-2, FR-3, FR-4).

When no local JSON config (`workers.json` or `WORKERS_CONFIG`) exists, or when it
declares no remote agent folders, the config resolves to **simple mode**: a single
local block matching spec 006 behaviour.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_TASK_QUEUE = "skills"
DEFAULT_CONFIG_FILENAME = "workers.json"
_TRUTHY = {"1", "true", "yes", "on"}
_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


class WorkersConfigError(ValueError):
    """Raised when `workers.json` or a referenced agent folder is invalid (spec 007 FR-3)."""


def worker_enabled(env: Mapping[str, str] | None = None) -> bool:
    """spec 006 FR-6 / spec 007 FR-1. Unset, empty, and false/0/no leave the worker off."""
    source = os.environ if env is None else env
    return source.get("SKILL_WORKER_ENABLED", "").strip().lower() in _TRUTHY


def parse_task_queues(raw: str | None, *, default: list[str] | None = None) -> list[str]:
    """Parse comma-separated Temporal task queue names, preserving order without duplicates."""
    fallback = list(default) if default else [DEFAULT_TASK_QUEUE]
    if raw is None:
        return fallback
    queues: list[str] = []
    for part in raw.split(","):
        name = part.strip()
        if name and name not in queues:
            queues.append(name)
    return queues or fallback


def task_queues(env: Mapping[str, str] | None = None) -> list[str]:
    """``SKILL_TASK_QUEUES`` as a comma-separated list. Default is ``skills`` (spec 006 FR-6)."""
    source = os.environ if env is None else env
    raw = source.get("SKILL_TASK_QUEUES")
    if raw is None or not raw.strip():
        raw = source.get("SKILL_TASK_QUEUE")
    return parse_task_queues(raw)


def parse_dotenv(path: Path) -> dict[str, str]:
    """Minimal stdlib `.env` parser matching `start.sh` conventions (spec 007 FR-3)."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _ENV_LINE.match(raw_line)
        if not match:
            continue
        key, val = match.group(1), match.group(2).strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].rstrip()
        values[key] = val
    return values


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Extract simple YAML frontmatter (`name`, `description`, folded/literal blocks) via stdlib."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text

    meta: dict[str, str] = {}
    fm_lines = lines[1:end_idx]
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        if not line.strip() or line.lstrip().startswith("#") or line[0].isspace():
            i += 1
            continue
        if ":" not in line:
            i += 1
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        val = raw_val.strip()
        if val in (">", "|", ">-", "|-"):
            block_lines: list[str] = []
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if nxt.strip() == "":
                    block_lines.append("")
                    i += 1
                elif nxt[0].isspace():
                    block_lines.append(nxt.strip())
                    i += 1
                else:
                    break
            joiner = "\n" if val.startswith("|") else " "
            meta[key] = joiner.join(part for part in block_lines if part).strip()
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        meta[key] = val
        i += 1

    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta, body


def _first_summary_line(markdown: str) -> str:
    """Pick the first non-heading, non-empty text line from a Markdown file as a short description."""
    for line in markdown.splitlines():
        text = line.strip()
        if not text or text.startswith("#") or text.startswith("```") or text.startswith("---"):
            continue
        if text.startswith(">"):
            text = text.lstrip(">").strip()
        if text:
            return text
    return ""


@dataclass(frozen=True)
class SkillDescriptor:
    """A skill discovered from `<folder>/skills/<name>/SKILL.md` (spec 007 FR-3, FR-4)."""

    name: str
    description: str
    path: Path
    content: str

    def to_catalog_dict(self) -> dict[str, str]:
        return {"name": self.name, "description": self.description}


@dataclass(frozen=True)
class ActivityDescriptor:
    """Routing metadata exposed for each agent/activity (spec 007 FR-4)."""

    name: str
    description: str
    task_queue: str
    task_queues: tuple[str, ...]
    agent: str
    skills: tuple[SkillDescriptor, ...] = ()

    def to_catalog_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "agent": self.agent,
            "task_queue": self.task_queue,
            "task_queues": list(self.task_queues),
            "skills": [skill.to_catalog_dict() for skill in self.skills],
        }


@dataclass(frozen=True)
class AgentFolder:
    """Resolved agent block (local or remote) with `.env`, `AGENTS.md`, and `skills/` (spec 007 FR-3)."""

    name: str
    description: str
    path: Path
    task_queues: tuple[str, ...]
    agents_md: str | None = None
    skills: tuple[SkillDescriptor, ...] = ()
    env_overrides: dict[str, str] = field(default_factory=dict)
    is_local: bool = False

    @property
    def task_queue(self) -> str:
        return self.task_queues[0]

    def find_skill(self, skill_name: str) -> SkillDescriptor | None:
        for skill in self.skills:
            if skill.name == skill_name:
                return skill
        return None

    def to_activity_descriptor(self) -> ActivityDescriptor:
        return ActivityDescriptor(
            name=self.name,
            description=self.description,
            task_queue=self.task_queue,
            task_queues=self.task_queues,
            agent=self.name,
            skills=self.skills,
        )


@dataclass(frozen=True)
class WorkersConfig:
    """Resolved worker configuration: local block plus zero or more remote folders (spec 007 FR-2)."""

    local: AgentFolder
    remotes: tuple[AgentFolder, ...] = ()
    config_path: Path | None = None

    @property
    def is_simple_mode(self) -> bool:
        """True when no remote folders are configured — run exact spec-006 local block."""
        return len(self.remotes) == 0

    @property
    def all_agents(self) -> tuple[AgentFolder, ...]:
        return (self.local, *self.remotes)

    def catalog(self) -> list[dict[str, Any]]:
        """JSON-serializable list of all available agents/activities for the `router` skill."""
        return [agent.to_activity_descriptor().to_catalog_dict() for agent in self.all_agents]


def parse_skill_md(path: Path) -> SkillDescriptor:
    """Read a `SKILL.md` file into a `SkillDescriptor` (spec 007 FR-3, FR-4)."""
    content = path.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(content)
    name = (meta.get("name") or "").strip() or path.parent.name
    description = (meta.get("description") or "").strip() or _first_summary_line(body) or f"Skill {name}"
    return SkillDescriptor(name=name, description=description, path=path, content=content)


def discover_skills(folder: Path) -> tuple[SkillDescriptor, ...]:
    """Scan `<folder>/skills/*/SKILL.md` and `<folder>/skill/*/SKILL.md` (spec 007 FR-3)."""
    found: dict[str, SkillDescriptor] = {}
    for sub in ("skills", "skill"):
        base = folder / sub
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir(), key=lambda p: p.name):
            skill_md = entry / "SKILL.md"
            if entry.is_dir() and skill_md.is_file():
                desc = parse_skill_md(skill_md)
                found.setdefault(desc.name, desc)
    return tuple(found.values())


def _resolve_folder_queues(
    env_overrides: Mapping[str, str],
    *,
    local_queues: list[str],
    explicit_queue: str | None = None,
    is_local: bool = False,
) -> tuple[str, ...]:
    """Precedence (spec 007 FR-3): remote `.env` override > JSON `task_queue` > local queues."""
    if not is_local:
        env_raw = env_overrides.get("SKILL_TASK_QUEUES") or env_overrides.get("SKILL_TASK_QUEUE")
        if env_raw and env_raw.strip():
            return tuple(parse_task_queues(env_raw, default=local_queues))
    if explicit_queue and explicit_queue.strip():
        return tuple(parse_task_queues(explicit_queue, default=local_queues))
    return tuple(local_queues)


def load_agent_folder(
    folder: Path | str,
    *,
    local_env: Mapping[str, str] | None = None,
    name: str | None = None,
    description: str | None = None,
    task_queue_override: str | None = None,
    is_local: bool = False,
) -> AgentFolder:
    """Load an agent folder's `.env`, `AGENTS.md`, and `skills/` (spec 007 FR-3, FR-4)."""
    path = Path(folder).expanduser().resolve()
    if not path.is_dir():
        raise WorkersConfigError(f"Agent folder does not exist or is not a directory: {path}")

    source_env = os.environ if local_env is None else local_env
    local_queues = task_queues(source_env)
    env_overrides = parse_dotenv(path / ".env")
    queues = _resolve_folder_queues(
        env_overrides,
        local_queues=local_queues,
        explicit_queue=task_queue_override,
        is_local=is_local,
    )

    agents_md_path = path / "AGENTS.md"
    agents_md = agents_md_path.read_text(encoding="utf-8") if agents_md_path.is_file() else None
    skills = discover_skills(path)

    resolved_name = (name or "").strip() or path.name
    resolved_desc = (
        (description or "").strip()
        or (_first_summary_line(agents_md) if agents_md else "")
        or f"Agent worker for {resolved_name}"
    )

    return AgentFolder(
        name=resolved_name,
        description=resolved_desc,
        path=path,
        task_queues=queues,
        agents_md=agents_md,
        skills=skills,
        env_overrides=env_overrides,
        is_local=is_local,
    )


def _optional_str(data: Mapping[str, Any], key: str, *, context: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise WorkersConfigError(f"{context}.{key} must be a string")
    return value.strip() or None


def load_workers_config(
    local_dir: Path | str | None = None,
    *,
    config_path: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> WorkersConfig:
    """Load local JSON worker config, defaulting to simple mode when absent/empty (spec 007 FR-2)."""
    source_env = os.environ if env is None else env
    root = Path(local_dir).expanduser().resolve() if local_dir is not None else Path.cwd().resolve()

    explicit_cfg = config_path
    if explicit_cfg is None:
        env_cfg = (source_env.get("WORKERS_CONFIG") or "").strip()
        explicit_cfg = env_cfg or None

    if explicit_cfg is not None:
        cfg_file = Path(explicit_cfg).expanduser()
        if not cfg_file.is_absolute():
            cfg_file = (root / cfg_file).resolve()
        if not cfg_file.is_file():
            raise WorkersConfigError(f"Configured workers config file does not exist: {cfg_file}")
    else:
        default_file = root / DEFAULT_CONFIG_FILENAME
        cfg_file = default_file if default_file.is_file() else None

    if cfg_file is None:
        local = load_agent_folder(root, local_env=source_env, is_local=True)
        return WorkersConfig(local=local, remotes=(), config_path=None)

    try:
        raw = json.loads(cfg_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkersConfigError(f"Failed to read workers config {cfg_file}: {exc}") from None

    if not isinstance(raw, dict):
        raise WorkersConfigError(f"Workers config {cfg_file} must be a JSON object")

    local_cfg = raw.get("local") or {}
    if not isinstance(local_cfg, dict):
        raise WorkersConfigError("workers config 'local' must be a JSON object")

    local = load_agent_folder(
        root,
        local_env=source_env,
        name=_optional_str(local_cfg, "name", context="local"),
        description=_optional_str(local_cfg, "description", context="local"),
        task_queue_override=_optional_str(local_cfg, "task_queue", context="local"),
        is_local=True,
    )

    raw_agents = raw.get("agents")
    if raw_agents is None:
        raw_agents = []
    if not isinstance(raw_agents, list):
        raise WorkersConfigError("workers config 'agents' must be a JSON array")

    remotes: list[AgentFolder] = []
    for idx, entry in enumerate(raw_agents):
        ctx = f"agents[{idx}]"
        if not isinstance(entry, dict):
            raise WorkersConfigError(f"{ctx} must be a JSON object")
        raw_path = _optional_str(entry, "path", context=ctx)
        if not raw_path:
            raise WorkersConfigError(f"{ctx}.path must be a non-empty string")
        target_path = Path(raw_path).expanduser()
        if not target_path.is_absolute():
            target_path = (cfg_file.parent / target_path).resolve()
        remotes.append(
            load_agent_folder(
                target_path,
                local_env=source_env,
                name=_optional_str(entry, "name", context=ctx),
                description=_optional_str(entry, "description", context=ctx),
                task_queue_override=_optional_str(entry, "task_queue", context=ctx),
                is_local=False,
            )
        )

    return WorkersConfig(local=local, remotes=tuple(remotes), config_path=cfg_file)
