# ACE-RS-HUNGER-30-90-V1 — hunger measurement and comparability protocol

**Type:** prospective measurement specification and retrospective evidence audit; not a new outcome, intervention, or approved cohort.  
**Research owner:** Research Scientist. **Decision:** PROTOCOL DRAFT / SCIENCE HOLD / NO-RUN.  
**Inspected immutable main:** a83c80edb7b8aa2936ecfada847281fabd6aebb2 (merge Lead #224, 2026-11-18). This SHA is the **audit base**, not a 90-day certified executable study base.  
**Related work:** Research #96 / #175 / draft PR #179; Core RC3 #201/#202, B lifecycle #200, B livelihood integration Lead #224; owner requests Biology #210, Economist #211, Core #212. Existing ACE-RS-96-V3-RC3 freeze candidate remains unratified and must not be overwritten.

## 1. Scientific question, competing explanations and scope

Question: What fraction of the **originally enrolled residents** are severely hungry at the end of each *actual* virtual day, on days 1–30 and 1–90, and is a purported legacy-versus-RC3-versus-B difference robust to the population, threshold, sampling instant, elapsed-time, initial-state, and physical/economic-contract differences?

- H0 (measurement-artifact explanation): an apparent difference is attributable to incompatible hunger threshold, observation cohort, elapsed clock, missing history, or initial conditions; there is no identified cross-mode causal effect.
- H1 (descriptive mechanism difference): after a common, evidence-backed day-end outcome definition, truly comparable within-family worlds differ; the difference can be described but **cannot** be causally attributed to legacy/RC3/B as a single factor because the modes change several rules, scheduling and affordances simultaneously.
- Falsification of *measurement comparability*: any unverified UTC day, resident, baseline, historical body, threshold, provenance, or end-time invalidates a pooled 30/90 severe-hunger statistic. Falsification of claims of a unique *overlap* effect: a mode contrast also changes economy, recovery, decision gateway, autonomy, or initial resource opportunities.

Primary unit for future inference: one independently initialized **world**. Seed and initial-body condition are blocking factors where matched. Persons, days and repeated snapshots are nested observations, **not independent experimental units**. This protocol defines a measurement instrument; it does not authorize a sample, choose new seeds, compute p-values, or assert calibrated human physiology. Any future intervention, sample size and power calculation require separate Lead-approved pre-registration *before* observing its outcomes.

## 2. Three distinct evidence families — never silently pool

| Family | Source / execution | Population and historical coverage | What is presently established | Prohibited inference |
| --- | --- | --- | --- | --- |
| **L: legacy** renewable / historical civilization drivers | app/experiments/renewable_economy.py; older civilization.py workflow | 12 residents in some renewable fixtures; 3-firm household access includes **6** managers/workers; an old 90-day reporting run used **40** residents | 16 worlds x 30 *scenario days* in ANALYSIS_ENDOGENOUS_FOOD_CAPACITY_30DAY; some legacy 90-day scenarios, each with its own end-time contract | A scenario-day or scheduler-iteration series is automatically 30/90 exact elapsed UTC days; 6 people imply whole-population welfare; 40-person civilization data share a 12-person denominator |
| **R: serial RC3** StudyDispatcher + authoritative day evidence | app/experiments/v3_dispatch.py; app/simulation/v3_day_evidence.py; app/experiments/rc3_study_evidence.py | precisely resident-000..011, opening 12 + 30 x 12 immutable end-of-UTC-day bodies, fixed 2035-01-01..2035-01-31 | exposed seed77 E1.0 H12/P20/R6 30-day diagnostic; 336/360 strict severe-hunger person-days, 12 paid-and-eaten person-days; 31 boundary records and real joins | seed77 is blinded confirmation, causal fee effect, a valid 90-day RC3 run, or comparison against a 6-person legacy cohort |
| **B: opt-in overlapping livelihood** ResidentActivityLifecycleV1 + ResidentLivelihoodDispatcherV1 | app/simulation/resident_activity_lifecycle.py; app/simulation/resident_livelihood_dispatcher_v1.py; Lead #224 merge | exactly 12 bodies per positive boundary; at exact midnight writes core_activity_day_snapshots_v1 (full character snapshot) | engineering B finite food/rest/water/work and shared 12-body physical time now integrated; short bounded fixture evidence | B has a completed 30-day hunger cohort; B has a certified 90-day world; fixture-approved explicit offline decisions demonstrate independent cognition |

**Immutable boundaries / status:** Source main@a83c80ed has V3_START_UTC=2035-01-01 and V3_END_UTC=2035-01-31 in app/simulation/causal_time.py; B admission and advance also require the endpoint <= V3_END_UTC; RC3 day evidence has DAYS=30 and 31 allowed boundaries. Thus **R90 and B90 are not executable under the present signed contracts**. Extending this requires explicit Core-owned versioned 90-day clock and day-history contract, owner agreement, reverified tests and independent QA. Do not change constants from the Research branch. No RC3-vs-B writer migration: the two enrollment modes are mutually exclusive.

Legacy threshold is not a single thing:
1. app/simulation/economic_bottleneck_audit.py classify_food_access uses **hunger >= 0.75** for its field named severe_hunger; household_access_summary aggregates this by day over active household requests. This generated the *historical* severe hunger counts, including 153/180 in the 16-world food study. It is **NOT** the RC3 definition.
2. app/experiments/renewable_economy.py additionally records daily severe_hunger_residents_12 at **hunger > 0.9** over all persisted 12 residents. This is a *different metric*, at the legacy driver's closing snapshot, not automatically a certified UTC midnight.
3. app/experiments/physiology_supply_audit.py uses hunger > 0.9 at **pre-work** among distinct employed workers; this is a workplace gate diagnostic, not end-of-day hunger.
4. RC3's exported strict endpoint is hunger > 0.9 at authoritative UTC end, not >=0.9 and not the legacy 0.75 threshold.

Historic seed77 Civilization v2 Action #43018162273 at source 565d7f40090fb035a0b563469418b3fa7e26cdf1 requested 90 reporting days with 40 inhabitants and 12 ticks/day but actually advanced **355.009 virtual days**. It must be labeled 90 *requested reporting intervals*, NOT 90-day biological exposure and not an admissible hunger benchmark.

## 3. Time, census and denominator contract

Define D in {30, 90}, t0 as the signed authoritative UTC starting instant, and t_k = t0 + k x 86400 exact **persisted elapsed seconds** for k=0..D. Each day k is [t_(k-1), t_k). For matched proposed R/B scenario t0=2035-01-01T00:00:00Z:
- D30 end-exclusive 2035-01-31T00:00:00Z; 2,592,000 seconds; last-ten days 21..30 = [2035-01-21, 2035-01-31).
- D90 end-exclusive 2035-04-01T00:00:00Z; 7,776,000 seconds; last-ten days 81..90 = [2035-03-22, 2035-04-01). These D90 instants are **proposal only**, not supported R/B run arguments today.
- Mid-run termination, nonprogress or missing snapshots cannot silently produce D full days. Report reached k and technical eligibility separately; an actually collapsed but continuously advanced world contributes every recorded resident-day and is not survivor-filtered.

Let N0 be the full *opening* census of persistent world-resident identities, independent of workplace or buying invitations. Require exactly one attributable day-end body per person per scheduled day. Denominator N0 x D applies **only to a technically complete world**. For the specific families:
- legacy historical 3-firm household-access cohort: N0_access=6; 6x30=180, 6x90=540 **potential**, only if a validated true-90-day trace exists;
- legacy all-resident 12-body view: N0=12; 12x30=360, 12x90=1080 **potential**, with independent UTC/identity checks;
- RC3 and B opening census: N0=12; 360 and 1080 **planned**, with R30 historical exposed proof but NO R90/B90 evidence;
- historical 40-person civilization: N0=40; 40x30=1200, 40x90=3600 **potential**, but the cited 355.009-day run is ineligible for both horizons.

For any real future death, departure, incapacitation or permanently inactive resident: the **initial-census denominator stays fixed**, track existence/eligibility/survival/status separately; never count an unknown missing hunger value as 0, 1, or removal from N0. Because current R/B evidence expects a complete fixed 12-person census, missing a body is a technical HOLD. Report food invitation/participation/paid-food cohort counts as separate numerators/strata; H6 means six invited buyers but does NOT change R's hunger denominator of 12.

## 4. Outcome definitions frozen *before* any new research

**Primary** at exact end of real day k: H_(i,k) = 1 when the **committed authoritative** body hunger(i,t_k) > 0.9, otherwise 0. A missing/nonfinite/out-of-range body is invalid, never negative. Define world-level severe_hunger_person_days = sum_i,k H_(i,k); rate = sum H / (N0 x D). Record numeric counts and denominator, threshold operator, horizon and sampling clock **together**. World-day prevalence = sum_i H_(i,k)/N0. Preserve resident pseudonyms, raw hunger value and day index in protected sanitized export.

**Predeclared secondary**: compatible end-of-day prevalence at hunger >= 0.75; per-resident number of severe days; longest consecutive run of strict severe hunger; first strict severe day, including never-event right censor; last-ten strict severe person-days / (N0 x 10); initial-to-day30 and day30-to-day90 trend **only where both true horizons exist**; day-end thirst >0.9, energy, acute fatigue and genuine recovery. A distinct **prework** severe/work gate has its own observation timestamp and worker denominator; never substitute it for midnight samples.

No claim of continuous 24-hour exposure from a midnight snapshot. If interval-wide severe-hunger *seconds* are later desired, require a separately approved event/time integrated body trajectory measure with every discontinuity at real completed consumption; do not interpolate from daily endpoints or treat clamp at hunger=1 as evidence of the whole previous day's state.

Nutrition secondary: paid-and-eaten person-days require a linked funded purchase, private ownership, legally **committed eat** and authoritative body effect, counted once per person/day even for multiple portions. Report distinct people, portions, offers, completed production, wages, finite harvest, sleep, drinking, denials/refusals and available stock separately. Legacy public pantry eating must be reported as **public/subsidized**, never paid-and-eaten. B purchase is a 300-second attempt; purchased food held or refused is not nutrition. One grain unit is not one purchased or eaten portion.

## 5. Initial conditions and comparability manifest

For every world capture **before first treatment-sensitive decision**:
- immutable base HEAD SHA, scenario version/path/content SHA-256, workflow path/run ID/job status, code and adapter/fingerprint versions, evidence contract; provider/offline policy and any exposed-seed history;
- authoritative t0, tick and tick duration; exact 12 (or legacy 6/40) opening identity/role/location/age/body snapshots with hunger, thirst, energy, health, acute fatigue, body mass and adaptation/carry as applicable; independent initial state hash;
- seed, opening initial_fatigue flag **and actual numeric physical values**; in RC3 initial_fatigue=false means E1.0, true sets **energy 0.15 only**, not high acute fatigue. No semantic conflation with an unspecified legacy fatigue regime;
- 12 opening roles (6 managers, 6 independent contracted workers) in RC3; full work contracts, local actor/public opportunities, seller and buyer ordering, consent fixture/policy and rights; do not treat B fixture decisions as autonomous;
- initial source capacities and units, regeneration, local water (ml), beds, grain/flour and pantry, reservation and loan state, company capital, wallets/treasury, price, recipe/yield, nutrition relief and actual eat/drink/sleep duration, every scenario flag and scheduler calendar;
- initial ledger bridge, no unearned money, opening inventories, material identity/provenance, resource location and actual access, and owner contracts.

**Verified current executable opening defaults, not a substitute for persisted opening proof:** app/domain/models.py BodyState defaults to age_days=18x365, health=1.0, energy=1.0, hunger=0.0 and thirst=0.0; app/experiments/civilization.py initialize creates such bodies at 2035-01-01 with three locations. In an ordinary legacy three-firm renewable trial, six employed manager/worker participants are the household-access sample and all twelve residents still exist. app/experiments/renewable_economy.py initial_fatigue=true sets energy=0.15 **for these employed actor IDs**, not necessarily every resident of a 12-person legacy world; other bodies retain their original initialization. In the six-firm RC3 fixture this intervention covers all 12 employed people. It does not set a positive acute-fatigue load. Legacy baseline/finite pantry/firm counts, nutrient density, source regeneration, time-bearing switch and opening wallet are experiment-flag dependent; the 16-world findings must be joined to their exact historical commands and JSON reports rather than substituted with today's defaults. The old 40-person Civilization v2 case additionally differs in population, number of firms, initialized raw material and no demonstrated household nutrition cycle. Thus identical seed numbers are **not** identical initial worlds.

**RC3 candidate anchor only** (docs/experiments/RESEARCH_V3_RC3_FREEZE_CONFIG.json, unratified): 12 people, 6 firms, 6 finite grain sources (each capacity12 / opening6 / R6), three places, initial firm grain20 and retail flour0 each, capital 2,500 minor/firm, 100 minor/resident after funded distribution; all 12 opening bodies physical profile 70kg, skeletal muscle25kg, fat15kg, 0.5 capacity, E1.0 or E0.15. Five candidate P/H/R arms and seed plan are unchanged; this document does NOT ratify them. Opening public pantry0. For B, do not assume these conditions automatically hold: record a **separate** B physical/economic fixture and check local water/ownership, rest capacity and signed food loop.

**Comparison eligibility matrix**:
- L30(6, >=.75, legacy closing) vs R30(12, >.9, UTC midnight): **NO pooled rate or causal comparison**. At most retain labelled side-by-side historical reference. Re-derive L from verified all-12 UTC-aligned raw persisted bodies if genuinely available; if not, NO common endpoint.
- L90 historical 40-person seed77 run vs any R/B: **REJECT** as true-90 because 355.009-day clock; other 90-day L runs require individual elapsed-seconds + census + threshold audit.
- R30 vs B30: **DESCRIPTIVE ONLY** after same 12-census, same t0, exact boundary proof, fully disclosed opening state and physical/accounting differences; cannot identify overlap as the sole treatment.
- R90 vs B90: **NOT CURRENTLY EXECUTABLE/IDENTIFIABLE**; needs new signed Core 90-day architecture and evidence chain.
- Same-family matched 30/90 treatment pairs: scientifically testable **only** with identical source SHA, policy/fixture, population, start bodies and resource/endowment/opportunity fingerprint apart from the one signed intervention. The factorial or P/H/R design, overlap, water and buyer order remain separate scientific questions and need distinct pre-approved controls. 30 and 90 outcomes of the same world are repeated measures, not two independent worlds.

When data are comparable descriptively, produce both numeric day-end thresholds from the *same actual bodies*, common resident/UTC census, distributions (not only totals), and unadjusted fixed-baseline coverage. Never post-stratify by those who survived, chose work, or bought food. No pooling across families for significance testing.

## 6. Read-only evidence, audit and missingness gates

Minimal required prospective sanitized artifacts per world:
- manifest.json: SHA/branch, scenario hash, initial-census N0, family and schema, prereg/version/permissions, source/workflow/run ID, exact t0/tend, expected and observed elapsed seconds, seed/stratum and exposure history;
- opening.json: opening 12 (or explicitly non-12) body snapshots, signed origin inventory/cash/beds/water and paired equality/exclusion attestations;
- daily_bodies.jsonl: exactly N0 x D rows with world pseudonym, resident pseudonym, actual UTC boundary, day 1..D, authoritative cause/boundary ID and body hunger/thirst/energy/fatigue, *without prompts, cognition, private memory or secret credentials*;
- action_receipts.jsonl: sanitized committed/declined/rejected buy, paid-owned-eat, sleep, drink, harvest, production and payroll with causal IDs/durations/owner/material/ledger joins; distinctions between offered, started, completed and merely theoretically available;
- aggregate.json: primary and secondary numerators/denominators, last-ten window, all worlds including failures; audit.json: time/history/12-body/resource/water/cash/food/restart/replay/observation checks, exact missingness and exclusion reasons; provenance SHA-256 hashes.

**RC3** read-only exporter must verify immutable opening+30 day chain, timestamp, 12 people, body hashes and receipts; never reconstruct days after the fact. **B** day snapshots are stored by Core at exact midnight in core_activity_day_snapshots_v1; before calling any B study dataset authoritative, independently verify opening and every midnight, boundary receipt link, full 12-body CAS/physical carry and terminal clock, idempotency and same-writer transaction. The current B table is NOT automatically the RC3 append-only hash chain; a new read-only, versioned B validator is needed for equivalently rigorous provenance. **Legacy** daily report aggregates are not a substitute for committed raw UTC bodies.

Technical **PASS** requires true D-day clock, full census/time coverage, authoritative same-writer days and source/event/meal joins, conservation, same-day uniqueness, read-only observer, negative fault/restart/replay tests and final-SHA CI/QA if code is changed. Technical success does NOT require low hunger or working markets. Invalid evidence => TECHNICAL HOLD, not a zero numerator and not a scientifically adverse outcome. Valid complete world with every person hungry, refused work, empty pantry or no sales => report that **negative scientific result** without excluding it. Report partial observation as partial **diagnostic only**, never a full D denominator.

## 7. Controls and analysis decision (NO RUN)

**Positive measurement controls to be checked in a future authorized focused suite:** exact midnight boundary changes and resident-level hunger transition due to a real purchased-and-eaten action; a resident with hunger exactly 0.9 is NOT strict-severe, one at exactly 0.75 IS legacy-threshold severe; H6 invitation does not suppress six residents' bodies. **Negative controls:** missing/moved/replayed/duplicate day record, changed timestamp, one absent body, corrupted hash, synthetic prior day, B snapshot copied into RC3, 90-day horizon via 90 scheduler iterations, purchase without consumption, unowned food, free pantry mistaken for paid meal, partial SQL rollback, inconsistent material/wallet/water and observer mutation all fail closed.

Future descriptive tabulation by **family x horizon x scenario x seed x stratum**: planned N0 x D, observed validated count, strict-severe count/rate, >=.75 count/rate, last-ten burden, first severe day and body/food/physiology diagnostics; no seed is silently missing. For legitimate matched contrasts, use per-world paired differences with seed/stratum blocks, plot or tabulate the distribution and failure cases and quantify uncertainty only if the approved count of independent worlds justifies it. A two-seed bridge, a single exposed seed77 and days nested in one world have no defensible general p-value or CI. Keep separately labelled **preregistered**, **exploratory** and **post-hoc** analyses. Any threshold, horizon or sampling change after outcome review requires a new version and exposure register, never silent retroactive editing.

**Known historical context only, not fresh research:** legacy 16-world food study #43995073326 records 30 scenario-day household-access series (six active participants and >=.75 threshold); RC3 exposed seed77 joined one-world run #44257393229 at dd90440fbeab595d80178b983ea1a03aad923f35 reported 336/360 strict severe days and 12 genuine paid-and-eaten person-days over real 2,592,000 seconds. The B integration main merge #224=a83c80ed passed scoped engineering CI at source head 0dba760a849fee0bdffeab798a63a7bff7008066 (Actions #44404010101), **not** a D30/D90 hunger outcome.

## 8. Acceptance, owners and current verdict

**Research** owns this measurement contract and later read-only audit. **Core** must ratify versioned D90 horizon/whole-population day storage, and stronger B evidence validator if a 30-day B study is proposed. **Biology** must sign both mode-specific body/needs equivalence and interpretation of E0.15, water, sleep and actual nutrition; **Economist** must sign buyer, price, pantry, material/owner and paid-eaten provenance. **Cognitive** reviews any new voluntary decision policy. **QA** independently verifies data quality, rollback/replay and negative tests on final candidate SHA. **Lead** alone approves a scientific freeze, seeds/world count, workflows, costs and any first study run. No new worlds, 80-world cohort, new seeds, paid LLM, production law, synthetic history, CI/workflow trigger or main merge is authorized here.

**Verdict:** measurement definitions and non-comparability diagnoses **PROTOCOL-READY FOR OWNER REVIEW**; **R90/B90 EXECUTION HOLD** (hard-coded 30-day contracts); **cross-family causal inference HOLD**; **all new 30/90 hunger research NO-RUN**. No artifact or documentation PR changes that status.

## 9. Exact source references as inspected

- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/app/simulation/economic_bottleneck_audit.py
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/app/experiments/renewable_economy.py
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/app/simulation/causal_time.py
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/app/simulation/v3_day_evidence.py
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/app/simulation/resident_activity_lifecycle.py
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/app/experiments/rc3_study_evidence.py
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/docs/experiments/ANALYSIS_ENDOGENOUS_FOOD_CAPACITY_30DAY.md
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/docs/experiments/ANALYSIS_SEED77_90D.md
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/docs/experiments/RESEARCH_V3_RC3_FREEZE_CONFIG.json
- https://github.com/Blovikos/artificial-civilization-engine/blob/a83c80edb7b8aa2936ecfada847281fabd6aebb2/docs/specifications/OPTIN_B_RESIDENT_LIVELIHOOD_DISPATCHER_V1.md
