# ACE-RS-96-V3-RC3 — Research integration review of Lead PR #164

**Review version:** ACE-RS-96-V3-RC3-INTEGRATION-REVIEW-1, 2026-11-18. **Research decision: HOLD / FREEZE NOT READY / NO-RUN.** Scope: documentation/source-identity review only. Not a frozen preregistration, new prospective outcome, final QA decision, or modification of biology, economics, providers or Core. Base integrated code examined: [PR #164](https://github.com/Blovikos/artificial-civilization-engine/pull/164) at **`e480d5b4f9ac444e76732816f6562097197632d8`**, descended from actual `main@dc132c3285b065a96fc47d2e2625f143c475aac5`. Research [PR #157](https://github.com/Blovikos/artificial-civilization-engine/pull/157) was drafted at `cefa5e68b9ad6597c7e73a50652ed93540e5375f`; Core [#161](https://github.com/Blovikos/artificial-civilization-engine/pull/161) at `fcf6a1e758dcfe51b1216405c3308333bb09ed07`; Economist [#162](https://github.com/Blovikos/artificial-civilization-engine/pull/162) at `6d8a2bfefaa9ec6aac4006fd33071f23e3249011`; Biology [#159](https://github.com/Blovikos/artificial-civilization-engine/issues/159#issuecomment-6970496105) signed the unchanged *uncalibrated* physical fixture, not scientific outcomes or a new code PR.

## 1. Source-identity correction; original Research proposal is historical

The candidate `docs/experiments/RESEARCH_V3_RC3_FREEZE_CONFIG.json` originally had blob `c6de9ca8cd2a10c3ea4c81cb45a1622a72466a78`. Its `base_main_sha=dc132c3...`, `merged_integration_commit_sha=28ec003...` and original `code_blob_sha` are valid **provenance of the earlier Research draft**, not the execution tree for Lead integration. In particular `app/experiments/v3_dispatch.py` was `e0c8da80f55eb9ea6861b302e69a8aaf5e52ef05` on the Research base, but is **`6bed0fdaa3682f36d79c0a8d53d1aa7d25483ba0`** on #164. The original inventory also omitted newly added Core/Economist/Lead RC3 modules. Reusing the earlier `code_blob_sha` as a final source freeze would be a scientific error.

This companion PR adds a separately labelled **integration-review source inventory** to the *unratified* config without altering historical hashes, treatment fields, pre-specified endpoints, original exposures, physics or approvals. It is *not* a Lead-signed final freeze. The runtime exporter reports the SHA-256 of the **bytes it actually reads** from this config; that digest is not a Git commit SHA and does **not** attest the source tree or protocol approval. For a future frozen run, Lead must pin **final commit SHA + exact config blob/content digest + Research document blob + all relevant implementation blobs + workflow revision + provider policy fingerprint** in a run manifest *before outcome execution*. A later docs commit changes the config bytes and must receive its own versioned frozen identity rather than silently replacing the earlier digest.

| File on integration #164@e480d5b4 | Verified Git blob SHA |
| --- | --- |
| `app/experiments/v3_dispatch.py` | `6bed0fdaa3682f36d79c0a8d53d1aa7d25483ba0` |
| `app/experiments/v3_economic_slots.py` | `92a9e79e3ba8c86a285699bce64cd854d5e84e77` |
| `app/experiments/renewable_economy.py` | `19600606bc6ff5bbee013b1c80274c7bb4d140c1` |
| `app/experiments/paid_harvest_economic_audit.py` | `bb4edb02e470c9739f14a4802c1e2d721657efb8` |
| `app/simulation/individual_economic_agency.py` | `14dd108ad43b4e186bc641c2f15036ccc3d8547e` |
| `app/experiments/rc3_economic_prescreen.py` | `2d5ca13e9e43cfe9d793c0184fb8908203931b71` |
| `app/experiments/rc3_economic_receipts.py` | `1851593fe5c363412ff53d4879b9c0a36ec8c1ed` |
| `app/simulation/v3_day_evidence.py` | `941bc96fb7ec9d4ca21e1e6d07a72acc80098866` |
| `app/experiments/rc3_study_evidence.py` | `c017308d2cf305ccdf9e6d24283f1543d58321f8` |
| `.github/workflows/tests.yml` | `4d3ef004eca42743cd837cd8f3f11c0688ae5e48` |

## 2. Scientific factors remain isolated *in the planned design*

| Arm | Offered T1 wage (minor/service) | Invited buyers | Source renewal (units/day/source) | Contrast |
| --- | ---: | ---: | ---: | --- |
| V3-U12 | 0 | 12 | 6 | Primary P0 control |
| V3-P12 | 20 | 12 | 6 | Primary P20 treatment; one exposed QA pilot |
| V3-U6 | 0 | 6 | 6 | H6/P0 |
| V3-P6 | 20 | 6 | 6 | H6/P20 |
| V3-P12-R0 | 20 | 12 | 0 | Ecological R0 control |

The primary estimand is the **world-level intention-to-offer total** `Y(P20,H12,R6)-Y(P0,H12,R6)` on matched seed and initial-body stratum. H6 vs H12 changes *invitations*, not number of residents or common biological time; R0 vs R6 changes *regeneration rate*, not initial stock. The fee is not read directly by `NeedsAwareHarvestProvider.decide`; therefore no direct wage-motivation claim can be identified. Economic transfers may affect subsequent paths. Prior and current P/H/R arms, candidate seeds, 2 energy strata and endpoints remain unchanged. Five arms × eight planned seeds × two strata = **80 possible future worlds**, **zero new cohort worlds authorized or executed in this review**. Paired worlds are the independent study units; 360 resident-days are repeated observations nested in a world, not 360 replications.

## 3. Exact time, actual physiology, source phase and economic evidence

Core's additive authoritative history uses same-transaction opening 12 actual bodies and 30 consecutive midnight post-transition bodies ×12. Read-only `export_v3_day_evidence(..., require_complete=True)` verifies persisted UTC `2035-01-01T00:00:00Z` to exclusive `2035-01-31T00:00:00Z` (**2,592,000 actual elapsed seconds**), 31 boundary manifests, 12 + 360 historical bodies, hashes, causal receipts and terminal snapshots. **This is an implemented engineering contract, not evidence that the older QA seed-77 world retroactively contains this history.** [Core #161 CI 44248215788](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44248215788) tested one bounded 30-day deterministic world; not a five-arm treatment cohort.

Biology's signed physics remains study-only `grain|units`: `600q` seconds for q1..q6, intensity 0.5, minimum health .3/energy .1, maximum hunger/thirst/acute fatigue .9. Both strata open at acute fatigue 0; legacy `initial_fatigue=true` means **energy E0.15**, not positive acute fatigue. All twelve age/need states advance under the actual shared clock. R6 at the terminal Jan31 00:00 boundary is a **next-day-opening regeneration pulse**; if it occurs in the source journal it must not be counted as stock available during study days 1–30.

Economist's `compare_rc3_opening_arms` checks five separately initialized pre-offer manifests, one permitted factor per contrast, same complete baseline/rights/providers/opening stock/money, and public seller ranking. `audited_rc3_economic_joins` requires accepted finite harvest with source debit and P0 or P20 wage receipt, real completed production, personal paid purchase, and accepted 1800-second eat action/receipt. This is **stage-level provenance, not a proven one-to-one grain-unit-to-eaten-flour lineage**. A declined action, unpaid proposal, unspent wage or available harvest potential is *not* a paid-and-eaten meal.

The new read-only `app/experiments/rc3_study_evidence.py` (`ace.rc3_joined_one_world_evidence.v1`) calls both strict Core and Economist exports; verifies the Core opening-world digest against the pre-offer manifest, exact 31+12+360 evidence, all six sources, resident/day meal uniqueness, and aggregates per-UTC-midnight body states. Its output labels itself **ENGINEERING_EXPOSED_BRIDGE_ONLY / RESEARCH_HOLD_NO_RUN**, reports config-byte SHA-256, opening/chain commitments and study-local pseudonyms; it rejects unseen seeds while unratified. The resulting 360 rows are **an assertion enforced on a *completed world*, not 360 observations already demonstrated for every arm**. The current `tests/test_rc3_study_evidence.py` contains three rejection tests (incomplete 360, mismatched opening and unknown arm), **not** an integrated positive 30-day one-world cross-domain acceptance test. Independent QA must verify final-harness privacy, repeatability, negative tampering and actual joined report. Read-only aggregation alone cannot establish a causal P/H/R effect.

## 4. Exposure-aware evidentiary accounting (do not cherry-pick)

| Seed/stratum/arm | Status | Observed evidence | What it cannot show |
| --- | --- | --- | --- |
| 77 / E1.0 rested / V3-P12 | **Already exposed before RC3** in independent [QA #153 run 44242773459](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44242773459), artifact ID 14399589270 | One real 30-day earlier-code world: 3 committed harvests, 12 grain, 60 minor harvest wages, 6 production orders, 12 paid purchases and 12 bought/eaten portions | No P0 contrast, no current Core 360-body history, no proof of 12 unique eaters or sustainable equilibrium |
| 77 and 88, historical 16-world study | **Exposed bridge seeds**, not blind prospective RC3 outcomes | Historical food-capacity observations in older scenarios | No unseen matched RC3 causal result; do not pool as fresh confirmation |
| 101,202,303,404,505,606 × two E strata × five arms | **Future candidate only** | No prospective outcomes authorized for this review | No estimates/p-values/CI/power claim |

The participant cannot be selected post-hoc because its seed 77 outcome was favorable. Failed and collapsed worlds remain in intention-to-offer denominators, separate from **technical HOLD** due to corrupted/absent authoritative evidence.

## 5. Decision gates to Lead #156/#163

1. **Source/freeze identity — HOLD:** companion source-ledger annotation fixes the *description* of which blob SHAs are historical vs integrated; a Lead-pinned **final** commit/config/protocol/workflow identity and documented approval still do not exist. No substitution of original `dc132c3...` for final `e480d5b4...`.
2. **Cross-domain bounded positive proof — HOLD:** existing Core 360 fixture and Economist small-action proofs test their components; the new combined exporter is not yet independently shown end-to-end on one already completed world with verified 360 body records and audited paid/eaten receipts. Do not infer receipt counts from just 360 rows.
3. **Independent adversarial QA — HOLD:** #132 must review final integration and artifacts (pre-offer P/H/R negatives, midnight/equal-time, denial vs rollback/replay, missing/orphan/forged economic receipts, privacy/observer read-only, E0.15 and source day30 phase). Research does not supply QA's verdict.
4. **Integration CI — ENGINEERING PASS on the reviewed code SHA:** [Actions run 44251233070](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44251233070) was rechecked after the initial in-progress observation: `head_sha=e480d5b4f9ac444e76732816f6562097197632d8`, **completed/success**, both `paid-food-fast` (Python 3.11/3.12) and both `test` (Python 3.11/3.12) **completed/success**. These jobs certify this reviewed integration code tree, **not the later docs-only PR SHA**, a completed joined one-world offline artifact, QA signoff, or a scientific effect. Completion of component [Core run 44248215788](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44248215788) and [Economist run 44249140887](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44249140887) is separately attributable to their own earlier SHAs. Recheck all four jobs if executable code or final merged tree changes; docs-only skipped matrices never count as executed tests.
5. **Approval/run authority — HOLD:** Biology #159 signs the fixture only. Core/Economist implement contracts; Lead alone signs the eventual immutable RC3 scientific freeze and any *separately approved* bounded offline test/80-world resources; independent QA remains separate. **No 80-world cohort, no paid LLM and no outcome-derived tuning.**

**Research interpretation:** engineering feasibility has improved; the first treatment-level causal difference, uncertainty, severe-hunger dynamics across 80 worlds, and 30-day equilibrium are all **unknown**. No research result or release claim follows from this review.
