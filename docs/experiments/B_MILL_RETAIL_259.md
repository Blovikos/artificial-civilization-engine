# Finite mill output and hunger (#259)

Unrun engineering pair on #258. Hold for owner review and budget. No change to
the original B opening, RC3, economic rules, Biology rates or persisted schema.

## Hypothesis and design

The original B driver lists 6 × 2 opening portions. Its six mills each
consume 10 kg grain to make 8 kg flour. Kilograms cannot enter the B
portion contract and the driver never lists manufactured output.

Both new arms use the proposed portion-mill-v1 fixture (10 kg grain → 8
discrete portions per 100 s order). This is an explicit new recipe assumption
for Economy review, never a conversion of existing stock. Both use the same
opening assets, 50 minor per portion, private single-portion reserve,
four-hour maximum reconsideration interval, eat preference at hunger ≥ 0.55
and signed 300 s purchases and 1800 s consumption. These are engineering
choices. Biology still enforces its own threshold. No extra wages or funding.

* withheld retains all manufactured stock.
* listed adds one manager offer per completed paid batch once the opening
  offer sells out. EnterpriseEngine authorizes this separate, idempotent
  decision after Core commits work. It cannot retroactively complete work.
  No automatic relisting on cancellation. Retry posting is supported. A
  partially executed study must use a fresh output directory for a new run.

The contrast isolates retail availability under this recipe and policy.
Comparing either arm to legacy B would mix several changes. Seed labels
in this fixture do not independently randomize resident behavior.

## Acceptance and limits

After release of the execution hold, use ace-heavy with
`python -m app.experiments.b_mill_retail_v1 --days 30 --seed 77 --source-sha <full-sha> --output <new-dir>`.
Repeat for 90 days, 88, and --fatigued as predeclared. Keep both reports,
pair.json and private databases. Verify checkout separately. Reject missing
certificates, missing days or any unbalanced ledger. Review completed work,
payroll, output, actual paid meals, distribution and last ten days, including
null and adverse effects. Compare listed minus withheld counts at exact
UTC midnight (>0.9, all 12 × days). Individual snapshots are driver
diagnostics cross-checked against certified daily totals. Continuous exposure
is unavailable. No claim about autonomous preferences or general survival.

Even full completion gives at most 12 + 48 portions. At 0.03 hunger/hour
and 0.55 relief, 12 residents generate 8.64 hunger/day before clamping.
The opening stock plus all output can offset at most 33 hunger in total.
Wallet limits tighten access further. No repeat harvest, water or beds.
Next isolate recurring finite extraction, compensated work, renewed orders
and cash circulation before any sustainability claim. No automatic rescue.
