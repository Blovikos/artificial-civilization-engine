# Enterprise Credit, Scheduled Obligations & Rule-Based Strategy v1

## Scope
This stage connects explicitly authorized inter-enterprise financing to the existing double-entry ledger and world clock, and ships a transparent deterministic operating policy compatible with the replaceable enterprise decision provider.

## Credit lifecycle
- An authorized manager of an active lender organization proposes a fixed-principal, fixed-total-repayment loan with bounded installments, exact due dates, and an acceptance deadline. The named borrower organization is a distinct active participant in the same world and currency.
- The borrower independently accepts. On acceptance, a **real ledger transfer** debits the lender treasury and credits the borrower treasury; no money is minted or borrowed from a system overdraft.
- The borrowed capital becomes borrower-owned cash, while an independently persisted loan contract records the full obligation. A signed ledger entry is not confused with an inventory transfer.
- Installments are explicit positive whole amounts in minor currency units. The final installment pays the remaining balance. Due times derive from a virtual first-due timestamp and interval; no wall-clock timers.
- The optional world scheduler services due installments using the authoritative virtual time. Each repayment debits the borrower and credits the lender inside the same transaction as contract progress and event logging. Re-running the scheduler cannot pay an installment twice.
- If the borrower lacks sufficient cash when an installment becomes due, the loan is marked **defaulted** with outstanding debt preserved, rather than fabricating an overdraft. An authorized borrower manager may later resume voluntary installments. A fully repaid loan becomes terminal.
- Unaccepted loan offers expire; an unaffordable lender cannot activate its offer. Loan proposal keys replay exactly or reject altered terms.

## Policy-based enterprise strategy
- `RuleBasedEnterpriseProvider` implements the same interface as any model-backed `EnterpriseDecisionProvider`. It only reads `EnterpriseRequest`: local public offers, bounded organization inventory, treasury balance, and current facilities.
- Per-organization `StrategyPolicy` can define inventory targets, maximum quantity, prices for surplus listings and protected cash reserves. The policy first considers affordable local inputs priced by publicly visible offers, then offers excess inventory.
- All decisions still go through `EnterpriseEngine.decide` and its authoritative purchase/listing validation. A provider never mutates SQL or receives unrelated inhabitants' private beliefs or memories.
- This strategy intentionally does **not** optimize global supply chains or guarantee solvency, profits or sustainability. Recipes, target quantities and price limits are scenario policy choices.

## Invariants and limitations
- Only matching-world, matching-currency organization treasuries exchange principal and installments.
- No unbacked money creation, negative character/organization balances, payment replay duplication, private cognition leakage, or unscheduled debt cancellation.
- Interest is an explicit fixed premium in the total due, not a continuously compounding rate.
- Missed payments currently set a simple financial default flag on the loan; they do not automatically seize assets, change organization status, or trigger courts/bankruptcy. Multi-creditor priority, collateral and negotiations remain future work.
- Current scheduler pays at most one installment per loan per cycle; overdue-but-solvent catch-up requires subsequent cycles.
- The full 90-virtual-day civilization experiment remains a **separate executable harness**, not a completed simulation; the protocol is in `docs/experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md`.
