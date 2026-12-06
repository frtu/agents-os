"""Router skill, remote-folder LLM context, and standalone agent activity workers (spec 007 FR-4..FR-7)."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

import pytest
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from workers.__main__ import main as worker_cli_main
from workers.config import load_agent_folder, load_workers_config
from workers.runner import build_agent_worker_activities, build_local_worker_components
from workers.workflows import SkillWorkflow


class CapturingAdapter:
    """Fake LLM adapter recording `(skill, params, system_prompt)` calls."""

    def __init__(self, response: dict) -> None:
        self.response = response
        self.calls: list[tuple[str, dict, str | None]] = []

    async def complete(
        self,
        skill: str,
        params: dict,
        *,
        system_prompt: str | None = None,
    ) -> dict:
        self.calls.append((skill, dict(params), system_prompt))
        return self.response


class _Env:
    def __init__(self, loop: asyncio.AbstractEventLoop, env: WorkflowEnvironment) -> None:
        self.loop = loop
        self.env = env

    def run(self, coro):
        return self.loop.run_until_complete(coro)


@pytest.fixture(scope="module")
def router_env():
    loop = asyncio.new_event_loop()
    env = loop.run_until_complete(WorkflowEnvironment.start_time_skipping())
    try:
        yield _Env(loop, env)
    finally:
        loop.run_until_complete(env.shutdown())
        loop.close()


def _setup_workspace(tmp_path: Path) -> tuple[Path, Path]:
    local_dir = tmp_path / "scheduler"
    local_dir.mkdir()
    finance_dir = tmp_path / "finance-agent"
    finance_dir.mkdir()
    (finance_dir / ".env").write_text("SKILL_TASK_QUEUES=finance-q\n", encoding="utf-8")
    (finance_dir / "AGENTS.md").write_text(
        "# Finance Agent\n\nOwns quarterly P&L reports and budget variance checks.\n",
        encoding="utf-8",
    )
    skill_dir = finance_dir / "skills" / "quarterly-report"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: quarterly-report\ndescription: Generate quarterly P&L report.\n---\n"
        "\nCompute revenue, cost, and margin JSON.\n",
        encoding="utf-8",
    )

    (local_dir / "workers.json").write_text(
        json.dumps(
            {
                "local": {"name": "scheduler-local", "description": "Default local worker"},
                "agents": [
                    {
                        "name": "finance-agent",
                        "description": "Quarterly P&L and budget analysis",
                        "path": "../finance-agent",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return local_dir, finance_dir


def test_simple_mode_does_not_inject_context_or_register_router_fr2_ac2(router_env, tmp_path, monkeypatch):
    # Even if AGENTS.md exists in local dir, simple mode runs identically to spec 006.
    (tmp_path / "AGENTS.md").write_text("# Local Agent\nShould not be injected in simple mode.\n", encoding="utf-8")
    cfg = load_workers_config(local_dir=tmp_path, env={"SKILL_TASK_QUEUES": "skills"})
    assert cfg.is_simple_mode is True
    workflows, activities = build_local_worker_components(cfg)

    adapter = CapturingAdapter({"summary": "simple-ok"})
    monkeypatch.setattr("workers.llm.adapter_factory", lambda: adapter)

    async def _go():
        async with Worker(
            router_env.env.client,
            task_queue="skills",
            workflows=workflows,
            activities=activities,
        ):
            return await router_env.env.client.execute_workflow(
                "WeeklyReportWorkflow",
                args=["weekly-report", {"region": "eu"}],
                id=f"simple-{uuid.uuid4().hex}",
                task_queue="skills",
            )

    result = router_env.run(_go())
    assert result == {"summary": "simple-ok"}
    assert adapter.calls == [("weekly-report", {"region": "eu"}, None)]


def test_router_reads_catalog_and_returns_target_task_queue_without_dispatching_fr6_ac6(
    router_env, tmp_path, monkeypatch
):
    local_dir, _ = _setup_workspace(tmp_path)
    cfg = load_workers_config(local_dir=local_dir, env={"SKILL_TASK_QUEUES": "skills"})
    assert cfg.is_simple_mode is False
    workflows, activities = build_local_worker_components(cfg)

    decision = {
        "task_queue": "finance-q",
        "agent": "finance-agent",
        "activity": "quarterly-report",
        "reason": "Matches finance P&L request",
    }
    adapter = CapturingAdapter(decision)
    monkeypatch.setattr("workers.llm.adapter_factory", lambda: adapter)

    async def _go():
        async with Worker(
            router_env.env.client,
            task_queue="skills",
            workflows=workflows,
            activities=activities,
        ):
            return await router_env.env.client.execute_workflow(
                "RouteRequestWorkflow",
                args=["router", {"prompt": "Prepare Q4 P&L report"}],
                id=f"route-{uuid.uuid4().hex}",
                task_queue="skills",
            )

    result = router_env.run(_go())
    # Route-only: returns decision JSON without dispatching another activity.
    assert result == decision
    assert len(adapter.calls) == 1
    skill, params, sys_prompt = adapter.calls[0]
    assert skill == "router"
    assert params == {"prompt": "Prepare Q4 P&L report"}
    assert sys_prompt is not None
    assert "Router Skill" in sys_prompt
    assert '"name": "finance-agent"' in sys_prompt
    assert '"task_queue": "finance-q"' in sys_prompt
    assert '"name": "quarterly-report"' in sys_prompt
    assert '"name": "router"' not in sys_prompt


def test_router_missing_task_queue_is_technical_error_fr6(router_env, tmp_path, monkeypatch):
    local_dir, _ = _setup_workspace(tmp_path)
    cfg = load_workers_config(local_dir=local_dir, env={"SKILL_TASK_QUEUES": "skills"})
    workflows, activities = build_local_worker_components(cfg)

    adapter = CapturingAdapter({"agent": "finance-agent"})  # missing task_queue
    monkeypatch.setattr("workers.llm.adapter_factory", lambda: adapter)

    async def _go():
        async with Worker(
            router_env.env.client,
            task_queue="skills",
            workflows=workflows,
            activities=activities,
        ):
            with pytest.raises(WorkflowFailureError) as raised:
                await router_env.env.client.execute_workflow(
                    "RouteRequestWorkflow",
                    args=["router", {"prompt": "bad response"}],
                    id=f"route-bad-{uuid.uuid4().hex}",
                    task_queue="skills",
                )
            return raised.value

    err = router_env.run(_go())
    found: list[ApplicationError] = []
    cur: BaseException | None = err
    while cur is not None:
        if isinstance(cur, ApplicationError):
            found.append(cur)
        cur = cur.__cause__
    assert found and found[0].type == "TechnicalException"


def test_standalone_remote_agent_activity_worker_injects_context_fr5_fr7_ac5_ac7(
    router_env, tmp_path, monkeypatch
):
    _, finance_dir = _setup_workspace(tmp_path)
    folder = load_agent_folder(finance_dir, local_env={"SKILL_TASK_QUEUES": "skills"}, is_local=False)
    assert folder.task_queue == "finance-q"

    adapter = CapturingAdapter({"revenue": 100, "margin": 0.4})
    monkeypatch.setattr("workers.llm.adapter_factory", lambda: adapter)

    async def _go():
        # Remote folder runs its own activity worker on its `.env` task queue (`finance-q`).
        async with Worker(
            router_env.env.client,
            task_queue=folder.task_queue,
            workflows=[SkillWorkflow],
            activities=build_agent_worker_activities(folder),
        ):
            return await router_env.env.client.execute_workflow(
                "FinanceWorkflow",
                args=["quarterly-report", {"quarter": "Q4"}],
                id=f"finance-{uuid.uuid4().hex}",
                task_queue=folder.task_queue,
            )

    result = router_env.run(_go())
    assert result == {"revenue": 100, "margin": 0.4}
    assert len(adapter.calls) == 1
    skill, params, sys_prompt = adapter.calls[0]
    assert skill == "quarterly-report"
    assert params == {"quarter": "Q4"}
    assert sys_prompt is not None
    assert "Owns quarterly P&L reports" in sys_prompt
    assert "Compute revenue, cost, and margin JSON." in sys_prompt


def test_cli_list_activities_for_remote_and_full_modes_fr7(tmp_path, capsys):
    local_dir, finance_dir = _setup_workspace(tmp_path)

    rc = worker_cli_main(["--dir", str(finance_dir), "--list-activities"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out["catalog"]) == 1
    assert out["catalog"][0]["name"] == "finance-agent"
    assert out["catalog"][0]["task_queue"] == "finance-q"

    rc = worker_cli_main(["--dir", str(local_dir), "--mode", "full", "--list-activities"])
    assert rc == 0
    out_full = json.loads(capsys.readouterr().out)
    assert out_full["simple_mode"] is False
    assert [a["name"] for a in out_full["catalog"]] == ["scheduler-local", "finance-agent"]
