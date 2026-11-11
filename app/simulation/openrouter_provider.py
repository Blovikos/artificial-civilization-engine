"""Bounded RouterAI-compatible enterprise decision adapter.

Remote suggestions are parsed, validated, and never directly mutate ACE world state.
Only sanitized failure categories are exposed. Credentials and reasoning stay private.
"""
import json
import os
from typing import Any

from app.domain.enterprise import EnterpriseDecision, EnterpriseRequest
from app.simulation.enterprise_intentions import summarize_local_opportunities

DEFAULT_MODEL = "qwen/qwen3-30b-a3b-instruct-2507"
DEFAULT_BASE_URL = "https://routerai.ru/api/v1"


class ModelProviderFailure(ValueError):
    """Sanitized failure category. Never include provider exception text."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(f"RouterAI model failure: {code}")


class ModelBudgetExceeded(ValueError):
    """Call/token budget exhausted before an additional remote request."""


def _parse_decision(content: str) -> EnterpriseDecision:
    """Accept a JSON object or one markdown JSON fence; reject extra prose.

    Never interpret free-form language as authority to mutate simulation state.
    """
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) < 3 or lines[0].strip().lower() not in {"```", "```json"} or lines[-1].strip() != "```":
            raise ModelProviderFailure("invalid_json_decision")
        text = "\n".join(lines[1:-1]).strip()
    try:
        payload = json.loads(text)
        if not isinstance(payload, dict):
            raise ValueError("Only an object is a valid decision.")
        # Ignore hallucinated supplementary keys only as Pydantic's established
        # domain schema permits; authoritative action still validates each field.
        return EnterpriseDecision.model_validate(payload)
    except (ValueError, TypeError):
        raise ModelProviderFailure("invalid_json_decision") from None


class RouterAIEnterpriseProvider:
    """Strictly bounded proposal provider with one optional format-only retry.

    A retry uses the same bounded public EnterpriseRequest, not a global-world
    search, and never bypasses the domain gateway. Failed calls count toward
    the budget. Backoff/network retries are deliberately disabled.
    """

    def __init__(
        self, *, client: Any = None, model: str = DEFAULT_MODEL,
        max_calls: int = 25, max_total_tokens: int = 100_000,
        max_output_tokens: int = 2048, preserve_reasoning: bool = True,
        max_format_retries: int = 1, enable_reasoning: bool = False,
    ):
        if any(type(v) is not int or v < 1 for v in (
            max_calls, max_total_tokens, max_output_tokens
        )) or type(max_format_retries) is not int or max_format_retries not in (0, 1):
            raise ValueError("Model budgets must be positive; format retries must be 0 or 1.")
        self.model = model
        self.max_calls = max_calls
        self.max_total_tokens = max_total_tokens
        self.max_output_tokens = max_output_tokens
        self.preserve_reasoning = preserve_reasoning
        self.enable_reasoning = enable_reasoning
        self.max_format_retries = max_format_retries
        self.calls = 0
        self.total_tokens = 0
        self.successful_responses = 0
        self.format_retries = 0
        self.recovered_format_errors = 0
        self.failed_format_attempts = 0
        self.empty_content_attempts = 0
        self.empty_content_retries = 0
        self.recovered_empty_content = 0
        self.empty_finish_reasons: dict[str, int] = {}
        self.reported_reasoning_tokens = 0
        self._history: dict[str, list[dict]] = {}
        if client is None:
            key = os.getenv("ROUTERAI_API_KEY")
            if not key or key == "apishka":
                raise ValueError("Set a real ROUTERAI_API_KEY in your environment.")
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise RuntimeError('Install optional dependency: pip install -e ".[llm]"') from exc
            client = OpenAI(base_url=DEFAULT_BASE_URL, api_key=key, timeout=60.0, max_retries=0)
        self.client = client

    def _request(self, messages: list[dict], *, reasoning_enabled: bool = True):
        if self.calls >= self.max_calls or self.total_tokens >= self.max_total_tokens:
            raise ModelBudgetExceeded("RouterAI request/token budget exhausted.")
        self.calls += 1  # Attempted requests include errors and timeouts.
        # Qwen3 Instruct is explicitly a non-thinking model. Avoid sending
        # NVIDIA-only routing or OpenRouter-specific reasoning instructions to
        # RouterAI; expose optional reasoning only when explicitly requested.
        params = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_output_tokens,
        }
        if self.enable_reasoning:
            params["extra_body"] = {"reasoning": (
                {"enabled": True, "max_tokens": min(512, max(1, self.max_output_tokens // 2))}
                if reasoning_enabled else {"enabled": False}
            )}
        try:
            result = self.client.chat.completions.create(**params)
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            if isinstance(status, int):
                code = f"http_{status}" if status in {400, 401, 402, 403, 404, 408, 422, 429, 500, 502, 503, 504} else "http_other"
            else:
                code = "transport_error"
            raise ModelProviderFailure(code) from None
        usage = getattr(result, "usage", None)
        used = int(getattr(usage, "total_tokens", 0) or 0)
        detail = getattr(usage, "completion_tokens_details", None)
        self.reported_reasoning_tokens += max(0, int(getattr(detail, "reasoning_tokens", 0) or 0))
        if used > 0:
            self.total_tokens += used
        else:
            # Provider did not report usage: prevent subsequent calls.
            self.total_tokens = self.max_total_tokens
        if not getattr(result, "choices", None):
            raise ModelProviderFailure("missing_choices")
        choice = result.choices[0]
        message = choice.message
        if not (message.content or "").strip():
            reason = getattr(choice, "finish_reason", None)
            if reason == "length":
                raise ModelProviderFailure("output_limit_reached")
            # Never echo raw provider message or reasoning. Only allow-list
            # finish reasons to prevent private or unexpected text in reports.
            safe_reason = reason if reason in {"stop", "tool_calls", "content_filter"} else "unspecified"
            self.empty_finish_reasons[safe_reason] = self.empty_finish_reasons.get(safe_reason, 0) + 1
            self.empty_content_attempts += 1
            raise ModelProviderFailure("empty_content")
        return message

    def decide(self, request: EnterpriseRequest) -> EnterpriseDecision:
        user_message = {
            "role": "user",
            "content": json.dumps({"organization_context":request.model_dump(mode="json"),
                                   "locally_observable_opportunities":summarize_local_opportunities(request)},
                                   ensure_ascii=False, sort_keys=True),
        }
        system_message = {"role": "system", "content": (
            "You manage one enterprise in an artificial civilization. You only know "
            "the supplied organization records and locally visible offers. Never "
            "infer other characters' private cognition or hidden world state. "
            "Choose exactly ONE action: no_action, list, cancel, reprice, buy, expense, or assess. "
            "Return exactly one JSON object with action and the required fields, "
            "without commentary or markdown. Example: {\"action\":\"no_action\"}. "
            "For list use stack_id, quantity, unit_price_minor not exceeding available_quantity; for cancel use offer_id; for reprice use offer_id and unit_price_minor on own local active offers; for buy use "
            "offer_id, quantity, facility_id; for assess use reserve_target_minor. "
            "Review local candidate opportunities, compare benefits and risks with treasury needs, "
            "and select a valid action only if it supports the firm. "
            "Candidates are non-binding; available_quantity excludes stock reserved by production, shipping or active listings. Do not list stock with zero available quantity. Reprice or cancel your existing local offers when appropriate. "
            "Prefer no_action rather than inventing IDs, prices or quantities. "
            "You cannot make real-world payments."
        )}
        messages = [system_message, *self._history.get(request.organization_id, []), user_message]
        recovered = False
        recovered_empty = False
        reasoning_enabled = self.enable_reasoning
        for attempt in range(self.max_format_retries + 1):
            try:
                message = self._request(messages, reasoning_enabled=reasoning_enabled)
            except ModelProviderFailure as exc:
                # Repair just one empty response. Retry the same actor-local
                # observation without model reasoning, never its raw hidden output.
                # The existing request budget is authoritative for the retry.
                if (exc.code != "empty_content" or not self.enable_reasoning
                        or attempt >= self.max_format_retries
                        or self.calls >= self.max_calls
                        or self.total_tokens >= self.max_total_tokens):
                    raise
                self.empty_content_retries += 1
                recovered_empty = True
                reasoning_enabled = False
                messages = [system_message, user_message]
                continue
            try:
                decision = _parse_decision(message.content)
            except ModelProviderFailure as exc:
                if exc.code != "invalid_json_decision":
                    raise
                self.failed_format_attempts += 1
                if attempt >= self.max_format_retries:
                    raise
                # A dedicated budget check avoids a futile repair when only
                # one request was permitted. No second request on network errors.
                if self.calls >= self.max_calls or self.total_tokens >= self.max_total_tokens:
                    raise
                self.format_retries += 1
                recovered = True
                # Do not echo the malformed content, reasoning or private context
                # into a second request. The same public observation is supplied.
                messages = [
                    {**system_message, "content": system_message["content"] +
                     " IMPORTANT: Your previous reply was not valid JSON. "
                     "Return only a valid JSON object, nothing else."},
                    user_message,
                ]
                continue
            if recovered:
                self.recovered_format_errors += 1
            if recovered_empty:
                self.recovered_empty_content += 1
            if self.preserve_reasoning and self.enable_reasoning:
                details = getattr(message, "reasoning_details", None)
                if details is None:
                    details = (getattr(message, "model_extra", None) or {}).get("reasoning_details")
                assistant_message = {"role": "assistant", "content": message.content}
                if details is not None:
                    assistant_message["reasoning_details"] = details
                # Only one previous valid exchange, isolated by organization.
                self._history[request.organization_id] = [user_message, assistant_message] if details is not None else []
            self.successful_responses += 1
            return decision
        raise AssertionError("Unreachable format retry state.")


# Compatibility for imports in historical tests and downstream users. Both
# names use RouterAI and its own key; the old OpenRouter endpoint is not used.
OpenRouterEnterpriseProvider = RouterAIEnterpriseProvider
