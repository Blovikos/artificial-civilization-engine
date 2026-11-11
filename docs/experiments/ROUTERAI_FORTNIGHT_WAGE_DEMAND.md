# Fortnight demand experiment: Qwen3 vs Gemma 4 in a wage-funded local market

## Scope

A 14-day paired ACE economy experiment starts both models from a **byte-identical SQLite initial world**. It has 12 inhabitants, three enterprises, three real settlements and three co-located, consent-based workers hired via the existing labor system. Grain and ore are **explicitly endowed**, not spontaneously created. At most 10 paid production batches per resource transform two input units into one flour or ingot unit, paid with real treasury funds. Wage-earners post **public, location-scoped, anonymous** demand for up to one flour unit daily (north village, maximum 125 minor RUB) and one ingot unit daily (central settlement, maximum 140 minor RUB). Workers must earn wages before purchasing goods; the trial does not create artificial consumer buying power or overdrafts.

The intent notices represent **explicit experimental shopping interests**. They are not a generated consumer need or a model of individual cognition; purchases are recorded as locally owned personal inventory. The flour and ingots are NOT physically consumed or converted to higher-value downstream goods in this stage, and no long-run independent demand system has been built.

Two **firm managers** receive their enterprise's own records and a summary of publicly announced local demand — product, maximum price and desired daily units — **never buyer identity, savings, memories, unrelated localities or unseen inventory**. Each manager gets one chance each virtual day to propose a market action. The only authorized changes occur through the real `EnterpriseEngine.decide`, with valid listings, purchase expenses and liquidity assessments checked transactionally. Household demand is fulfilled through `EnterpriseEngine.purchase`: stock changes owner and balanced ledger payments move wages back into company treasuries.

## Paired evaluation

- Qwen3 30B A3B Instruct 2507 and Gemma 4 31B IT start from **one shared initial SQLite database**, copied before any model decision.
- Each model receives at most **28 attempted paid decisions** (14 virtual days × 2 managers), 1,024 output tokens per request, and 70,000 provider-reported tokens for the whole model run; reasoning and automatic repair are off. Quota exhaustion is explicitly classified rather than attributed to low reasoning ability.
- Unlike the previous five-case benchmark, worlds are **only paired at initial state**. After day 1, they can legitimately diverge in prices, inventory reservation, sold goods and available money. The model decisions are not identical-context after divergence. This is an economic outcome experiment, not a controlled prompt-inference comparison.
- Every day executes real payroll-validated production opportunities and real locally funded purchases, counts completed work, failed demand, revenue, accepted management actions, firm-level balance and real goods moving into private inventory.
- Independent checks verify per-transaction ledger balance and overall money conservation plus **per-resource stock conservation across both personal and organization stocks**, adjusted for authorized recipe transformations.
- The cash contribution metric is `sales - procurement - payroll - operating costs`, but **this is not net accounting profit**: starter raw material is endowed without an acquisition cost basis, there is no depreciation, taxes, market clearing, final demand or guaranteed finished-goods valuation.

## Execution and cost controls

The exact-path one-shot workflow `.github/workflows/routerai-fortnight-demand.yml` is enabled only while the user-authorized first paid trial is executed; thereafter its push event must be removed, leaving manual dispatch only. The GitHub secret `ROUTERAI_API_KEY` is required. PR and ordinary main commits must run only offline Python 3.11/3.12 tests. No plaintext input, API response, credentials, reasoning or SQLite snapshots are uploaded. The workflow uploads only sanitized outcomes in `fortnight-report.json`.

A 28-attempt limit is per model, **not** a guaranteed currency expenditure ceiling, because provider usage/cost are observed only after each request. Requests cannot be freely retried after error in the trial. The provider's call cap applies even to failed API requests.

The study answers a narrow but important question: **does a model's repeated marketing policy produce actual wage-funded local sales and preserve an organization's working capital across 14 days?** It does not establish survival of an autonomous population or globally optimal profitability.

## Historical context

- [Successful RouterAI Qwen smoke](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43085917987).
- [Seven-day capped Qwen vs deterministic](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43086733538).
- [Five matched-decision cases, Qwen vs Gemma](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43089676740).

Only the present follow-up demonstrates repeated real sales opportunities and wage-funded demand with two policy-driven sellers. Final outcomes must be verified on the live workflow before claims about the relative performance of the models.
