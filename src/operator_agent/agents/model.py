"""One model call through OpenRouter that must answer with checked JSON.

Adapted from the Week 2 harness (factory/models.py).
"""

import json
import os
import urllib.error
import urllib.request
from typing import Any, TypeVar

import anyio
from pydantic import BaseModel, ValidationError

URL = "https://openrouter.ai/api/v1/chat/completions"
CHEAP = "anthropic/claude-haiku-5.5"
# Past this, every agent uses the cheap model; past the second, no model is called.
RUN_SOFT_USD = float(os.getenv("RUN_SOFT_USD", "0.45"))
RUN_HARD_USD = float(os.getenv("RUN_HARD_USD", "0.70"))
T = TypeVar("T", bound=BaseModel)


class ModelError(Exception):
    pass


def _post(payload: dict[str, Any]) -> dict[str, Any]:
    if "PYTEST_CURRENT_TEST" in os.environ:
        raise ModelError("tests never call a paid model")
    request = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers={
        "Authorization": f"Bearer {os.getenv('OPENROUTER_API_KEY', '')}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=45) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as e:
        raise ModelError(f"HTTP {e.code}") from None
    except OSError as e:
        raise ModelError(type(e).__name__) from None


async def ask(model: str, system: str, user: str, schema: type[T], max_tokens: int,
              spent: float = 0.0) -> tuple[T, dict[str, Any]]:
    """Returns the checked answer, and what the call used."""
    if spent >= RUN_HARD_USD:
        raise ModelError("the run's model budget is used up")
    if spent >= RUN_SOFT_USD:
        model = CHEAP
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    used = {"model": model, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
    problem = ""
    for attempt in range(3):
        try:
            data = await anyio.to_thread.run_sync(_post, {
                "model": model, "messages": messages, "max_tokens": max_tokens, "usage": {"include": True},
                "reasoning": {"enabled": False} if model == CHEAP else {"effort": "low"},  # some models must reason
                "response_format": {"type": "json_object"}})
        except ModelError as e:
            problem = str(e)
            if problem.startswith("HTTP 4") and problem != "HTTP 429":
                raise
            await anyio.sleep(1.5 * (attempt + 1))
            continue
        usage = data.get("usage") or {}
        used["tokens_in"] += usage.get("prompt_tokens") or 0
        used["tokens_out"] += usage.get("completion_tokens") or 0
        used["cost_usd"] += usage.get("cost") or 0.0
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        try:
            return schema.model_validate_json(text[text.index("{"):text.rindex("}") + 1]), used
        except (ValueError, ValidationError) as e:
            problem = f"not the JSON asked for: {str(e)[:300]}"
            messages += [{"role": "assistant", "content": text or "(empty)"},
                         {"role": "user", "content": f"That was {problem}. Answer again with only the JSON."}]
    raise ModelError(problem)
