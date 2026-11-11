# Enterprise Cash Reconciliation v1

## Purpose
Use actual treasury-account transactions to distinguish company operating cash activity from initial system funding and inter-company lending. This is a mechanical ledger reconciliation, **not** a net-profit statement.

## Classification
Known operating transfers are retail/inter-enterprise sales, operating-expense payments, wage payments, and physical freight escrow/final settlement/refund/carrier payment. These are counted from the actual organization's treasury entries only; a freight escrow payout does not count as a second expense for the original buyer.

Known financing transfers are explicitly audited system funding and inter-enterprise loan disbursements and repayments. Loans include principal and interest in the same flow in the existing prototype; the breakdown is intentionally not invented in this report. Other transaction kinds are kept in `unclassified_net_minor` and counted. No other cash receipts are silently presumed to be sales.

Total `operating_net_minor + financing_net_minor + unclassified_net_minor` must equal the existing `EnterpriseEngine.cash_flow.net_flow_minor` AND the treasury's stored cash balance. A discrepancy is an exception, never a success report.

The report carries cost-basis coverage and direct-material covered-sale gross margin from the separate cost-basis service. The net accounting profit field remains deliberately null: costs of historical endowed stock, wages allocated to production, financing charges, transit costs, depreciation and timing/recognition remain incomplete. Do not infer profits or solvent renewable economies from operating-cash positivity alone.

## Safety
Read-only computations use the existing SQLite store and ledger. No new payment authority, provider private knowledge, API key, or paid model call. Unknown transaction kinds are surfaced without exposing private counterparties to models; this is an internal accounting API, not an automatically published provider context.
