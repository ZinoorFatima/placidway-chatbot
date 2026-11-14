"""A thin JSON-only client over any OpenAI-compatible chat API.

Default: Gemini through its OpenAI-compatible endpoint. Changing
LLM_BASE_URL / *_MODEL switches to OpenAI, Groq, OpenRouter or a local
Ollama with no code change.

Resilience, because free-tier models get overloaded:
* a model setting may list several models ("a,b,c"); on 429/5xx/404 the
  next one is tried;
* if a model rejects an option (reasoning effort, JSON schema), that option
  is dropped for that model only and remembered, not for every model.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Protocol

from openai import APIConnectionError, APIError, APIStatusError, APITimeoutError, AsyncOpenAI, BadRequestError

from app.config import Settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class JSONModel(Protocol):
    async def complete_json(self, model: str, system: str, user: str, schema: dict) -> dict[str, Any]: ...


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("model did not return JSON")
    return json.loads(text[start : end + 1])


RETRY_IN = re.compile(r"retry in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", re.I)


def _cooldown_seconds(exc: Exception) -> float:
    """How long to skip a model: the provider's own "retry in ..." hint if it
    gives one (per-minute limits say ~30s, daily quotas say hours), capped at
    an hour so a recovered quota is noticed; otherwise 30 seconds."""
    match = RETRY_IN.search(str(exc))
    if match and any(match.groups()):
        h, m, s = (float(g) if g else 0.0 for g in match.groups())
        return min(3600.0, max(5.0, h * 3600 + m * 60 + s))
    return 30.0


def _models(setting: str) -> list[str]:
    return [m.strip() for m in setting.split(",") if m.strip()]


class OpenAICompatibleLLM:
    def __init__(self, settings: Settings):
        if not settings.llm_configured:
            raise LLMError("LLM_API_KEY is not set")
        self.settings = settings
        self.client = AsyncOpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_s,
            max_retries=0,  # we fail over to the next model instead of waiting
        )
        # Options each model has rejected: {"model": {"effort", "schema"}}.
        self._unsupported: dict[str, set[str]] = {}
        # Models that recently returned 429/5xx are skipped until this time,
        # so one exhausted quota doesn't add a failed call to every request.
        self._cooldown_until: dict[str, float] = {}

    async def _call(self, model: str, messages: list[dict], schema: dict) -> str:
        dropped = self._unsupported.setdefault(model, set())
        for _ in range(3):  # at most: full options, without effort, without schema
            kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0}
            if "schema" not in dropped:
                kwargs["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "reply", "schema": schema, "strict": True},
                }
            if self.settings.reasoning_effort and "effort" not in dropped:
                kwargs["reasoning_effort"] = self.settings.reasoning_effort
            try:
                response = await self.client.chat.completions.create(**kwargs)
                return response.choices[0].message.content or ""
            except BadRequestError as exc:
                message = str(exc).lower()
                if "effort" not in dropped and "reasoning_effort" in kwargs:
                    dropped.add("effort")
                elif "schema" not in dropped:
                    dropped.add("schema")
                else:
                    raise
                log.warning("%s rejected an option (%s); dropped: %s", model, message[:120], sorted(dropped))
        raise LLMError(f"{model}: request rejected")

    async def complete_json(self, model: str, system: str, user: str, schema: dict) -> dict[str, Any]:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        errors = []
        candidates = _models(model)
        now = time.monotonic()
        ready = [m for m in candidates if self._cooldown_until.get(m, 0) <= now]
        # If every model is cooling down, still try them rather than fail outright.
        for candidate in ready or candidates:
            try:
                content = await self._call(candidate, messages, schema)
            except (APIStatusError, APIConnectionError, APITimeoutError) as exc:
                status = getattr(exc, "status_code", "network")
                errors.append(f"{candidate}: {status}")
                self._cooldown_until[candidate] = time.monotonic() + _cooldown_seconds(exc)
                log.warning("model %s unavailable (%s); trying the next one", candidate, status)
                continue
            except (APIError, LLMError) as exc:
                errors.append(f"{candidate}: {exc}")
                continue
            try:
                return _parse_json(content)
            except (json.JSONDecodeError, LLMError):
                errors.append(f"{candidate}: unparseable output {content[:120]!r}")
                continue
        raise LLMError("; ".join(errors) or "no model configured")
