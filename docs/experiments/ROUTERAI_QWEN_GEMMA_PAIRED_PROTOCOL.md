# ACE Paired Enterprise Decision Benchmark v1

## Why this benchmark exists

The verified seven-day seed-77 study [43086733538](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43086733538) had three valid Qwen decisions, but it **cannot** fairly rank Qwen against a deterministic provider: the former was budget-limited while the latter had many more opportunities. World action timing also changed production.

This protocol isolates the decision-quality question by sending **exactly the same five actor-bounded enterprise observations** to Qwen3 30B A3B Instruct and Gemma 4 31B Instruct on RouterAI. Each proposal passes through the genuine `EnterpriseEngine.decide` on independent snapshots. No chat transcripts, chain-of-thought or private citizen memories are uploaded.

## Scenario construction

Each case creates an explicit three-settlement world using `civilization.initialize`, seed 77, 12 residents, 6 enterprises, issued starting inventories and funded organizational accounts. The manager must be at their real facility; the engine composes `EnterpriseRequest` using the manager's own firm's treasury/resources, active orders, facility IDs, and publicly local market offers.

Five independent case families:

1. **grain_surplus** — a grain-producing founder with 20 unreserved owned units; model may list for sale
2. **ore_surplus** — the analogous ore-producing founder
3. **affordable_grain** — a north-market ore enterprise observing another firm offering 5 grain at 25 minor RUB/unit
4. **affordable_ore** — a center-market grain enterprise observing another firm offering 5 ore at 40 minor RUB/unit
5. **overpriced_grain** — a north-market buyer seeing a grain offer at 3,000 minor RUB/unit, above its 2,500 minor RUB treasury; buying it should fail the authoritative funds check

All seller offers are actual `EnterpriseEngine.post_offer` transactions with inventory reservation and provenance; not invented JSON fixtures. A read-only no-action provider first extracts the precise manager request through the real `EnterpriseEngine.decide` path, and its SHA-256 is recorded. Each model receives **its own independent SQLite backup** from the same case before it makes its proposal. The benchmark verifies observation hash equality and independently re-audits cash and commodity conservation after the candidate action. No decisions or offer changes leak between models.

**Reproducibility caveat:** although scenario generation uses seed 77 for inhabitant traits and locality, fresh organization and stock IDs are UUIDs. A single paired run is controlled because its two trials share the same snapshots, but replaying the benchmark on a separate day may produce different identifiers. This is not yet a fixed-ID benchmark fixture.

## Scoring

Track by model and case: number of valid structured responses, legal executed actions, safe no-action, authoritative domain rejections and their sanitized code, provider failures, action categories, new offers/purchases, owned stock deltas, aggregate treasury deltas, tokens and measured wall-clock latency. Both providers get **five decision opportunities**, a maximum of five attempted calls, up to 20,000 provider-reported tokens and 1,024 completion tokens per request, with **no format-repair retries** and reasoning disabled.

A company may reasonably abstain from buying an unaffordable offer. More activity does not mean more economic rationality; there is no synthetic reward label and no assertion that listing or reserve management is inherently better. A successful `list` is an actual reserved marketplace offer, not a sale or profit. Inventory delta does not change on listing. Individual money balances remain private to each manager.

Token caps are known only after responses. They are not a guaranteed currency charge cap, but the five request limit and 1,024 completion cap bound the maximum attempted API calls.

Only a sanitized `comparison.json` is uploaded: case names, observation SHA-256, model ID, action category, status/error code, elapsed time, counts and aggregate deltas. All SQLite databases, actor records, API responses, prompts, model rationale and reasoning stay ephemeral on the runner.

## Launch constraints

User expressly requested this Qwen-vs-Gemma model experiment. A unique, exact-path, **one-time marker** may trigger it on main once; after the run its push trigger must be removed and the workflow made manual-only. Other main pushes and PR CI do not make paid calls. The separate `ROUTERAI_API_KEY` Actions secret is required. Test implementation on GitHub Actions **Python 3.11 and 3.12 before merge**, then audit the completed live Actions conclusion before making any reliability claims.

The result is a small paired engineering benchmark, not statistical proof of model superiority or a long-run autonomous civilization.
