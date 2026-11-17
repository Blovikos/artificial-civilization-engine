# Issue #96 / PR #101 — PROSPECTIVE v3 DRAFT: same-gateway voluntary unpaid vs paid timed harvest

**Status: PROPOSED / NOT FROZEN / NO-RUN / RELEASE HOLD.** Prepared 2026-11-17 before any v3 treatment outcomes. This is an alternative research protocol for Lead and domain-owner decisions, **not** an instruction to execute, an experimental result, or an authorization to merge production branches. This new file does not amend either historical text in place.

## 0. Immutable provenance and precedence

- Fresh public baseline: **main d82695fd1abd65e3fe61f6e5ca24ee2e3510f06b**, whose workflow/docs-only change followed original main 0895e27e346f5dba24d6e6648c0d40b73ed1ee64.
- Research PR #101 pre-v3 HEAD **4366baf1a431ebafbb5ad6d682ef4549ffda7b2a**; frozen v1 **blob 433d1707f46f094c955264f0f54a992b6dc9783a**; proposed v2 addendum **blob 368a5b2deb212dd3074bd5df568ca92ca8fa6ecb**. Neither is silently replaced, modified, or approved by this draft.
- Integrated unmerged code candidate: Core #102/#114 **5ffb2c5074130446e5a8d697df52428370804440** → Biology #106 **94d105c1ca98570ee7f294c948c74b6df5b39674** → Economist #109 **8e21a0fcfb70362df54107cf67824aa25a776932** (draft, not main). Independent QA #99 latest audit source: QA #124 **2057760088f5ac85d1378f8823d10ef6b85d1af9**; independent run **44065451578**, 38 focused / 719 full passed on both Python 3.11/3.12, at the distinct QA probe SHA. Canonical Economist **44060147391** and QA **44065451208** failed at hosted change-scope before pytest: matrix jobs skipped. Independent engineering regression PASS is **not** exact-head canonical release acceptance; release HOLD and scientific NO-RUN persist.
- Related: [#93](https://github.com/Blovikos/artificial-civilization-engine/issues/93), [#95](https://github.com/Blovikos/artificial-civilization-engine/issues/95), [#96](https://github.com/Blovikos/artificial-civilization-engine/issues/96), [#97](https://github.com/Blovikos/artificial-civilization-engine/issues/97), [#98](https://github.com/Blovikos/artificial-civilization-engine/issues/98), [#99](https://github.com/Blovikos/artificial-civilization-engine/issues/99); [Research PR #101](https://github.com/Blovikos/artificial-civilization-engine/pull/101); [Economist PR #109](https://github.com/Blovikos/artificial-civilization-engine/pull/109).
- This draft uses inspected code, not hypothetical production behavior: app/experiments/paid_timed_harvest.py offers the same separately consenting nonmanager worker a service fee of **0 or 20 minor RUB** via the same Core timed gateway. The legacy instant transfer remains manager-only. app/experiments/renewable_economy.py still configures **grain|units, seconds_per_unit=600, labor_intensity=0.5** for its opt-in engineering scenario; v2 proposed **5/6**, not yet adopted. Existing engineering scenario and research fixture are **not** already equivalent.
- No v3 outcomes examined. The older 16-world source (historical capacity workflow **43995073326**, seeded 77/88, rested/fatigued, four prior profiles) is background only. Historical manager-only instant **T0 is a historical comparator, never a paired causal control** for worker-timed v3.

**Supersession rule:** v3, only **after** the required Lead/domain signoffs, would govern *a newly defined study* with a new world-level estimand and arm grid. It does not retroactively validate v1 A5 zero-total-time or v1/v2 A1−A0, change the meaning of old data, or authorize an existing 96-world workflow.

## 1. Causal question, hypotheses, analysis unit, and estimand

**Question:** In an identical six-firm/six-source, 12-real-resident world with the *same trusted timed-worker harvest action*, local managerial offer, separately consenting nonmanager worker, employment contract, physical policy, resource budget, purchase opportunities and decision policy, does an **offered and contingent 20-minor payment** versus a **legally authorized voluntary 0-minor service** change realized harvesting and the downstream paid-food chain?

**Primary intervention** is the fee visible to the manager and individual worker at offer time: P0=0 and P20=20 minor RUB per **committed** harvest service, paid by the actual firm's treasury. Everything pre-treatment except the fee must be matched. The intervention may affect whether a manager offers, whether a worker accepts, requests q, available firm liquidity, and later purchases: these are part of the **total intention-to-offer effect**, not variables to match away. Manager response to company cost is also part of this economic policy effect. Neither "effect of cash receipt holding acceptance fixed" nor "pure worker motivation" is identified without a separate design.

**World-level potential outcome:** Y_s,b(P,H,R; phi), with whole initialized world as experimental unit, seed s, preregistered body stratum b, purchase-invitation treatment H, daily regeneration R, and a **single fixed owner-approved physics vector phi shared across P arms**. Primary estimand is the paired total effect:

  Delta_P,H12 = Y_s,b(P20, H12, R6; phi) − Y_s,b(P0, H12, R6; phi).

The sharp H0 is zero paired difference for every seed/stratum on each predeclared endpoint; H1 is a nonzero, potentially adverse and heterogeneous difference. This design does **not** assume better food, survival, willingness or wages. Do not restrict analysis to accepted harvesters: that is treatment-dependent postselection.

**Secondary falsifiable comparisons:** (i) H12−H6 at fixed P0 and separately fixed P20, a purchase-*invitation* policy, not six new workers or free meals; (ii) [Delta_P,H12 − Delta_P,H6], a 2×2 fee-by-invitation policy interaction (exploratory with modest sample); (iii) R6−R0 at P20/H12, a bounded-regeneration effect, holding opening source stocks unchanged. H0 for each is zero world-level paired difference. There is **no v3 estimate of instantaneous versus timed harvest or pure time versus exertion**. Authorized gateway denial is a QA negative test, not an economic arm.

If a worker is never exposed to a genuine offer, this is an observed no-offer pathway, not a rejected-action observation. A measured zero fee effect may reflect a decision policy insensitive to fee; it cannot establish universal invariance to compensation.

## 2. Factorial matched arms, historical controls and identifiable contrasts

All five *proposed, unexecuted* research arms are timed **T1** using one legal manager→nonmanager worker offer/acceptance/harvest route and the **same phi**:

| v3 arm | Timed gateway / independently consenting worker | Harvest fee | Invited food buyers | Regeneration | Role |
| --- | --- | --- | --- | --- | --- |
| **V3-U12** | Same T1, same six eligible workers | **P0 = 0** | H12 | R6 | **Primary unpaid voluntary control** |
| **V3-P12** | Same T1, same six eligible workers | **P20 = 20 minor** | H12 | R6 | **Primary paid treatment** |
| **V3-U6** | Same T1 | P0 | H6 | R6 | Unpaid H6 factorial diagnostic |
| **V3-P6** | Same T1 | P20 | H6 | R6 | Paid H6 factorial diagnostic |
| **V3-P12-R0** | Same T1 | P20 | H12 | **R0 = no renewal** | Finite-ecology negative comparison |

At the H6/H12 boundary all **12** people still exist, have their same jobs, bodies and wallets. H6 changes only *who receives an opportunity to buy*, not guaranteed eating. A no-renewal world is a mechanistic resource-negative, not a placebo wage arm.

| Contrast | Identifies if matching gates pass | Does NOT identify |
| --- | --- | --- |
| **V3-P12 − V3-U12 (primary)** | Total effect of offering 20 versus 0 minor for independently voluntary T1 service with H12 | Pure time/energy effects; effect per compliant worker; guaranteed receipt; isolated worker preference |
| **V3-P6 − V3-U6** | Fee policy effect under H6 market access | The same numerical effect under H12 |
| **V3-P12 − V3-P6**; **V3-U12 − V3-U6** | Marginal effect of paid purchase *invitation eligibility* at each fee | Effect of changing employment count, free food, universal nutrition |
| **[P12−U12] − [P6−U6]** | Fee-by-invitation interaction within this bounded fixture | A universal cross-world economic law |
| **V3-P12 − V3-P12-R0** | Renewal effect under paid timed harvest at H12 | Fee effect, independent climate realism |
| Historical 16-world **T0 manager instant** vs any V3 | **Only descriptive transport/context** | **Not causal T1−T0**: actor, rights, consent, opportunity, capacity and physics differ |
| v1 **A0→A1** | **UNIDENTIFIED / not carried forward** | No defensible isolated time effect from legacy manager-only T0 |
| Valid authority-denial QA fixture | Invariant of rejection/time/rollback | Behavioral no-harvest arm or economic causal control |

Future same-worker instant/no-effort control would require Core/Biology/Economist owner-approved *new* API, identical worker/manager legal rights and opportunity clocks, and a **separately preregistered** contrast. Do not manufacture it by toggling physiology, zeroing common body needs, changing refusal tick semantics or calling manager instant a match.

## 3. Constant fixture and opportunities to fingerprint *before* viewing outcomes

Use v1's prospective six-local-firm/six-source **capacity accounting** as a design requirement, not a claim that the current integration automatically supplies every setting: 12 residents, six distinct local firm managers plus six distinct separately contracted nonmanager workers, two firms per each of three locations, six finite grain sources (per-source capacity 12, initial 6, daily renewal R6 capped at +6 in four arms), 20 opening firm grain per firm, zero initial flour/free public food, six 2,500-minor firm endowments (15,000 total non-system monetary stock), 100-minor opening wallet transfers per resident **from** its own firm's treasury (no minted second stock). Same firm treasury and user wallet owner/balance and production rights for every paired arm. All non-harvest labor wages, production, retail, local stock visibility and consent policies fixed. Six firms with at most one real 100-second daily 6-grain→2-flour production batch each, and 100-minor verified worker/manager-service payments where the underlying rules require them; no credited synthetic shifts. Dense paid flour meal is an actual purchase and 1,800-second eat action; at most one per person/day. Six sources at +6/day could theoretically add 36 grain/day, enough for at most 12 produced portions/day **before** refusals, body/clock, production and affordability losses. A source upper bound is never a purchase/meal.

Fixed study start **2035-01-01 00:00 UTC**, intended exclusive cutoff **2035-01-31 00:00 UTC**: thirty actual persisted 24-hour intervals, not merely 30 scheduler loops. Both initial-body strata: rested canonical and fatigued initial energy=0.15 for all twelve, no later artificial rescue. Keep the same body weight/composition and other starting physiology **within every paired arm**, recording their values, initialization code SHA and before/after hashes. The current opt-in engineering scenario sets weight=70kg and a specific PhysicalConditionState, which differs from the historical profile; Biology must explicitly approve this as a **study fixture** rather than treating it as a universal baseline. Matching excludes only *declared* treatment fields (P, H, R), never actor, role, contracts, starting cash, body, clocks, stocks or offer eligibility.

Fingerprint canonical, hashed **pre-treatment**: world/time, all twelve bodies/traits/locations and locally available information, six manager IDs, six employee IDs and contracts, authorization rights, source/facility ownership, offer source/day slots and their order, q cap ≤6, local 24-grain reserve target (=four batches), firm/wallet balances, opening material/ecological states, schedules, offline provider/model/version, H6/H12 invitations, ecology and phi. Emit explicit field-level manifest differences; treatment-sensitive H/R/P fields are the *only* allowed exclusions. Do not fake identical post-treatment cash, consent, q or offers.

Technical observation must distinguish (i) no scheduled opportunity (ii) manager saw opportunity but chose no offer (iii) manager offer, worker declined (iv) accepted agreement but gateway rejected at physical, domain or authority validation (v) committed harvest (vi) P0 accepted zero-amount service receipt, no wage transfer (vii) P20 actual firm debit/worker credit; include what event *actually* entered the authoritative gateway. The current scheduler's manager-/worker-declined paths can occur **before** action proposal; there is no basis to charge them a synthetic 60-second rejected-gateway tick. Capture genuinely elapsed independent scheduling time without making it a harvest rejection.

Agent decisions remain voluntary and use the **same** offline, locally informed policy across arms. P0 must be independently legal; its service is not an unauthorized action. Do not force positive harvest for scientific worlds, alter policy as function of arm, share global observer state to residents, or condition entry into analysis on willingness. If the provider has no fee sensitivity, document this *a priori* as a scope limitation; do not add fee-sensitive behavior after seeing a null result.

## 4. Physics vector phi: owner decision needed, no tuning from outcomes

Both primary arms **must use exactly the same timed gateway, physical policy, unit, actor exertion, body gates and bystander needs**. None of the numbers below is a validated universal physiological constant:

| Parameter | Current integrated Economist engineering fixture | v2 prospective proposal / Biology conditional review | Status for v3 |
| --- | --- | --- | --- |
| Resource key | **grain|units** | **grain|units**; Biology example grain|kg was illustrative | Keep persisted actual units; verify source schema |
| Accepted action duration | **600q seconds**, q=1..6, max 3600 | **600q seconds**, max 3600 | Structure compatible; **owner confirmation / horizon audit required** |
| Trusted labor intensity | **0.5** | **5/6 ≈0.8333333333333334** | **OPEN**: choose one as pre-outcome study policy; not both across fee arms |
| Additional actor energy vs equal-duration ordinary needs | **0.01q** (q=6: 0.06) | **q/60** (q=6: 0.10) | Derived via min(0.5, intensity×600q/3600×0.12); **not independently tunable** |
| Acute fatigue | Biology record_labor, separate and nonlinear | Same law with chosen intensity/duration | Must record separately, may change with phi |
| Eligibility/body gates | min health 0.3, energy 0.1; max hunger/thirst/acute fatigue 0.9 | Same proposed gates | Explicit Biology review needed for physical baselines and predicted post-action checks |
| Ordinary needs/global clock | **600q total** for accepted action, once for all 12 | Same | 60s rejection is not added to accepted q |
| Day crossing/checkpoint | Reject uncheckpointed or cross-day action | Same | Audit at *actual* persisted clock, never scenario-label-only day |

**Recommended scientific default for owner review:** preserve currently implemented intensity **0.5** in both P0/P20 *if* Biology confirms this is a coherent study-only profile. The v2 **5/6** normalization is an equally explicit alternative, **not approved**. The choice must be resolved and documented **before** collecting any v3 outcomes; label study BLOCKED if unresolved. Do not silently switch from 0.5 to 5/6 to reproduce v1's q=6/0.10 energy or to improve late food outcomes. The same 600q structure at partial q changes v1's fixed-per-action estimand; v3 intentionally does not estimate that v1 physical contrast.

## 5. Refusal, rollback and replay (engineering acceptance, not study treatment)

| Case | New persisted time/body | Extra harvesting actor effort | Source / owned grain / service payroll | Required distinct observation |
| --- | --- | --- | --- | --- |
| **Accepted T1 q=1..6** | Exactly **600q s total** common elapsed time/needs for 12 | Phi-dependent q-proportional effort plus separately tracked acute fatigue | q real grain transfer, P20 **−20/+20** exactly once, P0 zero actual wage | Accepted gateway plus independently reconciled receipts |
| **Otherwise valid, committed preflight/authority denial** | **One ordinary 60s tick** for all 12 once, ordinary needs | 0 | 0/0/0 | Persisted *rejected* action, not manager/worker refusal |
| **Voluntary absence of offer or declined service before proposal** | No gateway rejection; only any **separately observed legitimate scheduler time** | 0 harvest effort | 0/0/0 | No-proposal / manager-declined / worker-declined distinguished |
| **Stale/partial full-population CAS, failed SQL settlement, transaction exception** | **0 committed new time/body/event** | 0 committed | 0 | Full rollback; invalid attempt is **not** a valid ordinary 60s rejection |
| **Exact accepted/rejected action-ID replay after restart** | **0 additional** | 0 additional | 0 additional | Read prior result; no new event |
| **Same ID with altered payload** | 0 new persisted effects | 0 | 0 | Domain mismatch error |

Do not delete or xfail the frozen v1 A5 zero-total-clock assertion. It continues to demonstrate **v1–Core contract conflict**. Only Lead-ratified v3 gets a *separate versioned QA* 60s-rejection assertion. QA positive/negative fixtures may construct willing valid proposals; experimental worlds must allow genuine refusal. A single "no harvest" observed world is not a denial-gateway test.

## 6. Sampling, preregistered outcomes, comparisons and uncertainty

**Proposed, not authorized sampling budget:** paired seed list **77, 88, 101, 202, 303, 404, 505, 606** crossed with rested/fatigued starting-body stratum and **five** v3 study arms = **80 possible future worlds** (four-arm fee×invitation core =64; additional R0 negative arm =16). This is **not** the historic 96-world v1 plan and **none is requested to run now**. The first two seeds 77/88 are historically exposed **bridges**, not unseen confirmatory evidence. The six other seeds are prospective pilot replicates only. The two body strata of a seed share seed ancestry and are analyzed as explicit strata, not 16 independent fresh seeds. World is the replicate; residents/companies/days/ticks are nested observations. No statistical power guarantee is currently defensible; 6 unseen paired seeds/stratum are low-power and should be interpreted descriptively.

**Co-primary endpoints per world, always all 12 residents, full 30 actual UTC days and final ten [2035-01-21,2035-01-31):** (1) paid-and-eaten meal **person-days**, requiring a genuinely bought portion with provenance and a separate persisted consumption; (2) severe hunger **person-days** using fixed >0.9 boundary on *all twelve* at each actual-day sample; (3) genuinely completed production shifts with matching material/clock/wages; (4) confirmed harvested quantity and accepted actions, with P0 actual zero harvest wage and P20 matching real 20-minor ledgers. Retain v1's resident coverage ≥1 and ≥8 paid meals in last ten days, hunger/energy, firm/person wallet, final stock, per-role/per-location equity and economic pipeline diagnostics as secondary. A proposed meal, six theoretical portions, a posted sale, a service agreement or a refused work proposal is **not** a purchase/eat/paid shift. Count real manager/worker declines, authority rejections, solvency blocks, q choices, offered and paid fees, source depletion, world clock and acute fatigue.

For each primary contrast compute **within-seed and within-body-stratum paired world delta**, show all 8 seeds and six unseen seeds separately, individual deltas, median, full range, sign counts, world trajectories, collapses and failures without survival selection. No pseudo-replication or p-value/CI manufactured at n=6; future interval estimates require an independently justified variance/power plan. Record time-to-failure (e.g., first 7 consecutive full virtual days without completed production *and* paid eating) and censoring. Post-treatment response/consent/quantity and later cash are mediators, not covariates to match or adjust away for total treatment effect. Factorial interaction and ecological negative are secondary; distinguish preregistered descriptive from any later exploratory/post-hoc comparisons.

Hard acceptability is **technical invariant pass, regardless of starvation or total refusal**, not late-day economic survival. A final-day payment or meal does not prove ecological equilibrium, human-level cognition or sustainability. If strict persisted time horizon cannot be achieved with the proposed daily schedule, classify the 30-day arm **BLOCKED** and amend prospectively *before* outcomes, rather than calling 30 scheduler labels 30 days or dropping late worlds.

## 7. Technical gates, artifacts and restrictions

Before execution, owner-approved isolated QA controls must verify: an otherwise eligible zero-fee *separately consenting* nonmanager worker can complete q=1 and q=6 with no payroll transfer; same worker offered 20 minor gets a genuinely funded −20/+20 treasury→worker **single** balanced receipt, once-only source→firm-owned stack and matching agreement/action/service IDs; denial at valid authority gate incurs 60s ordinary time for all 12 but no harvest; missing or stale 12-person CAS, SQL after-wage failure and exact replay after restart create zero new effects. Check source day/JSON-index consistency, bounded ordered regeneration, no duplicate same source/firm/day, wrong locality/firm/work contract, 0/19 minor treasury failure, no manager self-pay, no knowledge leakage/read-only observer, action/clock/resource ledgers and old persisted snapshots. The original independent QA canaries remain unchanged; earlier green tests at a probe head are evidence **for that probe scope only**.

A research artifact, if ever approved and executed, must contain: protocol version/blob SHA and Lead approval; exact frozen domain+scenario HEAD SHA, workflow path/version/run ID, seed, fatigue stratum, arm, full args/config and provider version; normalized pre-treatment actor/rights/opportunity fingerprint; initial body/money/source balances; actual action event timestamps and authoritative committed receipts (with public-safe pseudonyms), refused/absent/denied stages, P0/P20 payments, all twelve body snapshots at true UTC boundaries; conservation/restart/replay and observer audits; final persisted clock, actual elapsed days and release gates. Keep actor private memory, prompts, rationales, secrets and hidden reasoning out of public artifact. Immutable sanitized raw and machine aggregates must be accessible to **two independent analysts**; Judge/Arbitr reconciles disagreements, Research does not self-arbitrate.

No main push, production rule edits, historical fanout, private laptop study, live paid LLM, 96-world campaign, or 80-world v3 study is authorized here. If future permission is granted, use a study-specific offline ace-heavy workflow with bounded resources and a documented final SHA; completed focused and full Python 3.11/3.12 **on the final integrated implementation SHA**, independent QA and actual offline artifacts are separate necessary evidence. Documentation CI skip is not pytest; current hosted classifier failure remains release HOLD.

## 8. Decision matrix and questions requiring Lead disposition

| Owner | Prospective decision or deliverable, not claimed completed |
| --- | --- |
| **Core #95 / #102/#114** | Sign off one 600q **total** accepted interval and 60s valid ordinary denial; full 12-person CAS even for denied actions; rollback/replay invariants; actual no-proposal scheduler timing; no production behavior edited for v3 |
| **Biology #97 / #106** | **Choose or reject** scenario-only phi: intensity **0.5 vs 5/6** with 600s/unit (or require a *new versioned* rationale); validate unit grain|units, gates, profile 70kg/composition vs canonical starting state, q-proportional actor energy, fatigue, day boundaries and source regeneration audit |
| **Economist #98 / #109** | Explicit legal confirmation that **same** manager, same separately consenting **nonmanager worker**, rights, offer schedule, contract/source and **0/20** fee paths share one trusted timed gateway; P0 no money but real service receipt; P20 funded −20/+20; no hidden self-pay, fixed initial treasury/wallets, H6/H12 eligibility parity; expose receipt-stage counts |
| **QA #99 / #124** | Keep unchanged historical v1 negative evidence, independently certify matched actor/rights/opportunities and new versioned denial assertion *only after approval*; maintain original stale CAS, SQL/index forgery, rollback, replay, full-body and privacy tests on final integrated HEAD |
| **Lead #93** | **Approve or reject v3 estimand as paid *offer* vs unpaid voluntary offer at H12** (and whether H6 factorial/R0 retained); expressly classify historical T0 as descriptive only; choose v3 rather than v2/v1 ladder; ratify semantics/physical profile **after domain approvals**; decide future sampling budget and strict virtual-clock feasibility; resolve canonical CI infrastructure release HOLD |

**Five open decisions for Lead:** (1) accept removal of A1−A0 time effect as unidentified rather than demand worker-instant implementation; (2) select the primary H12 P20−P0 total fee-offer estimand and optional H6 fee interaction; (3) ratify ordinary 60-second committed denial while preserving v1 red assertion; (4) approve *one* Biology-owned uncalibrated fixed phi for **both** pay arms and body initialization; (5) authorize future separate 80-world budget **only** after matched fixture, strict real-time cutoff, final-head four Python CI jobs, QA and offline workflow design (currently **NO**).

**Scientific position:** The currently observed stack and independent regression make a matched **timed P0 vs timed P20** mechanism test *plausible*, **not ratified or causally demonstrated**. No empirical world-level arm × seed results, no estimated effect, no coefficient calibration, and no claim of sustainable civilization are contained in this document.
