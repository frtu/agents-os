"""Workers configuration, `.env` task-queue fallback, and agent-folder discovery (spec 007 FR-1..FR-5)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx2
import pytest

from workers.activities import build_system_prompt, get_activity_meta
from workers.config import (
    WorkersConfigError,
    load_agent_folder,
    load_workers_config,
    parse_dotenv,
    parse_skill_md,
)
from workers.llm import LlmAdapter
from workers.runner import build_agent_worker_activities, build_local_worker_components
from workers.workflows import RoutableSkillWorkflow, SkillWorkflow


def _write_skill(base: Path, name: str, description: str, body: str = "Follow instructions.") -> Path:
    skill_dir = base / "skills" / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    path = skill_dir / "SKILL.md"
    path.write_text(
        f"---\nname: {name}\ndescription: >\n  {description}\n---\n\n# {name}\n\n{body}\n",
        encoding="utf-8",
    )
    return path


def test_simple_mode_when_no_config_file_fr2_ac2(tmp_path: Path):
    cfg = load_workers_config(local_dir=tmp_path, env={"SKILL_TASK_QUEUES": "skills"})
    assert cfg.is_simple_mode is True
    assert cfg.remotes == ()
    assert cfg.local.is_local is True
    assert cfg.local.task_queue == "skills"

    workflows, activities = build_local_worker_components(cfg)
    assert workflows == [SkillWorkflow]
    assert [get_activity_meta(a).name for a in activities] == ["execute_skill", "execute_bash"]


def test_simple_mode_when_agents_list_empty_fr2_ac2(tmp_path: Path):
    (tmp_path / "workers.json").write_text(json.dumps({"agents": []}), encoding="utf-8")
    cfg = load_workers_config(local_dir=tmp_path, env={"SKILL_TASK_QUEUES": "local-q"})
    assert cfg.is_simple_mode is True
    assert cfg.local.task_queue == "local-q"

    workflows, activities = build_local_worker_components(cfg)
    assert workflows == [SkillWorkflow]
    assert [get_activity_meta(a).name for a in activities] == ["execute_skill", "execute_bash"]


def test_remote_dotenv_overrides_task_queue_else_uses_local_fr3_ac3(tmp_path: Path):
    local_dir = tmp_path / "scheduler"
    local_dir.mkdir()
    finance_dir = tmp_path / "finance-agent"
    finance_dir.mkdir()
    (finance_dir / ".env").write_text(
        "# Finance queue override\nSKILL_TASK_QUEUES=finance-q,finance-priority\n",
        encoding="utf-8",
    )
    (finance_dir / "AGENTS.md").write_text("# Finance\n\nHandles quarterly finance reports.\n", encoding="utf-8")
    _write_skill(finance_dir, "quarterly-report", "Build quarterly budget and variance summaries.")

    ops_dir = tmp_path / "ops-agent"
    ops_dir.mkdir()
    (ops_dir / ".env").write_text("OTHER_VAR=1\n", encoding="utf-8")
    (ops_dir / "AGENTS.md").write_text("# Ops\n\nIncident triage and oncall automation.\n", encoding="utf-8")

    (local_dir / "workers.json").write_text(
        json.dumps(
            {
                "local": {"name": "scheduler-local", "description": "Default local worker"},
                "agents": [
                    {
                        "name": "finance-agent",
                        "description": "Quarterly reports and budgets",
                        "path": "../finance-agent",
                    },
                    {
                        "path": "../ops-agent",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    cfg = load_workers_config(local_dir=local_dir, env={"SKILL_TASK_QUEUES": "default-local"})
    assert cfg.is_simple_mode is False
    assert len(cfg.remotes) == 2

    finance, ops = cfg.remotes
    assert finance.name == "finance-agent"
    assert finance.description == "Quarterly reports and budgets"
    assert finance.task_queue == "finance-q"
    assert finance.task_queues == ("finance-q", "finance-priority")
    assert [s.name for s in finance.skills] == ["quarterly-report"]
    assert "variance summaries" in finance.skills[0].description

    # No task queue in ops/.env -> falls back to local SKILL_TASK_QUEUES.
    assert ops.name == "ops-agent"
    assert ops.description == "Incident triage and oncall automation."
    assert ops.task_queue == "default-local"
    assert ops.task_queues == ("default-local",)

    catalog = cfg.catalog()
    assert [entry["name"] for entry in catalog] == ["scheduler-local", "finance-agent", "ops-agent"]
    assert catalog[1]["task_queue"] == "finance-q"
    assert catalog[1]["skills"] == [
        {
            "name": "quarterly-report",
            "description": "Build quarterly budget and variance summaries.",
        }
    ]
    assert catalog[2]["task_queue"] == "default-local"

    # Remote-configured mode layers router activity + RoutableSkillWorkflow on top.
    workflows, activities = build_local_worker_components(cfg)
    assert workflows == [RoutableSkillWorkflow]
    act_names = [get_activity_meta(a).name for a in activities]
    assert "execute_skill" in act_names
    assert "execute_bash" in act_names
    assert "router" in act_names
    assert "scheduler-local" in act_names


def test_missing_remote_folder_raises_config_error_fr3(tmp_path: Path):
    (tmp_path / "workers.json").write_text(
        json.dumps({"agents": [{"name": "ghost", "path": "./does-not-exist"}]}),
        encoding="utf-8",
    )
    with pytest.raises(WorkersConfigError, match="does not exist"):
        load_workers_config(local_dir=tmp_path, env={})


def test_explicit_missing_workers_config_env_raises_fr2(tmp_path: Path):
    with pytest.raises(WorkersConfigError, match="does not exist"):
        load_workers_config(local_dir=tmp_path, env={"WORKERS_CONFIG": "missing.json"})


def test_parse_dotenv_handles_export_quotes_and_comments_fr3(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        "export SKILL_TASK_QUEUE='custom-q'\n"
        'SKILL_LLM_MODEL="gpt-4o"\n'
        "PLAIN=abc # inline comment\n",
        encoding="utf-8",
    )
    parsed = parse_dotenv(env_file)
    assert parsed == {
        "SKILL_TASK_QUEUE": "custom-q",
        "SKILL_LLM_MODEL": "gpt-4o",
        "PLAIN": "abc",
    }


def test_parse_skill_md_fallback_when_no_frontmatter_fr3_fr4(tmp_path: Path):
    p = tmp_path / "skills" / "digest" / "SKILL.md"
    p.parent.mkdir(parents=True)
    p.write_text("# Weekly Digest\n\nSummarise team updates for leadership.\n", encoding="utf-8")
    desc = parse_skill_md(p)
    assert desc.name == "digest"
    assert desc.description == "Summarise team updates for leadership."


def test_build_system_prompt_and_llm_adapter_context_injection_fr5_ac5(tmp_path: Path):
    import asyncio

    (tmp_path / "AGENTS.md").write_text("# Agent Rules\nAlways answer concisely.\n", encoding="utf-8")
    _write_skill(tmp_path, "budget-check", "Check budget variance.", "Return {status, variance}.")
    folder = load_agent_folder(tmp_path, local_env={}, name="finance")

    prompt = build_system_prompt(folder, "budget-check")
    assert prompt is not None
    assert "Always answer concisely." in prompt
    assert "Return {status, variance}." in prompt

    # Without system_prompt (simple mode), messages contain only the user message.
    seen_bodies: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen_bodies.append(json.loads(request.content))
        return httpx2.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}]},
        )

    adapter = LlmAdapter.from_env(
        {"SKILL_LLM_BASE_URL": "http://llm.example/v1"},
        transport=httpx2.MockTransport(handler),
    )
    asyncio.run(adapter.complete("budget-check", {"quarter": "Q4"}))
    assert [m["role"] for m in seen_bodies[-1]["messages"]] == ["user"]

    asyncio.run(adapter.complete("budget-check", {"quarter": "Q4"}, system_prompt=prompt))
    assert [m["role"] for m in seen_bodies[-1]["messages"]] == ["system", "user"]
    assert "Always answer concisely." in seen_bodies[-1]["messages"][0]["content"]
    assert "Return {status, variance}." in seen_bodies[-1]["messages"][0]["content"]


def test_agent_worker_registers_named_activity_with_description_fr4_fr7(tmp_path: Path):
    (tmp_path / "AGENTS.md").write_text("# Docs Agent\n\nMaintains architecture docs.\n", encoding="utf-8")
    folder = load_agent_folder(tmp_path, local_env={}, name="docs-agent")
    activities = build_agent_worker_activities(folder)
    metas = [get_activity_meta(a) for a in activities]
    names = [m.name for m in metas if m is not None]
    assert names == ["execute_skill", "execute_bash", "docs-agent"]
    assert metas[0] is not None and metas[0].description == "Maintains architecture docs."
    assert metas[2] is not None and metas[2].description == "Maintains architecture docs."
