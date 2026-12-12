"""Temporal worker package split from `app/` (spec 007 FR-1).

Exports are loaded lazily via ``__getattr__`` so Temporal's workflow sandbox
can import ``workers.workflows`` without eagerly loading ``httpx2`` or I/O modules.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORTS: dict[str, tuple[str, str]] = {
    "ActivityDescriptor": ("workers.config", "ActivityDescriptor"),
    "ActivityMeta": ("workers.activities", "ActivityMeta"),
    "AgentFolder": ("workers.config", "AgentFolder"),
    "LlmAdapter": ("workers.llm", "LlmAdapter"),
    "LlmBusinessError": ("workers.llm", "LlmBusinessError"),
    "LlmError": ("workers.llm", "LlmError"),
    "LlmSettings": ("workers.llm", "LlmSettings"),
    "LlmTechnicalError": ("workers.llm", "LlmTechnicalError"),
    "RoutableSkillWorkflow": ("workers.workflows", "RoutableSkillWorkflow"),
    "SkillActivityExecutor": ("workers.activities", "SkillActivityExecutor"),
    "SkillDescriptor": ("workers.config", "SkillDescriptor"),
    "SkillWorkflow": ("workers.workflows", "SkillWorkflow"),
    "WorkersConfig": ("workers.config", "WorkersConfig"),
    "WorkersConfigError": ("workers.config", "WorkersConfigError"),
    "adapter_factory": ("workers.llm", "adapter_factory"),
    "build_agent_worker_activities": ("workers.runner", "build_agent_worker_activities"),
    "build_local_worker_components": ("workers.runner", "build_local_worker_components"),
    "build_router_system_prompt": ("workers.activities", "build_router_system_prompt"),
    "build_system_prompt": ("workers.activities", "build_system_prompt"),
    "bash_enabled": ("workers.bash", "bash_enabled"),
    "described_activity": ("workers.activities", "described_activity"),
    "discover_skills": ("workers.config", "discover_skills"),
    "execute_bash": ("workers.bash", "execute_bash"),
    "execute_skill": ("workers.activities", "execute_skill"),
    "get_activity_meta": ("workers.activities", "get_activity_meta"),
    "load_agent_folder": ("workers.config", "load_agent_folder"),
    "load_workers_config": ("workers.config", "load_workers_config"),
    "make_execute_skill_activity": ("workers.activities", "make_execute_skill_activity"),
    "make_named_activity": ("workers.activities", "make_named_activity"),
    "make_router_activity": ("workers.activities", "make_router_activity"),
    "parse_dotenv": ("workers.config", "parse_dotenv"),
    "parse_skill_md": ("workers.config", "parse_skill_md"),
    "resolve_adapter": ("workers.llm", "resolve_adapter"),
    "run_agent_worker": ("workers.runner", "run_agent_worker"),
    "serve_with_api": ("workers.runner", "serve_with_api"),
    "task_queues": ("workers.config", "task_queues"),
    "worker_enabled": ("workers.config", "worker_enabled"),
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr = target
    return getattr(import_module(module_name), attr)
