"""LLM client (Lemonade, OpenAI-compatible) with mock routing and JSON repair."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ..config import settings
from . import mock

log = logging.getLogger("leuchtfeuer.llm")
PROMPT_DIR = Path(__file__).parent / "prompts"

T = TypeVar("T", bound=BaseModel)


class AIError(RuntimeError):
    """Raised when the model could not produce a usable answer. Callers MUST
    catch this and fall back to a deterministic path."""


_semaphore: asyncio.Semaphore | None = None
_stats = {"calls": 0, "fallbacks": 0, "total_ms": 0.0}


def _sem() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(max(1, settings.llm_max_concurrency))
    return _semaphore


def stats() -> dict:
    calls = _stats["calls"] or 1
    return {
        "calls": _stats["calls"],
        "fallbacks": _stats["fallbacks"],
        "avg_ms": round(_stats["total_ms"] / calls),
    }


def note_fallback() -> None:
    _stats["fallbacks"] += 1


@lru_cache
def _client():
    from openai import AsyncOpenAI

    return AsyncOpenAI(
        base_url=settings.lemonade_base_url,
        api_key=settings.lemonade_api_key,
        timeout=settings.llm_timeout_s,
        max_retries=0,
    )


def current_model(model: str | None = None) -> str:
    if model:
        return model
    try:
        from ..modules.power import current_llm_model

        return current_llm_model()
    except Exception:
        return settings.llm_model_performance


@lru_cache
def load_prompt(name: str) -> str:
    path = PROMPT_DIR / f"{name}.md"
    if not path.exists():
        raise AIError(f"prompt '{name}' not found")
    return path.read_text(encoding="utf-8")


def render(name: str, variables: dict[str, Any]) -> str:
    """Fill {placeholders}. Plain replace, because the prompts themselves
    contain JSON braces that str.format would choke on."""
    text = load_prompt(name)
    for key, value in (variables or {}).items():
        text = text.replace("{" + key + "}", "" if value is None else str(value))
    return text


SYSTEM_JSON = "You are a precise JSON API. You answer with one JSON object and nothing else."

# Gemma-4 and Qwen3.5 otherwise burn the whole token budget on hidden thinking
# and come back with finish_reason="length" and content="". Both switches do the
# same job; send both because the server names it differently across builds.
NO_THINKING: dict[str, Any] = {
    "reasoning_effort": "none",
    "chat_template_kwargs": {"enable_thinking": False},
}


async def chat(
    messages: list[dict],
    *,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 512,
) -> str:
    if settings.is_mock:
        await asyncio.sleep(random.uniform(0.15, 0.4))
        return ""
    started = time.perf_counter()
    used = current_model(model)
    async with _sem():
        try:
            response = await _client().chat.completions.create(
                model=used,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                extra_body=NO_THINKING,
            )
        except Exception as exc:
            raise AIError(str(exc)) from exc
    ms = (time.perf_counter() - started) * 1000
    _stats["calls"] += 1
    _stats["total_ms"] += ms
    message = response.choices[0].message
    text = (message.content or "").strip()
    if not text:
        # Reasoning models can still spend the budget on hidden thinking and
        # return content="" with everything in reasoning_content. Use it rather
        # than failing the parse.
        text = (getattr(message, "reasoning_content", None) or "").strip()
        finish = getattr(response.choices[0], "finish_reason", None)
        log.warning(
            "llm model=%s ms=%d empty content (finish_reason=%s, reasoning=%d chars)",
            used, ms, finish, len(text),
        )
        return text
    log.info("llm model=%s ms=%d ok", used, ms)
    return text


_JSON_RE = re.compile(r"\{.*\}", re.S)


def _parse_json(raw: str) -> dict:
    try:
        return json.loads(raw)
    except Exception:
        pass
    match = _JSON_RE.search(raw or "")
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            pass
    raise AIError("model did not return JSON")


async def chat_json(
    system: str,
    user: str,
    schema: type[T],
    *,
    model: str | None = None,
    retries: int = 1,
) -> T:
    """response_format -> json.loads -> regex -> retry -> AIError (§4.7)."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    attempt = 0
    last: Exception | None = None
    while attempt <= retries:
        try:
            raw = await chat(messages, model=model, max_tokens=900)
            return schema.model_validate(_parse_json(raw))
        except (AIError, ValidationError) as exc:
            last = exc
            attempt += 1
            messages = [
                *messages,
                {"role": "assistant", "content": "…"},
                {"role": "user", "content": "Return ONLY valid JSON, no prose, no markdown fences."},
            ]
    _stats["fallbacks"] += 1
    raise AIError(f"chat_json failed: {last}")


async def run_prompt(
    name: str,
    variables: dict[str, Any],
    schema: type[T],
    *,
    model: str | None = None,
) -> T:
    """The call site used by every module: renders prompts/<name>.md, or in
    mock mode routes to the scenario-aware mock with the same variables."""
    if settings.is_mock:
        started = time.perf_counter()
        await asyncio.sleep(random.uniform(0.15, 0.4))
        payload = mock.respond(name, variables)
        ms = (time.perf_counter() - started) * 1000
        _stats["calls"] += 1
        _stats["total_ms"] += ms
        log.info("llm model=mock prompt=%s ms=%d ok", name, ms)
        return schema.model_validate(payload)
    return await chat_json(SYSTEM_JSON, render(name, variables), schema, model=model)


async def health() -> dict:
    if settings.is_mock:
        return {"ok": True, "mode": "mock", "models": ["mock"]}
    try:
        models = await _client().models.list()
        return {"ok": True, "mode": "live", "models": [m.id for m in models.data]}
    except Exception as exc:
        return {"ok": False, "mode": "live", "error": str(exc)}
