> **HISTORICAL RUNBOOK:** This document describes the former OpenRouter/NVIDIA Nemotron experiments. The active provider is now RouterAI and uses a **separate** API key and non-thinking paid model. See [current RouterAI runbook](ROUTERAI_PAID_RUNBOOK.md). None of the old OpenRouter CLI commands below applies unchanged to the current router.

# Running ACE's civilization experiment with OpenRouter (Nemotron)

The runtime has two **explicitly selected** modes: offline deterministic decisions (default) and optional network decisions from NVIDIA Nemotron via OpenRouter. No secret is stored in the repository, logs, SQLite world data, or output manifests.

## Install

```bash
python -m pip install -e ".[dev,llm]"
```

Create an OpenRouter API key in your own OpenRouter account. Set it as an environment variable; never commit it, paste it in an issue/PR, or add it to a CLI argument.

PowerShell:

```powershell
$env:OPENROUTER_API_KEY = "YOUR_ACTUAL_OPENROUTER_API_KEY"
```

Bash:

```bash
export OPENROUTER_API_KEY="YOUR_ACTUAL_OPENROUTER_API_KEY"
```

The string `apishka` in the supplied example is only a placeholder and is rejected as a key.

## Run locally

Start with a no-cost, no-network, small deterministic experiment:

```bash
python -m app.experiments.civilization --days 2 --residents 6 --enterprises 3 --ticks-per-day 2 --database data/ace-smoke.sqlite3 --output data/ace-smoke-report
```

Then a fresh longer experiment (different output/database paths):

```bash
python -m app.experiments.civilization --days 90 --residents 40 --enterprises 8 --ticks-per-day 12 --database data/ace-90d.sqlite3 --output data/ace-90d-report
```

Finally enable explicitly budgeted real OpenRouter decisions:

```bash
python -m app.experiments.civilization --days 2 --residents 6 --enterprises 3 --ticks-per-day 2 --provider openrouter --llm-max-calls 3 --llm-max-tokens 10000 --database data/ace-llm.sqlite3 --output data/ace-llm-report
```

If a previous database exists, choose a new path; the runner refuses to overwrite a previous experiment.

## Model request contract

- OpenAI-compatible endpoint: `https://openrouter.ai/api/v1`
- Model (default as of November 11, 2026): `nvidia/nemotron-3-ultra-550b-a55b:free`
- Provider constraint: `{"only":["nvidia"],"allow_fallbacks":false}`
- Reasoning: `{"enabled":true,"max_tokens":512}` (capped within the 2,048-token completion budget)
- `reasoning_details`, when returned, are passed unchanged in the subsequent message for **that same organization's** transient reasoning conversation.
- All proposals are parsed as `EnterpriseDecision` then revalidated against ACE's state via `EnterpriseEngine`; model responses cannot mutate the authoritative world.
- Requests receive only the bounded existing `EnterpriseRequest` (not other characters' private memories).
- `--llm-max-calls` and `--llm-max-tokens` cap attempted requests and *reported* token consumption. A failed request still counts toward the call budget. Token usage is reported by the provider; if unavailable, the token budget is treated as exhausted. Calls may exceed the remaining token allowance because actual usage is only known after the response.
- Reasoning history is **ephemeral**, capped to one preceding exchange per organization, and not saved through process restarts.
- Free access may be rate-limited, revoked or temporarily unavailable. A network failure is not proof of a faulty simulator.

## Metrics and limits

The runner creates `manifest.json` and `daily_metrics.csv`, and restarts from SQLite halfway through the simulated run. A daily independent audit checks all transaction ledgers balance, all non-system accounts are nonnegative, and that money and initial resource endowments are conserved in this deliberately **no-production** initial scenario. The official GitHub Actions workflow runs only offline two-day smoke experiments on Python 3.11 and 3.12 and uploads metrics.

**This is the first *executable foundation* of a civilization integration experiment, not proof of a self-sustaining 90-day civilization:** the scenario instantiates a real persistent three-settlement world with organizations and local market decisions, but it does not yet run a full wage-dependent production cycle, realistic population replenishment, dynamic price competition, interfirm transport staffing, or complete social schedules within the harness. The detailed larger protocol remains in `docs/experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md`. A 90-day CLI run requires an explicit execution outside the CI smoke run.

OpenRouter endpoint availability and usage policies are external; the free label is not an unlimited request entitlement.


## Running with the GitHub Actions secret

Repository Settings → Secrets and variables → Actions must contain `OPENROUTER_API_KEY`.
The `OpenRouter Nemotron live smoke (manual)` workflow is exclusively `workflow_dispatch`, not PR- or push-triggered. Go to **Actions → OpenRouter Nemotron live smoke (manual) → Run workflow**, choose `main`, and use `max_calls=1` first. The workflow uses the scoped secret only during the model call, restricts to the exact NVIDIA free model/provider, and publishes only daily CSV/manifest metrics (never SQLite, model output, prompts, reasoning_details or the key). It fails if every LLM proposal is rejected, so a green run proves at least one parseable, validated provider response—not necessarily a successful economic action. It remains subject to free endpoint availability and rate limits.

CI still runs independent tests on Python 3.11/3.12 without external API calls. Do not consider the live test executed until the manually dispatched Actions run completes successfully.


## Live smoke failure diagnosis

The first manual smoke on November 11, 2026 (Actions run `43013554821`) confirmed the repository secret was available but ended with zero validated decisions. The initial scheduler hid all provider `ValueError` details, so that log **cannot distinguish** HTTP errors, malformed replies or reasoning exhausting the output limit. It is not evidence of a bad key. The corrected adapter increases the output cap to 2,048 tokens, caps reasoning at 512, and records **only sanitized diagnostic codes**.

When a live run fails, read the failed step and the uploaded `manifest.json` file's `enterprise_rejection_codes` and `provider_calls`:
- `http_401` / `http_403`: credential or permission problem (do not print the key);
- `http_429`: rate limit/quota for the free endpoint;
- `http_400` / `http_422`: provider rejected a request setting;
- `transport_error`: connection or timeout, with raw exception suppressed;
- `output_limit_reached`: reasoning used the available completion budget;
- `empty_content` / `invalid_json_decision`: reply lacked a parseable structured decision;
- `domain_rejection`: valid proposal could not pass authoritative world validation;
- `budget_exhausted`: configured attempt/token cap reached.

No request/response bodies, reasoning payloads, model prompts or credentials are included in the diagnostics. The workflow remains manual-only; after CI passes on the fix, retry with `max_calls=3` to allow limited alternate opportunities, subject to the endpoint's rate limits. A successful run proves at least one structurally validated model response, not economic success.


## Structured output reliability
On November 11, 2026, live Actions run `43014845256` succeeded with 2 OpenRouter calls and 1,757 reported tokens. There was one validated `no_action` response and one invalid JSON response. The provider now accepts one JSON object or a complete `json` fence and may make at most one optional **format-only** repair request, respecting the same API-call and token ceilings. Repairs contain only the public enterprise request and do not resend invalid replies or private reasoning. No HTTP/network retry is introduced. The report includes `model_format_retry_attempts`, `model_failed_format_attempts`, and `model_recovered_format_errors`; a valid `no_action` is not equivalent to an executed economic action. See [LLM Decision Reliability v1](../specifications/LLM_DECISION_RELIABILITY_V1.md).


## Model change — Nemotron 3 Ultra free (2026-11-11)

ACE now defaults to `nvidia/nemotron-3-ultra-550b-a55b:free` for every `--provider openrouter` experiment and both secret-backed manual Actions workflows. The previous `nvidia/nemotron-3.5-super-vl:free` inference results (including runs `43014845256` and `43020397706`) are **historical Super VL measurements**, not Ultra benchmarks. The manifest now records `provider_model` for future reproducibility.

The OpenRouter model directory confirms this is a free, text-in/text-out, NVIDIA-served reasoning model. Its endpoint currently supports tool calling, but **does not enforce `response_format`**, so ACE retains its strict JSON parsing, bounded format-only repair and authoritative enterprise validation. The free endpoint has request limits and is not guaranteed to remain available. We retain the NVIDIA-only, no-fallback routing policy, existing 60-second SDK timeout, 2,048 completion-token ceiling, 512 reasoning-token ceiling and explicit call/token caps until real Ultra smoke evidence suggests adjustment. No API call is performed by PR CI or merely by changing the default.

The OpenRouter API key remains unchanged and must not be logged. [New Ultra free model page](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b:free).


## Ultra: HTTP-successful but empty chat completions (2026-11-11)

The first Nemotron 3 Ultra manual smoke [43078081791](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43078081791) completed two OpenRouter requests but received zero validated decisions, both classified `empty_content`. This does **not** prove a bad API key, malformed JSON, or exhausted output tokens; the previous adapter mapped all successful but empty messages to `empty_content` unless `finish_reason=length`. The free Ultra endpoint sometimes returns reasoning without public text, and the precise cause must be observed rather than guessed.

The adapter now records **only sanitized counters**: `model_empty_content_attempts`, `model_empty_content_retries`, `model_recovered_empty_content`, allow-listed `model_empty_finish_reasons`, and `model_reported_reasoning_tokens` when the API reports usage. It never logs raw messages, private chain-of-thought or the key. A single optional retry of an empty response retransmits the **same actor-local request with reasoning disabled** and no previous failed output. This counts against the existing call and token budgets, shares the existing one-repair maximum with JSON formatting repair, and is not attempted if the request or token ceiling is reached. Non-empty outputs are still parsed as strict `EnterpriseDecision`; responses are never executed as free-form instructions. No automatic network, HTTP or quota retries are added.

**Avoid immediate blind re-runs.** Once this change passes both offline Python CI jobs, a fresh, explicitly selected manual live smoke with `max_calls=2` or `3` may determine whether disabling reasoning can recover output. A passing offline test is not evidence that Ultra has been fixed on the real endpoint. The old Super VL outcome remains a separate historical measurement.
