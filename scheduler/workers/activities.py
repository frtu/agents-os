"""Temporal activities, metadata descriptors, and the `router` activity (spec 006 FR-4/5, spec 007 FR-4/5/6)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from temporalio import activity
from temporalio.exceptions import ApplicationError

from workers.config import AgentFolder, WorkersConfig

ACTIVITY_META_ATTR = "__scheduler_activity_meta__"
DEFAULT_ROUTER_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "skills" / "router" / "SKILL.md"
)


@dataclass(frozen=True)
class ActivityMeta:
    """Discoverable name and description attached to a Temporal activity (spec 007 FR-4)."""

    name: str
    description: str


def described_activity(*, name: str, description: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register a Temporal activity carrying discoverable `name` & `description` metadata (spec 007 FR-4)."""

    def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        fn.__doc__ = description
        decorated = activity.defn(name=name)(fn)
        setattr(decorated, ACTIVITY_META_ATTR, ActivityMeta(name=name, description=description))
        return decorated

    return _decorator


def get_activity_meta(fn: Any) -> ActivityMeta | None:
    """Return attached `ActivityMeta` if the activity was registered with `described_activity`."""
    meta = getattr(fn, ACTIVITY_META_ATTR, None)
    return meta if isinstance(meta, ActivityMeta) else None


def _event(logger: Any, event: str, **fields: Any) -> None:
    """One JSON object per line (spec 006 FR-7). Callers must not pass secrets or payloads."""
    logger.info(json.dumps({"event": event, **fields}))


def build_system_prompt(folder: AgentFolder, skill: str) -> str | None:
    """Combine agent `AGENTS.md` and matching `SKILL.md` for LLM context (spec 007 FR-5).

    Returns ``None`` when neither file is present so the LLM call stays minimal.
    """
    sections: list[str] = []
    if folder.agents_md and folder.agents_md.strip():
        sections.append(f"# Agent Context ({folder.name})\n\n{folder.agents_md.strip()}")
    matched = folder.find_skill(skill)
    if matched is not None and matched.content.strip():
        sections.append(f"# Skill Instructions ({matched.name})\n\n{matched.content.strip()}")
    if not sections:
        return None
    return "\n\n---\n\n".join(sections)


def build_router_system_prompt(
    config: WorkersConfig,
    *,
    router_skill_path: Path | None = None,
) -> str:
    """Build the system prompt for the `router` skill with the full activity/agent catalog (spec 007 FR-6)."""
    skill_path = router_skill_path or DEFAULT_ROUTER_SKILL_PATH
    skill_text = (
        skill_path.read_text(encoding="utf-8").strip()
        if skill_path.is_file()
        else (
            "You are the router skill. Select the best matching agent/activity from the "
            "catalog and return a JSON object with keys: task_queue, agent, activity, reason."
        )
    )
    catalog = [
        {
            **entry,
            "skills": [s for s in entry.get("skills", []) if s.get("name") != "router"],
        }
        for entry in config.catalog()
    ]
    catalog_json = json.dumps(catalog, indent=2, ensure_ascii=False)
    return (
        f"{skill_text}\n\n"
        "---\n\n"
        "# Available Agents and Activities Catalog\n\n"
        f"```json\n{catalog_json}\n```"
    )


class SkillActivityExecutor:
    """Executes skills against the LLM adapter with optional agent-folder context (spec 006/007)."""

    def __init__(self, folder: AgentFolder | None = None, *, use_context: bool = False) -> None:
        self.folder = folder
        self.use_context = use_context

    async def run(
        self,
        skill: str,
        params: dict,
        *,
        system_prompt_override: str | None = None,
    ) -> dict:
        """Durable LLM call. Business failures do not retry; technical ones do (spec 006 FR-4, FR-5)."""
        info = activity.info()
        fields = {"executor": skill, "queue": info.task_queue, "workflow_id": info.workflow_id}
        _event(activity.logger, "llm_attempt_started", **fields)
        try:
            # Imported here so workflow sandbox imports never load httpx2.
            from workers.llm import LlmBusinessError, LlmTechnicalError, resolve_adapter

            env_overrides = self.folder.env_overrides if self.folder is not None else None
            adapter = resolve_adapter(env_overrides)
            prompt = system_prompt_override
            if prompt is None and self.folder is not None and self.use_context:
                prompt = build_system_prompt(self.folder, skill)
            if prompt:
                result = await adapter.complete(skill, params, system_prompt=prompt)
            else:
                result = await adapter.complete(skill, params)
        except LlmBusinessError as exc:
            _event(
                activity.logger,
                "llm_attempt_failed",
                classification="BusinessException",
                **fields,
            )
            raise ApplicationError(str(exc), type="BusinessException", non_retryable=True) from None
        except LlmTechnicalError as exc:
            _event(
                activity.logger,
                "llm_attempt_failed",
                classification="TechnicalException",
                **fields,
            )
            raise ApplicationError(str(exc), type="TechnicalException") from None
        except Exception:
            _event(
                activity.logger,
                "llm_attempt_failed",
                classification="TechnicalException",
                **fields,
            )
            raise ApplicationError("unexpected executor error", type="TechnicalException") from None
        _event(activity.logger, "llm_attempt_finished", **fields)
        return result


_DEFAULT_EXECUTOR = SkillActivityExecutor(folder=None, use_context=False)


@described_activity(
    name="execute_skill",
    description="Execute a skill via the configured LLM endpoint (simple local block)",
)
async def execute_skill(skill: str, params: dict) -> dict:
    """Default spec-006 skill activity (simple mode, no extra system prompt)."""
    return await _DEFAULT_EXECUTOR.run(skill, params)


def make_execute_skill_activity(
    folder: AgentFolder,
    *,
    use_context: bool = True,
) -> Callable[..., Any]:
    """Create a folder-scoped `execute_skill` activity (spec 007 FR-5, FR-7)."""
    executor = SkillActivityExecutor(folder=folder, use_context=use_context)

    @described_activity(name="execute_skill", description=folder.description)
    async def _execute_skill(skill: str, params: dict) -> dict:
        return await executor.run(skill, params)

    return _execute_skill


def make_named_activity(
    folder: AgentFolder,
    *,
    use_context: bool = True,
) -> Callable[..., Any]:
    """Create a named & described Temporal activity for an agent folder (spec 007 FR-4, FR-7)."""
    executor = SkillActivityExecutor(folder=folder, use_context=use_context)

    @described_activity(name=folder.name, description=folder.description)
    async def _agent_activity(skill: str, params: dict) -> dict:
        return await executor.run(skill, params)

    return _agent_activity


def make_router_activity(
    config: WorkersConfig,
    *,
    router_skill_path: Path | None = None,
) -> Callable[..., Any]:
    """Create the route-only `router` activity added when remote folders are configured (spec 007 FR-6)."""
    executor = SkillActivityExecutor(folder=config.local, use_context=False)

    @described_activity(
        name="router",
        description="Read all available activities and agents and route requests to the matching task_queue",
    )
    async def _router(skill_or_params: str | dict, params: dict | None = None) -> dict:
        if params is None and isinstance(skill_or_params, dict):
            skill_name = "router"
            req_params = skill_or_params
        else:
            skill_name = str(skill_or_params)
            req_params = params if isinstance(params, dict) else {}

        prompt = build_router_system_prompt(config, router_skill_path=router_skill_path)
        result = await executor.run(skill_name, req_params, system_prompt_override=prompt)
        target_queue = result.get("task_queue") if isinstance(result, dict) else None
        if not isinstance(target_queue, str) or not target_queue.strip():
            raise ApplicationError(
                "router response missing non-empty task_queue",
                type="TechnicalException",
            )
        return result

    return _router
