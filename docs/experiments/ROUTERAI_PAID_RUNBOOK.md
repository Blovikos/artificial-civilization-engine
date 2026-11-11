# RouterAI: inexpensive paid LLM decisions for ACE

## Provider migration

The supported endpoint is **`https://routerai.ru/api/v1`**, using the OpenAI-compatible Chat Completions API. The default paid model is `qwen/qwen3-30b-a3b-instruct-2507` (non-thinking, text instructions). It is configurable per run via `--llm-model`. The historical provider option `--provider openrouter` is accepted as a CLI compatibility alias but also uses **RouterAI**, not the old OpenRouter endpoint. Use `--provider routerai` for new runs.

A **new RouterAI API key** is required, stored only in `ROUTERAI_API_KEY`. Existing `OPENROUTER_API_KEY` credentials are not reused or forwarded. No account secret belongs in the repository, command line, public logs or output manifests.

The adapter passes an ordinary OpenAI-compatible request, without the obsolete `provider.only=["nvidia"]` restriction or provider-specific reasoning parameters. **Reasoning is disabled by default** to avoid unnecessary token spending and empty reasoning-only replies for an instruction model. Specialized experiments can explicitly enable it through the provider constructor; the existing bounded reasoning repair is retained when enabled. All LLM responses remain mere proposals checked through the strict `EnterpriseDecision` schema and authoritative transactional world state.

The SDK uses a 60-second request timeout and no SDK retries. In addition, the experiment enforces a per-run maximum of attempted calls, a maximum of **reported** tokens, strict JSON parsing and one optional format-only repair. The token cap is not a hard pre-billing spend limit: the provider reports usage only *after* a request, and any single request can exceed the remaining cap. Price may vary by upstream endpoint.

## Setup

1. Create and fund an account at [RouterAI](https://routerai.ru).
2. Create a RouterAI API key. Put it in GitHub → repository Settings → Secrets and variables → Actions as `ROUTERAI_API_KEY`.
3. Install optional packages locally with `python -m pip install -e ".[dev,llm]"`.

PowerShell:

```powershell
$env:ROUTERAI_API_KEY = "YOUR_ROUTERAI_KEY"
python -m app.experiments.civilization --days 1 --residents 6 --enterprises 3 --ticks-per-day 2 --provider routerai --llm-model qwen/qwen3-30b-a3b-instruct-2507 --llm-max-calls 2 --llm-max-tokens 5000 --require-llm-decisions --database data/routerai-smoke.sqlite3 --output data/routerai-smoke-report
```

Use a new SQLite filename for each run. For a no-cost baseline, omit `--provider routerai` (deterministic is the default).

## Manual live workflows

- `.github/workflows/openrouter-live-smoke.yml` retains its historical filename, but its UI title is now **RouterAI Qwen3 paid live smoke (manual)**. Select a model and cap at 1–3 paid API calls. No push/PR event launches it.
- `.github/workflows/civilization-nemotron-comparison.yml` likewise keeps its historical filename while its UI title is now **Civilization v2 RouterAI paid model comparison (manual)**. It compares the same seven-day seed with deterministic enterprise actions and a configurable paid model at a capped 3/5/10 provider calls. **Its previous one-shot push trigger was removed** to prevent accidental paid invocations.

Both workflows require the RouterAI key to be deliberately added to repository Actions secrets. They publish only sanitized aggregate metrics, not prompts, raw responses, reasoning or credentials. The model ID is included in each manifest for exact provenance. Passing Python 3.11/3.12 offline CI does not confirm live paid-provider operation.

## Current paid candidates (catalogue prices, RUB per million tokens)

| Model | RouterAI ID | Input | Output | ACE use |
|---|---|---:|---:|---|
| Qwen3 30B A3B Instruct 2507 | `qwen/qwen3-30b-a3b-instruct-2507` | 5.35 ₽ | 21 ₽ | Default fast non-thinking action selection |
| Gemma 4 31B | `google/gemma-4-31b-it` | 9 ₽ | 37 ₽ | Alternative for structured decisions and A/B |
| DeepSeek V3.2 | `deepseek/deepseek-v3.2` | 23 ₽ | 34 ₽ | Richer strategic decisions |
| GPT-4.1 Mini | `openai/gpt-4.1-mini` | 45 ₽ | 180 ₽ | More expensive reference baseline |

Source: official RouterAI model pages, accessed 2026-11-11:
- https://routerai.ru/models/qwen/qwen3-30b-a3b-instruct-2507
- https://routerai.ru/models/google/gemma-4-31b-it
- https://routerai.ru/models/deepseek/deepseek-v3.2
- https://routerai.ru/models/openai/gpt-4.1-mini
- https://routerai.ru/docs/guides/overview/provider-selection

Prices fluctuate and per-provider pricing can differ. A cheap valid JSON response is more valuable for ACE than costly reasoning or aggressive action. Evaluate **valid response rate, accepted/declined economic decisions, absence and resource effects, latency and measured cost** on matched seeds. Do not declare a model best based on size or a single successful call.

## Historical records

Prior NVIDIA Nemotron Super VL and Ultra experiments used OpenRouter and `OPENROUTER_API_KEY`. Those CI logs and historical reports stay unchanged and **are not evidence of RouterAI-Qwen or RouterAI-Gemma performance**. Provider/runtime independence is preserved by keeping the deterministic engine authoritative and separate from the replaceable API adapter.
