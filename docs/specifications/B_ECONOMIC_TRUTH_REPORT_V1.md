# B economic truth report v1 — Economist #226

**Owner:** Economist. **Status:** staged engineering contract, **HOLD / NO-RUN**.
**Base:** `main@a83c80edb7b8aa2936ecfada847281fabd6aebb2`.
**Core dependency:** #231; staged B30 physical witness #229 (`core.b_physical_time_coverage.v1`).
**Research:** #227 / draft PR #230; **Biology:** #225 (physical-body semantics pending).
**JSON Schema:** [B_ECONOMIC_TRUTH_REPORT_V1.schema.json](B_ECONOMIC_TRUTH_REPORT_V1.schema.json).
**Producer:** `app.experiments.b_economic_truth_report_v1.certify_b_economic_report_v1`.
No new heavy runs, changes to economic laws, grants, wages, prices, recipes, source
regeneration, physical rates, scheduler or scenarios.

## 1. Observation is not authority

Only `SQLiteStore` **SELECTs** are used. The outer audit connection has
`PRAGMA query_only=ON` and a stable read transaction. A separate trusted Core
observer must issue the full 12-body UTC coverage certificate. There is **no**
public `coverage=` argument: neither an arbitrary JSON document, daily counter,
human signature nor downstream reporter can certify physics. The internal
`_assemble` function is a unit-test seam only. Core #229 is staged outside
`main`; until integrated, the public API **raises**
`BEconomicReportUnverified`. A B90 call is accepted **only** with Core #231/PR #232's signed
90-day horizon and the same trusted 12-body physical-time verifier; until
integration, it fails closed.

A completed report is **engineering evidence, not a science-freeze acceptance**.
The supplied `source_sha` is a required 40-hex source **claim**, not a trusted
repository introspection. Its authenticity must be checked by the runner/CI
against exact checkout and stored raw artifact hash. A report digest is
SHA-256 of canonical, sorted JSON before the digest key is attached; it is a
reproducibility fingerprint, not a cryptographic proof of SQLite immutability.

Input scenario must explicitly include `family=B`, `version=livelihood_b_v1`,
`seed` (integer), `initial_condition=rested|fatigued`, and `days=30|90`.
Never use it to reclassify existing legacy 3-firm or RC3 worlds. Enrollment,
Core writer, physical evidence contract, persisted world head, exact `D*86400`
seconds *per original resident*, 12 unbroken UTC day checkpoints and 12
persisted resident bodies per checkpoint are required. A missing/duplicate/day
gap, wrong actor/world, partial cohort, future/deleted receipt or mismatching
clock raises and yields **no certified JSON output**.

**Protocol timestamps:** nominal B30 enrollment `2035-01-01T00:00:00+00:00`,
B30 end `2035-01-31T00:00:00+00:00` (2,592,000 seconds);
proposed B90 end `2035-04-01T00:00:00+00:00`
(7,776,000 seconds). Future Core #231 must sign actual B90 semantics.
The 12×30=360 / 12×90=1,080 denominators refer solely to **day-end body
snapshots**, not continuous severe-hunger seconds. `hunger > 0.9` is measured
at committed UTC day-end only. Continuous exposure remains null.

## 2. Independent economic joins

- **Cash/initial capital:** require all `economic_accounts` SQL/JSON identities,
  all transactions, two authentic balanced ledger entries per transfer, account
  balance = **entire world account ledger** and absence of other-world postings.
  System-to-organization disbursements before start are *opening funding*, never
  operating sales or profit. Count genuine `enterprise_sale` receipts as sales
  and gross non-system debits as *gross debits* (not profit). Money remains integer
  minor units with separate currencies; undisclosed cost basis => `profit_minor:
  null`.
- **Work:** completed signed Core `work` action with terminal owner receipt,
  positive real elapsed seconds, matching `WorkRecord` and settled
  `wage_payment` ledger. Production-labor seconds additionally require matching
  `OrganizationLaborContribution` and `production_payroll_attributions`.
  Intention, open contract, proposed schedule or missing payroll are **not work**.
- **Extraction:** signed B `harvest` action, material
  `RenewableHarvest`, paid service `HarvestServicePayment`, wage transaction
  and `economy_b_harvest_receipts_v1` must match. Finite source remaining
  quantity is independently checked against explicit opening quantity + actual
  regeneration receipts − harvest receipts. Regeneration is **ecological
  supply**, not firm ownership or money.
- **Manufacturing:** count only `OrganizationProductionOrder` completed with
  persisted `organization_production_costs.output_stack_id`. Never count an
  uncompleted order as output. The current code does **not** persist complete
  immutable per-input consumption receipts after its reservations are deleted,
  so `consumed_input_units=null` and
  `production_input_consumption_status=unverified_without_immutable_input_receipts`.
  `material_cost_minor=null` is unknown cost, never zero.
- **Offers:** verify persisted `EnterpriseOffer` records and their *current*
  status and value; historical availability/denial intervals are **unverified**
  without immutable offer-history receipts. Do not infer every buyer saw the
  offer or that a currently canceled/repriced listing was never available.
- **Purchase:** must join original accepted 300-second B intent, completed Core
  `buy`, immutable `economy_b_purchase_receipts_v1`,
  `EnterprisePurchase`, seller organization, original offer, real character
  debit and organization credit, and unique received `ResourceStack` identity.
  Forging `purchase_json.received_stack_id` does not change the original
  B purchase receipt or make unpaid stock edible.
- **Eating:** requires a *separate* completed `eat` action, genuine
  `economy_b_eat_debits_v1`, original paid purchase/stack, plus matching
  `core_activity_livelihood_receipts_v1.biology` with actual body relief.
  Exact before/after stock quantities must reconcile with unconsumed personal
  flour at the checkpoint. A paid purchase is **not** food consumed.
  No automatic hunger relief is computed by the observer.

The report contains per-UTC-day real work/payouts, harvested units, output,
purchases, remaining personally owned food, genuine eaten portions, snapshots
above `>0.9`, zero **economic** action days, last paid work day, last economic
day, the last-ten-day window, proof receipt IDs, provenance and totals.
`no_completed_economic_activity` never means no sleep, drink, refusal,
decision, fatigue, or state change. Partial snapshots are invalid, not zeros.

## 3. Known integration limitations and gate

1. #229 covers only <=30-day signed B. The **public B30 export remains blocked
   on owner main** until its Core witness is integrated and aligned with exact
   B livelihood scenario start. The current narrow Core test fixture starts at
   06:00 UTC, not a prospectively signed 00:00 D30 experiment. Some internal
   tests use a fabricated **unit-only** midnight witness to exercise SQL joins:
   **never** publish its denominator or interpret it as Core/Biology evidence.
2. B90 requires #231/PR #232 signed horizon enrollment, durable
   writer/carries/clock, and all-body checkpoint chain. Only a trusted
   `livelihood_b_horizon_90_v1` with real 90-day Core certificate is accepted.
   On current `main`, both public horizons fail closed. No change to
   `V3_END_UTC`.
3. Historical offers and exact physically consumed recipe input quantities
   currently have *unknown provenance*; these fields are marked unverified/null,
   not silently derived from mutable listings or recipes. The observer does not
   backfill.
4. Independent QA #228 must adversarially verify cross-world account/source
   contamination, duplicate paid-stock identity, forged Biology completion,
   missing physical day, corrupted mutable SQL/JSON, stale/restarted receipts,
   and no SQLite writes. The signed Biology #225 body/time equivalence and
   Research #227 cutoff/initial-state/denominator signoff remain gates.
5. Only after owner+Core+Biology+Research+QA agreement and **completed 4/4
   Python 3.11/3.12 CI on the exact integrated source SHA** may Lead authorize
   bounded rested/fatigued B30/B90 heavy diagnostics. No auto-launch.
   Historic seed77 outputs, source ZIP and RC3 data remain immutable/unpooled.

**Contract change:** additive observer/schema only. No second clock, worker
authorization, ledger transaction, inventory write or schema migration.
