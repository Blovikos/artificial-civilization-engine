# Actor-private LLM choices across residents' daily economic life v1

## Scope

The deterministic household/worker/harvest/rest policies remain test oracles,
not the intended cognition of ACE residents. This stage enables a **replaceable
shared-budget LLM policy** for residents' existing real individual opportunities:
accepted or declined wage work, nearby ecological extraction, local purchases,
consumption of personally paid food, and time-consuming sleep or visible public
food care. Providers propose typed choices but cannot execute actions directly.

`RouterAIResidentProvider.decide(request)` supports four already-authoritative
contracts: `WorkOpportunity -> WorkChoice`,
`HarvestOpportunity -> HarvestChoice`,
`HouseholdRequest -> HouseholdChoice`, and
`RecoveryRequest -> RecoveryChoice`. Observations are built by each existing
actor-owned scheduler, **not** by aggregating the world. Work choices see only
the individual's workplace/contract, wage, own cash, own warnings and body;
households see only their own cash, bought food, hunger and true local offers;
harvesting sees an individually visible source and own firm's local stock;
care sees own physiology and personally visible food. No other person's
wallet, hidden memory, remote inventory or whole-world outcome is passed.

The same resident-provider instance is shared across individuals and modalities
to ensure **one common request/token budget**. Requests are independent,
two-message prompts: no cross-resident chat history. The model must respond
with a single JSON object validated against the corresponding choice schema;
proposals inconsistent with the actor's own opportunity fall back to the
established deterministic individual policy. Transport failures and exhausted
budgets also fall back deterministically; they are counted by *kind*, never
reported with private IDs or raw model replies. The authoritative economic,
inventory, biology and clock transaction remains in the underlying scheduler;
the model cannot grant wages, food, energy, reservations or world time.

## API and explicit paid experiment

`renewable_trial(..., individual_work_and_harvest=True,
individual_households=True, individual_recovery=True,
resident_provider=provider)` activates the single injected policy. This is
strictly opt-in, incompatible with scripted reserve-planning, and preserves
the existing deterministic default. The report includes aggregate attempted
calls, reported token usage, accepted typed proposals and deterministic
fallback counts per modality. It does not store prompts or responses.

The existing manually dispatched
`.github/workflows/renewable-live-llm-manual.yml` now has **separate**
owner-selected caps (1–6 attempted paid calls each) for firm decisions and
resident decisions: **at most 12 attempted requests** in total per manually
launched three-day run. Both use the same selected RouterAI model, but their
budgets are distinct and explicit. Requests have bounded max output tokens
and no automatic retries. This workflow never runs on push/PR, and requires
the existing `ROUTERAI_API_KEY` repository secret. It uses GitHub-hosted
Ubuntu rather than either personal Windows VPS.

Local opt-in usage adds
`--resident-provider routerai --resident-llm-max-calls 6` to the
existing `--adaptive --individual-households --individual-work-and-harvest
--individual-recovery` scenario. The optional `[llm]` dependency and
`ROUTERAI_API_KEY` are required; offline CI never calls the provider.

## Known boundaries

This is real **per-opportunity LLM choice**, not a fully free-form general
planning architecture, autobiographical memory or social theory of mind.
Provider response failure causes deterministic fallback; reported activity
must distinguish actual successful LLM decisions from fallback actions. The
model's typed choices are only proposals, and the scheduler remains free to
reject an action for fresh authoritative conditions. The live paid workflow
must be explicitly dispatched before claiming successful external inference.
The deterministic tests verify bounded requests, separation between actors,
invalid proposal fallback, transaction conservation and no extra public food.
Full Python 3.11 and 3.12 GitHub Actions must pass before merge.
