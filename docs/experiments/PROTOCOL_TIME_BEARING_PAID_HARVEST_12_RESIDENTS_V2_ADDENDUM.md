# Issue #96 — v2 PRE-OUTCOME AMENDMENT PROPOSAL: harvest time, effort and denial semantics

**Status: PROPOSED / EXECUTION BLOCKED; NOT OWNER-APPROVED, NOT EXECUTED.** Date: 2026-11-17 UTC. Study: [Issue #96](https://github.com/Blovikos/artificial-civilization-engine/issues/96), [PR #101](https://github.com/Blovikos/artificial-civilization-engine/pull/101). **Original v1 remains unmodified**: [PROTOCOL_TIME_BEARING_PAID_HARVEST_12_RESIDENTS_V1.md](PROTOCOL_TIME_BEARING_PAID_HARVEST_12_RESIDENTS_V1.md). This addendum is a *prospective change request*, not approval to run. It takes precedence over v1 **only for the explicitly listed clauses** once Lead Architect, Core, Biology, Economist and QA record their respective reviews; otherwise v1 is blocked and cannot be executed by replacing a red assertion.

## 1. Pre-outcome provenance and why this change is necessary

- Audited reference: `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`. Candidate heads at preparation: Research PR #101 `d534f7df321bb97301fe7a35b2bb06273b5f5f9e` (before this new doc commit); Core PR #102 `63195823fe34a0240f736b49e989584bca05223e`; stacked Biology PR #106 `9424f27af5395098d11240be35df12bdc8ff356b`; partial Economist PR #105 `02e38f15ae64ed0f2fa9ea3793e573f0dce72012`; independent QA #107 `9f95c05a52cc3d67d6ea4d013997a58f5c2be620`.
- Requested by [Lead in #96](https://github.com/Blovikos/artificial-civilization-engine/issues/96#issuecomment-6941703099) after [QA #99 negative audit](https://github.com/Blovikos/artificial-civilization-engine/issues/99#issuecomment-6941441531). QA's A5 test flags the disagreement between v1's **zero total clock/body on unauthorized harvest** and Core's existing **one 60-second ordinary rejected-action tick**. This is a specification mismatch, not evidence to edit common engine behavior.
- Biology's opt-in adapter authorizes `duration_seconds = quantity * seconds_per_unit` with `labor_intensity`, then uses existing `PhysicalAdaptationEngine.record_labor`. Its *example*, `900 s/unit, intensity=0.5`, yields at six units **5,400 seconds and 0.09 extra normalized energy**, not v1's fixed **3,600 seconds and 0.10**. These example coefficients are not a human-physiology calibration. A full per-action fixed fee for every partial quantity is **not available** through the current adapter. It must not be declared implemented.
- No A0–A5 outcome, 96-world campaign or paid LLM result is used to choose these values. Earlier 16-world historical capacity measurements are context only; they did not exercise the new time-bearing paid harvest.
- The known Biology journal checkpoint day-sequence integrity failure and the unimplemented paid-worker atomic 20-minor settlement are **separate release blockers**, not repaired by this document.

## 2. Proposed minimally changed physical estimand (requires Biology signoff)

Pre-register the following **study-specific, persisted**, actor-uneditable, `grain|units` physical opt-in for **T1 only**. The six-unit maximum from v1 is unchanged. The current economic scenario receipts use `grain:units`; the Biology specification's `grain|kg` JSON is only a sample and would not match that source:

```json
{
  "timed_harvest_epoch_utc_v1": "2035-01-01T00:00:00+00:00",
  "timed_harvest_physics_v1": {
    "grain|units": {
      "seconds_per_unit": 600,
      "max_duration_seconds": 3600,
      "labor_intensity": 0.8333333333333334,
      "minimum_health": 0.3,
      "minimum_energy": 0.1,
      "maximum_hunger": 0.9,
      "maximum_thirst": 0.9,
      "maximum_acute_fatigue": 0.9
    }
  }
}
```

**Prospective coefficient rationale, NOT evidence of calibrated human biology:** preserve the *v1 maximum-six-unit reference* of 3,600 seconds and approximately 0.10 additional labor energy, while admitting the quantity-proportional, single-interval model that Biology actually exposes. Six units × 600 seconds = 3,600; using the current code's `min(0.5, labor_intensity × duration_seconds/3600 × 0.12)`, six units at intensity 5/6 gives 0.10 to floating-point tolerance. Existing physical adaptation additionally charges acute fatigue and ordinary needs; **0.10 is not total energy loss**. This is a deliberate **unit-quantity linear model** (10 virtual minutes per grain unit) with no empirical biological validation. Biology must confirm the actual fixture unit `grain|units` (not the Biology example's `grain|kg`), scenario limits and gate constants rather than treating example configuration as physiological truth. If these coefficients are rejected by the domain owner, **do not substitute** `900/0.5` silently; file a separately versioned v3 (or return to fixed-action hook discussion) before outcome inspection.

For a committed harvest of integer `q ∈ {1,...,6}`:

- **Total accepted harvest interval:** `600 × q` virtual seconds on the **one serial global clock**; ranges 600–3,600 seconds; other eleven residents progress through exactly the same elapsed interval once.
- **Incremental harvester labor energy:** `min(0.5, (5/6) × (600 × q / 3600) × 0.12) = q/60` normalized units, subject to a numerical tolerance of `1e-9`; ranges about 0.0166667–0.10. Incremental energy is measured against the counterfactual **same-duration ordinary physiology progression**, not the actor's opening and closing energy difference.
- **Acute exertional fatigue:** existing `PhysicalAdaptationEngine.record_labor` applies its own intensity and square-root-duration rule **once** after its normal within-interval recovery; at q=6 the nominal labor-fatigue increment before caps is `(5/6) × sqrt(1) × 0.25 ≈ 0.2083333`. Do **not** equate fatigue to the 0.10 energy cost.
- **Body gates:** preflight and same-transaction recheck both require explicit opt-in physical profile, health/energy/hunger/thirst/fatigue gates from the above policy and a predicted valid post-action body. Predictive failure means an ordinary rejected action, not an accepted partial harvest.
- **End-of-day:** no accepted interval may cross the persisted ecological UTC regeneration checkpoint. Deny rather than fractionally settle or regenerate automatically. The 30-day horizon remains `2035-01-01T00:00:00Z` through `2035-01-31T00:00:00Z` exclusive; do not run past the cutoff. Record every day-boundary refusal, since T1 can change them.

The **estimand changes transparently** from v1's *fixed action-cost bundle* to v2's *per-unit time + intensity-dependent energy/fatigue bundle*. `A1−A0` is still a bundled time/physiology contrast; it cannot identify a pure energy, fatigue or time effect. For q<6 the v2 action is **less costly than v1's fixed 3,600s / 0.10**. No new primary outcomes, seeds, survival goals, thresholds, meal or wage coefficients are changed.

## 3. Denial/refusal/replay: replace v1's ambiguous “zero time” with two clocks

Define **ordinary action tick** (`tick_duration_seconds = 60` in the new matched fixture, explicit persisted configuration, subject to Core confirmation) separately from **incremental accepted harvest interval / labor exertion**. Full-population ordinary needs progress under the existing Core engine on a committed rejected-action tick.

| Proposal/settlement state | Persisted ordinary time | Extra accepted-harvest duration | Extra exertional energy/fatigue | Materials and P1 harvest wage | Required evidence |
| --- | ---: | ---: | --- | --- | --- |
| No harvest offered / actor voluntarily chooses ordinary `wait` | ordinary wait tick (60s in fixture) | 0 | 0 | 0 | voluntary choice, not a harvest authorization failure |
| Valid harvest proposal denied in preflight (A5 unauthorized, source/body/rights/day denial) | **60s** once, to entire population | **0** | **0** | **0** | rejected action + failure code + persisted time, ordinary needs only |
| Accepted T1 harvest of q=1..6 with successful atomic commit | **600q seconds total**, not 60s plus 600q | full authorized 600q interval (no second tick) | `q/60` actor labor energy plus existing fatigue; once only | q actual source→firm units; 20 minor paid once iff P1, zero iff P0 | matched source, owned-stack, action, time, body and ledger receipts |
| Accepted T0 instant extraction in A0 | legacy normal scheduler/action time, measured and pinned by owner; **no T1-specific 600q interval** | 0 | 0 | q material, 0 harvest wage | exact implementation path and real clock recorded; T0 comparison blocked until matched scheduling verified |
| Same-key exact replay of either persisted accepted or rejected action | **0 new time** | 0 | 0 | **0 new** materials/wage | original committed result; no repeated needs or private events |
| Changed-key-payload replay | **0 new time**, error | 0 | 0 | **0** | mismatched replay rejected without further commit |
| Exception / failed settlement after tentative material, body or ledger write | **0 persisted time** (full rollback) | 0 | 0 | **0** | DB transaction rollback and invariant audit; this is not a committed ordinary denial |

**A5 acceptance replaces v1's “0 clock/body” with “0 *incremental harvest* clock/exertion; a normal committed rejected-action tick (60s) and ordinary needs are permitted and required.”** Denials should be checked against a 60s ordinary-rejection counterfactual, **not** a frozen-body zero-time counterfactual. Repeated denied proposals can consume ordinary ticks; tabulate count and time, and do not interpret A5 as a pure causal no-harvest world.

For any voluntarily declined invitation with no `harvest_renewable` proposal, distinguish this from gateway refusal; it cannot be counted as a rejected authorization. All trial proposals must remain independently voluntary; no QA positive test can force actors in the 96 worlds.

## 4. Revised A0–A5 operational acceptance matrix (remaining setup unchanged)

`P0` means a **legally authorized, independently voluntary, zero-fee** act, not economic contract rejection. `P1` means **20 minor RUB of matched actual company-treasury harvest compensation after accepted material settlement**, in the same Core `BEGIN IMMEDIATE`. No self-approved wage. All arms have the same 12 bodies, six firms/sources, initial money/material, deterministic offline policy, job opportunities and dated regeneration policy except the indicated factor.

| Arm | Accepted harvest interval / actor incremental labor energy | Harvest payroll | Purchase invitations | Renewal | Denials (all arms) | Acceptance |
| --- | --- | --- | --- | --- | --- | --- |
| **A0 T0/P0/H6** | no time-bearing labor; measure legacy ordinary action timing | 0 | 6 | 6/source/day | committed rejection 60s + ordinary needs, 0 harvested exertion | real accepted finite source transfer, authorized voluntary actor, comparability of action opportunities |
| **A1 T1/P0/H6** | `600q s / q/60` + separately recorded fatigue | 0 | 6 | 6/source/day | same | exactly same eligible actor/role/consent gate as A2, zero-fee valid |
| **A2 T1/P1/H6** | `600q s / q/60` + separately recorded fatigue | 20 minor/committed harvest | 6 | 6/source/day | same | atomic wage/stock/clock/body, not merely a payroll offer |
| **A3 T1/P1/H12** | same T1 | same P1 | 12 | 6/source/day | same | only invitation eligibility differs from A2 |
| **A4 T1/P1/H12/no renewal** | same T1 | same P1 | 12 | **0** | same | same opening stock, journal and regeneration accounting |
| **A5 T1/P1/H12/no authority** | **no accepted harvest interval and no exertion** | **0 actual paid** | 12 | 6/source/day | authorized attempts **rejected for authority**: 60s ordinary tick + needs | 0 committed harvest/payroll, durable reject replay, reasons and all 12 body clocks; not a normal no-proposal control |

**Unresolved structural confounder — hard BLOCK:** Core/Biology's current manager-only *unpaid* harvest and Economist's proposed paid *nonmanager worker* are **different actors and permissions**. A1→A2 is NOT an isolated payment treatment if the role, contract, consent channel, selection or firm access changes with P1. A0→A1 is NOT an isolated T contrast if T0 continues through manager-only legacy instant route and T1 uses workers. A valid matched ladder requires the **same independently consenting harvest-eligible actor/role and identical source-day opportunities in A0/A1/A2**, with 0 versus 20 minor compensation the only A1/A2 difference; both payments must use owner-approved economic authority. A zero-fee worker control is not to be fabricated from a rejected/unsigned contract, and paid manager self-dealing is not an acceptable shortcut. **If Economist/Lead cannot approve a single actor/right basis for T0/P0, T1/P0 and T1/P1, mark the whole A0–A2 paired ladder BLOCKED and prospectively redesign/rename it in a new version; never claim a payment-only effect from actor substitution.**

**A5 needs one valid, otherwise feasible matched harvest proposal that fails at the explicit authorization gate;** deny only authority, not by changing source opening material, physics parameters, money or resident body. If the implementing fixture lacks such a test mode, A5 is BLOCKED, not silently replaced by zero harvest proposals.

## 5. Changelog (v1 → proposed v2), approval matrix and start gate

| Dimension | v1 frozen contract | Proposed v2 change / justification |
| --- | --- | --- |
| T1 accepted quantity/time | Any accepted q≤6: **fixed 3600s** | `600 × q` s; matches 3600 at q=6; existing Biology adapter is per-unit, not per-action |
| T1 extra actor energy | **fixed 0.10** | `q/60` plus distinct acute fatigue, 0.10 at q=6; exact existing labor formula, no new engine coefficients |
| T1 ordinary needs | ordinary elapsed needs | unchanged, now explicitly separate from incremental labor energy |
| Rejected unauthorized A5 | **0 total clock/body** | **60s ordinary rejected tick to all bodies; 0 incremental harvest interval/exertion**, consistent with Core; replay/rollback remain zero |
| T0 instant | zero dedicated harvest cost | no change, but legacy route's actual ordinary clock and actor equivalence must be verified; do not impute 0 elapsed world time |
| A0–A5 initial conditions, arms, incentives, ecology, recipes, seeds, horizon, outcomes and analysis | existing v1 | **unchanged**; explicit actor/rights equivalence needed for payment-only causal identification |
| QA negative assertion | v1 A5 asserts frozen clock/body | replace with identical-to-ordinary-rejection time/body and zero extraction/payroll/exertion; retain independent QA failure repro as evidence of prior mismatch |

Before **any** of the 96 research worlds: (1) **Core #95** confirms ordinary 60s rejected-tick semantics, once-only accepted clock/effort and zero replay/rollback plus T0 timing; (2) **Biology #97** approves or rejects the 600/5÷6 opt-in physics, actual unit, cross-day/pre/post checks, and fixes independent journal sequence integrity P2; (3) **Economist #98** resolves identical harvest actor/contract for A0/A1/A2 and atomic P0/P1 remuneration and the six-firm fixture; (4) **QA #99** updates the disputed A5 assertion only after approved contract and independently verifies negative, replay, rollback, source sequence, all-12 body and ledger gates; (5) **Lead #93** ratifies the *prospective* amendment and remaining study validity.

Until those approvals, `A0–A5=BLOCKED`; do not run treatment worlds, change main, merge stacked production branches, run paid provider calls or call docs-only CI a scientific pass. Existing deterministic historical runs remain non-treatment context. If implementation or owned policy differs again, create a new explicitly dated v3 before outcomes.

All v1 co-primary endpoints, absolute UTC day/30-day windows, arm/seed/initial-fatigue matrix (8×2×6=96, seeds 77,88,101,202,303,404,505,606), 12-resident denominators, initial-state fingerprints, conservation/replay/observer checks, resource budget, no outcome-driven tuning, **ace-heavy** offline workflow and independently sanitized receipts carry forward unchanged. Final manifest must cite **both v1 and this v2 addendum content SHA** plus exact approved implementation/runner/workflow SHA, release reviews, scenario configuration and actual virtual clock. This change is a preregistration proposal, **not an experimental result, not a code change and not owner signoff**.
