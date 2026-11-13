# Development Roadmap

**Document status:** Working plan  
**Version:** 0.1

This roadmap is a sequence of validation stages, not a delivery promise. Estimates are deliberately omitted until the first implementation reveals the actual pace and complexity.

## Stage 0 — Engineering foundation

- [x] Create repository.
- [x] Establish product charter and initial architecture.
- [ ] Set up local Python environment.
- [ ] Add package structure, configuration, logging, and test runner.
- [ ] Define initial domain models and event schema.
- [ ] Document first architecture decisions.

**Exit condition:** a clean project skeleton with clear boundaries and a runnable test command.

## Stage 1 — One persistent inhabitant

Implement:
- world state and simulation clock;
- one persistent inhabitant identity;
- minimal body and psychological state;
- needs and a small goal model;
- observations and bounded perception;
- episodic memory with provenance;
- candidate decisions and action validation;
- event log and save/restore.

**Exit condition:** a complete, inspectable event-to-action loop survives application restart without losing identity or state.

## Stage 2 — Small-scale social interaction

Expand to a handful of inhabitants:
- asymmetric relationships;
- direct communication;
- observation of others;
- information transmission and distortion;
- [x] direct-observation ownership awareness with evidence-backed, revisable beliefs;
- [x] persistent ownership requests with explicit owner acceptance or refusal;
- [x] optional owner-side autonomous response decisions with private bounded context, defer/decline/accept outcomes, and persisted cooldown scheduling;
- [x] optional asymmetric social reactions to ownership outcomes, with independent participant assessments and atomic relationship persistence;
- initiative, refusal, and silence;
- [x] provider-driven social opportunity discovery constrained to each inhabitant's learned map and known acquaintances;
- [x] optional autonomous social mobility and mutually assessed co-located encounters, using known routes and independent participant decisions;
- [x] optional provider-driven everyday activity selection and execution for environment-defined local activities;
- memory of interactions;
- independent goals and conflicting interests.

**Exit condition:** inhabitants can develop different relationship histories and make decisions based on their own knowledge and experience.

## Stage 3 — A minimal functioning community

Introduce only the mechanisms required for a small community:
- households and shared spaces;
- work and basic production;
- [x] explicit object ownership and co-located transfers (Resource & Ownership v0);
- [x] zero-balance wallets, explicit audited funding, balanced ledger transfers, and local whole-object market purchases (Economic Foundations v0);
- [x] stackable inventories, carried-versus-stored resources, partial handovers, reserved local resource offers, and atomic partial-quantity purchases (Inventory & Resource Exchange v0);
- [x] scenario-defined production recipes, local input reservations, cancellation, optional facility checks, and virtual-time completion with output creation (Production Foundations v0);
- [x] local job postings, voluntary applications, skill-gated hiring, persistent employment contracts, autonomous job search and hiring decisions, time-integrated work actions, atomic payroll, recurring weekly shifts, attendance, unpaid breaks, continuous-work limits, and bounded overtime (Employment, Autonomous Labor & Shift Operations v0);
- [x] persistent organizations with treasuries, founder/manager/worker memberships, location-bound facilities, organization-owned stock, and production orders that require member labor contributions (Organizations & Labor-Driven Production v0);\n- [x] organization-owned job postings and contracts, manager-authorized hiring, treasury payroll, and time-integrated productive work with atomic output creation (Organization-Integrated Employment & Productive Work v1);\n- [x] organization-to-organization procurement, character retail purchases, reservation-backed local listings, ledger-settled sales and operating expenses, cash-flow reporting, liquidity assessment and opt-in autonomous enterprise operation decisions (Autonomous Enterprise Operations v0);\n- [x] recipe-demand planning, reservation-aware local input procurement, persistent same-organization inter-facility logistics over personally learned routes, and virtual-time cargo settlement (Supply Chain & Logistics v1);\n- [x] escrow-backed inter-enterprise remote contracts, distinct carrier service payments, employed-driver dispatch, virtual-time delivery, deadline defaults and buyer refunds (Inter-Enterprise Freight v1);\n- [x] treasury-funded inter-enterprise credit offers, virtual-time installments and default/recovery, and deterministic local inventory-and-reserve-based enterprise decision provider (Enterprise Credit & Strategy v1);\n- deferred: vehicle movement, contractual priority, collateral, complex pricing, creditor law, bankruptcy and richer coordination;
- simple social norms;
- life events and a limited biological lifecycle (virtual-time age progression, configurable life stages, and opt-in individualized physical growth, and explicit physical-condition assessment, exercise load, fatigue, recovery, and coarse adaptation are implemented as foundations).

**Exit condition:** community-level outcomes arise from individual activity and resource constraints rather than manually authored sequences.

## Stage 4 — Institutional and economic complexity

Potential additions:
- more complete production chains;
- firms and labor markets;
- formal institutions and governance;
- law and dispute resolution;
- education, science, media, and culture;
- political organization and collective conflict;
- multiple settlements and regions.

Each domain requires explicit models and validation. Do not add a subsystem merely because it appears on this list.

## Stage 5 — Scale and research platform

Long-term research directions:
- larger populations and hierarchical simulation fidelity;
- multiple cities and states;
- advanced biological and cognitive models;
- generations and long-term historical development;
- provider/model benchmarking and optional self-hosted models;
- experiment branching, population analytics, and visualization;
- performance optimization based on measured bottlenecks.

## Cross-stage validation requirements

At every stage, test:

- **Continuity:** identity and state survive save/restore.
- **Epistemic boundaries:** no access to information unavailable to the inhabitant.
- **Provenance:** memories distinguish experience, observation, report, and inference.
- **Causality:** actions change the world only through valid rules.
- **Agency:** inhabitants can initiate, decline, defer, or revise actions.
- **Diversity:** identical initial conditions can produce different trajectories, while outcomes remain explainable.
- **Consistency:** repeated processing does not accidentally duplicate effects.
- **Observability:** important decisions and state transitions can be inspected.
- **Cost control:** model calls are measured and bounded.

## Explicitly deferred

Until there is a working small-scale loop:
- 10,000-agent population targets;
- realistic modern Earth at full geographic and institutional detail;
- full industrial supply chains;
- custom foundation-model training;
- distributed infrastructure;
- production-grade 3D rendering;
- autonomous connections to real-world services.

The long-term ambition remains a full artificial civilization. Deferring these items is an engineering strategy, not a change in the project's purpose.


## Planned integrated civilization experiment

Before wider scaling, create a reproducible 3-settlement 30–50-resident, 6–10-enterprise simulation over 90 virtual days, with daily economic/behavioral telemetry and strict ledger/inventory/causality/privacy audits. Distinguish technical invariants from legitimate economic collapse. See [Civilization Integration Experiment v1](experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md). This is an experiment plan, not a completed run.


## Civilization integration harness (initial executable slice)

- [x] A headless CLI seeds three settlements, persistent inhabitants, enterprises, inventories and audited initial funding; it runs the ordinary WorldSimulationScheduler and reloads the world from SQLite midway.
- [x] Offline CI smoke on Python 3.11/3.12, daily CSV/JSON output, financial ledger and stock-conservation checks.
- [x] Optional replaceable OpenRouter/NVIDIA Nemotron proposal adapter, strictly opt-in with environment key and call/token budgets.
- [ ] Extended genuinely self-sustaining 90-day production/labor/freight cycle, full invariants, fault scenarios, multiple seeded comparisons, reproducible canonical event trace and long-run performance thresholds.

See [experiment runbook](experiments/OPENROUTER_NEMOTRON_RUNBOOK.md).


- [x] First real optional Nemotron integration smoke passed, with explicit valid/rejected model outcome accounting (2026-11-11, Actions `43014845256`).
- [ ] LLM Decision Reliability v1: strict structured output, one capped format-only repair attempt, and separate malformed/recovered/validated telemetry (this change awaiting CI).
- [ ] Full 90-day scenario with genuine autonomous labor, production, freight and social telemetry; smoke success alone is not equivalent.


- [ ] Civilization integration v2: real staffed employment/production/wages, deterministic conditional opportunities, per-day stock-flow and ledger audits, and CI smoke (implementation under review).
- [ ] Full 90-day multi-seed comparison, real sustained production/consumption, complex social cycle, fleet logistics and stress scenarios; do not conflate unit smoke with this milestone.


- [x] First long-running seed-77 civilization evaluation executed; uncovered critical virtual-time discrepancy (90 requested reporting intervals = 355.009 virtual days), low work opportunity rate and finite nonrenewable inputs. See [long-run findings](experiments/ANALYSIS_SEED77_90D.md).
- [ ] Correct authoritative clock-based experiment horizon, add cause-specific inactivity diagnostics and manual bounded OpenRouter-vs-deterministic seven-day comparison (under CI review).
- [ ] Subsequent multi-seed 90-day *actual calendar-time* evaluation, endogenous supply and demand, transport, social behavior and production reinvestment.


- [ ] Voluntary workplace attendance & economic intent v1 (implementation under CI review): scenario-level individual choices based on personal wage/needs/schedule and known routes, plus nonbinding local opportunity cues for enterprise LLM decisions.
- [ ] Extend beyond scenario scaffolding to negotiated work/life preferences, wage utility learning, persistent personal daily planning and multi-seed 90-day trials with paid labor and AI strategy comparison.


- [x] Voluntary local livelihood attendance v1 and market-intent cues merged (PR #13); provisioned scenario with finite local eat/drink, resource audits and calibrated virtual action duration merged (PRs #14–15).
- [x] Matched seed-77 seven-day trial showed 8 → 16 paid productions, 44 → 0 worker absence, but 0 actual commutes and increased manager absenteeism. See [field results](experiments/ANALYSIS_LIVELIHOOD_SEED77_7D.md).
- [ ] Autonomous manager return, personally learned multi-hop commuting, adequate rest and actually paid/replenished nutrition; multi-seed 90-day sustainability evaluation remains open.


- [ ] RouterAI paid-provider migration: separate secret, non-thinking Qwen3 Instruct default, per-run selectable Gemma/DeepSeek, manual-only paid workflows. Under CI review; historical OpenRouter experiments remain distinct.
- [ ] Matched-cost multi-model benchmarking of truthful, actionable enterprise decisions and long-run agent sustainability. Do not equate paid LLM response validity with increased productivity.


- [ ] Paired enterprise model Qwen/Gemma evaluation: five identical local cases, separate authoritative SQLite state copies, bounded paid inference and explicit post-execution conservation checks. Pending PR CI and live outcome; see [protocol](experiments/ROUTERAI_QWEN_GEMMA_PAIRED_PROTOCOL.md).


- [x] Paired enterprise Qwen/Gemma test merged, Python 3.11/3.12 passed (316 each), and live RouterAI run [43089676740](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43089676740) completed: 5/5 valid operations each, Qwen 2 purchases, Gemma 0 purchases, both safe. [Full results](experiments/ANALYSIS_ROUTERAI_QWEN_GEMMA_PAIRED_V1.md)
- [ ] Compare profit, repeated sales, and input availability after actual demand emerges; test more seeds and model settings with equal call budgets. Current five cases do not establish an overall model ranking.


- [ ] Wage-funded 14-day trade: workers' explicit public local flour/ingot demand, 28 capped decisions per model, independent initial-state clones, payroll, real purchases and material-conserving inventory. Implementation pending CI; [trial protocol](experiments/ROUTERAI_FORTNIGHT_WAGE_DEMAND.md).
- [ ] Turn privately owned purchased flour into real bodily sustenance through explicit physical actions; introduce earned wages, production input costing, valuation and consumption before measuring economic profit or self-sustaining households.


- [x] Verified two-week wage-funded market [43092709282](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092709282): Gemma 8 actual household purchases/1,095 minor RUB sales vs Qwen 0, both 28/28 schema-valid responses, one real initial world per model and balanced accounts; [full report](experiments/ANALYSIS_ROUTERAI_FORTNIGHT_QWEN_GEMMA.md).
- [ ] Provide managers with **true unreserved inventory** and actionable domain rejection subcodes; cancellation/repricing of outstanding offers rather than blindly relisting restricted stock.
- [ ] Household physiological consumption from purchased inventory, work/payroll-driven savings and real input acquisition costs; measure multi-seed return on operating capital rather than treating endowed stock as free profit.


- [ ] Reserve-aware market and owned-food physiology: locally exact unreserved stocks, own offer cancellation/repricing and deduplicated transactional flour consumption integrated into wage-funded trial. Pending CI; [specification](specifications/RESERVE_AWARE_COMMERCE_AND_OWNED_FOOD_V1.md).
- [ ] Autonomous resident food selection, purchase and physical consumption via ordinary actions, with cost-basis accounting and renewable household sustenance.

- [x] Enterprise historical cost-basis foundation: paid procurement carries integer inventory cost, cost is conserved through partial sales and labor-gated production, with explicit unknown-cost coverage and direct-material gross margin (PR CI Python 3.11/3.12 verified). See [spec](specifications/ENTERPRISE_INVENTORY_COST_BASIS_V1.md).

- [x] Enterprise operating/financing cash bridge with ledger reconciliation and explicit unknown transaction categories (PR CI Python 3.11/3.12 verified). See [specification](specifications/ENTERPRISE_CASH_RECONCILIATION_V1.md).

- [x] Production payroll attribution v1: real work-to-order wage records, atomic paid labor mapping, remaining nonproductive wages and explicitly unattributed labor (PR CI Python 3.11/3.12 verified). See [specification](specifications/PRODUCTION_PAYROLL_ATTRIBUTION_V1.md).

- [x] Direct labor capitalization and conservative limited operating contribution (PR #26, Actions 43104784262 Python 3.11/3.12 successful). Completed orders close direct material and truly paid wages to one inventory cost; unknown contributions stay unknown. See [specification](specifications/DIRECT_LABOR_CAPITALIZATION_V1.md).

- [x] Finite regenerative world sources with daily ledgered ecological replenishment, authorized local extraction and offline 30-day paid-work/retail conservation trial (PR #27, Python 3.11/3.12 CI #43106322526 succeeded). [Specification](specifications/RENEWABLE_LOCAL_INPUTS_AND_30DAY_ECONOMY_V1.md).

- [x] Two independent 30-day renewable-input wage/household trial seeds (77/88) succeeded on GitHub Actions Python 3.11 and 3.12: **90 paid orders + 90 completed work sessions** per seed, monetary conservation. [Detailed report](experiments/ANALYSIS_RENEWABLE_30DAY_SEEDS77_88.md). Not a proof of autonomously profitable long-run economics.

- [x] Local bounded adaptive enterprise listing/pricing and ecological extraction based on locally available resources; 90-day baseline/scarcity/drought matrix and strict daily audits (PR #28, Python 3.11/3.12 CI #43108761728 successful). [Specification](specifications/LOCAL_ADAPTIVE_ECONOMY_90DAY_V1.md).

- [ ] Expand from scenario-managed work and demand notices to genuine individual actor-proposed harvesting, employment and nutrition with verified multi-seed crisis recovery and sustained operating capital. [Stress findings](experiments/ANALYSIS_LOCAL_ADAPTIVE_90DAY_STRESS_V1.md).

- [x] Individual replaceable local food choices and authoritative purchase/physiology; PR #29 passed Python 3.11/3.12 in Actions #43110303473. Extended 90-day scarce-input individual mode runs in standard CI. [Spec](specifications/INDIVIDUAL_HOUSEHOLD_FOOD_CHOICE_V1.md).

- [x] Individually chosen local paid work and bounded organization extraction with refusals; combined 30-day nutrition and conservation trial (PR #30, Python 3.11/3.12 Actions #43111688877 successful). [Spec](specifications/INDIVIDUAL_ECONOMIC_WORK_AND_EXTRACTION_V1.md).

- [x] Individual work, harvest and food choice integration passed Python 3.11/3.12; **90-day crisis experiments produced only 5 paid jobs and 4 purchases per case**, while resource/money audits remained correct. [Field report](experiments/ANALYSIS_INDIVIDUAL_AGENCY_90DAY_V1.md).
- [ ] Fix observed voluntary-work and extraction collapse through individually motivated nutrition/rest, visible job/harvest opportunities, learning from refusal and local coordination; re-run paired multi-seed controls without forced successful outcomes.

- [ ] Bounded pre-committed shift attendance, observed excuses, graduated warnings and dismissals with honest payroll/no-fine semantics; individual choice stress test (pending CI). [Spec](specifications/GRADUATED_ATTENDANCE_AND_DISCIPLINE_V1.md).

- [ ] Verify work attendance against immutable work records before sanction and reject early no-show accusations (pending PR CI). See [discipline specification](specifications/GRADUATED_ATTENDANCE_AND_DISCIPLINE_V1.md).

- [x] Release real public job vacancies after labor dismissal/voluntary resignation, plus privacy-bounded consensual local replacement hiring and atomic production membership (PR #33, GitHub Actions #43119584716 Python 3.11/3.12 successful). [Specification](specifications/LOCAL_REEMPLOYMENT_AFTER_DISCIPLINE_V1.md).

- [ ] Integrate character-led nutrition/rest and public hiring responses in multi-seed crisis experiments; compare economic recovery against disciplinary-only baseline without artificial replenishment.

- [x] Actor-private eating and actual physical sleep with once-per-day replay protection, 30-day trial and paired 90-day finite-food fatigue controls. PR #34, Python 3.11/3.12 CI #43122917204 successful. [Stress report](experiments/ANALYSIS_PRIVATE_CARE_90DAY_STRESS_V1.md). Sustainability remains unresolved. [Specification](specifications/INDIVIDUAL_RECOVERY_AND_CRISIS_CAUSALITY_V1.md).
- [ ] GUI / observer client **after the core actor loop matures**: read-only map, inhabitants, private/public visibility boundaries, real-time events, company financial and ecological charts, and replayable offline experiments; actions later via permissioned API. Keep simulation headless and independent of rendering/provider.

- [ ] Close the next economic coordination gap: manager-earned personal income, visibility-bounded new job discovery after vacancy reopening, actor-specific work/food/care plans and unified causal action time; verify recovery against matched finite-resource crisis controls.

- [x] Completed-order, real-payroll-backed management service income and local voluntary vacancy responses; 30-day integration and matched 90-day scarcity/drought CI Python 3.11/3.12 successful (PR #35, Actions #43125695737). No improved 90-day production; 0 rehires when 0 layoffs. [Report](experiments/ANALYSIS_COORDINATED_MANAGER_INCOME_90DAY_V1.md). [Spec](specifications/LOCAL_COORDINATED_MANAGEMENT_AND_REHIRING_V1.md).

- [ ] Make workforce shocks and rehabilitation causally observable: equally seeded worker departures or injuries, actor-visible vacancies, individual applications/recovery, newly issued attendance obligations and paired multi-seed resumption tests without forced hires or extra money.

- [x] Workforce shock recovery v1: exogenous worker departure, genuinely public replacement with prospective attendance duties, controlled paired scarcity/drought 90-day experiments. Python 3.11/3.12 CI #43127836929 successful; 1 voluntary replacement hire per treatment, but no production recovery (3 orders, 2 purchases in all runs). [Analysis](experiments/ANALYSIS_WORKFORCE_DEPARTURE_90DAY_V1.md). [Specification](specifications/WORKFORCE_SHOCK_AND_RECOVERY_V1.md).

- [x] Sequential private nutrition/rest recovery v1: independent post-meal voluntary sleep, real elapsed time and replay guards. Python 3.11/3.12 Actions #43131241470 successful. In matched 90-day workforce shocks output rose from 3 to 17/20 completed orders and purchases from 2 to 11/14, with no new cash or food; sustainability remains open. [Analysis](experiments/ANALYSIS_SEQUENTIAL_CARE_90DAY_V1.md). [Spec](specifications/SEQUENTIAL_PRIVATE_CARE_AND_WORK_READINESS_V1.md).

- [x] Parameterized finite-food stress and causal work-refusal telemetry: Python 3.11 and 3.12 Actions #43134385837 successful. Matched 90-day zero-public-meal trials yielded just 3 orders/2 paid purchases versus 17/11 scarcity and 20/14 drought with 72 starting meals. This confirms subsidy dependence under tested assumptions. [Analysis](experiments/ANALYSIS_FINITE_FOOD_DEPENDENCY_90DAY_V1.md). [Specification](specifications/FINITE_FOOD_WORK_READINESS_AUDIT_V1.md).

- [x] Private paid-morning nutrition v1: retain verified purchased flour overnight, independently eat it before the next shift, and compare 90-day zero-pantry scarcity/drought. Python 3.11/3.12 Actions #43138533215 succeeded: 6 real orders and 5 purchases vs. 3 and 2 in each original control. This is limited recovery, not sustained food independence. [Analysis](experiments/ANALYSIS_PAID_MORNING_NUTRITION_90DAY_V1.md); [specification](specifications/PAID_MORNING_NUTRITION_V1.md).

- [x] Integrate Gemini's standalone reporting tools from `test/newmsrobs`: fixed console newlines, recursive summary of arbitrary report counts with distinct last activity/economic days, offline HTML observer, verified synthetic 22-file CSV regression. Python 3.11/3.12 Actions #43142629823 successful. Actual original ZIP was not used as a fixture. [Guide](REPORTING_TOOLS.md).

- [ ] Transactional paid-food world time and post-meal voluntary sleep: same committed inventory, bodily physiology and global clock; true rollback and replay tests, paired 90-day zero-public-food 77/88 trials. Fast Python 3.11/3.12 unit gate precedes full matrix. [Specification](specifications/TRANSACTIONAL_PAID_FOOD_WORLD_TIME_V1.md). Pending CI.

- [ ] Actor-private anticipatory food purchasing and protected cash: optional local 1–3-day paid reserve, forward nutrition policy, genuine finite offers and 90-day matched no-public-pantry seed 77/88 comparisons. Python 3.11/3.12 CI pending. [Specification](specifications/PRIVATE_FOOD_RESERVE_PLANNING_V1.md).

- [ ] Aggregate food-access bottleneck attribution: classify hungry households by paid stock, true local sellable offers and actor-private wallet affordability (without leaking wallet or resident data to providers). Report shortage person-days, final paid trade and last actual production; test 90-day zero-pantry and synthetic partition fixtures in Python 3.11/3.12. [Spec](specifications/ECONOMIC_FOOD_ACCESS_BOTTLENECK_AUDIT_V1.md). CI pending.

- [ ] Matched local retail pricing and wage/cash-flow sensitivity v1: opt-in publicly bounded 95 versus alternative asking price, paired zero-public-food scarcity comparison, private affordability and cash conservation. CI Python 3.11/3.12 pending. [Specification](specifications/LOCAL_PRICE_CASHFLOW_SENSITIVITY_V1.md).


- [ ] Cross-seed ecological price robustness: up to eight actual deterministic matched-priced scenarios, zero public food, conserved earned-wage cash, individual hunger and paid purchase metrics, per-regime paired sign counts and strict study output auditing. Python 3.11/3.12 CI pending. [Specification](specifications/PRICE_REGIME_ROBUSTNESS_MATRIX_V1.md).


- [ ] Replaceable actor-local LLM enterprise proposals inside the authoritative renewable multi-day economy; manual 1–6 paid call RouterAI scarcity smoke, no paid CI, and independent parallel EPYC fast / dedik full GitHub Actions. Real households and work decisions remain non-LLM for now. CI Python 3.11/3.12 pending. [Spec](specifications/LLM_RENEWABLE_ENTERPRISE_INTEGRATION_V1.md).


- [ ] Actor-private LLM resident decisions in real local wage work, renewable harvesting, paid food market and physical recovery; shared request budget, no cross-resident prompt history, typed proposals and deterministic private fallback. Manually authorized max 6 enterprise + 6 resident paid model requests, offline Python 3.11/3.12 CI. [Specification](specifications/ACTOR_PRIVATE_LLM_RESIDENT_DECISIONS_V1.md).


- [ ] Persist replay-safe personally experienced economic outcomes (paid market, local extraction, physical recovery), evidence-linked private intentions, and bounded own-history context for LLM work/household/harvest/rest decisions. No global report injection, no fictional income or access, strict Python 3.11/3.12 CI. [Specification](specifications/PRIVATE_RESIDENT_EXPERIENCE_AND_INTENTIONS_V1.md).


- [ ] Audit immutable private daily firm treasury closes against actual wage, local sale, operating and financing ledger entries; introduce bounded conservative quote adjustment on own liquidity warning and sale-free period, with no invented profits, debts or bankruptcy. GitHub Actions Python 3.11/3.12 pending. [Spec](specifications/ENTERPRISE_CASH_RESILIENCE_PRICING_V1.md).


- [ ] Recoverable contractual borrower default: only authoritative unpaid defaulted loan status freezes new borrowing and discretionary company procurement, while sales/payroll/contractual repayment remain operational; private exposure, replay-safe transaction enforcement and real-revenue debt cure. No invented bankruptcy. Python 3.11/3.12 CI pending. [Specification](specifications/ENTERPRISE_DEFAULT_WORKOUT_CONTROLS_V1.md).


- [ ] Enterprise operational continuity: authoritative loan default prevents only *new* production orders; managers can persist voluntary pause/resume with replay-safe decisions; existing contracts, payroll, inventory and old orders remain authoritative; real sale/debt cure restores ability to operate. CI Python 3.11/3.12 pending. [Specification](specifications/ENTERPRISE_PRODUCTION_CONTINUITY_V1.md).


- [ ] Private three-close firm recovery strategy: opt-in conservative voluntary production pause on repeated real operating cash deficits, restart only on verified sales/cash recovery, continued owned-stock sales and strict default enforcement; no fictitious profit, free money, layoffs or legal bankruptcy. Python 3.11/3.12 GitHub Actions pending. [Specification](specifications/OWN_FIRM_RECOVERY_STRATEGY_V1.md).


- [ ] Real longitudinal enterprise survival science: matched 30–90-day authoritative baseline/recovery policies, firm-by-firm immutable cash-close validation, actual paid-food and hunger outcomes, pause/restart audits, no synthetic credit or free pantry, dedicated offline 30-day PR research artifact and manual 60/90-day horizons. Python 3.11/3.12 full/fast CI and study pending. [Specification](specifications/FIRM_SURVIVAL_LONGITUDINAL_STUDY_V1.md).


- [ ] Trace earned-wage circulation and food-access bottlenecks in actual 30–90-day actor-local markets: mutually exclusive no-listing/unaffordable/affordable/owned-food/not-hungry states, labor physiology and production barriers, conserved cash and zero free food, dedicated offline drought/scarcity report. Python 3.11/3.12 and research CI pending. [Specification](specifications/WAGE_FOOD_CIRCULATION_DIAGNOSTIC_V1.md).


- [ ] Ubuntu VPS migration, Linux-labeled independent fast/full Python 3.11/3.12 Actions and dedicated offline economic studies; actor-owned prework hunger/energy observation and matched initial-fatigue versus unfatigued 30/60/90-day real-economy probe, with no minted money, free food or forced employment. GitHub CI pending. [Spec](specifications/INITIAL_PHYSIOLOGY_SUPPLY_CAUSAL_PROBE_V1.md).


- [ ] Resolve the morning-purchase timing gap with opt-in *voluntary paid local food* before an ordinary worker shift, one shared household purchase per day, authoritative real time-consuming consumption and crash-safe market replay; matched 30–90-day evaluation without free meals, new wages or company omniscience. Python 3.11/3.12 and Ubuntu longrun CI pending. [Specification](specifications/VOLUNTARY_PREWORK_PAID_FOOD_V1.md).
