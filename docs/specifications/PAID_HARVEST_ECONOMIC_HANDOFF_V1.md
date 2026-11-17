# Paid finite-source harvest: economic contract and handoff v1 (Issue #98)

**Status: PARTIAL IMPLEMENTATION / AUTHORITY HANDOFF PROPOSED, NOT APPROVED.**
Base: `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64` (2026-11-17).
Owners: Economist #98; pending Core #95 / PR #102, Biology #97, Research #96 /
PR #101, independent QA #99 and Lead Architect #93.
This document is a proposal to those owners, **not** a new harvest API, signed
labor agreement, claim of completed paid extraction, or authorization to alter
physiology or Core persistence.

## 1. Current authority and receipts

- `RenewableResourceEngine.harvest` in main is a finite-source, co-located,
  **manager-only**, instant and unpaid resource transfer. It creates source,
  organization-inventory and event receipts, but no wage, body charge or
  `action_result`. Historic `IndividualHarvestScheduler` records the
  manager's private refusal/choice, not a paid work receipt. It must not be
  reinterpreted as accepted `harvest_renewable`.
- Production already requires an organization-owned input reservation, a
  completed `work` action, `record_work_in_transaction` with an active
  `EmploymentContract` and real treasury funds, and material output under
  the authoritative step. The worker's recorded shift is not a harvest shift.
- `EnterpriseEngine.post_offer/purchase` reserves owned local inventory and
  settles buyer money against physical purchased stock. `eat_owned_flour`
  requires an owned, paid local flour stack, charges shared virtual time and
  consumes the original paid provenance. A posted offer, a budgeted purchase
  intention and a consumed meal are different measures.
- Seeded grain and harvested grain have `inventory_cost_minor=None` until a
  verified cost basis exists. Direct-material-only COGS and known-covered sale
  margin are not operating cash, and neither is profit.

## 2. Proposed authority boundary (needs owner decision)

`TimedHarvestRequest` from PR #102 contains only
`source_id, organization_id, facility_id, local_day, quantity`; the actor and
world are in the enclosing `ActionProposal`. A resident never controls
duration, own pay, account IDs, body costs, crediting stock, or economic
authority via proposal parameters. A trusted, actor-specific opportunity may
expose the *offered* fee, source type, own contract, own locality, own hunger /
energy, and local publicly perceptible natural stock. It must not expose a
manager's other employees' wallets/plans, global prices, hidden stock or foreign
firm's cost basis.

**Employer / manager / harvester must be distinct concepts.** The company owns
harvested grain; the founder or active manager can establish organizational
procurement/harvest policy, but this office does not prove the officeholder
personally performed harvesting. A worker harvesting for the company must
have a live organization/workplace authorization, local source and body
capacity, and an independently accepted service/shift agreement. A manager
may personally volunteer to harvest, but manager status **alone is not a wage
contract**. For a manager's own harvest fee, owner/Lead Architect must
approve an auditable non-self-issued service authorization or explicit valid
contract. Do not silently repurpose a production contract, treat a founder's
signature as worker consent or use management powers to pay anyone without
a verified receipt. Current instant manager-only authorization must remain
available unchanged for historical controls.

**Open approval question for #95/#97/#93:** the trusted domain adapter needs
to check worker organization membership and valid harvest job authority (or
a separately authorized manager-service agreement), not only the current
`OrganizationEngine._manager` rule. Is accepted co-located *nonmanager* labor
allowed? Is a manager eligible for compensation by an explicitly approved
agreement, or must a different worker be selected? Freeze this rule **before**
activating P1 or any experiment; the current Core typed payload does not
carry contract IDs, so the agreement must be resolved from trusted persisted
world/organization/actor state, never invented from an LLM argument.

## 3. In-transaction settlement contract, after #97 signoff

The single author of the authoritative state is Core's existing
`SimulationEngine.step` → `SQLiteStore.commit_step` transaction. The Bio
domain adapter owns finite source debit, biological eligibility and energy
costs using the Core-injected `TimedHarvestAuthority`; the Economist supplies
a pure-in-connection compensation check/settlement **called from that same
domain settlement**. It must never open its own connection, commit or
advance the clock. No separate post-harvest `Economy._transfer` call.

1. On a *separate* voluntary acceptance by the real harvester, check firm,
   facility, source, world/day/location, inventory destination, member
   employment authority, terms, actor body and available finite source.
   `authorize` is non-mutating; a declined/refused/unpayable opportunity
   creates zero extraction and zero pay. In P1, check the firm's actual
   treasury for an exactly **20 minor RUB** contractual payment; no overdraft.
   P0 supports a **separately consented** zero-fee opportunity if approved,
   with no fabricated paid receipt.
2. Core computes the trusted time interval; Research #101 proposes
   3,600 seconds and a Biology-confirmed 0.10 incremental actor energy cost
   for T1. Neither number may be set by a model or "fixed" by Economist.
   The feasibility and physical fee rules must be approved or the study
   is explicitly BLOCKED before running.
3. Inside the *same* `BEGIN IMMEDIATE`, recheck *all* authority and treasury
   conditions against the current DB state. Debit exactly the physical
   `renewable_sources` units, create exactly one
   `organization_resources` stack **owned by the recipient organization**
   with `inventory_cost_minor=None` until complete cost rules are agreed,
   write one unique `renewable_harvests` receipt and
   `natural_resource.harvested` event bound to the action ID.
4. P1, and **only P1**, then posts a debit from that organization's real
   treasury and a credit to that harvester's verified same-world personal
   account, with two signed ledger entries summing to zero; persist a
   paid-harvest receipt bound to `action_id`, `harvest_id`, org, worker,
   agreement and ledger `transaction_id`. Match identity and amount.
   Use a unique guard on `action_id` **and** on `harvest_id`, with immutable
   replay fingerprints. A wage cannot be paid for a refusal, another firm's
   harvest, the same harvest with a new action ID, or a mere proposal.
   Reusing a production `WorkRecord` / accrual mechanism is permissible
   only if its hourly rate and actual 3,600-second duration exactly match
   the agreed harvest fee, the contract genuinely authorizes harvesting,
   and the source action and payroll bind to the same commit. Otherwise use
   a narrowly scoped, owner-approved service-pay receipt.
5. Core persists the accepted step, *all affected bodies and world clock*,
   material/event/ledger/pay receipts and replay identity together. Any
   failed debit, cross-world account, stale snapshot, partial inventory
   allocation, payroll collision, duplicate source/day or event fault must
   roll back money, physical stock, action result, body and clock. After
   restart, the same accepted/rejected ID has no incremental effects;
   changed parameters fail closed.

The paid-harvest wage is an **expense paid in cash**, not revenue for the
firm. The received organization's raw grain is still not evidence that
`20 minor` is the full attributable inventory cost: biological work,
material costing, historical seeded stock, freight, interest, manager service,
and timing are incomplete. Until a full cost-allocation contract exists,
never write zero for unknown full cost or report a derived net profit.

## 4. Implemented pre-integration H6/H12 economic fixture

`renewable_trial(..., study_food_invites=6|12)` is opt-in and preserves the
default three-firm scenario. It creates **six** real co-located flour firms
with one distinct manager and worker each (12 workers/managers total), six
finite grain sources, six real 2,500-minor audited treasury endowments,
20 initial grain per firm, six initial source units (capacity 12), and an
**audited 100-minor opening transfer from each person's own firm's treasury**
to all twelve personal wallets. No currency is minted by the wallet transfers.
No public food is provisioned. Its dense recipe remains the existing
6 grain → 2 flour; six genuine production shifts are a *maximum*, not
guaranteed supply.

H6 offers private local paid-food choices only to the first two employed
residents at each town (first three firms); H12 offers them to all twelve.
All twelve still have real contracts, wallets, body/clock progression, and
may decline work or local food. Refusal, stockout, insufficient income,
seller decision, and zero sales are valid outcomes. The observer counts
actual paid meal receipts and all twelve persisted bodies, never assuming
everyone bought food. `study_food_invites` requires a dense/finite,
capital-funded, no-public-rations scenario. Source regeneration is either
existing 6/day or explicit zero/day negative control. All five other study
factors are unchanged by the invitation switch.

**Critical limitation:** this fixture still uses historical **instant,
unpaid manager harvesting**, not the timed Core/Bio adapter; it is NOT a
preregistered A0–A5 study arm or a substitute for 96 valid experimental
worlds. The current daily loop is not verified to stop at the exact 30-day
virtual UTC boundary. Do not publish 2-day smoke-test metrics as a
preregistered causal result. Subsequent owners must also freeze actor
decision policy, exact 30-day chronology, restart/replay checkpoints,
optional paid harvest cases and all seed/stratum initial fingerprints.

## 5. Required adversarial acceptance before complete integration

- **Identity/consent:** wrong world/org/facility/source/day/location, inactive
  manager, nonmember worker, no explicit harvest agreement, expired contract,
  refusal, body unable, and attempted self-authorization all fail closed;
  no other resident's private data enters a provider request.
- **Ledger:** zero/19 minor treasury, wrong wallet owner/currency, duplicate
  action/pay/harvest ID, 20-minor verified payment exactly once, P0 zero pay,
  unpaid attempted P1 not labeled paid, no implicit overdraft; every
  `EconomicTransaction` has two reconciled entries.
- **Materials:** zero/overdrawn grain, alternate organization, duplicate
  source/org/day, competing production reservations/listings/purchases,
  same stock listed twice, production without real material/work and paid
  meal without real receipt; source opening + regeneration − harvest = close.
- **Crash/replay:** partial material write, failure after debit before credit,
  after payroll before result/event, during snapshot storage, replay
  accepted/rejected/changed parameters, restart, old source snapshot missing
  opening provenance, and redo after committed-but-unobserved action.
- **Study:** 12 distinct body/worker accounts, six firms and sources, stable
  15,000 non-system initial capital, H6 vs H12 changes *invitations only*,
  per-resident hunger and meal coverage, 30 actual virtual days, all six
  arms × 8 frozen seeds × 2 body states, zero claims of equilibrium.

**CI handoff:** each final code SHA requires completed focused and full
pytest on Python 3.11/3.12; a queued/cancelled/failed run, green old SHA,
or docs-only skip is not sufficient. The preregistered offline #101
artifact is required only after interfaces and fixture have been approved.
QA #99 must independently attack all four rollback boundaries. Do not merge
this partial implementation as a completed paid-harvest chain.


## 7. Opt-in integrated implementation on Economist #98 branch (NOT merged)

This section supersedes the *implementation status* of the earlier handoff,
not Biology/Research signoff. This integration branch is **stacked on Biology
#106 → Core #102**, and includes the H6/H12 preparatory fixture from #105.
Its code is proposed for cross-domain review, **not** a new unconditional
right for employees to take any firm's resources.

- `HarvestCompensationEngine.offer` checks a genuine company manager, active
  nonmanager worker membership, a separate accepted production employment
  contract tying that worker, manager, organization, facility, treasury and
  currency together. The offer binds one finite source, one workplace and
  exactly 0 (voluntary unpaid) or 20 minor RUB (service pay). A manager
  cannot be both issuer and beneficiary, and office alone is not wage work.
- `HarvestCompensationEngine.accept` records independent worker acceptance.
  Neither the production job nor a public local resource is automatically
  consent to extra harvest labor. `VoluntaryPaidHarvestScheduler` takes
  manager and worker decisions separately through their own local-only
  `HarvestOpportunity` inputs; either may refuse. A worker must independently
  accept each proposed extraction action through the ordinary trusted
  `harvest_renewable` gateway. The typed payload has NO fee/account ID.
- The existing Bio authority accepts the worker only if the trusted
  economic service independently verifies the accepted agreement,
  ACTIVE organization/membership/contract, local actor and facility,
  source/day, and actual payable treasury. Manager-only **unpaid**
  time-bearing and old instantaneous manager routes remain unchanged.
- Biology's canonical finite source→organizational inventory transfer accepts
  an **opt-in trusted employee validation callback** only during the timed
  Core transaction. The company owns the resulting source stack; a worker's
  personal wallet receives *money*, not free grain. Stock
  `inventory_cost_minor=None` remains **unknown**, even when the worker
  received a 20-minor payment (full attribution is not yet implemented).
- After a unique real `renewable_harvests` receipt + correlated
  `natural_resource.harvested` event, an in-connection service writes one
  `harvest_service_payments_v1` receipt keyed by **both** Core action ID and
  actual material harvest ID. P1 writes exactly two signed ledger entries
  (treasury -20, worker +20) and a matching `wage_payment` transaction with
  a unique replay key. P0 writes a zero-fee service receipt **without**
  fictitious money or wage event. If any check or write fails, Core's original
  `BEGIN IMMEDIATE` rolls back grain, stock, bodies, clock, events, pay,
  action and replay IDs together. There is no second world clock/commit.
- The opt-in `renewable_trial(study_food_invites=6|12,
  timed_harvest_fee_minor=0|20,harvest_reserve_batches=4)` routes
  local-only manager and worker choices, real timed physical harvest, six
  existing workshops, committed production wage, owned flour offers,
  local household purchases and timed paid flour eating. All 12 residents
  keep their own jobs, bodies and cash accounts regardless of H6/H12
  invitations. Observed outcomes distinguish accepted attempts, real
  payment, production output, purchases and actual consumption.

**Non-claims / owner decisions required before protocol execution:**

1. Biology owns physical feasibility. The engineering fixture currently
   supplies explicit initial body composition plus `grain|units` 600
   seconds/unit, 0.5 intensity, 3600-second max duration, and Bio's
   documented safety gates. These are *declared scenario assumptions*,
   not calibrated human physics and NOT Research #101's fixed
   3600-second/0.10-energy per-action treatment. Core must approve the
   optional employee validator; Biology must review the callback's
   source/organization/actor/facility signature and physical policy.
2. Research #101 remains immutable: no 96-world A0–A5 outcomes may
   be collected or presented until Research and Biology approve a
   prospective amendment or a contract meeting the frozen physical
   parameters, precise UTC horizon, and initial profile. This scenario
   reports `engineering_only_pending_biology_research_protocol_signoff`.
   It is not a confirmatory experiment, even if cash and material balance.
3. QA #99 and Lead Architect #93 must accept independent negative tests,
   full exact-head Python 3.11/3.12 pytest CI, appropriate offline
   regression, cross-domain rights and restart/rollback before merge.
   Neither `defaulted` nor a zero known-material-cost figure implies
   bankruptcy or profit; no viability/equilibrium claim is made.

## QA #111 P2: economic linkage and fail-closed historical receipts (2026-11-17)

This is a **draft** engineering amendment to Economist #98, stacked on the
author-owned Biology #106 receipt-index fix at `cd2fe6a` and Core #102
`63195823`. Biology owns the canonical physical
`_verified_harvest_receipts`: every material receipt's stored
`harvest_id/source_id/organization_id/day` must agree with immutable JSON;
the check applies to instant manager extraction, timed preflight, locked settle,
and source audit. Economist **does not** redefine finite-source physics.

The separately accepted paid **or zero-fee worker service** validates prior
service receipts for *all workers* on the same company/source before a new
action: `action_id`, `harvest_id`, `agreement_id`, world, employer, worker,
SQL/JSON harvest identity and any signed double-entry wage journal must agree.
A forged index day does not reopen the previous same-firm/day economic claim.
Settlement rechecks real owned-stack row/JSON, source type, quantity, location,
company, material action and `natural_resource.harvested` event before any
payroll receipt can be accepted. The same Core `BEGIN IMMEDIATE` rolls back
wages, source, stack, event, action result, clock and population on failure.

New service JSON receipts carry additive
`employment_contract_id`, `employer_account_id`,
`worker_account_id`, `currency`, `harvest_event_id`,
`debit_entry_id` and `credit_entry_id`. Older v1 receipt JSON remains
parseable with unknown optional fields; missing accounting history is **not**
silently reconstructed. For P1 exactly two real signed entries (-20/+20) bind
one transaction; for P0 no transaction or entries are created. The fee remains
a **scenario treatment**, not a universal wage law. The manager cannot
authorize their own paid service. No new cash/source issuance, alternate
clock, or guaranteed production/retail sale is introduced.

Remaining hard gates: independent QA #99 rerun of unweakened tests, completed
fast/full pytest on Python 3.11 and 3.12 at the **final SHA**, owner and Lead
approval, and Research #101 prospective A5/T1 amendment before any
confirmatory A0–A5/sustainability claims.
