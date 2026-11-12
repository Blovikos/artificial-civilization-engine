# Actor-bounded LLM enterprise decisions in renewable economy v1

## Rationale

The deterministic provider is a **regression oracle**, not ACE's target cognition.
The real economic simulation must accept replaceable external enterprise decision
providers on the same constrained `EnterpriseRequest` contract. The economy
still authoritatively enforces stock, offer, price, buyer balance, work, physiology,
idempotency and double-entry cash reconciliation.

## Opt-in implementation

`renewable_trial(..., adaptive=True, enterprise_provider=provider)` uses the
supplied provider's `decide(EnterpriseRequest)` for each local firm decision.
The same object is reused across firms/days to share a **global call budget**,
not a separate budget per firm. The provider receives only an enterprise's
current own inventory/treasury, published local demand, owned offers and other
bounded manager data. No resident wallet, private memory or global-world report
is injected. Proposals must pass the same `EnterpriseEngine.decide`
transactional validation as deterministic strategies. Sanitized provider errors
and exhausted request budgets are counted as rejected proposals without
fabricating trades or resource changes. Other individual labor, hunger, rest
and household policies remain deterministic in this stage — real LLM autonomy
is presently **enterprise-only**.

By default `enterprise_provider=None` preserves the offline policy, generates
no paid calls, and leaves the 95-minor asking-price baseline unchanged.

## Manually authorized paid experiment

The `.github/workflows/renewable-live-llm-manual.yml` workflow can only run
through `workflow_dispatch`, on GitHub-hosted Linux, with an explicit model,
1–6 paid request budget, existing `ROUTERAI_API_KEY` secret and an offline-
auditable three-day seed-77 zero-public-pantry scarcity economy. It uses the
existing RouterAI-compatible replaceable adapter; no new SDK or credential
is required. The provider is configured with a bounded 20,000 reported
aggregate tokens, 768 max output tokens per request, zero automatic retries,
and disabled reasoning. Provider usage is recorded as aggregate call/token
counts in the observer report; no prompts, private wallets or reasoning
are uploaded. Failed calls still consume the budget; do not infer a firm
profit or a successful purchase from a syntactically valid model suggestion.

A comparable local invocation uses `--adaptive --enterprise-provider routerai
--llm-model qwen/qwen3-30b-a3b-instruct-2507 --llm-max-calls 6` together with
ordinary renewable scenario switches; it requires `ROUTERAI_API_KEY`
and the optional `[llm]` dependency. Never invoke it in standard CI.

## CI

Offline integration tests inject a pure test provider to verify real
`EnterpriseRequest` isolation, bounded scenario gating, conserved financial
balances, the default offline behavior and on-disk aggregate provenance.
CI never contacts RouterAI; live availability is verified only by an
explicitly authorized manual workflow. Fast tests run on EPYC and full suites
on dedik independently, each checking Python 3.11 and 3.12.
