"""OpenRouter enterprise decision adapter, isolated from ACE world authority.

Optional OpenAI-compatible transport. No network calls unless explicitly selected.
Secrets are read from the environment, never stored in scenario manifests.
"""
import json
import os
from typing import Any

from app.domain.enterprise import EnterpriseDecision, EnterpriseRequest

DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


class ModelBudgetExceeded(RuntimeError):
    """Explicit model budget reached before another remote request."""


class OpenRouterEnterpriseProvider:
    """Return validated proposals; only EnterpriseEngine may mutate world state."""

    def __init__(
        self, *, client: Any = None, model: str = DEFAULT_MODEL,
        max_calls: int = 25, max_total_tokens: int = 100_000,
        max_output_tokens: int = 512, preserve_reasoning: bool = True,
    ):
        if any(type(v) is not int or v < 1 for v in (
            max_calls, max_total_tokens, max_output_tokens
        )):
            raise ValueError("Model budgets must be positive integers.")
        self.model = model
        self.max_calls = max_calls
        self.max_total_tokens = max_total_tokens
        self.max_output_tokens = max_output_tokens
        self.preserve_reasoning = preserve_reasoning
        self.calls = 0
        self.total_tokens = 0
        self._history: dict[str, list[dict]] = {}
        if client is None:
            key = os.getenv("OPENROUTER_API_KEY")
            if not key or key == "apishka":
                raise ValueError("Set a real OPENROUTER_API_KEY in your environment.")
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise RuntimeError('Install optional dependency: pip install -e ".[llm]"') from exc
            client = OpenAI(base_url=DEFAULT_BASE_URL, api_key=key, timeout=60.0, max_retries=0)
        self.client = client

    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        if self.calls >= self.max_calls or self.total_tokens >= self.max_total_tokens:
            raise ModelBudgetExceeded("OpenRouter request/token budget exhausted.")
        public = request.model_dump(mode="json")
        user_message = {
            "role": "user",
            "content": json.dumps(public, ensure_ascii=False, sort_keys=True),
        }
        messages: list[dict] = [
            {"role": "system", "content": (
                "You are a manager proposing ONE local organization decision for an artificial "
                "civilization simulation. You know only the provided organization context. "
                "No unseen inventory, other agents' private memories or hidden world state. "
                "Reply ONLY with one JSON object matching EnterpriseDecision: "
                "action is buy, list, expense, assess, or no_action; "
                "all chosen IDs and quantities must be justified by the provided data. "
                "Prefer no_action when uncertain. Never request real payments."
            )},
        ]
        messages.extend(self._history.get(request.organization_id, []))
        messages.append(user_message)
        # Count a request *before* the network call, including timeouts and malformed outputs.
        self.calls += 1
        result = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=self.max_output_tokens,
            extra_body={
                "provider": {"only": ["nvidia"], "allow_fallbacks": False},
                "reasoning": {"enabled": True},
            },
        )
        usage = getattr(result, "usage", None)
        used = int(getattr(usage, "total_tokens", 0) or 0)
        if used > 0:
            self.total_tokens += used
        else:
            # Reject unknown token usage rather than falsely claiming a precise cap.
            self.total_tokens = self.max_total_tokens
        message = result.choices[0].message
        content = message.content or ""
        if content.strip().startswith("```"):
            text = content.strip().splitlines()
            if len(text) >= 3 and text[-1].strip() == "```":
                content = "\n".join(text[1:-1])
        try:
            decision = EnterpriseDecision.model_validate_json(content)
        except Exception as exc:
            raise ValueError("OpenRouter did not return a valid EnterpriseDecision JSON object.") from exc
        if self.preserve_reasoning:
            # OpenRouter's reasoning_details must be replayed unchanged, not summarized.
            details = getattr(message, "reasoning_details", None)
            if details is None:
                details = (getattr(message, "model_extra", None) or {}).get("reasoning_details")
            assistant_message = {"role": "assistant", "content": message.content}
            if details is not None:
                assistant_message["reasoning_details"] = details
            # Limit context and keep it ephemeral. It is not persisted as character memory.
            self._history[request.organization_id] = [
                user_message, assistant_message
            ] if details is not None else []
        return decision
