"""OpenAI-style chat adapter for Temporal skill workers (spec 006 FR-3/FR-4, spec 007 FR-1/FR-5).

``POST {SKILL_LLM_BASE_URL}/chat/completions``. The base URL is used as given
(include ``/v1`` in the env value when the gateway needs it). One user message
carries ``{"skill", "params"}``; when agent/skill context is provided (spec 007
FR-5), a leading ``system`` message carries ``AGENTS.md`` / ``SKILL.md`` /
router catalog instructions. ``response_format`` asks for a JSON object.
The parsed ``message.content`` object is the result.

Failure text never includes the API key or the request/response payload.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import httpx2

# Activity start_to_close in workers/workflows.py. The HTTP timeout must be
# strictly below it so Temporal's timeout is not the thing that fires first.
ACTIVITY_START_TO_CLOSE_SECONDS = 300
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT_SECONDS = 120.0


class LlmError(Exception):
    """Adapter failure whose message is safe to surface in Temporal."""


class LlmBusinessError(LlmError):
    """Do not retry (spec 006 FR-4): HTTP 4xx, or a missing/invalid endpoint config."""


class LlmTechnicalError(LlmError):
    """Retry (spec 006 FR-4): HTTP 5xx, connect/timeout, or a non-object response."""


@dataclass(frozen=True)
class LlmSettings:
    """Endpoint configuration. Built from ``SKILL_LLM_*`` (spec 006 FR-6)."""

    base_url: str
    api_key: str | None
    model: str
    timeout: float

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> LlmSettings:
        source = os.environ if env is None else env
        timeout = _timeout(source.get("SKILL_LLM_TIMEOUT"))
        base_url = (source.get("SKILL_LLM_BASE_URL") or "").strip()
        api_key = (source.get("SKILL_LLM_API_KEY") or "").strip() or None
        model = (source.get("SKILL_LLM_MODEL") or "").strip() or DEFAULT_MODEL
        settings = cls(base_url=base_url, api_key=api_key, model=model, timeout=timeout)
        _validate(settings)
        return settings


def _timeout(raw: str | None) -> float:
    if raw is None or not raw.strip():
        return DEFAULT_TIMEOUT_SECONDS
    try:
        return float(raw.strip())
    except ValueError:
        raise LlmBusinessError("SKILL_LLM_TIMEOUT is not a number") from None


def _validate(settings: LlmSettings) -> None:
    if not settings.base_url:
        raise LlmBusinessError("SKILL_LLM_BASE_URL is not set")
    if settings.timeout <= 0 or settings.timeout >= ACTIVITY_START_TO_CLOSE_SECONDS:
        raise LlmBusinessError(
            "SKILL_LLM_TIMEOUT must be greater than 0 and less than "
            f"{ACTIVITY_START_TO_CLOSE_SECONDS}"
        )


class LlmAdapter:
    """Calls the configured chat-completions endpoint (spec 006 FR-3, spec 007 FR-5)."""

    def __init__(
        self,
        settings: LlmSettings,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> LlmAdapter:
        return cls(LlmSettings.from_env(env), transport=transport)

    async def complete(
        self,
        skill: str,
        params: dict,
        *,
        system_prompt: str | None = None,
    ) -> dict:
        """Return the assistant message parsed as a JSON object."""
        _validate(self._settings)
        try:
            content = json.dumps(
                {"skill": skill, "params": params},
                ensure_ascii=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError):
            raise LlmBusinessError("params are not JSON-serializable") from None

        messages: list[dict[str, str]] = []
        if system_prompt and system_prompt.strip():
            # spec 007 FR-5: include agent/skill context only when provided.
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": content})

        settings = self._settings
        headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
        body = {
            "model": settings.model,
            "messages": messages,
            "response_format": {"type": "json_object"},
        }
        try:
            async with httpx2.AsyncClient(
                transport=self._transport,
                timeout=httpx2.Timeout(settings.timeout),
            ) as client:
                response = await client.post(
                    f"{settings.base_url.rstrip('/')}/chat/completions",
                    json=body,
                    headers=headers,
                )
        except httpx2.TimeoutException:
            raise LlmTechnicalError("LLM request timed out") from None
        except httpx2.TransportError:
            raise LlmTechnicalError("LLM request failed to connect") from None
        except httpx2.RequestError:
            raise LlmTechnicalError("LLM request failed") from None

        if 400 <= response.status_code < 500:
            raise LlmBusinessError(f"LLM endpoint returned HTTP {response.status_code}")
        if response.status_code != 200:
            raise LlmTechnicalError(f"LLM endpoint returned HTTP {response.status_code}")
        return _object_content(response)


def _default_adapter_factory() -> LlmAdapter:
    return LlmAdapter.from_env()


adapter_factory: Callable[[], LlmAdapter] = _default_adapter_factory
"""Adapter used by skill activities. Tests replace this."""


def resolve_adapter(env_overrides: Mapping[str, str] | None = None) -> LlmAdapter:
    """Resolve an LLM adapter, honoring folder `.env` overrides unless tests patched `adapter_factory`."""
    if adapter_factory is not _default_adapter_factory:
        return adapter_factory()
    if env_overrides:
        merged = {**os.environ, **env_overrides}
        return LlmAdapter.from_env(merged)
    return adapter_factory()


def _object_content(response: httpx2.Response) -> dict:
    try:
        payload = response.json()
    except (json.JSONDecodeError, ValueError, UnicodeError):
        raise LlmTechnicalError("LLM response was not JSON") from None
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise LlmTechnicalError("LLM response is missing message content") from None
    if not isinstance(content, str):
        raise LlmTechnicalError("LLM message content is not a JSON object") from None
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise LlmTechnicalError("LLM message content is not a JSON object") from None
    if not isinstance(parsed, dict):
        raise LlmTechnicalError("LLM message content is not a JSON object") from None
    return parsed
