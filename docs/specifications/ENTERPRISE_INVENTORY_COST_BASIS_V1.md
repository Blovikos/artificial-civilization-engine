# Enterprise Inventory Cost Basis v1

## Semantics
A company-owned resource stack optionally records an integer minor-unit historical inventory cost. `None` means **unknown**; it is not free inventory. Existing SQLite JSON without the field migrates transparently to unknown, avoiding a fictional valuation of seeded assets.

When an organization pays for local procurement through the authoritative sale ledger, its received inventory is recorded at the actual transaction amount. On a partial disposition, integer floor allocation attributes a proportional amount to the departed goods and the residual stack retains the remainder. Full disposition releases the full remaining cost. This guarantees no cost is minted or lost by rounding.

Labor-gated production consumes the reserved inputs in its existing authoritative transaction. When every consumed input has a known cost, the produced stack inherits the sum of allocated direct-material costs. If any input is uncosted, the output remains unknown. This is **direct material cost only**: labor, depreciation, freight, interest, expenses and overhead are not silently estimated. Provisioning of initial stock remains uncosted unless backed by an actual purchase.

Each enterprise purchase persists the seller's allocated inventory cost on the immutable purchase record. `EnterpriseEngine.inventory_cost_report` reports total revenue, revenue with known inventory cost, cumulative known direct-material COGS, unknown-cost sale count, and the covered-sales gross margin. Gross margin is not cash flow, profit, or return on invested capital. `cash_flow` continues to reflect actual ledger payments independently.

## Invariants
- All allocation and sale/production mutations use existing SQLite IMMEDIATE transactions.
- Purchase idempotency returns the original valuation without moving stock or cash again.
- Unknown cost never becomes zero merely due to an old JSON snapshot.
- Partial and full disposition preserve total known historical cost exactly.
- Unrelated organizations do not receive another company's private costing.
- No model provider is required or given authority to set valuation.

## Deferred
Cost attribution for wage-producing labor, real transport, credit/interest, carrying inventory, depreciation, free endowments, and inter-enterprise freight remains open. A rigorous profit-and-loss statement needs those cost categories and explicit opening capital accounting. No paid model experiment is enabled by this stage.

## CI boundary
This change is tested through the main-targeted pull-request workflow on both Python 3.11 and Python 3.12. A queued run is not evidence of a passing implementation; merging remains blocked until both matrix jobs have completed successfully.
