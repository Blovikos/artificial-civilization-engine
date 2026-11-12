# Contractual enterprise default, private exposure and consensual workout v1

## Scope

ACE already creates prefunded enterprise loans, moves principal via the existing
double-entry ledger, schedules installments by virtual world time and records
actual missed-payment defaults. This stage connects that *committed default*
to bounded operational consequences, while retaining a feasible route back to
normal activity through genuine sales and actual repayments.

**A loan default is not legal bankruptcy.** Neither a cash-pressure warning nor
a negative/unknown accounting contribution triggers the controls here. Only
an authoritative loan record whose status is `defaulted` and whose remaining
contractual obligation is positive does.

## Borrower-private exposure

`own_debt_exposure(connection, world_id, organization_id, at)` reads only
loan contracts naming the given business as borrower. It reports the number
of active and defaulted obligations, remaining total agreed debt,
defaulted remaining debt, and the next currently due installment from active
contracts. Loan offers and fully repaid contracts are excluded. This is not
lender cash, another firm's liabilities or a balance sheet.

The output in `EnterpriseRequest.own_debt_exposure` contains only bounded
aggregate borrower fields, never lender treasury balances or hidden third-party
information. This preserves the partial-knowledge manager contract for
rule-based and optional model providers. Local managers can continue listing
and selling owned goods to earn money while indebted.

## Executable consequences

If the borrower has any defaulted loan with an unpaid balance:

- A fresh loan proposal naming that firm as borrower is rejected before
  writing a loan offer. An old identical proposal can still be replayed by
  its idempotency key without writing a second contract.
- Activation of an already offered new loan is rejected inside the same
  transaction, even if the offer predates the default. Previously accepted
  loan disbursements are not repeated.
- **New discretionary company purchases** through
  `EnterpriseEngine.purchase(... buyer_organization_id=...)` are blocked
  inside the real purchase transaction before stock or money moves.
  An exact replay of an earlier completed purchase returns its original
  receipt before evaluating current restrictions.
- A customer's personal purchase, company sales of already owned stock,
  payroll settlement and consensual installment repayment are unaffected.
  A borrower can earn actual revenue and voluntarily repay. Upon full
  contractual repayment and status `repaid`, restrictions cease without
  an invented transfer, asset seizure or automatic debt forgiveness.

`RuleBasedEnterpriseProvider` and
`summarize_local_opportunities` avoid suggesting procurement when their
own borrower-specific request says it is frozen. The authoritative market
still enforces the rule independently of providers (including LLMs).

## Audits and limitations

Tests use a real funded lender, actual physical commodity transfers, explicit
cash operating expense, virtual-time default and subsequent third-party sale
receipts. They verify default restrictions and atomic non-mutation, idempotent
prior trades, active/defaulted obligation isolation, partial repayment still
restricting spending, and full restoration after genuine installments.
Neither external credit nor household money is invented in the workout.

This is a narrow, conservative default-management policy, not legal
restructuring, creditor enforcement, bankruptcy law, collateral, auctions,
debt writeoff, cross-creditor priority or liquidation. Future work must
address those mechanisms separately with explicit legal state and evidence.

No paid LLM calls run in CI. The whole Python 3.11 and 3.12 fast/full matrix
on the dedicated two-VPS GitHub Actions configuration must pass before merge.
