"""Opt-in live test of spec 006 against a real Temporal and a loopback fake LLM.

Run: ``SCHEDULER_E2E=1 uv run --extra dev pytest tests/test_skill_workflow_e2e.py``
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from temporalio.client import Client
from temporalio.worker import Worker

from app.temporal_schedule_client import TemporalSettings
from workers.activities import execute_skill
from workers.workflows import SkillWorkflow

pytestmark = pytest.mark.skipif(
    os.environ.get("SCHEDULER_E2E") != "1", reason="set SCHEDULER_E2E=1 to run against Temporal"
)


class _Handler(BaseHTTPRequestHandler):
    seen: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        body = json.loads(raw)
        type(self).seen.append(
            {"path": self.path, "body": body, "auth": self.headers.get("Authorization")}
        )
        envelope = json.loads(body["messages"][0]["content"])
        content = json.dumps({"echo": envelope["skill"], "region": envelope["params"]["region"]})
        payload = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt: str, *args) -> None:
        return


def test_unknown_workflow_completes_against_temporal_e2e(monkeypatch):
    _Handler.seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    monkeypatch.setenv("SKILL_LLM_BASE_URL", f"http://{host}:{port}")
    monkeypatch.setenv("SKILL_LLM_API_KEY", "e2e-key")
    monkeypatch.setenv("SKILL_LLM_MODEL", "e2e-model")
    monkeypatch.delenv("SKILL_LLM_TIMEOUT", raising=False)
    try:
        result = asyncio.run(_run())
    finally:
        server.shutdown()
        thread.join(timeout=5)

    assert result == {"echo": "weekly-report", "region": "eu"}
    assert _Handler.seen, "fake LLM was not called"
    call = _Handler.seen[0]
    assert call["path"] == "/chat/completions"
    assert call["auth"] == "Bearer e2e-key"
    assert call["body"]["model"] == "e2e-model"
    assert call["body"]["response_format"] == {"type": "json_object"}
    envelope = json.loads(call["body"]["messages"][0]["content"])
    assert envelope == {"skill": "weekly-report", "params": {"region": "eu"}}


async def _run() -> dict:
    settings = TemporalSettings.from_env()
    client = await Client.connect(settings.address, namespace=settings.namespace)
    queue = f"e2e-skill-{uuid.uuid4().hex[:8]}"
    async with Worker(
        client,
        task_queue=queue,
        workflows=[SkillWorkflow],
        activities=[execute_skill],
    ):
        return await client.execute_workflow(
            "TotallyUnknownWf",
            args=["weekly-report", {"region": "eu"}],
            id=f"e2e-skill-{uuid.uuid4().hex}",
            task_queue=queue,
        )
