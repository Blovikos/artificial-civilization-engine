# ACE locally adaptive enterprise 90-day scarcity matrix (offline)

## Verified run and controls

GitHub Actions [43108761728](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43108761728) completed successfully on **both Python 3.11 and Python 3.12**, head `1e3f360a187243b8dba517fbc094de85896e6201`. This workflow included all project tests, legacy two-day civilization smokes, existing 30-day two-seed tests, and **three explicit 90-day** locally adaptive executions with seed 77 and ecological regeneration rates 2, 1 and 0 units per source per day. One source per firm, three firms and one local paid buyer per firm.

| 90-day ecological scenario | Actual completed paid work orders | Actual household purchases | Unfulfilled household demand | Extraction skips | Cash audited |
|---|---:|---:|---:|---:|---|
| Normal, rate 2 | 270 | 270 | 0 | 30 | yes |
| Scarcity, rate 1 | 156 | 156 | 114 | 30 | yes |
| Drought, rate 0 | 33 | 33 | 237 | 267 | yes |

Counts are directly from process output for both Python versions and are not estimated or extrapolated. Daily JSON traces and organization cash balances are available as GitHub Actions artifacts `civilization-smoke-py3.11` and `civilization-smoke-py3.12` on that run. The experiment checks global money conservation and each source's finite opening + regeneration - extraction balance, plus company/personal resource conservation with actual production conversions and physical flour consumption **on every day**. An authorized work action and a real payroll transfer are required for counted productive work. Retail purchases debit real personal wage-backed wallets; missing funds are not supplemented.

## Causal interpretation

The environmental difference is exogenous and intentional. In normal conditions the three businesses retain sufficient inputs to continue one daily paid production cycle; under scarcity and drought they run out of local renewable input more often and cannot maintain that cadence. A demand shortfall is therefore reported as a failure of local supply, *not* silently patched with imported goods or minted money. At identical seed and a fixed policy, these are deterministic stress scenarios, not measurements of variation across general agents.

## Scope of agent autonomy

The new `AdaptiveEnterpriseProvider` sees only locally public aggregate demand, own available and reserved output stock, own outstanding offers and own treasury; it proposes price/list operations through the standard validated gateway. The bounded extraction heuristic uses a co-located public source and the company's own local raw-material inventory. Other firms' unpublished stock, individual household balances and distant places remain private. Natural sources regenerate at a configured finite rate; their use remains domain-authorized.

**Not demonstrated:** autonomous resident consumption choices, learned commuting, individual planning, independently discovered mining, negotiated wages, endogenous ecology, fully allocated extraction costs, net profit, or indefinite financial sustainability. Existing deterministic work attendance and demand notices are still scenario-managed. Further development should move household, work and harvesting decisions into normal actor proposals, with repeated multi-seed adverse-shock experiments and actual adaptive crisis recovery.
