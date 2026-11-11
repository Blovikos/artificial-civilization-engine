# Direct Labor Capitalization & Limited Operating Contribution v1

## Authoritative accounting boundaries
Completed organization production orders now record a cost-close journal in SQLite. It contains exact material cost removed from input stacks and exact **already-paid** payroll attributed to the order. Both are stored in the same transaction as production completion. The final work's wage is provided by the authoritative work recorder, because its attribution row is inserted after the production service returns within that same transaction.

Existing productive work attribution must cover every labor contribution to the order to mark labor cost as known; manually submitted contributions remain **unknown** rather than silently free. An order's output stack carries the sum of direct material and attributed paid labor cost only if BOTH are known. No fractional currency; resale uses the existing integer remaining-cost allocation and purchase idempotency. Historical orders created before this implementation do not acquire fictional closing valuations.

The read-only `production_cost_closures` report lists known/unknown material and wage valuation separately. `enterprise_operating_contribution` reports realized local sale proceeds, historically costed inventory, cash operating expenses and other (nonproduction) paid wages, without charging productive wages both in COGS and again as a period expense. It reports null if any sale has unknown cost. Importantly, it is a **restricted operating contribution**, never full net accounting profit.

## Deferred profit categories and correctness caveats
The report explicitly excludes freight cost recognition, disbursement-vs-interest split for enterprise credit, depreciation, taxation, historical opening valuation and unpriced work. An order can have wages attributed but no known inventory value when raw materials were endowed. Production capitalizes actual paid amounts, not hypothetical wage accrual. Mid-period financial results need inventory/WIP roll-forward and robust time-based accrual beyond this all-time report. No external model sees this internal accounting report automatically.

All money continues to originate in audited account transfers; authoritative engine approves each sale and production action. No new LLM provider calls, scripts granting resources, or economic outcome constraints are introduced.
