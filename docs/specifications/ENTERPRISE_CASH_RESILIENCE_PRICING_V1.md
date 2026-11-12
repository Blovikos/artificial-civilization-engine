# Own-ledger cash resilience and cautious retail price policy v1

## Scope and economic meaning

ACE already has authoritative enterprise payroll, production cost attribution,
inventory cost reports, separate cash bridge and limited operating contribution.
Neither cash flow nor known inventory COGS constitutes full accounting profit.
This milestone adds **day-close, own-firm cash monitoring** to the finite
renewable wage-to-food world, plus a conservative opt-in local pricing response
to real recent sales and cash pressure.

The trial flag `--adaptive --firm-cash-discipline` keeps the existing physical
production, real worker wages, local buyer balances and property settlements
unchanged. It cannot be combined with an externally injected enterprise
decision provider (that path remains separate and model-independent).

## Ledger-derived close

After each simulated day's last household transaction,
`FirmCashHistory.close` collects only that firm's actual treasury ledger.
It separates cumulative positive retail sale receipts, paid wage outflows,
other operating net, real financing net and unclassified net. Each day's close
reconciles exactly with `enterprise_cash_bridge` and the authoritative
treasury balance. Daily cash change derives from differences between
consecutive *cumulative* close totals, not fictitious accruals. Financing is
never treated as business revenue or sales. Every close is immutable by
(world_id, organization_id, local_day); repeat reads return the original
record, never double count money. The report contains cumulative financial
numbers and explicitly marks `cash_reconciles`.

`cash_pressure` is only a **cash warning**: the treasury is below twice the
actual wages paid since the preceding close (or below 100 minor RUB if no wage
was paid in that interval). It is not a forecasted mandatory payroll bill,
negative capital, a profit number or a legal insolvency determination. Cash
pressure can coexist with real inventory or a solvent firm.

## Conservative price signal

`OwnCashAdaptiveProvider` reads at most two most recent committed closes
of the *same* enterprise. When the previous close reports cash pressure and
the most recent recorded period has zero actual sales, the policy may lower
its own listing/repricing **asking quote** by at most five minor RUB, while
respecting public local demand ceiling and price >= 1. The enterprise can
still decline; inventory ownership, available stock and action validation
stay with `EnterpriseEngine.decide`. There is no forced sale, guaranteed
buyer funds, automatic financing, mandatory price change or fabricated cost
basis. Earlier firm snapshots remain private, and there is no global
market optimizer or disclosure of other firms' treasuries or resident wallets.

## Reproducibility / limitations

The opt-in trial outputs `firm_cash_history` with per-day, per-firm audited
cash closes. No raw LLM prompt is stored, and ordinary research defaults are
unchanged. Automated tests cover multiple real simulated days with finite
food, real wage-backed purchases, conservation and reconciliation; immutable
daily closes; a synthetic prior cash signal affecting only a typed bounded
price proposal; and foreign-world denial.

The milestone does **not** implement accounting net profit, arbitrary
automatic layoffs, cross-organization priority, capital impairment, judicial
bankruptcy, insolvency resolution or debt writeoff. Those require full
liabilities, known opening endowments and explicit legal/contract rules,
rather than re-labeling a cash warning as bankruptcy.

No paid LLM calls are made in PR CI. Both Python 3.11/3.12 fast and full GitHub
Actions suites must finish green before merge.
