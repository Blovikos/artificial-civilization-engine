"""Opt-in actor-private LLM resident choices: proposals, never world authority.

A request belongs to exactly one individual and one current opportunity.
No world snapshot, population data, private third-party wallets or histories
are assembled here. All chosen actions go through existing ACE schedulers.
"""
from __future__ import annotations

import json
from collections import Counter

from pydantic import ValidationError

from app.simulation.autonomous_households import (
    HouseholdChoice, HouseholdRequest, NeedsBasedHouseholdProvider,
)
from app.simulation.daily_personal_recovery import (
    FatigueRecoveryProvider, RecoveryChoice, RecoveryRequest,
)
from app.simulation.individual_economic_agency import (
    HarvestChoice, HarvestOpportunity, NeedsAwareHarvestProvider,
    NeedsAwareWorkProvider, WorkChoice, WorkOpportunity,
)
from app.simulation.openrouter_provider import (
    ModelBudgetExceeded, ModelProviderFailure, RouterAIEnterpriseProvider,
)


_TYPES = {
    WorkOpportunity: ("work", WorkChoice, NeedsAwareWorkProvider),
    HarvestOpportunity: ("harvest", HarvestChoice, NeedsAwareHarvestProvider),
    HouseholdRequest: ("household", HouseholdChoice, NeedsBasedHouseholdProvider),
    RecoveryRequest: ("recovery", RecoveryChoice, FatigueRecoveryProvider),
}

_GUIDANCE = {
    "work": "Choose work or decline. Work costs real time and must be physically safe.",
    "harvest": "Choose quantity between zero and available_quantity, never more than ten.",
    "household": "Choose buy, eat or no_action. Buying requires a locally listed offer_id. "
                 "Eat only personally paid food at a meal opportunity.",
    "recovery": "Choose sleep, eat or no_action. Eat requires a visible local public "
                "object_id; sleep consumes real world time.",
}


def _plausible_choice(request, decision) -> bool:
    """Syntactic validity alone is not an executable local opportunity."""
    if isinstance(request, WorkOpportunity):
        return decision.action != "work" or (
            request.location_id == request.workplace_location_id
            and request.energy >= 0.2 and request.hunger <= 0.9)
    if isinstance(request, HarvestOpportunity):
        return decision.quantity <= request.available_quantity
    if isinstance(request, HouseholdRequest):
        if decision.action == "no_action":
            return True
        if decision.action == "eat":
            return (request.opportunity == "meal" and request.hunger >= 0.4
                    and request.owned_paid_flour > 0)
        return (request.opportunity == "purchase" and any(
            offer.offer_id == decision.offer_id
            and offer.location_id == request.location_id
            and offer.resource_type == "flour"
            and offer.unit == "units"
            and offer.remaining_quantity > 0
            and offer.unit_price_minor <= request.wallet_minor
            for offer in request.offers))
    if isinstance(request, RecoveryRequest):
        return decision.action != "eat" or decision.object_id in request.visible_public_food_ids
    return False


class RouterAIResidentProvider:
    """One shared paid-call budget across residents and decision modalities.

    A failure or exhausted budget uses the existing deterministic per-actor
    policy, not an invented purchase, wage or physical recovery.
    A provider session retains no cross-resident conversation history.
    """

    def __init__(
        self, *, model: str = "qwen/qwen3-30b-a3b-instruct-2507",
        max_calls: int = 6, max_total_tokens: int = 20000,
        max_output_tokens: int = 768, client=None, transport=None,
    ):
        if transport is not None and client is not None:
            raise ValueError("Provide either a transport or an OpenAI-compatible client.")
        if transport is None:
            transport = RouterAIEnterpriseProvider(
                model=model, max_calls=max_calls,
                max_total_tokens=max_total_tokens,
                max_output_tokens=max_output_tokens, max_format_retries=0,
                enable_reasoning=False, preserve_reasoning=False, client=client,
            )
        if not callable(getattr(transport, "_request", None)):
            raise ValueError("Resident transport must support budgeted requests.")
        self.transport = transport
        self.fallbacks: Counter[str] = Counter()
        self.accepted: Counter[str] = Counter()
        self._experience_engine = None
        self._experience_world_id = None

    def attach_experience(self, engine, world_id: str) -> None:
        """Bind a specific simulation's private observations, not a global log."""
        if not world_id or not callable(getattr(engine, "private_context", None)):
            raise ValueError("Invalid resident experience source.")
        self._experience_engine = engine
        self._experience_world_id = world_id


    @property
    def calls(self) -> int:
        return int(self.transport.calls)

    @property
    def total_tokens(self) -> int:
        return int(self.transport.total_tokens)

    def decide(self, request):
        for kind_type, (kind, choice_type, fallback_type) in _TYPES.items():
            if isinstance(request, kind_type):
                break
        else:
            raise TypeError("Unsupported resident decision request.")

        # Only the request supplied by the existing resident-owned scheduler.
        # A bounded prior *personal* outcome may inform an intention; the world
        # report and other residents' histories never enter this request.
        actor_id = (request.character_id if isinstance(request, HouseholdRequest)
                    else request.actor_id)
        context = (self._experience_engine.private_context(
            self._experience_world_id, actor_id)
            if self._experience_engine is not None else
            {"recent_experiences": [], "personal_intention": None})
        messages = [
            {"role": "system", "content": (
                "You are the individual resident who owns the supplied observation, "
                "not an omniscient narrator. Choose ONE legal personal action from "
                "this observation only. Do not invent offer IDs, locations, inventory, "
                "money, physical recovery or knowledge of other residents. "
                "Return exactly one JSON object with the required action fields, "
                "no markdown, reasoning, commentary or personal information. "
                + _GUIDANCE[kind]
            )},
            {"role": "user", "content": json.dumps({
                "opportunity": kind,
                "own_observation": request.model_dump(mode="json"),
                **({"personal_history": context} if self._experience_engine is not None else {}),
            }, ensure_ascii=False, sort_keys=True)},
        ]
        try:
            response = self.transport._request(messages, reasoning_enabled=False)
            raw = (response.content or "").strip()
            payload = json.loads(raw)
            if not isinstance(payload, dict) or not set(payload).issubset(choice_type.model_fields):
                raise ValueError("Invalid resident decision fields.")
            decision = choice_type.model_validate(payload)
            if not _plausible_choice(request, decision):
                raise ValueError("Resident proposal violates its own visible opportunity.")
            # A valid proposed choice still has no world authority: the
            # existing scheduler must validate and execute it.
            self.accepted[kind] += 1
            return decision
        except (ModelBudgetExceeded, ModelProviderFailure, ValidationError,
                ValueError, TypeError, AttributeError):
            self.fallbacks[kind] += 1
            return fallback_type().decide(request)
