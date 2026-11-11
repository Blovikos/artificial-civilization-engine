# LLM Decision Reliability v1

## Validated observations

The manually dispatched OpenRouter live experiment on 2026-11-11 (GitHub Actions run `43014845256`) completed successfully, using 2 API requests and reporting 1,757 tokens in that run. One model reply produced an accepted `no_action` proposal; another failed structured parsing (`invalid_json_decision`). This confirms a real model-to-authoritative-gateway path, **not** proof of useful economic actions or a functioning 90-day civilization.

The external OpenRouter dashboard can aggregate multiple runs; its total is not the same metric as the per-run ACE manifest.

## Reliability contracts

- The adapter requests one JSON object with a precisely named `action`. A plain object or a complete `json` markdown fence is accepted; surrounding prose, trailing instructions, arrays, and invalid field values are not.
- Any reply that cannot be parsed as `EnterpriseDecision` is rejected before the authoritative engine. No model content is treated as an instruction to bypass the ledger, facility, ownership, budget, or knowledge rules.
- At most **one** optional formatting repair request is made per decision. The repair retransmits only the same public `EnterpriseRequest`, with a short JSON-format correction. It never echoes the malformed response or its reasoning, and never replays another organization's history. No retries are made for HTTP, quota, transport, missing choices, empty responses, or reasoning-budget exhaustion.
- Both first requests and repairs count against `max_calls`; reported model usage across all attempts counts against `max_total_tokens`. If a provider does not supply usage, further API calls are disabled. Like the existing adapter, a request can exceed remaining token allowance because token usage is known only after completion.
- Only a successfully validated answer may enter the ephemeral one-exchange `reasoning_details` history for that organization. Details are carried forward unchanged; no chain of thought is persisted as a character memory or exposed to other enterprises.
- The scheduler logs only bounded rejection categories. The experiment manifest reports attempted calls, validated replies, malformed attempts, repair attempts and successful repairs, plus the established token and economic counters. Raw prompts, replies, reasoning details and API credentials are **never** included in the reports.
- The GitHub live workflow remains **manual only**, with small bounded request caps; the default CI uses fake clients and deterministic world decisions on Python 3.11 and 3.12.

## Interpretation

The first stable goal is a high rate of structurally validated model replies. The separate goal is **useful and legal economic decisions**; `no_action` proves structured output but not market activity. Neither a free endpoint nor retry behavior guarantees unlimited capacity.

Before extensive 90-day model-backed experiments, collect multiple run manifests, calculate validity/recovery/authorized-action rates, and confirm latency, money conservation, inventory conservation and restart behavior under existing world invariants. Full long-horizon economic outcomes remain research questions, not automated pass criteria.
