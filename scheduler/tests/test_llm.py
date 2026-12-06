"""LLM adapter tests — spec 006 FR-3 / FR-4. No network: httpx2.MockTransport."""

from __future__ import annotations

import json

import httpx2
import pytest

from workers.llm import LlmAdapter, LlmBusinessError, LlmTechnicalError

SECRET = "super-secret-key"
BASE = "http://llm.example/v1"


def _adapter(handler, **env: str) -> LlmAdapter:
    settings = {"SKILL_LLM_BASE_URL": BASE, "SKILL_LLM_API_KEY": SECRET, **env}
    return LlmAdapter.from_env(settings, transport=httpx2.MockTransport(handler))


def _ok(content: str, status: int = 200) -> httpx2.Response:
    return httpx2.Response(
        status,
        json={"choices": [{"message": {"role": "assistant", "content": content}}]},
    )


def _chain(exc: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        parts.append(str(current))
        nxt = current.__cause__ or current.__context__
        current = nxt if isinstance(nxt, BaseException) else None
    return "\n".join(parts)


def test_complete_posts_envelope_and_returns_object_fr3():
    seen: dict = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return _ok(json.dumps({"summary": "ok"}))

    result = _run(_adapter(handler).complete("weekly-report", {"region": "eu"}))

    assert result == {"summary": "ok"}
    assert seen["url"] == f"{BASE}/chat/completions"
    assert seen["auth"] == f"Bearer {SECRET}"
    body = seen["body"]
    assert body["model"] == "gpt-4o-mini"
    assert body["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in body["messages"]] == ["user"]
    assert json.loads(body["messages"][0]["content"]) == {
        "skill": "weekly-report",
        "params": {"region": "eu"},
    }


def test_complete_omits_auth_header_without_key_fr6():
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert "authorization" not in {k.lower() for k in request.headers}
        return _ok("{}")

    env = {"SKILL_LLM_BASE_URL": BASE, "SKILL_LLM_API_KEY": "  "}
    adapter = LlmAdapter.from_env(env, transport=httpx2.MockTransport(handler))
    assert _run(adapter.complete("s", {})) == {}


def test_complete_strips_trailing_slash_and_uses_model_fr6():
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url) == "http://llm.example/v1/chat/completions"
        assert json.loads(request.content)["model"] == "local-model"
        return _ok("{}")

    adapter = LlmAdapter.from_env(
        {
            "SKILL_LLM_BASE_URL": "http://llm.example/v1/",
            "SKILL_LLM_MODEL": "local-model",
        },
        transport=httpx2.MockTransport(handler),
    )
    assert _run(adapter.complete("s", {})) == {}


def test_http_4xx_is_business_and_hides_secret_fr4():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(422, json={"error": SECRET, "echo": request.content.decode()})

    with pytest.raises(LlmBusinessError) as raised:
        _run(_adapter(handler).complete("weekly-report", {"region": "eu"}))
    assert "HTTP 422" in str(raised.value)
    assert SECRET not in _chain(raised.value)
    assert "eu" not in _chain(raised.value)


def test_http_429_is_business_fr4():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(429, text="slow down")

    with pytest.raises(LlmBusinessError, match="HTTP 429"):
        _run(_adapter(handler).complete("s", {}))


def test_http_5xx_is_technical_fr4():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(503, text="down")

    with pytest.raises(LlmTechnicalError, match="HTTP 503"):
        _run(_adapter(handler).complete("s", {}))


def test_connect_and_timeout_are_technical_fr4():
    def connect(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused")

    def timeout(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow")

    with pytest.raises(LlmTechnicalError, match="connect"):
        _run(_adapter(connect).complete("s", {}))
    with pytest.raises(LlmTechnicalError, match="timed out"):
        _run(_adapter(timeout).complete("s", {}))


@pytest.mark.parametrize(
    "content",
    ["not-json", "```json\n{}\n```", "[1, 2]", '"a string"', "null", ""],
)
def test_non_object_content_is_technical_fr3(content: str):
    def handler(request: httpx2.Request) -> httpx2.Response:
        return _ok(content)

    with pytest.raises(LlmTechnicalError, match="JSON object"):
        _run(_adapter(handler).complete("s", {}))


def test_non_json_http_body_is_technical_fr3():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=b"<html>nope</html>")

    with pytest.raises(LlmTechnicalError, match="not JSON"):
        _run(_adapter(handler).complete("s", {}))


def test_missing_message_content_is_technical_fr3():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"choices": []})

    with pytest.raises(LlmTechnicalError, match="missing message content"):
        _run(_adapter(handler).complete("s", {}))


def test_missing_base_url_is_business_fr4():
    with pytest.raises(LlmBusinessError, match="SKILL_LLM_BASE_URL"):
        LlmAdapter.from_env({})


@pytest.mark.parametrize("raw", ["0", "-1", "300", "301", "nope", "  "])
def test_bad_timeout_is_business_fr4(raw: str):
    env = {"SKILL_LLM_BASE_URL": BASE, "SKILL_LLM_TIMEOUT": raw}
    if raw.strip() == "":
        adapter = LlmAdapter.from_env(env)
        assert adapter._settings.timeout == 120.0
        return
    with pytest.raises(LlmBusinessError, match="SKILL_LLM_TIMEOUT"):
        LlmAdapter.from_env(env)


def test_params_that_are_not_json_are_business_fr2():
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("request must not be sent")

    with pytest.raises(LlmBusinessError, match="not JSON-serializable"):
        _run(_adapter(handler).complete("s", {"when": object()}))


def _run(coro):
    import asyncio

    return asyncio.run(coro)
