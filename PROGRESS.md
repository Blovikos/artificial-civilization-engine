> **Lead #263.** [Role-level paid access](docs/experiments/B_FOOD_ACCESS_263.md) adds an optional 20/100 management fee comparison on renewing worlds. Existing settlement and snapshot formats retained. No survival claim.

> **Lead #261, opt-in grain pair, pending review.** Repeated mill orders from finite paid field services, bounded recovery and a matched regeneration control. [Design and limits](docs/experiments/B_GRAIN_CYCLE_261.md). No population result.

> **Lead #259 – finite retail experiment (stacked on #258, unrun, HOLD).** Added paired withheld/listed mill output, private paid reserve and day-end hunger comparison. No measured improvement yet. See [design](docs/experiments/B_MILL_RETAIL_259.md).

> **2026-11-19 Lead #237/PR #246 integrated owner remediations; HOLD pending FINAL CI and QA:** Source base `main@9fa9adf8` after independent QA #250 merged; rebased B30/B90 candidate `fc200afa` combined with exact signed source deltas Core #251 `0c737d11` (seven Core-owned files including focused selection) and Economist #252 `d8714ef2` (two read-only report/test files). Core validates borrowed SQLite transaction query_only, prior DML and same-store identity; Economist validates offer seller SQL/JSON and original signed listing world/location/currency. Original owner exact-HEAD CI 4/4 on each source; **not** final combined CI. Independent QA #228 and owner integrated re-ACK, all four `paid-food-fast` / full `test` 3.11/3.12 on final PR HEAD required. No experiment run or scientific evidence of hunger improvement. Original Core/Biology/Economy laws, RC3 optimized dispatcher and SSD/ENOSPC CI retained.

> **2026-11-19 Lead #237 rebased B30/B90 integration candidate — ENGINEERING HOLD / NO MERGE / NO HEAVY:** Reassembled signed Core #232, Economist #233 and Research #230 source on main@e17dcf97 after DevOps #240 and Core #243 merge, preserving SSD/ENOSPC protection, fast-only RC3 30-day deselection and both full Python matrices. Shared observer snapshot ABI remains HOLD per Core #231 (borrowed read-only transaction and same-store DB identity). Economic provenance remains HOLD per Economist #226 (seller SQL/JSON and signed listing identities). No B30/B90 science or demonstrated hunger improvement. Independent Core/Economist repairs, exact-head four-job CI and QA #228 required. Old Lead PR #238 is superseded as integration base and not merged.

> **2026-11-19 CORE #241 / PR #243 — RC3 30-day CI hot path (QA gate pending):** Base `main@299ceb5f`. Profiled 2,455 dispatcher steps and 4,876 live slot searches: 849,849 SQL statements and 58,028 SQLite connects before. Same 30-day test with Core-only batched journal scan + 12-snapshot read retained all calls/31 UTC boundaries/372 rows and reduced to 179,764 SQL statements and 28,568 connects. Instrumented test was 109.18→75.11s (3.11), 116.50→74.86s (3.12), one sample each, with cProfile/tracing overhead. Intermediate runs #44458354691 and #44459633916 completed 4/4; they do **not** attest later final SHA. No schema/domain-law changes or scientific study. Independent QA/Lead and final exact-SHA 4/4 remain mandatory. See `docs/performance/CORE_241_RC3_DISPATCH_PROFILE.md`.

> **2026-11-19 DevOps P1 #239, PR #240 (first candidate CI verified; final docs-SHA CI and QA pending):** Source `main@5821af0df5ba777dcdb73435dfb1cd0687131611`; fast-only `--deselect` of the ~95s 30-day V3 dispatcher E2E (full 3.11/3.12 continues to exercise it). First candidate `f6e4b0cc294d74696ef4e4bbc8a69f229c341644` [run #44447044374](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44447044374) completed 4/4 success (+ classifier): fast 3.11/3.12 = 283 passed in 67.60/66.71s on perviy/tretiy; full 3.11/3.12 = 1218 passed in 242.88/247.11s on tretiy/perviy. Wall clock **6m41s** vs historical #236 **8m18s** (19.5% less, different SHA), still above 4–5m target. Historical main #44423437794 fast 148.64/157.34s, full 243.37/247.43s at 284/1218 tests; historical #238 #44443898737 8m08s at 397/1331. Single candidate benchmark = low statistical confidence, not a 3-repeat equal-SHA study. `xdist -n 4 --dist loadfile`, two ace-vps listeners, docs-only behavior, ENOSPC SSD temp/capacity/cleanup, heavy isolation remain unchanged. Subsequent docs-only follow-up produces a **new SHA requiring exact 4/4 revalidation**; independent QA + Lead approval still required. Core/QA long-test handoff [#241](https://github.com/Blovikos/artificial-civilization-engine/issues/241); see docs/DUAL_RUNNER_CI.md.

> **2026-11-19 DevOps P1 Issue #235 (PR candidate; CI acceptance pending):** Following recovered #234 `/tmp` tmpfs ENOSPC, canonical `tests.yml` is changed on isolated `devops/235-ssd-pytest-temp` branch to use an SSD-mount-verified, per-run/attempt/job temporary directory under each runner's `$RUNNER_TEMP`, explicit pytest `--basetemp`, byte/inode preflight, sampled disk telemetry, and `if: always()` job-owned cleanup. The 16-GiB/100,000-inode preflight floors are provisional until concurrent peak measurements. Ordinary 3.11/3.12 matrices and existing domain tests remain unchanged. Green 4/4 final-HEAD CI, perviy/tretiy mounts, and cleanup measurements are **NOT YET CONFIRMED**; see docs/DUAL_RUNNER_CI.md and Issue #235. No archived #234 evidence or host configuration changed.

> **2026-11-18 CORE #212 / integration PR #218 (engineering candidate, NOT MERGED):** main baseline `40ce2c78`; signed Biology #213 `968ecf44` and Economist #214 `593b39a5` integrated with Cognitive ACK #215. `ResidentLivelihoodDispatcherV1` admits explicit opt-in actor-private voluntary intents for overlapping 12-resident finite harvest, genuinely paid work, local 300-second buy, owned-food eating, finite drinking and 7200-second sleep under one Core SQLite writer and clock. Atomic versioned paid-B→livelihood migration preserves full 12-body CAS and rejects missing/downgraded enrollment; the restricted offline witness tests finite materials, real wages, race, rollback, reboot/replay and exact physiological person-seconds. This is NOT cognitive autonomy, a scientific cohort, or evidence of sustained hunger control. Merge stays HOLD until exact final-SHA 4/4 paid-food-fast/test on Python 3.11+3.12 AND independent QA. See docs/specifications/OPTIN_B_RESIDENT_LIVELIHOOD_DISPATCHER_V1.md and PR #218.

> **2026-11-18 Economist B buy owner closure (#211 / Lead 6985235405), PR #214 UNMERGED:** `economy.b_local_purchase_duration.v1` defines strictly 300 virtual seconds (min=max=300) for a voluntary one-unit local flour buy, bound to the accepted public offer, place, actor, Core fingerprint and UTC start/end. No sale, reserve, or clock change on acceptance. Terminal settlement revalidates offer, unchanged price, local seller stock, wallet and actual 300s occupancy; lawful cancellation, repricing, depletion and refusal can fail without payment. Existing RC3 slot purchases, Biology food duration and buyer-order factor are unchanged. Requires Core #212 typed acceptance+12-body time and independent integrated QA; no full B loop or scientific outcome is asserted. Exact final-SHA CI still required; older 156db5e green is not the new code's CI. Science HOLD / NO-RUN.

> **2026-11-18 Economist owner branch (#211), NOT MERGED/NOT INTEGRATED:** From exact main 40ce2c78199da860b7848e46c65bb5bae4aaee1a, proposed PR #214 adds Economy B livelihood owner receipts for voluntarily authorized paid finite harvest, optional paid local B buy, and held personally paid flour portion debit. Signed Biology #210 food interface fields and opt-in worker-first buyer *opportunity ordering only* are documented in docs/specifications/ECONOMY_B_LIVELIHOOD_OWNER_V1.md. Core #212 production gate still rejects B harvest/buy/eat; absent Core+Biology integration, no live B full chain or research result is claimed. Requires final 4/4 exact-SHA CI and independent QA; science HOLD / NO-RUN. This is a PR scope note, not current main capability.

# ACE — Project Progress & Working Context

> **CURRENT post-merge engineering status (2026-11-18; #208):** Lead merged [PR #202](https://github.com/Blovikos/artificial-civilization-engine/pull/202) including Core #206 into **main merge SHA `eb6f4e3c6d511d3b9c868b780481930a2fe2388b`**, exact tested source `d7434b412a2daaff28fcb7b6a9dabeb9eadf1e49`. [source 4/4 CI #44324758555](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44324758555) completed 4/4 (208 focused and 1102 full tests on each Python 3.11/3.12); QA #204 reported [scoped engineering PASS](https://github.com/Blovikos/artificial-civilization-engine/issues/204#issuecomment-6982179512) including three new #207 negatives ([independent QA 4/4 #44328069550](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44328069550); 211 focused and 1105 full each). RC3 serial day evidence and opt-in B overlap have **mutually exclusive authoritative SQLite writers** across enrollment, replay, transition and export. Accepted B does **not** include automatic actor-private provider access, full same-head multi-actor admission, `eat`/`harvest` or every due/food integration. Research `science_freeze.ratified=false`; prospective RC3 cohort remains **HOLD / NO-RUN**. One already-exposed seed77 world yielded **336/360 severe-hunger person-days** and **12 paid-and-eaten person-days**: diagnostic engineering evidence, not survival, sustainability or causal inference. Older pre-merge HOLD paragraphs are historical checkpoints. Post-merge main push [run #44334212361](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44334212361) is **4/4 completed/success** on exact `main@eb6f4e3c6d511d3b9c868b780481930a2fe2388b`; raw logs: `paid-food-fast` 208 passed on Python 3.11 and 3.12, full `test` 1102 passed on each; executed on `ace-vps` runners `perviy`/`tretiy`. These are main verification, **not** a substitute for separate final PR #209 CI.

> **2026-11-18 Lead #175 / QA #189 — SCOPED ENGINEERING PASS, opt-in B only:** independently verified Core #192 `15a65316f342c967273cd151ab74ca769d467dc9` with signed Economist #198 `82325b9b0aa1fb4add562b2411b1c32e86406d77`; QA-only PR #199 `034d143e3bb1c0a0563232fec0794afc636d8272` adds 11 negative/metamorphic cases without production changes. Core CI #44304429894 completed 4/4 (135 fast / 989 full on each Python 3.11/3.12); QA CI #44307671970 completed 4/4 (135 fast / 1000 full on each). Previous P1 actor+duplicate bypass no longer reproduces; single-writer 12-body/time/payroll/material/fee/loan rollback and replay confirmed on bounded work. See [QA verdict](https://github.com/Blovikos/artificial-civilization-engine/issues/189#issuecomment-6979146672). **This is not a complete B scheduler or scientific survival result.** Actor-scoped decision gateway, same-head automatic admission, `eat`/`harvest`, full due classes and prospective RC3 cohort remain unimplemented/not verified; separate Lead #185 research integration requires conflict review. Older QA HOLD callouts are historical.

> Living handoff document for ChatGPT Projects and future development sessions.
> Pre-integration `main` verified **2026-11-18** at `dc132c3285b065a96fc47d2e2625f143c475aac5`; previously accepted engineering v3 merge `28ec0035502bdf6f3376de08659ca25e41d6f99b`. Older milestone and HOLD records below are historical, not the present gate.
> Repository: https://github.com/Blovikos/artificial-civilization-engine

## 1. What this project is

**Artificial Civilization Engine (ACE)** is a long-term research and engineering project for a persistent simulated world populated by autonomous artificial individuals. The objective is not to generate a scripted story or a collection of chatbots: it is to build the mechanisms from which individual lives, relationships, organizations, economies, cultures, institutions, and eventually civilizations can emerge.

The developer defines initial conditions and world rules, not the inhabitants' predetermined roles, moral alignment, social order, or historical destination.

Core principles:
- The simulated world is authoritative; model outputs are proposals, never direct world-state mutations.
- Each inhabitant has bounded, subjective knowledge. They must not receive hidden world state or other inhabitants' private cognition.
- Personal memories preserve provenance: observed, experienced, reported, inferred, etc.
- Characters may form, revise, or abandon goals, beliefs, relationships, habits, and social intentions through experience.
- The world should continue independently of observation.
- No scripted requirement that society becomes peaceful, democratic, technologically advanced, or any other predetermined form. Conflict, cooperation, crime, institutions, and social change may emerge through rules and actions.
- Do not claim that simulated inhabitants are conscious. Functional autonomy and memory do not establish subjective experience.
- LLM providers must remain replaceable. Deterministic domain logic and validation remain authoritative.
- Start with a modular monolith and measurable experiments; do not prematurely introduce distributed infrastructure or expensive model calls.

Long-term ambition includes a complete biological lifecycle, complex production chains, multiple settlements and states, and potentially populations of thousands. These are research goals, not current capabilities or MVP requirements.

## 2. Current repository state

- Repository: `Blovikos/artificial-civilization-engine` (private GitHub repository).
- Default branch: `main`.
- Latest merged implementation commit: `5c00aa4bb9842c4260748d490134bf95d98b0ba2` (PR #21, two-week wage-funded local demand and repeated Qwen/Gemma decisions).
- Verified implementation PR CI: [43092416724](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092416724) passed **319 tests each** on Python 3.11/3.12; latest post-documentation main CI checked separately.
- The test workflow runs on Python 3.11 and 3.12.
- Stack: Python, Pydantic, SQLite, pytest; modular monolith.
- Local development environment: Windows / PowerShell, project path historically `D:\\ase\\v2\\artificial-civilization-engine`, Python virtual environment `.venv`, VS Code and Git.

**Important documentation note:** `docs/ROADMAP.md` and the later sections of `README.md` describe substantial implemented functionality. However, the short status block near the top of README still says “first vertical slice” and “LLM integration not yet added”. Treat that banner as stale; verify implementation against code, specifications, commits, and CI rather than relying on that one line.

## 3. Implemented foundations

The following capabilities are present in the repository. Their exact boundaries and limitations are described in the linked specifications.

### Simulation core
- Persistent world and character state; SQLite snapshots and event history.
- Deterministic virtual clock and action-duration accounting.
- Transactional simulation steps, rollback safety, and action idempotency.
- Bounded perception: only locally visible objects and accessible exits are exposed.
- Individual learned spatial maps and navigation over known routes.
- Physiology foundations: hunger, thirst, energy; food, water, sleep.
- Physiological goals and a deterministic baseline decision policy.

### Cognition and individual continuity
- Personal episodic memories and lexical memory retrieval.
- Evidence-backed beliefs, belief updates, and supersession.
- Structured action failures and limited failure-aware behavior.
- Social testimony, source-specific trust updates, and reported memories.
- Provider-independent dialogue interfaces and persistent conversation sessions.
- Social motivations and autonomous social initiative.
- Replaceable provider protocols for several cognition/decision domains; no claim that a production LLM provider is fully integrated by default.

### Social systems
- Direct co-located communication and relationship continuity.
- Optional independent participant-specific social reactions.
- Social conflict identification and later conflict dynamics.
- Ownership requests and autonomous owner-side responses.
- Social opportunity discovery, known-route mobility, and mutually assessed encounters.
- Optional autonomous everyday activity selection and execution.
- Participant-specific context boundaries: private memories/cognition are not shared with the other participant.

### Biology and physical condition
- Biological age progression and configurable life stages.
- Optional individualized physical growth profiles.
- Optional physical-condition profiles and capability assessment.
- Exercise exposure, fatigue, recovery, and coarse physical adaptation.
- These are experimental abstractions, not clinically validated human models.
- Full reproduction, pregnancy, heredity, disease, and complete life/death lifecycle are not yet established by these foundations.

### Economy, resources, and production
- Currency wallets using integer minor units.
- Audited funding, balanced double-entry ledger transfers, and idempotent transactions.
- Object ownership, inventory stacks, carried versus stored resources, partial transfers, local offers, and purchases.
- Scenario-defined production recipes, input reservations, virtual-time progress, cancellation, and output creation.
- These are foundations, not yet a self-sustaining economy: autonomous firms, workforce-dependent output, dynamic prices, supply chains, and organization-level accounting remain incomplete.

### Employment and labor — latest completed major stage
Implemented in the current `main`:
- Local job postings, applications, skill-gated hiring, contracts, and termination.
- Autonomous worker and employer decisions through provider interfaces.
- Recurring weekly shift templates and persistent shift instances.
- Attendance based on presence at the workplace during the configured grace window; missed-shift outcomes.
- Authoritative `work` and unpaid `work_break` actions.
- Work duration advances shared virtual time and normal time-dependent biological systems.
- Work intensity adds coarse occupational fatigue.
- Continuous-work limits and bounded overtime.
- Work records, contract accrual, shift totals, payroll, balanced ledger entries, events, action results, and world/character snapshots are committed transactionally.
- Action replay cannot duplicate work or payroll.

Specification: `docs/specifications/LABOR_TIME_SHIFTS_ATTENDANCE_V0.md`.

Known labor limitations:
- No employer organizations yet.
- No holiday calendar, timezone database, daylight-saving policy, or rotating/on-call rosters.
- No proactive prevention or automatic resolution of overlapping contracts and conflicting shifts.
- Breaks are explicit actions; they are not automatically enforced by the scheduler.
- Overtime is paid at base rate; no premium multipliers.
- No taxes, benefits, paid leave, labor-law model, collective bargaining, or labor disputes.
- Payroll is settled after each work action rather than in a periodic payroll cycle.
- No task-specific productivity, injury, ergonomic, skill-learning, or production-output model.
- World scheduling remains sequential, not simultaneous.

## 4. Current development position

The project has moved beyond the original one-person vertical slice. It now has foundations for individual cognition, social interaction, biological progression, resource ownership, markets, production, and employment.

The next major architectural gap is the connection between **organizations, labor, and production**. At present, a character can be employed and paid, and a production process can consume inputs and create outputs, but these mechanisms do not yet form an autonomous enterprise that hires people, schedules work, operates facilities, manages stock, sells output, pays expenses, and can become profitable or fail.

### Latest completed major stage — Organizations & Labor-Driven Production v0

**Organizations & Labor-Driven Production v0**

Treat this as one cohesive stage, not a series of tiny disconnected patches. Candidate scope:
1. Organization domain model and lifecycle; organizations own accounts, facilities, inventories, job postings, and production assets.
2. Employer authority moves from an individual character to an organization while retaining individual managers/decision-makers where appropriate.
3. Organization-level accounting and audited transactions.
4. Facility/workstation capacity and production jobs that require actual labor input.
5. Worker task assignment and task progress through authoritative simulation time.
6. Output depends on completed work, required skills, available inputs, facility capacity, and elapsed time.
7. Hiring, staffing, wages, shift rosters, and production demand connect through explicit validated rules.
8. Revenue, operating costs, cash-flow constraints, insolvency, and orderly shutdown/failure foundations.
9. Autonomous organizational decisions should use bounded, role-appropriate context; organization records must not grant agents unrestricted access to private character memories.
10. Tests for transactionality, idempotency, resource conservation, payroll, production accounting, and Python 3.11/3.12 CI.

Merged to `main` in commit `71de3feab093e051fc5baf454b5a8fde1c11e38b`. The stage adds organization identities and non-overdraft treasury accounts, founder/manager/worker membership with rejoining history, location-bound facilities and parallel-order capacity, organization-owned stock, reservation-backed production orders, skill-aware labor contributions, and atomic input consumption/output creation on completion. CI run `42985674630` passed on Python 3.11 and 3.12 (248 tests each).

Known limits: organization membership is not yet an employment contract; organization labor contributions are an explicit service operation rather than an authoritative simulation action and do not advance shared virtual time or physiology. There is no organization payroll, autonomous management, procurement, sales, operating-cost model, or insolvency lifecycle.

### Next major stage — Organization-Integrated Employment & Operations v1

The next cohesive stage should connect the new organization layer to existing employment, shifts, authoritative work actions, and the economic ledger: organizations become employers, members can hold contracts with them, payroll debits the organization treasury, production labor is recorded through time-integrated work actions, and enterprises can make bounded operating decisions. Include procurement/sales and basic cash-flow/insolvency behavior where they can be implemented transactionally. Preserve actor-specific knowledge and do not expose private member cognition to organization decision providers.

## 5. Development workflow and collaboration rules

These are important preferences for future ChatGPT sessions:

1. **Work from the actual GitHub repository.** Before modifying code, fetch the latest `main` versions of relevant files and current blob SHAs. Do not rely only on this document or an old conversation summary.
2. Use the GitHub integration for repository changes. The user works on Windows locally, but does not want to run local tests after every small package.
3. Prefer GitHub Actions as the validation gate. Check both Python 3.11 and 3.12. Do not claim CI passed until the actual run is complete and successful.
4. Make logically cohesive, substantial stages. Combine tightly related mechanisms into a larger working capability instead of releasing one tiny subsystem at a time.
5. Do not ask the user to choose the next obvious engineering task. Make a reasoned choice and proceed unless a genuine product decision blocks implementation.
6. Do not send progress narration after every small change. Report after a major stage is complete, with commit, CI result, implemented behavior, and honest limitations.
7. Keep documentation in sync: relevant specification, README, architecture, and roadmap.
8. Preserve transactional guarantees, idempotency, bounded knowledge, actor-specific privacy, and authoritative validation as cross-cutting invariants.
9. Avoid invented commit hashes, test counts, workflow IDs, or implemented capabilities. Verify them.
10. The user is the sole developer at present, has limited programming experience, and uses AI coding assistance. Prefer clear explanations and practical instructions over assuming deep familiarity with the codebase.

## 6. How to start a new ChatGPT Project

Add this file as a Project source and add the GitHub repository link:
https://github.com/Blovikos/artificial-civilization-engine

Also add these repository documents as Project sources:
- `docs/PRODUCT_CHARTER.md`
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`

At the start of a new development session, inspect the current repository state and this progress file. The repository code and current specifications take precedence over this handoff if they disagree. Update this file after each major completed stage so it remains a useful handoff rather than a stale changelog.


## 7. Development update — Organization-Integrated Employment & Productive Work v1

Merged to `main` through PR #2 in commit `77f0a13f883347fe77f09c99be36925bd940ceae`. GitHub Actions PR run `43002198462` completed successfully on Python 3.11 and 3.12. This stage connects manager-authorized organization job postings/contracts, organization treasury payroll, and work-action-linked production labor with transactionally committed output. See `docs/specifications/ORGANIZATION_INTEGRATED_EMPLOYMENT_V1.md`. Autonomous enterprise strategy, procurement, sales, operating costs and insolvency remain future work.

Previous next-stage recommendation has now shipped as a bounded v0. Follow-on recommendation partially implemented in Supply Chain & Logistics v1: demand planning and same-organization facility shipments. Inter-firm freight and enforceable obligations remain deferred.


## 8. Development update — Autonomous Enterprise Operations v0 (merged)

The implementation stage adds local enterprise listings and procurement, quantity-conserving inventory settlement, personal and organizational buyers, balanced ledger sales/expenses, cash-flow inspection, liquidity insolvency flags and optional bounded manager decisions on persisted world-tick cadence. Code/specification: `app/simulation/enterprise.py`, `app/simulation/enterprise_scheduler.py`, and `docs/specifications/AUTONOMOUS_ENTERPRISE_OPERATIONS_V0.md`. Merged through PR #3 at `93d1cda5688de823058920c86fbcb406895b260d`. PR GitHub Actions run `43003846002`: 260 tests passed on both Python 3.11 and Python 3.12. Genuine bankruptcy, credit, logistics and optimized enterprise strategy are outside this stage.


## 9. Supply Chain & Logistics v1 — merged, validated

Adds resource-demand planning for recipe batches, unreserved stock and inbound accounting, bounded local procurement, causal inter-facility shipment dispatch over manager-known and world-valid routes, transit custody and due delivery from the optional world scheduler. See `docs/specifications/SUPPLY_CHAIN_LOGISTICS_V1.md`. This is not a remote trade or transport-economy simulator; vehicle labor, inter-firm freight and sophisticated financial obligations remain deferred. Merged through PR #4 in commit `2505f78d3f206f413259776302d94c3b04207621`. GitHub Actions PR run `43005128923` completed successfully: 268 passed each on Python 3.11 and 3.12. Next cohesive stage should address staffed freight/logistics contracts, inter-enterprise remote trade and executable financial obligations while retaining bounded knowledge and transactionality.


## 10. Inter-Enterprise Freight & Contractual Delivery v1 — merged and validated

Implements explicit seller proposals, remote buyer acceptance, full-price+freight escrow, carrier-employee dispatch with actor-known route verification, causal in-transit inventory, due seller/carrier payout, pre-dispatch deadline default and refund. Tests cover conserved inventory, balanced monetary settlement, authorization and replays. Specification: `docs/specifications/INTER_ENTERPRISE_FREIGHT_V1.md`. A separate full civilization integration experiment is planned at `docs/experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md`; it has not yet run. Merged through PR #5 as `b2b31a40bef113dcec8f74bb2b18fb54f1f299c7`; GitHub Actions PR run `43007157685` passed 275 tests on Python 3.11 and Python 3.12. The full 90-day civilization experiment remains a separate **planned**, not executed, milestone.
\n\n**Next recommended major work:** enforceable multi-period financial obligations and enterprise planning, then build the headless reproducible 3-settlement/30–50-resident 90-day integration experiment harness with invariants, telemetry and checkpoints. Carrier staff authorization is implemented, but physical driver traversal, vehicle/fuel costs and worker trip-time payroll are not.\n\n\n## 11. Enterprise Credit & Strategy v1 — merged and verified\n\nAdds explicitly financed organization-to-organization installment loans, ledger disbursement, due-date repayment and default detection, recoverable debt, and deterministic bounded enterprise target-stock/reserve policy using existing provider gateways. Specification: `docs/specifications/ENTERPRISE_CREDIT_STRATEGY_V1.md`. Merged through PR #6 in commit `a6c3d904a460b5402c234061f0f928421dae8adf`. PR Actions run `43008578321`: 282 tests passed on Python 3.11 and Python 3.12. The 90-day experiment is still a planned standalone milestone.\n\n\n**Next planned major stage:** implement a real, headless, reproducible civilization integration harness, following `docs/experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md`, starting with an inexpensive no-LLM deterministic smoke run. Full-scale 90-day experiment is not yet executed.\n

## 12. Headless Civilization Experiment & OpenRouter Nemotron — merged and verified

Added a runnable, parametrized 3-settlement/enterprise/population scenario with persisted world ticks, halfway restart, daily audit and report outputs; opt-in OpenRouter Nemotron enterprise decision provider with transient reasoning_details continuation and budget controls, and offline GitHub Actions smoke. Do not describe a real 90-day, multi-seed, complete production/labor simulation as executed: this first harness is a limited world economy experiment and tests only offline scenarios in CI. See `docs/experiments/OPENROUTER_NEMOTRON_RUNBOOK.md` and the longer `docs/experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md`. Merged through PR #7 at `222808ef5d8874019220a49d5359b6375074bce0`. PR Actions run `43010970784` completed successfully with 286 tests on each Python matrix and offline experiment smoke metrics. Live OpenRouter calls and full 90-day runs were not performed in CI.


## 13. Secret-backed manual OpenRouter smoke workflow — merged, offline CI verified

Adds `.github/workflows/openrouter-live-smoke.yml`, a manual-only, capped `OPENROUTER_API_KEY`-backed live model smoke, plus per-run outcome counts and fail-closed success check if no valid model response occurs. It avoids uploading prompt/reasoning/secret data and is independent from offline Python 3.11/3.12 test workflows. Merged as PR #8 in `9c78ea3e2f97ec4ba3ae1a17cbf0082f763e3746`; PR CI run `43013149254` passed on Python 3.11 and 3.12. The live API has **not** been run merely by creating this workflow; run it via the Actions tab after merge.


## 14. Nemotron live smoke diagnostics fix — merged and offline CI verified

Manual live Actions run `43013554821` verified the repository secret passed to the runner, but returned no validated LLM decisions. The original scheduler swallowed categorized request failure information. This stage adds sanitized provider HTTP/transport/JSON/reasoning-budget codes, limits reasoning tokens, increases the completion allowance, and preserves a failure manifest for debugging. The original run does not establish which provider condition failed. PR #9 merged at `5edb6c8b2419dcbc174469b95191d1522afde219`, 290 tests passed on each Python version in Actions run `43014111430`. Live-provider validation remains pending a separate manual dispatch. 


## 15. LLM Decision Reliability v1 — merged and offline CI verified
Following successful manual OpenRouter live run `43014845256`, which reported 2 attempts, 1,757 tokens, 1 valid `no_action`, and 1 invalid JSON proposal, this stage adds bounded format-only retry and deterministic JSON parsing, preserves private reasoning boundaries, and reports recovery metrics. No large live experiment is claimed. See `docs/specifications/LLM_DECISION_RELIABILITY_V1.md`. Merged via PR #10 at `1be3161eeb77c2a1bbe458e3a562b34a7832f015`; run `43015825485` passed 295 tests on Python 3.11 and 3.12. Live provider verification of this specific change is still pending manual dispatch.
\n\n**Next proposed stage:** increase actual autonomous economic action coverage in the civilization harness, then run reproducible multi-seed 90-day scenarios with staffed labor, production, freight, social activity, stronger invariants and telemetry. The 2026-11-11 OpenRouter dashboard displayed 5 total requests and 4.28K tokens across runs; ACE run `43014845256` reported 1,757 tokens for its two requests. These are different scopes, not contradictory measurements.\n

## 16. Civilization Integration Experiment v2 — merged, CI verified

Optional seeded workforce scenario: explicit initial local hiring and worker membership, authoritative hourly-wage work actions linked to actual organization production and stock conversion, local enterprise decisions and paid market transfers, plus daily production-adjusted stock conservation and ledger checks. A deterministic two-day integrated smoke runs on the Python 3.11/3.12 CI matrix. This is not a completed 90-day, multi-seed or fully self-sustaining society experiment. See `docs/experiments/CIVILIZATION_INTEGRATION_V2.md`. Merged via PR #11 at `ceaa3ab604d49d6aa21e67fea91fae396cfd647f`; the Python 3.11/3.12 CI matrix passed 298 tests each. A manual 7/30/90-day workflow is available but no 90-day execution has been verified.
\n\n**Next experiment action:** manually dispatch `.github/workflows/civilization-integration-v2.yml` with 7 days first, then 90 days and seeds 42/77/123; inspect sanitized metrics, labor participation, production, trade, depletion and causality. A passing short CI suite is not proof of long-run autonomy.\n

## 17. World-time fidelity and first LLM integrated comparison — merged, CI verified

The completed manual seed-77 run [43018162273](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43018162273) proved 8 committed productions, 8 work actions, 3 purchases and balanced money/stock, but a configured 90-day run actually advanced **355.009 virtual days** and skipped 712 of 720 production opportunities. Full analysis: `docs/experiments/ANALYSIS_SEED77_90D.md`. The follow-up branch terminates integrated scenarios by the **actual virtual clock**; attributes skipped opportunities to explicit categories; and adds a manual-only matched seven-day Nemotron versus deterministic comparison with repository-secret access, capped calls and sanitized artifacts. PR #12 merged at `f288fa44c6e6be52ff905480c8f9e647d7d3e20b`. Both Python 3.11/3.12 passed 299 tests each in run `43020012532`; the post-merge main workflow also passed.


The comparison workflow also has a **single path-filtered push trigger** for `.github/experiment-triggers/civilization-nemotron-seed77-v1.txt`: this permits a one-time 7-day, 5-attempt Nemotron run only after the validated workflow is merged into main. Normal code pushes and CI will not invoke the real provider. Monitor the resulting Actions run before claiming live success.


## 18. First clock-corrected matched LLM comparison — completed, provider authentication failed

The one-time live comparison run [43020397706](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43020397706) ran two seed-77, seven-day worlds to 7.009 authoritative virtual days each. Baseline: 8 completed production orders, 4 enterprise purchases, 7 executed enterprise decisions. Both worlds had 8 paid jobs and 48 missed opportunities, of which **44 worker absent and 4 manager absent**; no treasury or input-stock shortages caused skipped opportunities. Live Nemotron comparison made five OpenRouter calls, all rejected with `http_401`; zero valid remote decisions or reported provider tokens. The strict live step failed as intended and uploaded sanitized artifacts. The secret was present but the provider rejected authorization: the user must verify/rotate the secret within GitHub Actions and OpenRouter before another live experiment. No automatic retry should be scheduled. See `docs/experiments/ANALYSIS_NEMOTRON_COMPARISON_7D.md`.

**Next major stage after restoring API authorization:** genuinely voluntary, schedule-aware workplace attendance and related livelihood decisions, followed by another full multi-seed, clock-corrected 90-day integrated comparison. Do not count a completed workflow upload as successful LLM inference.


## 19. Nemotron authenticated seven-day comparison — verified successful retry

GitHub Actions run [43020397706](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43020397706), attempt #2 (November 11, 2026), completed successfully after the user renewed the expiring OpenRouter key. Five authorized API calls used 4,184 reported tokens and returned 5 structurally valid decisions, all `no_action`. Two further scheduler proposals were rejected at the explicit call budget. The seven-day deterministic baseline produced 7 executed operating actions and 4 purchases, while Nemotron performed 0. Both worlds completed eight paid production orders and recorded 44 worker-absence plus four manager-absence skips over 7.009 actual virtual days. The earlier HTTP 401 comparison failure belongs to attempt #1, not attempt #2. Full interpretation is in `docs/experiments/ANALYSIS_NEMOTRON_COMPARISON_7D.md`. Next recommended work: endogenous labor attendance and explicit economics-driven agent intentions, not merely more model calls.


## 20. Voluntary Work Attendance & Economic Intent v1 — merged, CI verified

Built a bounded individual commute policy based on active employment, worker-owned cash, physical needs, initiative, optional schedule weekdays and only personally learned routes; manager attendance is similarly voluntary and uses organizational treasury rather than another character's private wealth. All movement uses authoritative ACE actions. Integrated economy records commute attempts, successes and refusal reasons. The OpenRouter enterprise request now includes non-binding local economic opportunity summaries from only its existing visible public offers and own stock. Specification: `docs/specifications/VOLUNTARY_WORK_ATTENDANCE_V1.md`. This is a scenario-level provider, not a claim of achieved long-term labor market autonomy. PR #13 merged at `aa5e42caa71bfabf76e1aa5104344fcd3ac29416`. Python 3.11/3.12 passed 302 tests each in run `43022869520`.


## 21. Finite sustenance and attendance follow-up — merged and field-evaluated

A live seven-day seed-77 attendance evaluation (Actions 43023376108) completed with **zero accepted commutes**, unchanged 8 production orders and 48 missed work opportunities. Diagnostics: 80 high health/need decisions and 8 unknown routes. This is explicit evidence that routing/motivation alone was insufficient, **not** evidence of improved labor attendance. To address a root-cause modeling gap, the integrated scenario now explicitly initializes finite public food/water in all three settlements and lets workers/managers satisfy hunger and thirst through real co-located, transactionally depleted `eat`/`drink` actions before deciding on a commute. World-object inventory is independently checked for no unexplained replenishment; report `basic_needs_outcomes`. Sleep, longer-term physical recovery, voluntary residential mobility and economic self-sufficiency are still unresolved. PR #14 merged as `e38cbe62385414bdc11fe8bff10504ec94923564`. PR #15 calibrated action durations at `03f8980df59e870f54ff09e059503a7b94adeead`. The matched seed-77 seven-day field run `43025188710` completed: production and paid work rose 8 → 16, worker absence 44 → 0, but manager absence rose 4 → 36. **No commutes were attempted or accepted**. 26 food and 70 water units were physically consumed; this is a finite initial endowment. The earlier uncalibrated provisioned field run `43024667225` failed the virtual-time safety cap. See `docs/experiments/ANALYSIS_LIVELIHOOD_SEED77_7D.md`.


**Next major stage grounded in observed field results:** autonomous manager duty and long-term work attendance together with legitimate local route learning, routine rest and genuine purchased/produced food and water. Preserve need-based refusal, actor-specific knowledge and conservation. Run multi-seed long-horizon experiments before claiming a self-sustaining civilization; no additional live LLM calls were made in this stage.


## 22. Default Nemotron 3 Ultra 550B A55B free — merged and CI verified

At the user's request, switch the optional OpenRouter enterprise provider default from `nvidia/nemotron-3.5-super-vl:free` to `nvidia/nemotron-3-ultra-550b-a55b:free`. Preserve NVIDIA-only routing, no fallback, format-only retry, 512 reasoning-token and 2,048 completion-token caps, individual knowledge boundaries, and authoritative decision validation. Add `provider_model` to sanitized run manifests so prior Super VL metrics cannot be mislabeled as Ultra results. Update model assertion tests and two manual workflow labels, retaining manual-only real API access. Historical Super VL runs are not evidence of Ultra performance. Merged via PR #16 at `68e0cc1b12259326e26edeb9106938e32a444b8e`. GitHub Actions run `43077525163` completed successfully with 303 passing tests on Python 3.11 and Python 3.12. Actual Ultra live-provider validation remains a separate manual step; the historical Super VL live results must not be represented as Ultra validation.


## 23. Nemotron 3 Ultra empty-output investigation — merged, offline CI verified

The first actual Ultra live smoke [43078081791](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43078081791) failed: two attempted calls, no validated enterprise decisions, `empty_content: 2`. Neither `http_401` nor `invalid_json_decision` was reported, so the former expired-key episode is **not** established as the cause. The provider adapter now distinguishes safe finish categories and reported reasoning-token counts without exposing private reasoning; it can retry **once** without reasoning after an empty response if call/token budget remains. This retry shares the existing format-repair allowance. Model and decision validation remain independent; no real API calls occur in PR CI. Merged via PR #17 at `99de1d98d999bdaf3595e25c8e54ffdf39ff8d1a`. PR CI `43079355980` passed 309 tests on both Python 3.11 and 3.12. A manual post-merge Ultra live run is still required before claiming provider reliability. See the updated OpenRouter runbook.


## 24. RouterAI endpoint and paid inference baseline — merged, CI verified

User requested migrating the OpenAI-compatible enterprise adapter to `https://routerai.ru/api/v1` and identifying low-cost paid models. The adapter now uses only `ROUTERAI_API_KEY`, default `qwen/qwen3-30b-a3b-instruct-2507` and non-thinking Chat Completions; it removes the obsolete NVIDIA-only routing and automatic reasoning. The default paid model is chosen for simple structured actions, not proven superior to competitors. Alternative `google/gemma-4-31b-it` and `deepseek/deepseek-v3.2` can be selected per experiment with `--llm-model`, and saved in sanitized manifests. The deprecated `--provider openrouter` still works as a **RouterAI alias** so existing scripts remain executable; it never forwards legacy keys. Both paid workflows now require **manual** dispatch and a separate RouterAI Actions secret; the previous one-time live push marker was removed to prevent unexpected charges. Prices and instructions: `docs/experiments/ROUTERAI_PAID_RUNBOOK.md`. Merged via PR #18 at `85e37e54c41dadcdcdc4c133cb199321c471f60c`; Python 3.11/3.12 CI passed 313 tests each in `43082573645`. A RouterAI paid Qwen smoke was subsequently completed successfully in GitHub Actions `43085917987` (2 validated responses, 2 executed operating actions, 1,127 reported tokens). See the next section for the seven-day comparison.


## 25. First live RouterAI Qwen3 seven-day comparison — verified, paid trigger disabled

At the user's explicit request, a one-time exact-path paid workflow trigger was introduced via PR #19 ([CI 43086527462](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43086527462), Python 3.11/3.12 success), activated exactly once, then **removed** from the workflow after the run. All subsequent paid experiments again require manual workflow dispatch. The comparison [43086733538](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43086733538) finished **success** with seed 77, 40 residents, eight enterprises, seven actual virtual days, `qwen/qwen3-30b-a3b-instruct-2507`, 3 attempted RouterAI requests, 2,090 provider-reported tokens and 3/3 valid, executed enterprise decisions. Zero malformed responses, zero empty outputs and zero format repairs. The matched deterministic baseline completed 16 paid production orders, 4 enterprise purchases, 14 firm operating actions and 5 domain rejections; the capped Qwen world completed 20 paid production orders, 0 purchases, 3 firm actions and 16 **`budget_exhausted`** scheduler rejections. These sixteen events are not invalid model decisions. Manager absence remained 36 skipped work opportunities in both worlds. This tiny capped study is **not an equal-opportunity economic model ranking** and does not establish that Qwen increases output; schedule timing differs. Full audit: `docs/experiments/ANALYSIS_ROUTERAI_QWEN_SEED77_7D.md`.

The next meaningful evaluation should compare models on the **same bounded enterprise decision observations**, recording accepted action types and changes in firm's inventory, reserves and costs. No additional live paid calls are authorized by this documentation update.


## 26. Controlled paired enterprise model benchmark (Qwen vs Gemma) — merged, CI and live test verified

User requested directly testing Gemma 4 31B vs Qwen3 30B A3B Instruct, following successful Qwen RouterAI live smoke and the capped seven-day experiment. Implemented a five-case frozen-state benchmark using real ACE seeded organizations, manager-local market observations, actual posted offers, and identical SQLite backup snapshots per model. Both models receive matching `EnterpriseRequest` objects and each proposed action is validated and executed independently by the real `EnterpriseEngine`; cash and per-resource conservation audited after each decision. Models have five paid attempts each, no output-format retries, independent reported-token budgets and a 1,024-token completion cap. The user-authorized one-off workflow trigger must be disarmed after completion. See `docs/experiments/ROUTERAI_QWEN_GEMMA_PAIRED_PROTOCOL.md`. PR #20 merged at `491080151fb031d0c2ffc6f2a644b0fa4762e692`; PR CI `43089379135` passed 316 tests each on Python 3.11 and 3.12. The one-off paid run `43089676740` completed successfully and its push trigger was disabled afterward. See measured findings in `docs/experiments/ANALYSIS_ROUTERAI_QWEN_GEMMA_PAIRED_V1.md`.


## 27. Verified model-comparison results — Qwen vs Gemma, five paired cases

[GitHub Actions 43089676740](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43089676740) completed **success**. Each model received precisely the same five enterprise decision observations from individually cloned real ACE worlds, at most five paid requests and no automatic retries. Qwen3 30B A3B Instruct 2507: **5/5 valid and executed proposals**, 3 listings, **2 actual paid purchases** (5 grain for 125 minor RUB; 5 ore for 200 minor RUB), 3,893 provider-reported tokens, cumulative 10.797 s. Gemma 4 31B IT: **5/5 valid and executed proposals**, 5 listings, zero purchases, 4,140 tokens, cumulative 8.191 s. Neither model attempted the unaffordable grain purchase. No engine rejections, API errors or JSON errors. Paid push trigger was disarmed in commit e0841c06f4c5233539bf88360e435956b0406fa3; future runs manual-only. This is evidence of contrasting local strategies, not a reliable conclusion about profit or general intelligence. Complete report: docs/experiments/ANALYSIS_ROUTERAI_QWEN_GEMMA_PAIRED_V1.md. **Current default remains Qwen3** pending longer, multi-seed demand-and-production evaluation. No further paid requests have been launched automatically.


## 28. Fortnight wage-funded demand and repeated firm decisions — merged, CI and live evaluation verified

Added real public locality-only demand notices (flour in north, ingots in center) by the actual co-located employed workers; wages come from ACE-authorized real labor, and household purchases go through `EnterpriseEngine.purchase` with inventory transfer, personal wallet debit, firm treasury credit and balanced double-entry ledger. Only commodity, price and desired quantity are exposed in `EnterpriseRequest.local_demand`; no buyer identity, wages, private memory or distant demand is revealed. New `app/experiments/fortnight_market.py` clones one explicitly seeded initial market into independent Qwen3/Gemma4 worlds, runs 14 days of consent-based real paid production plus 28 maximum enterprise decisions per model, and audits per-resource inventory across personal and organizational ownership after each day, including recipe deltas. Sanitized output records real orders, sales, wages, cash contribution and budget failures. No genuine net profit is claimed: raw materials are start endowments without cost basis. Consumer goods remain purchased personal inventory, **not biologically consumed**. Full constraints: `docs/experiments/ROUTERAI_FORTNIGHT_WAGE_DEMAND.md`. User expressly authorized the test; one-off paid push marker must be disabled immediately after its completion. Merged in PR #21 at `5c00aa4bb9842c4260748d490134bf95d98b0ba2`, 319 tests passed on both Python versions in CI `43092416724`. Completed paid run `43092709282` verified success; exact-path paid trigger disabled in `ba94dc959e791a8653afb6e392f037619578ac39`.


## 29. Measured fourteen-day cash economy: Gemma leads on realized sales (one seed)

Live RouterAI paid workflow [43092709282](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43092709282) completed success: 14 days, two controlled initial-state economy clones, 12 inhabitants, three endowed firms, two evaluated managers, real paid work, public local anonymous household demand, and **28 paid decisions per model** with no reasoning or retries. Both Qwen3 and Gemma4 returned 28/28 valid model replies, all action `list`. Qwen: **2/28 executed**, 26 authoritative `domain_rejection` outcomes, 12 paid production batches, 0 retail purchases, 0 retail revenue, 29,101 tokens, and combined firm treasury 7,500→6,300 minor RUB. Gemma: **13/28 executed**, 15 domain rejections, 22 production batches, **8 real employee retail purchases** (1 flour and 7 ingots), **1,095 minor RUB revenue**, 37,508 tokens, and combined treasury 7,500→6,395. Gemma's sales and throughput are better on this explicit, narrow scenario; **neither economy was cash-flow positive** after payroll, and no net accounting profitability is established because seeded materials lacked cost basis. All ledgers and combined personal/organization inventory balances passed conservation checks. The exact reason for each domain rejection is not yet broken down; repeated stock listing/production competition must be diagnosed, not assumed. The bought goods remain private stock rather than actual food consumption, and customer demand is scripted. Full audit: `docs/experiments/ANALYSIS_ROUTERAI_FORTNIGHT_QWEN_GEMMA.md`. One-time paid push trigger removed; future paid experiments require explicit manual dispatch.

**Next recommended major stage:** authoritative reserve-aware local firm inventory and meaningful reasons for domain rejects; genuine inventory sale/cancellation/repricing; real paid household consumption, renewable production and stock-cost basis before long-run profit claims. Do not replace the global Qwen default solely on this one seed; Gemma has, however, demonstrated stronger realized local sales in this experiment.


## 30. Reserve-aware enterprise offers and owned-food consumption — awaiting dual-Python CI

Following the confirmed 14-day Qwen/Gemma outcome (26/15 domain-rejected listings), introduced **actual available_quantity/reserved_quantity** per locally owned enterprise stock, computed by the existing authoritative stock-reservation engine (active offers, production and applicable freight). Managers additionally see only their own publicly active local offer IDs and may propose **cancel** or **reprice** actions, checked and committed transactionally by EnterpriseEngine; they never receive distant firms' inventory, savings or cognition. New typed domain error codes include `stock_reserved`, `offer_not_owned`, `offer_inactive` and invalid offer/price parameters. LLM actions remain proposals, not direct mutations.

Workers in the wage-funded market can now actually **eat purchased and personally held flour** when hungry; one IMMEDIATE SQLite transaction reduces owned inventory, lowers hunger, appends a causal event and records idempotent daily consumption. A separate once-per-virtual-day scenario checkpoint advances buyer hunger using the NeedsEngine rate, without inventing water or sleep actions. Material audits now subtract documented physiological flour consumption from organization-plus-person inventory, without touching monetary conservation. No free food or artificial wages are introduced. Scenario needs/food are not yet self-planned via autonomous agents, consumption has no extra elapsed action duration, and starting resource endowments still have no proper acquisition cost basis: no net accounting profit claimed. Full specification: `docs/specifications/RESERVE_AWARE_COMMERCE_AND_OWNED_FOOD_V1.md`. No extra paid RouterAI tests in this stage; offline CI Python 3.11 and 3.12 must complete before merge.

## 31. Enterprise paid-inventory historical cost basis — proposed

Dependent implementation on PR #22 adds integer inventory cost provenance to organization stacks, explicit unknown cost for endowed resources, ledger-paid procurement cost propagation, conservation through partial sale and production, and direct-material realized gross-margin reporting. Payroll, freight, interest, overhead, and initial capital remain outside this valuation. See `docs/specifications/ENTERPRISE_INVENTORY_COST_BASIS_V1.md`. This is not a claim of net profit or long-run economic sustainability. CI validation and merge pending.

## 32. Ledger-verified operating vs financing cash bridge — proposed

A separate read-only per-enterprise report isolates actual operating treasury payments from externally funded starting capital and loans, preserves unknown transaction kinds, reconciles to authoritative account balance, and reports direct-material cost coverage without claiming a net profit. See `docs/specifications/ENTERPRISE_CASH_RECONCILIATION_V1.md`. Pending CI; no paid provider runs or merge completed.


## 33. Paid productive labor attribution — implementation pending CI

Authoritative paid work with a specific order now attributes the actual wage transaction amount to that order in the existing step transaction. Per-firm reports reconcile production-paid and other payroll against balanced financial transfers; unpaid or historical unlinked labor remains uncosted. Direct-material valuation and production wage attribution remain distinct; this does not claim accounting profit. See `docs/specifications/PRODUCTION_PAYROLL_ATTRIBUTION_V1.md`. CI and merge pending.


## 34. Verified implementation consolidation — PR #22–25

All four economic-stage pull requests were merged after successful GitHub Actions Python 3.11 and 3.12 jobs. PR #22: reserve-aware commerce, paid food and ownership provenance; head `b823f2cd`, CI [43098631000](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43098631000), squash `40c7b7d`. PR #23: direct material inventory basis, head `5b0f90ce`, CI [43100711043](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43100711043), squash `ec799759`. PR #24: operating versus financing cash reconciliation, head `ff0136b35`, CI [43100979580](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43100979580), squash `d713232a`. PR #25: productive work-to-wage ledger attribution, head `dda751f4`, CI [43101685977](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43101685977), squash `e56c4023`. Each relevant PR CI completed successfully on Python 3.11/3.12. This consolidation documentation commit requires its own post-merge main CI verification.

Current limits: historical endowments can have unknown material cost; paid wages can be attributed to production orders but are **not** capitalized into finished inventory; loan principal and interest are not split for P&L; exact operating profit, reproducible multi-seed 90-day self-sustaining results and renewable resource cycles remain open. Provider prompts remain organization-local; no live paid LLM calls were used for these stages.


## 35. Capitalized direct labor with conservative operating contribution — pending CI

Production completion closes directly consumed material cost and real order-attributed paid wages in the same authoritative transaction, conservatively preserving unknown cost on manually contributed labor or seeded inputs. Retail resale continues to conserve integer historical inventory cost. New internal reports expose cost closure and bounded realized operating contribution, **not** full net profit. See `docs/specifications/DIRECT_LABOR_CAPITALIZATION_V1.md`. PR CI on Python 3.11/3.12 and integration are required before claiming delivery.


## 36. Direct labor capitalization delivered, CI verified

PR #26 merged at `d8420cb2b6209b88a8c0cb434fdd74b28ea116cb`. GitHub Actions [43104784262](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43104784262) completed successfully on both Python 3.11 and 3.12 after correcting failing initial tests. Real wage payments are added to finished production stock only when all production contributions have authoritative paid-work attribution and all material costs are known. Otherwise the output's full historical inventory valuation stays `None`, while a dedicated cost-close journal records whichever components are known. Partial sales retain integer cost conservation. `enterprise_operating_contribution` reports a deliberately restricted historical contribution and never claims net profit; freight, loan interest, taxes, depreciation, opening inventory basis and time/accrual accounting remain deferred. The documentation commit has a separate main CI verification gate.


## 37. Finite renewable local inputs and 30-day wage/retail trial — proposed

Introduced a world-local bounded natural source with idempotent sequential daily regeneration, authorized co-located manager harvesting, physically conserved movement into privately owned organization inventory, and a persistent extraction journal. Harvested goods have unknown cost rather than fictional free production. A deterministic offline 30-day experiment composes existing paid labor, production, locally posted offers, wage-earned household purchases, owner-verified food consumption, daily money and material reconciliation, and per-source resource audits. Actual 30-day viability must be demonstrated in CI, not assumed. Full specification: `docs/specifications/RENEWABLE_LOCAL_INPUTS_AND_30DAY_ECONOMY_V1.md`.


## 38. Renewable resource integration verified in PR, expanded CI runs queued

PR #27 was merged on commit `15b750053dd2e4df5dc8ea899c48175154cde3dd` after [GitHub Actions #43106322526](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43106322526) succeeded on both Python 3.11 and 3.12 (343 tests including a 30-day conservation trial). The preceding failing run diagnosed an overly specific unauthorized-user error assertion, corrected without weakening domain validation. The existing source permits a finite regenerative ecological inflow, never an unaudited company stock injection. Regenerated and harvested materials reconcile to each source's finite opening stock; business inventory and resident consumption reconcile through production and sales, with no additional monetary transfers. A separate CI step now executes full 30-day trials for seeds 77 and 88 and uploads their daily JSON telemetry; this step requires successful main CI before being called verified. Autonomous harvesting/food-seeking, labor costs of extraction, environmental seasons, and economic profitability remain unresolved.


## 39. Verified 30-day renewable-economy experiment — 2 seeds, both Python versions

[GitHub Actions 43106628262](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43106628262) completed successfully for Python 3.11 and 3.12 on main commit `259401c390ea362641f3ae8073a4bfe5cb116b23`. The separate headless 30-day experiments on seeds 77 and 88 each performed 90 completed paid work sessions and 90 actual household retail purchase orders, with no per-day artificial funding and strict money conservation; bounded ecological replenishment, actual harvest and mass-balance checks passed daily. The full JSON reports are saved as workflow artifacts. See `docs/experiments/ANALYSIS_RENEWABLE_30DAY_SEEDS77_88.md`. Constraints remain: deterministic scenario household demand/work/selling, fixed ecological source rate, unknown extraction costs, and no full net-profit or general 90-day sustainability claim. This documentation update requires its own main CI validation.


## 40. Local responsive enterprise policy + 90-day stress suite (under review)

A bounded deterministic policy now produces only validated local enterprise offers/reprices from the same EnterpriseRequest available to an LLM, without seeing private resident accounts or distant inventory. A separate co-located source heuristic chooses actual extraction amounts based on own resource need and finite public local availability, and leaves the transaction to the domain service. The existing renewable experiment now supports 90-day drought (0), scarcity (1), normal regeneration (2) scenarios with daily real cash, mass, source and production audits. Regeneration, mining and market actions are not guaranteed successful; telemetry records suppressed extraction and rejected offers. Individual labor and household actions remain scenario managed, so autonomous 90-day viability is not established; this is a measured bridge, not emergent cognition. CI pending.


## 41. Verified PR #28: local adaptive enterprise + 90-day ecological stress

PR #28 merged as `25a7fa99cf3e71f25a6ebebc22c4eccee305d9c9`. [GitHub Actions 43108761728](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43108761728) passed both Python 3.11/3.12 with 90-day adaptive seed-77 normal/scarcity/drought: completed work orders and real retail purchases **270/156/33**; unfilled household demand **0/114/237**; all cash and physical audits succeeded. This validates a causal shortage response without fabricated transactions, not autonomous household cognition or profitable long-run survival. Detailed analysis and scope boundaries are in `docs/experiments/ANALYSIS_LOCAL_ADAPTIVE_90DAY_STRESS_V1.md`. Documentation-only main CI must also be checked before declaring the final head verified.


## 42. Individual food purchase and consumption choices (pending CI)

A per-resident provider can now choose whether to purchase local food, eat personally owned paid-for food or decline, using only the resident's hunger, own finances, owned food and local market offers. All effects still use authoritative market and physiology services, and a per-world/day journal avoids duplicated independent decisions. An opt-in renewable trial replaces only scripted daily public demand fulfillment, leaving labor and extraction orchestration explicitly unchanged. The transition to generalized actor ActionProposal, employment choice and autonomous extraction remains open. CI verification and merge pending.


## 43. Individual food decisions integrated; extended 90-day CI

PR #29 merged at `b287a4b6ae366c1d81823cb7f530f98d1e858c2e` after GitHub Actions [43110303473](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43110303473) passed both Python 3.11 and 3.12, including a 30-day opt-in individual food-choice test and the existing full simulation matrix. A further regression now checks 90-day individual food choices under low ecological regeneration and exactly reconciles *daily* eaten units against the authoritative consumption journal. The ongoing main verification must pass before this additional 90-day coverage is considered proven. Broader individual work choice, unscripted notice formation and resident-initiated harvesting remain open.


## 44. Individual work and finite extraction (pending CI)

New opt-in economic stage adds replaceable private worker choices to accept/refuse a valid paid local shift, based on individual hunger, energy, cash and initiative; never fabricates payroll. A manager likewise proposes local capped extraction from a finite source, with persisted daily decisions and downstream authoritative resource transfer. The 30-day cross-system scenario combines voluntary work/harvesting and previously implemented individual local food purchase and consumption, still auditing actual money/material flows daily. Job discovery and general cognition-loop harvesting remain future work. See `docs/specifications/INDIVIDUAL_ECONOMIC_WORK_AND_EXTRACTION_V1.md`; CI and integration pending.


## 45. Individual work/harvest delivered; extended crisis validation pending

PR #30 merged as `3ea37c0a839d10b9370232eb9a34a39d07f757ef` after [GitHub Actions #43111688877](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43111688877) finished successfully on Python 3.11 and 3.12. Work proposals are private and optional, with real payroll executed via the authoritative engine only after acceptance; manager extraction choices consume real local source stock with day-specific checkpoints. The combined 30-day individual-work/harvest/food scenario passed. Extended CI now tests 90-day seed-77 scarcity and seed-88 drought, with log counters for voluntary work refusals; results must not be asserted before its CI completion. Harvest replay recovery checks durable receipts before trying to re-decide a potentially changed stock, preventing duplicated extraction or mislabelled refused choices.


## 46. Verified 90-day individual-work/extraction crisis — conservation passes, survival does not

GitHub Actions [43112136608](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43112136608) succeeded on Python 3.11 and 3.12 on main `3a469b9ac631d94df28ee1e7a0b623b6a435a384`. The expanded individual-choice experiments over 90 days, seed 77 regrowth 1/day and seed 88 drought 0/day, both produced only **5 actual completed paid work orders, 4 real resident food purchases, 265 voluntary work declines and 270 skipped extractions**, while all daily cash and physical conservation audits passed. This is a serious negative behavioral result, not a successful autonomous economy. A scarce ecology is not yet a clean causal factor when worker/manager individual refusal dominates. The individual actor work/extraction/food choice stage is merged and CI verified; long-run adaptive resilience is unproved. Detailed analysis: `docs/experiments/ANALYSIS_INDIVIDUAL_AGENCY_90DAY_V1.md`. This report commit requires a separate successful main CI verification.


## 47. Labor attendance obligations and graduated sanctions — pending CI

A manager-authorized forward day calendar makes a real employment obligation explicit. On a voluntary absence when the employer is present and funded, the authoritative worker's health, energy, hunger and locality determine whether the absence is excused. Unexcused absences receive a warning, final warning and then termination on the third distinct day, atomically audited with shift cancellations. No fines or confiscation. Work cannot continue under a terminated contract, and repeat calls preserve the disciplinary record. This is opt-in in the individual 30/90-day experiment and intentionally tests whether sanctions help or deepen economic collapse, without forcing any outcome. See `docs/specifications/GRADUATED_ATTENDANCE_AND_DISCIPLINE_V1.md`. Python 3.11/3.12 CI pending.


## 47. Attendance evidence hardening — PR pending CI

Follow-up to PR #31: a paid work record on the committed day is authoritative proof of attendance, so it cannot be punished as a refusal. Accusations before the scheduled calendar day are non-disciplinary. These states are replay-stable and have dedicated tests. This strengthens legal/causal discipline while preserving previously validated warning/final warning/third-absence dismissal. Requires CI Python 3.11 and 3.12 before integration.


## 48. Labor-discipline-to-local-replacement causal chain — pending CI

Disciplinary dismissal and ordinary quitting now both release a real occupied posting slot inside the terminating contract transaction; job availability becomes publicly discoverable rather than remaining forever filled. An optional local recruitment service asks candidate and employer policies independently for consent, then delegates to authoritative application, qualifications, wallet, and contract services. Candidate/manager local visibility prevents global omniscience, and private disciplinary history is not leaked to future employers. Tests cover dismissal, voluntary exit, rehire, authority, geographic privacy and employer decline. See `docs/specifications/LOCAL_REEMPLOYMENT_AFTER_DISCIPLINE_V1.md`; this stage is not complete until GitHub Actions passes Python 3.11/3.12.


## 49. Labor replacement and production authorization verified — PR #33

PR #33 merged as `7314a769337a263c690f94679d5eacf37bbb0552` after [GitHub Actions #43119584716](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43119584716) completed successfully on both Python 3.11 and 3.12. The authoritative transition releases an occupied public job slot in the same SQL transaction as dismissal or voluntary contract termination, emitting a privacy-safe vacancy event when a fully filled posting reopens. A locally qualified applicant can independently apply, and the employer independently approves; standard employment validation and wallet controls remain in effect. On company hiring, an absent worker organization membership is added atomically; integration tests prove the replacement can actually complete paid production without script-granted wages, while a worker who has been terminated receives no retroactive penalty or wage clawback. The initial CI failure exposed a historical test manually duplicating membership; corrected test now checks automatic enrollment. No indefinite economic recovery has been demonstrated, and individual nutrition/rest and job discovery still require deeper actor decision integration. Specification: `docs/specifications/LOCAL_REEMPLOYMENT_AFTER_DISCIPLINE_V1.md`. This documentation commit requires its own main CI verification.


## 50. Individual physical recovery with causal time and GUI roadmap — pending CI

A new private local fatigue policy optionally chooses actual sleep through the authoritative SimulationEngine. No direct mutation of hunger, energy or clock takes place in the policy; real step durations advance all inhabitants and event/snapshot histories. A deterministic action ID prevents duplicate sleep after partial journal writes; the daily observer ledger stores declines. The 30-day renewable economy can now run individual work, harvesting, food purchases and **voluntary rest** as one conservatively audited scenario. The new specification explicitly records a future read-only GUI with visibility/privacy and permissioned action separation. Baseline and recovery CI must pass both Python 3.11 and 3.12 before merging.


## 51. Verified PR #34 — voluntary actor care and finite-food crisis evidence

PR #34 merged as `0490d6c65f6bf6af839261a720ae4e15423f77d1` after [GitHub Actions 43122917204](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43122917204) passed Python 3.11 and 3.12, including the 30-day opt-in trial and paired 90-day normal/drought finite-food fatigue stress. Actual individual `eat` and `sleep` proposals are authorized and committed through `SimulationEngine`, spending source food or causal time respectively; decisions remain private, never directly allocate resources, and are replay-safe by deterministic action IDs. Hunger accounting avoids double-charging hours spent on an accepted care action. Both seed 77 scarce and seed 88 drought controls produced **0 paid work / 0 retail purchases**; with voluntary care each produced **3 actual paid production operations / 2 real purchases**, with **178 sleeping actions / 72 accepted community meals**, exhausting the entire 72-unit explicitly endowed public food supply. All monetary, source and goods audits passed. **This is not a recovered economy**: no source extraction was resumed, and ecological scarcity remained unable to express its effects beyond blocked local initiative. Results/limits: `docs/experiments/ANALYSIS_PRIVATE_CARE_90DAY_STRESS_V1.md`. A GUI observer/replay milestone was added to the roadmap as a later, strictly non-authoritative client. This documentation-only change requires final main CI confirmation.


## 52. Manager-earned service fees and locally responsive hiring (pending CI)

New opt-in coordinated labor market pays small bounded manager service fees only against verified completed production they started, from actual company cash and via standard double-entry ledger. A manager now has their own otherwise empty wallet and can independently choose retail food. Public local vacancies created by actual termination are exposed to locally available candidates and separately authorized employer acceptance; only a real contract updates the workplace slot. This does not force employer/worker consent, resurrect dismissed workers or invent earnings, and it does not promise crisis recovery. Specification: `docs/specifications/LOCAL_COORDINATED_MANAGEMENT_AND_REHIRING_V1.md`. Full Python 3.11/3.12 CI pending.


## 53. Verified PR #35 — lawful management income and voluntary local recruitment, no crisis recovery

PR #35 merged as `5ee7e972f39305de899075e97777ea0b885599b9` after [Actions #43125695737](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43125695737) passed **Python 3.11 and 3.12** with all unit/integration checks and paired 90-day finite-food fatigue crisis trials. Three genuine completed production orders each yielded one **20 minor RUB** management service fee from enterprise treasury to a manager's separate personal wallet, verified against a committed management start event and **real paid labor attribution**. Management fees are not company dividends and cannot be paid on unpaid manually credited production. Managers can now publish local household demand and buy using actual earnings, not company capital. The worker replacement pathway uses only open local positions, voluntary applications, employer approval and an authoritative employment contract; a replacement can work only after real hiring. For both seed 77 scarcity and seed 88 drought, 90-day treatment output stayed **3 real completed orders and 2 genuine purchases**, matching the care-only controls, with **282 vs 178 personal sleep actions** and all 72 pre-endowed public meals used. **0 disciplinary dismissals and 0 local hires** occurred in those trials; economic recovery was **not** demonstrated. All cash/material audits succeeded. Detailed analysis: `docs/experiments/ANALYSIS_COORDINATED_MANAGER_INCOME_90DAY_V1.md`. This documentation-only commit requires final main CI.


## 54. Verified PR #36 — workforce shock and replacement attendance

Optional fixed-day exogenous worker departure reopens the actual job; only independently accepted local replacement hires get a new prospective attendance calendar, aligned with hire-time rather than the scenario's initial date. A paired 12-day audit compares the same seed with and without departure. This does not establish autonomous crisis recovery; 90-day multi-seed experiments remain necessary. See `docs/specifications/WORKFORCE_SHOCK_AND_RECOVERY_V1.md`. PR #36 Python 3.11/3.12 Actions #43127836929 passed full unit/integration tests and matched seed 77 scarcity / seed 88 drought 90-day trials. In each treatment there was exactly 1 actual voluntary departure and 1 accepted local replacement, versus 0 departures and 0 replacements in controls. Each of four 90-day trials produced 3 real completed orders and 2 purchases. Cash conservation succeeded. Thus rehiring is demonstrated but output recovery is **not**; individual motivation, work opportunities and material availability remain binding constraints. [Analysis](docs/experiments/ANALYSIS_WORKFORCE_DEPARTURE_90DAY_V1.md).


## 55. Sequential actor-led food/rest recovery — verified PR #37

Experimental opt-in `--sequential-care` permits a character to make a second voluntary rest choice following an actual local public food meal on the same scenario day. Both actions are authoritative, consume physical time and preserve individual private body state. A separate deterministic action identity and durable checkpoint defend against duplicate sleep after restart. Existing once-a-day behavior remains the default. [Actions #43131241470](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43131241470) passed the entire Python 3.11/3.12 suite. Matched 90-day day-10 workforce-shock scarcity/drought controls completed 3 actual orders and 2 purchases each (282 personal sleep actions); sequential care produced 17 orders and 11 purchases in scarcity, and 20 orders and 14 purchases in drought (410 sleep actions per treatment), with exactly the same 72 finite public meals and one voluntary departure/replacement each. All cash audits reconciled. This is a genuine improvement under these bounded conditions, not proof of indefinite viability. [Analysis](docs/experiments/ANALYSIS_SEQUENTIAL_CARE_90DAY_V1.md); [specification](docs/specifications/SEQUENTIAL_PRIVATE_CARE_AND_WORK_READINESS_V1.md).


## 56. Verified PR #38 — finite public food dependence and work-readiness attribution

An opt-in finite pantry can now be explicitly seeded with 0–240 meals per settlement (default unchanged at 24). The actual world food and money audits still govern every transaction; no fallback meals appear when an initial pantry is empty. The production opportunity loop now counts executable offers and distinguishes bodily (energy/hunger) work refusals from other voluntary refusals, without exposing private worker cognition to company policy. [PR #38 Actions #43134385837](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43134385837) compares day-10 workforce-shock treatments with 0 versus 72 public meals, otherwise matched for seed, fatigue, policy, cash and ecology. Python 3.11 and 3.12 completed successfully: scarcity output fell from 17 orders/11 paid purchases to 3 orders/2 purchases without public meals; drought from 20/14 to 3/2. Sleep actions fell from 410 to 252 in both zero-meal experiments. Real exit and rehire still each occurred once, and cash remained conserved. This is strong evidence that the preceding output recovery depends on finite public food in these scenarios; no market-funded self-sufficiency demonstrated. PR CI passed on both supported Python versions; final main CI remains a separate check. [Analysis](docs/experiments/ANALYSIS_FINITE_FOOD_DEPENDENCY_90DAY_V1.md).


## 57. Verified PR #39 — market-funded pre-shift nutrition and limited recovery

An opt-in `--paid-morning-care` in the renewable trial makes household purchasers retain real purchased flour at the close of day, and independently choose whether to eat their own available paid food next day after the accounted hunger interval and immediately before the shift decision. Only the existing authoritative verified-provenance inventory consumer can debit food and relieve hunger, and a durable morning choice ledger prevents repeated decisions on replay. The work provider, source regeneration, real wages, stock conservation, and free community pantry controls are unchanged. Model limitation: paid flour consumption currently has no independent simulated duration; no claim of complete physical action timing is made. [Actions #43138533215](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43138533215) passed the entire Python 3.11/3.12 matrix and paired 90-day zero-public-food trials with day-10 worker departure. In both seed 77 scarcity and seed 88 drought, earned-food morning care yielded 6 real production orders and 5 paid purchases versus 3 and 2 under existing immediate post-purchase eating. All runs preserved total world cash and retained one genuine departure/replacement. Improvement is modest and not indefinite self-sufficiency; zero-public-food households still have initial enterprise capital, real stocks and severe personal hunger limits. See [analysis](docs/experiments/ANALYSIS_PAID_MORNING_NUTRITION_90DAY_V1.md). See `docs/specifications/PAID_MORNING_NUTRITION_V1.md`.


## 58. Gemini reporting and offline observability integration — verified PR #40

Imported the corrected runnable console demo, recursion-based renewable-report summaries and browser-only HTML observer from `test/newmsrobs` on top of the current main economy, without force-updating the contributor branch. Reporting now distinguishes the last economic day (paid orders or completed work) and the last active day (also including public meals and individual sleep), including a compatible fallback for older JSON reports. Existing `last_economic_activity_day` and elapsed-time fields are respected when present. Added synthetic 22-report recursive CSV regression and offline observer safety checks; [GitHub Actions #43142629823](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43142629823) completed successfully on Python 3.11 and 3.12, including demo execution and synthetic 22-report recursive CSV tests. The original uploaded smoke ZIP was not used as a fixture. Final main CI after merge remains to be verified. [Tools guide](docs/REPORTING_TOOLS.md).


## 59. Transactional paid-food world time and independent post-meal rest (pending CI)

Opt-in `--paid-food-world-time` routes a personally chosen meal of actually purchased, locally carried flour through a first-class `SimulationEngine.step` action with deterministic identity and 1800 seconds of global elapsed physical time by default. Purchase provenance, food-stack debit, consumption ledger, saved world clock, all affected body snapshots, memory/event records and action result are committed in **one SQLite transaction**; failed commits cannot grant a meal or time. Existing default instant household nutrition is unchanged for legacy scenarios. `--paid-food-postmeal-rest` permits a separately chosen and independently checkpointed real sleep after an evidenced paid meal. The long 90-day paired zero-public-food stress experiments and both Python versions must finish before any claim of improvement. See `docs/specifications/TRANSACTIONAL_PAID_FOOD_WORLD_TIME_V1.md`.


## 60. Actor-private food reserve and protected-cash planning (pending CI)

An optional `FoodReservePlanningProvider` now distinguishes a private opportunity to eat from a private opportunity to shop. It can proactively purchase **one real locally offered paid flour unit per day** before the actor is hungry, retain up to three planned days of personally bought food and preserve an independently configured amount of its own wallet balance. The provider does not see other wallets, future wage guarantees, distant prices or undisclosed inventory. Existing `HouseholdDemandMarket` / `EnterpriseEngine.purchase` remain transaction authorities; the previous default provider is unchanged. The opt-in `--household-food-reserve-days 1..3` mode requires timed, privately purchased morning food. A matching 90-day zero-public-food seed 77/88 control tests whether stock preparation improves real labor and paid commerce instead of merely inflating inventories; monetary and material conservation remain mandatory. Fast targeted Python 3.11/3.12 CI before full matrix. See `docs/specifications/PRIVATE_FOOD_RESERVE_PLANNING_V1.md`.


## 61. Household food access and economy-stall attribution (pending CI)

A read-only, **aggregate-only** audit classifies each real participating household's actual local food access each day. The analysis checks its private physiological hunger, carried paid-provenance flour, its own RUB balance, genuinely available local offers, and an optional liquidity reserve; it reports group totals **without identity or wallet disclosures to any economic agent**. Hungry households are partitioned into those with owned food, with no local sellable flour offer, with an offered but unaffordable unit, or with at least one currently affordable offer. Aggregate person-days of each shortage, severe hunger, last paid purchase and last completed production are recorded in every experiment report, exposing whether an apparent 90-day civilization can still transact or has entered a production/food-access freeze. The audit changes no money, food, choices or world clocks. The one-per-day historical scarcity/drought tests remain unchanged, while fast Python 3.11/3.12 tests validate exact partitions, protected cash, private output, and the real zero-public-pantry integration. No claim that any observed barrier is *the* causal reason for a work refusal is made until a controlled intervention tests it. [Specification](docs/specifications/ECONOMIC_FOOD_ACCESS_BOTTLENECK_AUDIT_V1.md).


## 63. Dedicated EPYC / High-CPU runner split (pending PR CI)

Fast paid-food regression checks now split across both Windows VPS: Python 3.11 targets EPYC label `ace-vps` (runner `VDSWIN2K22`) and Python 3.12 targets `ace-heavy` (runner `dedik`), with two fast jobs allowed concurrently. Full Python test matrices and manually dispatched long economic stress target the dedicated Windows `dedik` label `ace-heavy`, with serial Python 3.11/3.12 execution to avoid oversubscribing its 4 vCPU during `pytest -n 4`. The generic `self-hosted` target is removed from both workflows to avoid accidentally using the laptop. The owner registered `dedik` with both `ace-fast` and `ace-heavy`, but idle-capacity spillover is not implemented: GitHub label matching alone does not provide priority-aware preemption. See `docs/DUAL_RUNNER_CI.md`. This stage requires an actual green PR matrix with runner identities observed in job metadata.


## 64. Parallel fast regression across both VPS (pending CI)

The fast test matrix now specifies one Python version per existing VPS runner: 3.11 -> `ace-vps` (EPYC), 3.12 -> `ace-heavy` (dedik). `max-parallel: 2` runs them concurrently. Full tests still require both fast jobs to finish, then run sequentially on dedik to avoid oversubscribing 4 vCPU with two `pytest -n 4` jobs. Exact runner identities and the completed Python matrix must be confirmed in Actions before merging. This is fixed pairing, not a preemptive cross-PR priority scheduler.

## 62. Local asking-price and wage-cashflow sensitivity (pending CI)

Opt-in price interventions can vary an adaptive firm's initial local flour quote within existing public demand ceilings, without exposing buyer balances to the seller or overriding the authoritative buyer wallet, physical stock or double-entry settlement. A matched-seed pair compares 95-minor default pricing against a bounded alternate price over identical finite starting enterprise cash, actual wages, private paid meals, zero public food and ecological conditions. The new observer reports real paid sales, production, revenue, meal consumption, hunger/food-access exposure and employer treasury constraints, without granting global information to an agent or assuming a higher price is better. The default scenario price remains 95; the existing low-treasury offer repricing remains in place. A 12-day integration regression and both Python 3.11/3.12 full suites require Actions verification. See `docs/specifications/LOCAL_PRICE_CASHFLOW_SENSITIVITY_V1.md`.


## 65. Cross-seed ecological price robustness study (pending CI)

A bounded offline research matrix now runs up to eight independent real matched-price pairs across deterministic seeds and per-day resource regeneration regimes. Each pair preserves its own authoritative cash, public-food and treasury audits and produces raw reports. The matrix publishes exact pair-level deltas and per-ecology positive/negative/zero seed counts for paid sales, revenue, hunger, food accessibility, refusal and enterprise stress, without revealing aggregate observations to agents or claiming price-mediated causality. CLI, synthetic regression tests, failure/no-overwrite validation and [spec](docs/specifications/PRICE_REGIME_ROBUSTNESS_MATRIX_V1.md) included. Python 3.11/3.12 GitHub Actions pending.


## 66. Live, actor-local enterprise proposals and parallel VPS CI (pending CI)

Opt-in renewable-economy enterprise provider injection delegates individual firm decisions to the existing bounded `EnterpriseRequest`/transactional `EnterpriseEngine` pipeline; the offline deterministic policy remains default. A strictly manual RouterAI workflow (1–6 paid attempts) permits real model proposals over the individual-wage, finite-community-food scarcity simulation without leaking resident wallets, cloning money or granting an agent aggregate reports. Offline stub-provider regression verifies private observations, cash conservation and correct provider provenance; no live network requests are made in CI. Fast tests on EPYC and full pytest on dedik now launch as independent jobs, each serially covering 3.11/3.12, thereby permitting concurrent execution across VPS without involving the laptop. [Specification](docs/specifications/LLM_RENEWABLE_ENTERPRISE_INTEGRATION_V1.md). Current PR CI pending.


## 67. Bounded actor-private LLM work, market, ecology and care (pending CI)

Existing actor-owned WorkOpportunity, HarvestOpportunity, HouseholdRequest and RecoveryRequest flows now accept one replaceable resident proposal provider, shared across residents and modes with a single bounded network request budget. Strict typed JSON, locally plausible action checks, no cross-resident prompt history, deterministic personal fallback on invalid/exhausted model proposals and pre-existing authoritative execution preserve private knowledge and real money/food/time causality. Opt-in renewable_trial injections and CLI support, manual paid RouterAI workflow with separately capped enterprise/resident budgets, tests and specification added. No paid calls in ordinary CI, no world-wide intelligence granted to agents. Requires green Python 3.11/3.12 fast and full Actions on EPYC/dedik. [Specification](docs/specifications/ACTOR_PRIVATE_LLM_RESIDENT_DECISIONS_V1.md).


## 68. Durable actor-owned economic experience and evidence-linked intentions (pending CI)

The opt-in resident economy persists a personally attributable, per-day subset of committed real household purchase, local extraction and recovery outcomes as typed first-hand `character_memories` with replay-stable IDs. A separate transactional private intention, linked to its source memory, remains across quiet days and can change on fresh economic experiences. Only a bounded, actor-owned last-four memory context and private intention can enter that actor's existing strictly typed LLM decision; public/paid meal provenance is distinct, arbitrary model plans cannot create world facts, and observer reports never enter prompts. Existing finance, biology, inventory, market and provider boundaries are unchanged. Two-day real-economy, personal-history and idempotence regressions added, plus [specification](docs/specifications/PRIVATE_RESIDENT_EXPERIENCE_AND_INTENTIONS_V1.md). GitHub Actions Python 3.11/3.12 fast and full required before merge.


## 69. Verified firm treasury closes and bounded cash-responsive price discipline (pending CI)

In the renewable paid-food economy, opt-in `--adaptive --firm-cash-discipline` records immutable per-firm per-virtual-day close snapshots of actual ledger-backed cumulative receipts, wages, other operating/financing/unclassified net and treasury, with cash bridge reconciliation and exact period deltas. Only a firm's two most recent committed closes can inform its own cautious quote reduction after a cash-pressure warning and a sale-free period; no household wallet, competitor private accounts, created credits, mandatory sales, fictitious cost basis or accounting profit assumptions. Integrated physical/cash conservation tests and bounded policy checks; specification: [enterprise cash resilience v1](docs/specifications/ENTERPRISE_CASH_RESILIENCE_PRICING_V1.md). Legal bankruptcy, full-period profit and labor termination remain separate future economic stages; CI Python 3.11/3.12 pending.


## 70. Recoverable contractual defaults and borrower-private debt exposures (pending PR CI)

Creditor-funded, virtual-time enterprise loans already record actual defaulted installment states. New borrower-private exposure reports aggregate genuine active/defaulted outstanding loans and currently due installment amounts, with no competitor's private treasury. A borrower with a committed unpaid default is now barred from new credit proposals/activations and new discretionary enterprise procurement, enforced in real SQLite transactions and reflected in manager-local EnterpriseRequest/strategy cues. Genuine sales, payroll, prior idempotent trades and repayment remain available; clearing the last defaulted contract restores access without minted money or fictional bankruptcy. Audited multi-enterprise loan/trade/workout tests and [specification](docs/specifications/ENTERPRISE_DEFAULT_WORKOUT_CONTROLS_V1.md) included. Python 3.11/3.12 Actions must complete before merge.


## 71. Enterprise production continuity under real contractual default (pending CI)

A real unpaid defaulted firm loan now blocks NEW production order initiation inside the order-creation SQLite transaction, after idempotent prior-order replay; it leaves existing production, materials, worker contracts, trading and debt repayments intact. Manager-owned, persistent, idempotent voluntary pause/resume choices are available through the same typed EnterpriseRequest/EnterpriseDecision interface used by deterministic and LLM policies. Only the company's own default and pause state can enter its manager context. Full debt cure via actual commercial receipts and installments restores permission unless a voluntary pause remains; no legal bankruptcy or invented cash. Integration regressions cover real loan default, physical market sale and cure, replay and manager authority. [Specification](docs/specifications/ENTERPRISE_PRODUCTION_CONTINUITY_V1.md). Python 3.11/3.12 full/fast GitHub Actions required before merge.


## 72. Private history-backed enterprise crisis strategy (pending CI)

Opt-in firm crisis management now combines three prior audited private daily cash closes, the manager's own production pause state and loan-default restrictions to propose bounded production shutdown/restart using existing authenticated, transactional EnterpriseDecision pathways. Two negative operating cash periods plus cash pressure permit pause; two subsequent nonnegative periods, real recent receipts and relief of pressure permit restart, but never override an unpaid credit default. Existing adaptive own-stock sales and local quote responses remain available during a pause. Cash/stock/clock/payroll obligations stay authoritative; no artificial earnings, net-profit assumptions or employee dismissals. Added policy unit checks, four-day genuine renewable market integration, CLI, observer-only action counts and [specification](docs/specifications/OWN_FIRM_RECOVERY_STRATEGY_V1.md). Python 3.11/3.12 fast and full CI must pass before merging.


## 73. Real matched longitudinal firm-survival research (pending CI and 30-day study)

Added a strictly observer-side 30/60/90-day paired ACE economic experiment with matched seed, ecology, starting capital and zero public food. The baseline and treatment use the same authoritative individual labor/harvest, wage-backed purchase, hunger and cash reconciliation; only the own-cash managerial crisis policy differs. Reports count verified firm-days without sales, firm-days with cash pressure/negative operating flow, manager pause/restart transitions, final cash, real local spending and food access. All closing world cash, borrower/firm treasury bridges, daily cumulative snapshots and no extra funding or public provisions are checked without promoting operating cash to net profit. Offline workflow runs a real 30-day pair on dedik when study code changes and offers manual 60/90-day research; normal Python 3.11/3.12 full/fast pytest remains on the two VPS runners. [Specification](docs/specifications/FIRM_SURVIVAL_LONGITUDINAL_STUDY_V1.md). CI pending; no live LLM inference claimed.


### Longitudinal study first empirical observation (2026-11-12)

The dedicated [30-day seed-77 regeneration-1 paired Actions study #43197281623](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43197281623) **completed successfully** with zero artificial food/funding and reconciled financial ledgers. In both baseline and crisis-treatment worlds: 5 real paid purchases, 475 minor RUB transaction revenue, 5 paid meals, 6 completed work units, 169 severe-hunger person-days, 175 hungry-without-paid-food person-days; 85/90 firm-days had no fresh sales. Both arms had zero cash-pressure days and zero pause/resume actions, despite six negative operating-cash firm-days. Consequently the crisis policy was not triggered and treatment differences were zero. This is a *scenario-specific* null intervention, **not proof of economy viability or policy inefficacy**. Next investigation should target earned wages, household purchasing power, local offers and production-supply circulation; final Python 3.11/3.12 PR CI remains a separate gate.


## 74. Transaction-grounded wage-food circulation audit (pending CI / long-run evidence)

Responding to the 30-day observed low retail throughput despite high total enterprise treasury balances, ACE now captures per-day **pre-purchase** mutually exclusive own-household hunger/paid-food/local-listing/true-wallet-affordability categories without changing decisions. Observer aggregate `wage_food_circulation` additionally counts actual paid purchases, issued work, physiological and voluntary work refusals and unavailable production. A matched-parameter 30/60/90-day drought-versus-scarcity research module conserves real cash, wages and finite food, and a dedicated `ace-heavy` offline workflow archives the source reports. This is evidence of reachable opportunities and barriers, **not** proof of a global causal bottleneck, free household credit or a new manager wallet oracle. Unit/regression and real two-ecology scenarios added. CI Python 3.11/3.12 and 30-day study pending. [Specification](docs/specifications/WAGE_FOOD_CIRCULATION_DIAGNOSTIC_V1.md).


## 75. Ubuntu dual-runner migration and initial-physiology economic causal probe (pending CI)

Owner has migrated both dedicated CI VPS runners from Windows to Ubuntu. The fast and full test matrices, three offline longitudinal workstreams and manual economic stress workflows now target explicit `self-hosted, linux, x64, ace-vps/ace-heavy` labels using Bash only; no Windows bootstrap or laptop runs. Existing provider-only workflows remain GitHub-hosted Ubuntu. New pre-shift actor-body observer measures mutually exclusive hunger and exhaustion before work, together with actual job completions, harvested units, new retail offers and paid meals. Controlled full 30-day `initial_fatigue` versus `no_initial_fatigue` real-world pair holds all cash, ecology, wages, prices and public-food (zero) fixed, without overriding worker consent; adds deterministic two-day integration and offline Ubuntu research workflow, [specification](docs/specifications/INITIAL_PHYSIOLOGY_SUPPLY_CAUSAL_PROBE_V1.md). Python 3.11/3.12, actual Linux runner routing and 30-day research must finish successfully before merge.


## 76. Voluntary paid morning food purchase before work (pending CI)

The matched early-physiology test exposed a transaction-order bottleneck: mornings could only eat food previously paid for, while fresh purchase opportunities appeared after the shift, too late for hungry workers. New opt-in `prework_paid_market` allows a worker with local already-listed flour, own funds and appetite to propose one real market purchase before a shift and independently eat through authoritative world-time physical action. This uses the same idempotency key and SQLite household checkpoint as afternoon buying, with crash receipt recovery, explicit seller-stock/wallet settlements, no second purchase that day, no minted food/cash and no force-work. A reproducible 30/60/90-day matched no-subsidy study, real market replay/physical meal tests, Ubuntu workflow and [specification](docs/specifications/VOLUNTARY_PREWORK_PAID_FOOD_V1.md) were added. Python 3.11/3.12 full/fast CI and actual longrun result pending.


### First observed prework food intervention (2026-11-13)

The [real 30-day paired experiment #43375681844](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43375681844) **completed successfully** on Ubuntu `vdshhighcpuperf`: prework purchases were zero in the intervention and zero by definition in control; both worlds produced 5 paid orders, 6 work shifts, 84 physiology-related refusals, 169 severe-hunger person-days, 170 buyer-opportunities without a local flour offer and 7,255 minor RUB of closing firm treasuries. The optional morning market had no realized effect **under these observed input conditions**, despite working in explicit real-market transaction/replay tests with actual affordable stock. Next investigation must disaggregate earlier production, food inventory still held or reserved, active offers and local reachability in time, rather than inferring that prework access alone solves starvation. Python 3.11/3.12 final CI remains separate.


## 77. Committed flour supply phase observability

An observer-only audit captures physically committed enterprise flour and active stock-backed offers before morning work/purchases, after production/listing, and after actual household shopping. It separately reports unlisted unreserved stock and production reservations without counting listed goods twice. No character/organization identifiers, wallets, secret beliefs, or aggregate economic intelligence are passed to action providers. A real two-day no-public-meal regression and Python 3.11/3.12 GitHub Actions are the validation gate. This is a diagnostic response to the 30-day prework intervention's zero purchases, not a claim that missing offers alone caused the hunger/work trap. Specification: `docs/specifications/COMMITTED_FLOUR_SUPPLY_PHASES_V1.md`.


## 78. Longitudinal flour availability timeline in matched real paid-food worlds

The existing 30/60/90-day paired prework purchase experiment now exports per-day **before-prework, after-production/listing, and after-household-purchase** committed company flour and active market offer totals for both matched arms. It separately flags no physical food, unlisted free stock, morning offer gaps and later-only listing days. Every phase conserves physical stock and actual offer reservations; it neither changes anyone's choices nor broadcasts observer knowledge into providers. Python 3.11/3.12 full/fast tests and real dedicated Ubuntu 30-day paired run must finish before conclusions. See `docs/specifications/LONGITUDINAL_FLOUR_AVAILABILITY_V1.md`.

### Observed 30-day result (2026-11-13)

In the [matched seed-77 run](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43380341042), neither arm had company flour before work or after household shopping on any of the 30 days. On days 1–5, one flour unit per day was listed after work and sold that day. On the other 25 days, no company flour was present after work. No phase recorded unlisted free stock. The morning market had no available stock to trade. These observations support testing a finite opening inventory of physical retail flour while keeping public provisions at zero and cash, wages, and voluntary decisions paired. The audited implementation passed [full and focused Python 3.11/3.12 Actions](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43380340961).

## 79. Opening retail flour and purchase timing

The 30-day phase audit motivated a four-world experiment crossing a finite opening mill inventory with permission to buy before work. The opening treatment adds six physical flour units per mill to its baseline inventory. Managers retain ordinary listing decisions, residents spend their own cash, and public provisions remain at zero. The study reports matched differences in paid sales, meals, work and severe hunger, with raw reports for each world. [Specification](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md).

### Observed 30-day result (2026-11-13)

In the [four seed-77 worlds](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43381405817), the twelve-unit opening endowment increased paid purchases and paid meals from 5 to 12 and completed work units from 6 to 11 under both shopping schedules. Physiological refusals fell from 84 to 59, severe-hunger person-days from 169 to 162, and hungry household purchase opportunities without a local offer from 170 to 60. Offer-free mornings fell from 30 to 1 across the world, but morning purchases remained zero. Both stocked worlds closed with ten flour units across organization and household holdings. The aggregate inventory and offer counts leave open whether a hungry resident could reach and afford flour in their own location before work. Observe those local barriers at the morning decision point before testing another intervention.

The implementation passed [full and focused Python 3.11 and 3.12 Actions](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43381405837), along with the [physiology study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43381405925) and [wage-food circulation study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43381405859).

## 80. Morning purchase barriers and stocked price sensitivity

Morning market decisions now record aggregate outcomes at each resident's actual turn. The study distinguishes insufficient hunger, personally owned food, absent local offers, insufficient cash, provider decisions and rejected settlements. Each day's outcomes reconcile with scheduled buyers and actual new purchases. A stocked lower-quote comparison holds opening food, cash, ecology and work rules fixed and varies the scenario's initial asking price. The 30-day Actions study runs six matched worlds for each of seeds 77 and 88. See the [study specification](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md).

### Observed 30-day result (2026-11-13)

In the [two six-world studies](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43383497497), the stocked 95-minor-RUB prework arm recorded 104 unaffordable local offers, 64 absent local offers and 12 already-owned paid meals per 180 resident mornings on both seeds. Of the 64 local gaps, 58 occurred on days with offers somewhere in the world before shopping. Across both seeds and both schedules, a 25-minor-RUB starting quote increased paid sales from 12 to 15 and reduced severe-hunger person-days from 162 to 159. Completed work fell from 11 to 10 and realized flour revenue from 1,140 to 375 minor RUB. Morning purchases remained zero, while local gaps increased as goods sold sooner. These are results of the observed runs. UUID-based tie breaks can produce small variations on reruns with the same seed.

The next experiment should distinguish an empty wallet from a positive balance below the asking price, then test a matched change to the timing of genuine earned wages. Local availability remains a separate constraint, and low prices can change seller receipts and the timing of stock depletion.

## 81. Empty wallets and shopping after earned pay

The morning audit distinguishes empty wallets from balances below the local quote. A new matched stocked arm moves the early shopping opportunity to immediately after work and genuine payroll, before new offers. It uses the existing purchase checkpoint, voluntary choice and paid-food provenance. Both stocked price levels run the additional schedule in the 30-day two-seed study. [Specification](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md).

### Observed 30-day result (2026-11-13)

In the [16 simulation runs on seeds 77 and 88](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43385217091), the stocked 95-minor-RUB arm saw 58 empty-wallet mornings with local flour on each seed and another 42–45 with positive balances below the asking price. At 25 minor RUB, empty wallets still blocked 58–59 mornings and positive balances blocked 1–2.

The window immediately after payroll completed 10–11 purchases at the standard quote and 4–6 at the lower quote. The prework window completed zero. Across these matched runs, the post-payroll purchases displaced afternoon purchases one for one. Total sales, paid flour consumption, completed work and severe-hunger person-days were identical at each seed and price. This is evidence about when residents can shop relative to committed pay and existing offers. Work also changes physical state, so the contrast does not isolate wage timing as a single cause. [Python 3.11/3.12 Actions](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43385216965).

## 82. Opening household liquidity under a fixed money supply

A matched study reallocates 95 minor RUB per participant from existing workplace treasuries to resident wallets before the run. It crosses this allocation with both stocked flour prices and both purchase schedules. Opening physical food, public provisions, wage rules, and total opening cash are matched. Results measure whether one-time liquidity changes actual purchases, nutrition and completed work. [Specification](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md).

### Observed 30-day result (2026-11-13)

Across both seeds and shopping schedules in the [30-day experiment](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43386980874), moving 570 minor RUB from workplace treasuries to six resident wallets increased sales and paid meals from 12 to 16 at the 95-minor-RUB quote. Severe-hunger person-days fell from 162 to 158 and completed work stayed at 11. At the 25-minor-RUB quote, paid meals rose from 15 to 17, severe-hunger person-days fell from 159 to 157, and completed work fell from 10 to 6. No prework purchases occurred in the funded arms. At the lower quote, 163 of 180 funded-arm morning observations lacked a local offer; the other 17 residents already held paid flour.

The study changes opening household and employer liquidity together. A follow-up can distinguish food acquired from food retained across days and compare ordinary selling with earlier manager-driven listing of existing owned stock.

## 83. Early manager listing and retained household flour

The funded stocked experiment now tests an earlier daily flour-retail decision at both quotes and with both household purchase schedules. Managers still use local observations and ordinary enterprise decisions. The audit distinguishes carried stock entering and leaving the day from new purchases and committed consumption. The matched 30-day workflows cover seeds 77 and 88. [Specification](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md).

### Observed 30-day result (2026-11-13)

In the [matched seed-77 and seed-88 worlds](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43389181989), moving flour listings before work enabled 14 morning purchases at 95 minor RUB and 16 at 25, up from zero in the respective funded controls. At the standard quote, total paid purchases and meals stayed at 16, completed shifts fell from 11 to 10, and severe-hunger person-days increased from 158 to 164. At the lower quote, purchases and meals fell from 17 to 16, shifts fell from 6 to 4, and severe-hunger person-days increased from 157 to 164. The early-listing arms with afternoon-only household shopping kept the same total purchases, meals, shifts and severe hunger as their controls on both seeds.

Early access changed when households bought food. Its effect on work and hunger also includes the decision to wait until the next morning before listing new output, and the change in the distribution of purchases across residents and days. A next matched comparison could retain the morning opportunity while allowing the existing seller policy to consider newly made flour after work.

## 84. Two flour listing windows and single-runner Ubuntu CI

The funded and stocked matched study adds an afternoon flour decision to the early-listing policy. The two windows use distinct transaction keys and the existing actor-local enterprise decisions. The focused and intact full Python 3.11/3.12 matrices share the single High CPU Ubuntu runner. [Experiment](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md) · [Runner routing](docs/DUAL_RUNNER_CI.md).

### Observed 30-day result (2026-11-16)

On both seeds in the [matched Actions study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43916600244), the extra afternoon seller window at 25 minor RUB gave one additional paid meal, one additional completed shift and one fewer severe-hunger person-day when buyers could shop before work. With afternoon-only buyers, it gave three additional paid meals, three additional shifts and three fewer severe-hunger person-days. At 95 minor RUB, the second window left these totals unchanged under either shopping schedule. The comparison holds starting cash and stock fixed and measures the effect of a second selling opportunity, including any repricing or listing of previously held stock.

## 85. Fresh-output afternoon listing and restored parallel CI

The matched study compares morning-only listing, a fresh-output afternoon opportunity, and the existing unrestricted afternoon opportunity. Fresh flour must have a committed production record and appear during the current work phase. The seller still uses its own stock and local demand. Focused Python checks return to the regular VPS, with the full Python 3.11/3.12 matrix and offline experiments on High CPU. [Study specification](docs/specifications/OPENING_RETAIL_FLOUR_STUDY_V1.md) · [Runner routing](docs/DUAL_RUNNER_CI.md).

### Observed 30-day result (2026-11-16)

In the [paired seed-77 and seed-88 runs](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43920779474), the fresh-output window matched the unrestricted afternoon window on paid meals, completed shifts and severe-hunger person-days at both quotes and both buying schedules. At 25 minor RUB, adding the fresh-output window to morning listing produced one more paid meal and shift and one fewer severe-hunger person-day with prework buying enabled. With afternoon-only buying, the improvement was two to three on each measure. At 95 minor RUB, those outcomes matched morning-only listing. This bounds the role of old-stock listing and repricing in these runs. The comparison remains limited to the funded, stocked scenario and two seeds.

## 86. Paid reserve planning in the stocked two-window flour market

The two-unit household reserve policy can shop before work while sated or carrying a partial reserve. The matched study compares afternoons alone and morning access at both price points with fixed opening money, stock, and listing policy. It tracks carried reserves and real meals on mornings without offers. [Specification](docs/specifications/PRIVATE_FOOD_RESERVE_PLANNING_V1.md).

### Observed 30-day result (2026-11-16)

Across both seeds in the [reserve-window study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43925048481), the two-unit policy matched reactive households at both quotes and in both buying schedules. Paid purchases, carried reserve unit-days, meals on offer-free mornings, completed shifts and severe-hunger person-days were identical in all eight comparisons. In the 25-minor-RUB afternoon-only arm, both policies ate three paid meals on mornings without offers; with morning shopping at that quote, both used all 17 paid units without any closing carried stock. The integration regression separately demonstrates real prework reserve accumulation while sated and consumption after the local offer is withdrawn.

This result applies to the funded, stocked, one-unit-per-day scenario. A follow-up should measure how often a resident could afford to build a reserve while sated or partly stocked, before choosing a supply or liquidity intervention.

## 87. Concurrent offline research seeds on High CPU

A matched 30-day reserve-study benchmark on the 4-vCPU High CPU runner
reduced simulation wall time from 123 to 67 seconds with two processes.
The opening flour and household reserve studies now run independent worlds
for seeds 77 and 88 concurrently with separate SQLite outputs and a shared
success condition. The Python 3.11/3.12 test matrices retain their existing
worker counts. [Runner documentation](docs/DUAL_RUNNER_CI.md).

## 88. First-hand food access experience and short-lived reserve plans

Residents can optionally remember mornings when hunger and an empty personal
food reserve coincide with no visible local flour offer. Two recent own
observations can activate a temporary reserve purchase policy. The matched
offline study varies this rule with the existing stocked prices and ordinary
market authority. [Specification](docs/specifications/PRIVATE_RESIDENT_EXPERIENCE_AND_INTENTIONS_V1.md).

## 89. Work plans informed by recent pay

Residents in the optional paid-work mode can reconsider a savings-based refusal after two recent, personally received wages on the same contract. The normal work action still validates and commits labor, payroll and production. The paired offline experiment tests whether the additional willingness produces committed work in a stocked economy. [Specification](docs/specifications/PAID_WORK_COMMITMENT_V1.md).

## 90. Trusted testimony can guide an object search

Co-located structured testimony now persists with reported provenance.
An opt-in decision policy can follow a trusted, recent location report
for an active object goal using only the resident's learned routes. Direct
evidence and checks of the reported location can retire the lead. The
integration scenarios compare two residents who heard the same report but
have different personal trust histories. [Specification](docs/specifications/SOCIAL_COGNITION_V0.md).

## 91. Actor-private paid-work experience from committed payroll — merged

PR [#81](https://github.com/Blovikos/artificial-civilization-engine/pull/81), merged at `7d26a554da9440c966588f2203a6a490bbc9e3f9`, adds private, replay-safe experienced memories for personally completed paid work. Only work records with positive wages and a matching committed transaction in the same world qualify. Personal work intention is still advisory; the simulation's existing authoritative labor, payroll and physiology checks govern actions. See [specification](docs/specifications/COMMITTED_WORK_PERSONAL_MEMORY_V1.md).

A first CI attempt found an omitted `work` category in the intention priority tuple; it was fixed before merge. The final [full Actions run](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43956691884) completed successfully with **546 passed on Python 3.11 and 546 passed on Python 3.12**, including the separate fast checks. [Food-access experiment CI](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43956691777) also passed. More human-like error, stubbornness, rejection of advice and contradictory beliefs remain future psychology work, not implemented by this stage.

## 92. Private daily livelihood plans across work, food and recovery — merged and verified

Merged in PR [#82](https://github.com/Blovikos/artificial-civilization-engine/pull/82), main commit `49d303f36ef9d9aef3ad4b45f210f5e4f960dec9`. The opt-in deterministic planner uses actor-owned, replay-safe evidence of actually paid work and completed sleep, plus two firsthand local food gaps, to fix a private one-day choice between earning, building a one-unit food reserve, and protecting recovery. Plans are immutable for each virtual day, expire without relevant recent evidence, and can change the following day. No plan bypasses action, purchase, physiological, contract or payroll authority. Existing default policies are unchanged unless the experimental flag is enabled.

[Specification](docs/specifications/PRIVATE_LIVELIHOOD_PLANS_V1.md) · [Reproducible paired experiment](app/experiments/livelihood_plan_study.py). The full [PR Actions run 43958773550](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43958773550) completed successfully with **550 tests passed on Python 3.11 and 550 on Python 3.12**; the separate focused tests also succeeded on both versions. Five existing offline study workflows associated with this PR completed successfully as regression coverage. The new planner itself was exercised by a three-day audited integration test and targeted actor-private wage, sleep, location-gap, purchase and restart/replay tests. A full 30-day paired run of the **new** planner experiment has not yet been executed, so there is no measured claim of longitudinal welfare improvement.

Next research task: run the paired planner study across multiple seeds and stressed scenarios, compare committed work, real purchases/meals, energy and company cash over time, then extend evidence-informed plans to job search and social obligations. The larger psychology of mistaken beliefs, stubbornness and selective listening remains explicitly deferred.

## 93. Matched private livelihood plans — 30-day null result

[PR #83](https://github.com/Blovikos/artificial-civilization-engine/pull/83) added a repeatable six-pair, two-seed, 30-day experiment under ordinary, resource-scarcity and workforce-departure conditions, with audited raw JSON artifacts and independent individual simulation state. [Analysis](docs/experiments/ANALYSIS_PRIVATE_LIVELIHOOD_30DAY_SEEDS77_88.md) · [Completed matched experiment](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43960981440).

In both seeds all planner-versus-reactive differences were zero on paid purchases, meals, work, severe hunger, physical unavailability and closing enterprise treasury cash. In the ordinary world each arm completed 5 shifts and 17 paid meals; resource scarcity produced 1 shift and 5 meals. No scenario had any work or paid meal in the final ten virtual days, and all observed new harvest totals were zero. The planner did record 151 food-focus resident-days and 163 personal local food-gap observations in the ordinary case, but could not convert them to real additional food. This is a decisive negative outcome for these specific parameters, *not* proof that private plans never help. Both seeds produced equal aggregates and should not be treated as independent stochastic successes.

The study's authoritative material and money conservation audits and firm cash bridges reconciled, and CI passed on both Python 3.11 and 3.12. The follow-up should measure actor-visible harvest blockers before changing ecology or cognition.

## 94. Harvest-readiness causal audit, bounded recipe buffers and recovery ordering — merged

The opt-in actor-local harvest decision audit records all contemporaneous potential barriers and the real proposed quantity. It aggregates per-day causes without leaking private actor snapshots to other providers, and explicitly labels missing predecision observations after crash recovery. A matched experiment additionally tests two legal interventions: reordering **real voluntary** care opportunities (workers first, managers second) and raising the manager's *own recipe-backed* local source buffer from one to two batches. Both preserve serialized world time, authoritative sleep, payroll and finite ecological stock. [PR #84](https://github.com/Blovikos/artificial-civilization-engine/pull/84) was merged to main at `afe1dedce13b74bb6dc59c759febf512764f6d18`. Two seeds (77, 88), fatigued/rested starting conditions, and 30-day paired experiments were completed. Baseline had zero harvesting at all 90 local manager opportunities per world: the firm already held its target local raw inventory, despite co-occurring low energy and severe hunger. Doubling the own-recipe inventory buffer still produced zero harvest and no changed economic outcome. In fatigued worlds, workers-first care reduced completed work 5 to 0 and paid meals 17 to 12, increasing severe-hunger person-days from 163 to 168; in rested worlds, neither intervention changed outcomes. Cash/physical invariants remained enforced. This is evidence **against** those interventions under the chosen scenario, not a general proof about optimal care timing or buffer needs.

[Specification](docs/specifications/HARVEST_READINESS_AND_RECOVERY_ORDER_V1.md) · [Measured report](docs/experiments/ANALYSIS_HARVEST_READINESS_BUFFER_30DAY_SEEDS77_88.md) · [Matched study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43963592022) · [full Python 3.11 and 3.12 Actions](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43963591841), **565 tests passed on each version** and all five existing triggered economic studies completed successfully. Next: instrument the actual work-to-food cycle and independent worker attendance/retail constraints instead of guessing that absent harvest is the cause of declining nutrition.


## 95. Observer-only executable work-to-food pipeline audit — proposed stage

An opt-in observer classifies the real pre-attempt facility, worker, manager, production stock, firm cash, credit/pause and bodily work gates using anonymous descriptive counts only. It joins daily work readiness with real completed output, local offer affordability, purchases and paid food consumption, without giving observer knowledge to actors or changing the authority of the core simulation. The matched two-seed, fatigued/rested 30-day study is an observational protocol and must not be called a successful intervention. [Specification](docs/specifications/WORK_FOOD_EXECUTABLE_PIPELINE_AUDIT_V1.md). Record measured outcomes and Python 3.11/3.12 CI results only after those workflows finish.


### Observed work-to-food pipeline result (2026-11-17)

The [new four-world 30-day diagnostic](docs/experiments/ANALYSIS_EXECUTABLE_WORK_FOOD_30DAY_SEEDS77_88.md) completed in [Actions run 43967259689](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43967259689). Each seed (77 and 88) and each physical starting condition (fatigued/rested) reported 30 of 30 last-ten-day workplace observations with worker body unready as the primary gate, zero fully ready choices, zero completed work and zero paid meals. This is an observer classification, not causal proof of a unique reason for exhaustion or hunger. The [full Python CI 43967259378](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43967259378) passed **569 tests on 3.11 and 569 on 3.12**; focused jobs also passed. Next work should study real pre-threshold nutrition/recovery and local affordability, not hard-code worker attendance.


## 96. Same-day private paid food and prethreshold physiological audit — measured

An opt-in after-afternoon-market meal now offers residents a voluntary, independently chosen consumption of *already personally purchased* food on that same virtual day. The unchanged authoritative paid-food ledger limits each resident to one consumed purchased unit per day; the new replay-safe action ID and observational checkpoint prevent double time/food debit. The action advances world time for everyone, not a synthetic hunger or energy grant. The optional observer samples two real per-resident local food opportunities and counts workers approaching or past their work-related hunger/energy thresholds, emitting anonymous aggregates only. The paired study compares sixteen real 30-day worlds (two retail schedules) across seeds 77/88, initially tired/rested, with/without same-day food choice. See [specification](docs/specifications/SAME_DAY_PAID_NUTRITION_V1.md) and [research workflow](.github/workflows/same-day-nutrition-study.yml). Longitudinal outcomes are now measured, including negative effects. Full code CI and the merge gate remain tracked by PR #86; never infer success before the corresponding Actions run completes.


### Observed sixteen-world same-day meal result (2026-11-17)

The [completed matched 30-day study 43975133771](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43975133771) compared seeds 77/88, fatigued/rested starts and two distinct market timings. Under prework-first shopping the added evening choice was never exercised and all measured welfare/work results were unchanged. Under afternoon-first retail, the new independently consented paid meal actually executed 13 times (fatigued) or 14 times (rested) per world, yet completed shifts fell **8→2 / 15→3**, meals **19→13 / 26→14**, and severe-hunger person-days rose **155→167 / 148→166**, respectively. Both seeds matched these aggregates; final ten days still had no paid meals or completed work. This is a genuine negative finding within the selected scenario, not a universal verdict on earlier feeding. Transactional money and stock invariants and firm cash bridges remained valid. [Analysis](docs/experiments/ANALYSIS_SAME_DAY_PAID_NUTRITION_30DAY.md). Next study should separate actor-specific care durations and the sequential global-clock effect without zero-time magic or forced decisions.


## 97. Time-bearing care interference and rotating voluntary opportunities — implementation stage

The new opt-in care clock observer records the real elapsed intervals committed by paid meals and rest, measuring shared worker-person exposure and readiness crossings during one's own versus other residents' genuine care actions. Temporary per-worker snapshots never enter output or other resident/company decision context. A second opt-in schedule rotates the invitation order daily without changing any individual's choices, physiological rules, action duration, money, food or production authority. A matched sixteen-world, two-seed 30-day study crosses sorted/rotating care with next-morning/voluntary-same-day paid meals. [Specification](docs/specifications/SHARED_CARE_CLOCK_AND_ROTATION_V1.md). This is **not** parallel sleep; CI and measured longitudinal outcomes must be recorded from completed workflows before any merge.


### Completed shared-clock rotation study — 2026-11-17

The [real 16-world 30-day result](docs/experiments/ANALYSIS_SHARED_CARE_CLOCK_ROTATION_30DAY.md) from [workflow 43979492940](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43979492940) found no benefit from rotating the order of voluntarily chosen care. In the fatigued, next-morning-food group, completed shifts dropped **8→3**, paid meals **19→14**, and severe hunger rose **155→160** person-days, per world, seeds 77/88 alike. All other matched schedule/condition groups were unchanged. Rotating fatigued care took up to 1,321,200 real simulated seconds in the observed care intervals; the aggregate is not proof of a unique cause of collapse. [Full CI 43979492833](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43979492833) completed **579 tests passed each on Python 3.11 and 3.12**; the long-run workflow and other triggered studies succeeded. Next stage: a narrow, transactionally sound independent overlap of voluntary sleep actions, preserving global interval and all physiology.


## 99. Dual Ubuntu runner queue balancing and historical-study scope

The normal VPS label `ace-vps`, already validated by focused Python jobs, now owns both focused and full Python 3.11/3.12 matrices. Heavy research remains on `ace-heavy`, so full pytest cannot compete with multi-world workloads for that runner; the VPS uses two xdist processes for its full job. Eight historical, costly experiment workflows now use study-specific PR file filters rather than the frequently edited shared `renewable_economy.py`. The three previously missing per-PR concurrency guards were added. Their complete longitudinal protocols remain accessible through manual Actions dispatch; the currently active research workflow remains automatic. [Runner and scheduling guide](docs/DUAL_RUNNER_CI.md). The final PR-head dual-Python run and correct VPS routing must be observed in GitHub Actions before this operational change is considered validated.


## 100. Day-five purchase priority and real food-work feedback — implementation stage

From the actual seed-77 30-day physiology artifact, both initial-fatigue arms cease **new work and paid purchases after day five**. The source-level mechanism may be manager service compensation of 20 minor RUB per completed shift, compared with a 95-minor flour offer and sorted manager-before-worker retail turns. Managers could first afford scarce food on their fifth workday, depriving employees of subsequent paid meals; this remains a hypothesis pending role-group receipt evidence. A new opt-in afternoon worker-first invitation policy and deliberately single-market, opt-in anonymous per-role actual purchase audit permit an eight-world matched test over seeds 77 and 88, while retaining private decision authority, wages, material conservation, no initial public food and the original time-bearing morning meals. [Specification](docs/specifications/DAY_FIVE_FOOD_PURCHASE_PRIORITY_V1.md). Full Python 3.11/3.12 CI and a completed experiment are required before merging; no favorable result is presumed.


### Measured day-five food buyer priority result (2026-11-17)

[Eight real 30-day worlds](docs/experiments/ANALYSIS_DAY_FIVE_BUYER_PRIORITY_SEEDS77_88.md) completed in [Actions 43986778994](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43986778994). The sorted purchase order is demonstrated to let managers buy all day-five flour (2 unfatigued or 1 fatigued), whereas the workers-first voluntary invitation treatment postpones last production and purchase from day 5 to **day 10**. Unfatigued completed work/paid meals improve **11/10 → 21/20** and severe hunger falls **164 → 154** person-days; fatigued figures improve **6/5 → 11/10** and **169 → 164**, identical aggregates at seeds 77 and 88. The economic loop still dies after day 10, when mills run out of initial grain and actual renewable harvesting remains zero. The study is a narrow causal test of ordering, not a universal priority policy or a sustainable-economy claim. Final Python 3.11/3.12 CI on the merged candidate must still complete successfully.


## 101. Verify genuine early renewable extraction and window flags — implementation stage

The historical [completed harvest readiness study](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43983257373) observed zero harvest over 90 local opportunities, all with own company raw input above the tiny one-recipe-batch target; manager severe hunger co-occurred on later days. This is a real strategy/physiology timing trap, not proof the renewable source domain is disconnected. This stage keeps the default target unchanged but expands its opt-in scenario range to 1–12 recipe batches, allowing a consented manager to extract *earlier* while still healthy. Actual stock, finite ecological source receipts and work/payroll money conservation remain authoritative. A two-seed × two-fatigue × two-market-order × two-inventory-target 16-world paired study and short real integration tests measure the result. The apparent identical totals under alternate listing-window flags are bounded outcomes; source, archived phase audits and existing regression tests verify the individual manager proposal/window/provenance paths are truly connected. [Protocol](docs/specifications/EARLY_LOCAL_HARVEST_AND_WINDOW_AUDIT_V1.md). CI on Python 3.11 and 3.12 and long-run experiment must complete before merging or claiming increased harvest.


### Measured anticipatory harvest result — 2026-11-17

The [successful 16-world, 30-day genuine harvest study](docs/experiments/ANALYSIS_EARLY_LOCAL_HARVEST_30DAY.md) in [Actions 43989906200](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906200) verified that a private local stock target of **24 units** can trigger **real, conserved** extraction *before* severe hunger in rested worlds: 11 (seed77) or 19 (seed88) harvested units with sorted shopping; 6 or 9 with workers-first shopping. The reactive 2-unit reserve yielded zero in every fixture. All initially fatigued worlds remained at zero real harvest, so raising the target cannot defeat physical low energy and hunger. With workers-first purchases the rested two-seed shift counts rise **21→22/23**, food meals **20→21/22**, and last work day **10→11**; sorted outcomes remain 11 shifts and last work day 5. Neither arm has any work or meals in the final ten days. [Full Python 3.11/3.12 CI](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906050) passed **585 tests per version**. The factored retail flags are demonstrably wired in pre-existing targeted integration tests, though the 30-day resource ceiling remains binding. Next: executable manager food, real replenishment labor, and food-capacity feasibility without fake supply.


## 102. Endogenous physical food throughput — opt-in feasibility experiment (pending CI)

A new research configuration uses three genuine grain/flour firms instead of two flour mills and one ore enterprise, plus two flour outputs per real four-grain paid work shift. Each local deposit has an 8-grain physical capacity, 4-grain opening stock, and an explicitly selectable 0–4 daily regeneration. Separate company-paid opening wallets and verified manager compensation let worker/manager households buy genuine flour without injecting new cash. An observer separates the theoretically sufficient six portions/day from actual consensual harvest, work, retail, food, hunger and the last ten days. A 12-world seed/fatigue/ecology study runs via a dedicated heavy-runner workflow. **This does not yet prove that production continues or prevent hunger.** The actual harvest engine remains an inventory transaction with no explicit time-bearing farm labor; 12 residents exist but only six are in the firm's paid-food cohort. [Specification](docs/specifications/ENDOGENOUS_FOOD_LIVELIHOOD_CAPACITY_V1.md) · [Study implementation](app/experiments/livelihood_capacity_study.py). Full 3.11/3.12 CI and the completed study must precede conclusions.


### Measured 16-world nutrient and ecology capacity result (2026-11-17)

[Real GitHub Actions research #43995073326](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43995073326) ran seed 77/88 × initial fatigue × historical scarcity / bulk ordinary flour / nutrient-dense no-renewal / nutrient-dense renewable: 16 genuine 30-day worlds with authoritative material conservation and paid ledger receipts. The earlier 12-world capacity-only run proved an additional physical bound: 0.72/day hunger gain exceeds a single ordinary paid meal's 0.55 relief. The nutrient-dense option consumes **3 grain per meal** and gives **0.85 relief**, supported by three actual mills, real company payroll, finite six-grain daily source renewal per mill, and company-financed opening wallets. In rested nutrient-dense renewable worlds, seed 77/88 produced **45/56 completed shifts, 66/88 paid meals, 248/324 true harvested grain**, and kept actual work **10/13** and meals **20/28** during the last ten days, with activity still present on day 30. However severe hunger remains **108/86** person-days, markets/production alternate, and all initially fatigued worlds still have **zero** late-ten-day work and meals or harvest. Neither ordinary capacity nor dense food without renewable inputs maintained late work. [Full measured analysis](docs/experiments/ANALYSIS_ENDOGENOUS_FOOD_CAPACITY_30DAY.md). A complete agricultural time-bearing action, full 12-resident nourishment, and stable daily food equilibrium are **not** yet implemented. Final 3.11/3.12 CI must be verified independently.


### Core-owned opt-in timed harvest gateway (Issue #95; 2026-11-17)

Fresh `main` inspected at `0895e27e346f5dba24d6e6648c0d40b73ed1ee64`.
[Open PR #88](https://github.com/Blovikos/artificial-civilization-engine/pull/88)
(`13c4509e8b7f17495e36b67afe6e171aff9137d8`) is divergent
and GitHub reports `mergeable=false`; do not merge based on old SHA CI.
New Core v1 `harvest_renewable` proposal gateway reuses the serial
`SimulationEngine.step` duration/all-resident biology and transactional
`SQLiteStore.commit_step`. It requires a trusted domain-authorized duration
and synchronous finite material settlement, validates material-event provenance,
captures immutable accepted/rejected replay identities, rejects stale or partial
population and rolls back the shared interval after any SQL/material failure.
Legacy `RenewableResourceEngine.harvest` stays untouched and instant.
See [specification](docs/specifications/TIME_BEARING_HARVEST_GATEWAY_V1.md).
Production activation is blocked on Biology/Ecology and Economist ownership
agreement. This change does not introduce overlap, production rates or payroll;
PR-head focused/full 3.11/3.12 CI and relevant regressions must still be verified.


## 104. Core #95 rejected-harvest full-population CAS (2026-11-17; HOLD)

After inspecting `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`
and `Core #102@63195823fe34a0240f736b49e989584bca05223e`,
identified a consistency hole: accepted harvest was protected by full-world /
full-population `BEGIN IMMEDIATE` CAS, while denied, malformed and
missing-authority proposals could persist an ordinary rejection tick without
the same CAS or full resident evolution. The separate Core-owned hardening
branch `core/issue-95-rejected-harvest-cas-hardening` adds immutable
`TimedHarvestPreconditions` for every non-replayed harvest, checked at
`SQLiteStore.commit_step` before world/time/body/event/result writes for
**both** outcomes. A valid refusal still spends exactly one ordinary 60-second
tick (no extra harvest exertion/material/pay); stale or absent population aborts
without a partial clock or receipt. Additive Python API; no schema migration.
Negative tests target omitted/partial data, actor mismatch, stale snapshots,
two competing rejection requests, 12 residents, SQL-trigger rollback and
restart/changed-parameter replay. Downstream Biology #106, Economist #109
and independent QA #111 **have not been rebased or modified** by this branch.
Research A5 remains an owner decision; QA and Lead approval are required
before merge. Update the PR SHA and actual completed CI evidence separately;
no tested/merged release status is implied here.


## Pending Biology & Ecology integration — Issue #97 (stacked draft)

As of 2026-11-17, `main` remained `0895e27e346f5dba24d6e6648c0d40b73ed1ee64` when Biology began Issue #97. Core PR #102 (unmerged at integration start, head `63195823fe34a0240f736b49e989584bca05223e`) adds `TimedHarvestAuthority.authorize/settle`, serial shared-world time, and atomic step settlement. Biology has proposed an opt-in real finite source adapter in an explicitly stacked branch, including an in-connection reusable material transfer, scenario-persisted duration and physical gates, trusted exertion routed through Core's existing body-effects path, a virtual-day anchor, and negative/rollback/replay tests. **This text records proposed code in an open review branch, not merged implementation, accepted inter-domain contracts or final successful CI.** Core has now accepted the narrow trusted exertion field for this stacked PR, but Economist #98 still owns paid-worker rights and wage settlement; Research #96 must resolve the frozen treatment mismatch before any 96-world run. QA #99 P2 exposed a COUNT/SUM-equivalent corruption (day 0 replaced by day 999). Biology's draft branch now validates the **exact ordered regeneration day sequence** and per-day finite flow both in preflight and under Core's settlement lock, with adversarial negative, restart-compatibility and rollback tests. This is not merged and **new-head CI 3.11/3.12 is still a release gate**. Rejected preflight retains Core's ordinary tick, not a harvest labor charge. [Design](docs/specifications/TIMED_RENEWABLE_HARVEST_BIOLOGY_V1.md); [Core contract](docs/specifications/TIME_BEARING_HARVEST_GATEWAY_V1.md).


## Biology #97 / Issue #121 — Core #114 author-owned stack integration (2026-11-17)

Reviewed canonical Core #102 at `5ffb2c5074130446e5a8d697df52428370804440` after Core #114 entered that
dependency (not `main`). Kept Biology #106 historic authored commits at
`cd2fe6a494ff39fa8d40c7d1b8a36077d91292bf` and merged this Core parent into the same stacked Draft branch,
preserving trusted `labor_intensity` and existing resource physics. Core
owns required `TimedHarvestPreconditions` for all fresh accepted, denied,
malformed and missing-authority requests, actor-matching complete population,
and exact in-connection CAS at `BEGIN IMMEDIATE`; valid denials advance one
ordinary tick for every resident, stale/partial/fault/replay cannot advance.
Biology retains canonical SQL↔JSON `renewable_harvests` identity and
logical same-source/firm/day uniqueness, ordered regeneration, real finite
stock→owned stack transfer, body safety and preflight+locked settlement.
No payroll, general time, wages or physiological coefficients changed.
Research proposed v2 still requires cross-domain pre-outcome approval and
a valid actor/contract-matched T0 control. Keep PR #106 Draft/HOLD; the
next Economist author restack, independent QA #117 and exact-final-SHA CI
are mandatory. Historical runs on other SHAs are not release evidence.

### Issue #98: draft time-bearing contractual worker-harvest integration (2026-11-17)

A separate Economist branch stacked on Biology #106 (itself on Core #102)
implements a review candidate, distinct from preparatory H6/H12 #105.
The previous manager-only instantaneous extraction remains unchanged.
An explicit manager service offer and independent nonmanager worker
acceptance bind existing active employment, membership, local facility
and source, with no permission for managers to pay themselves. Core's
existing action/transaction advances the whole population clock,
debits finite ecology, credits only real organization-owned grain,
and writes a correlated event and immutable service receipt; an
optional P1 fee debits true treasury and credits worker wallet through
two balanced ledger entries within that transaction. P0 deliberately
pays zero. Negative checks cover no consent, liquidity, wrong rights,
rollback after both material and payroll, and replay after restart.

The six-firm fixture is opt-in; all 12 wallets/people remain real and
H12 offers all 12 local paid food opportunities, with no fabricated
meals or cash. Engineering-only body parameters remain a blocker to
the frozen Research #101 treatment; **no A0–A5 outcomes or sustained
economy are claimed**. This stage is awaiting final exact-SHA CI,
independent QA #99, Lead #93 and Bio/Core contract signoff, and an
approved Research prospective amendment if necessary. No merge.

## Economist #98 / QA #111 audit — 2026-11-17 (stacked draft, not in main)

Starting candidate `151e9a36`; parent Core #102 `63195823`.
QA #111 `8d709acf` proved that corrupting only
`renewable_harvests.day` after a paid accepted day-zero harvest reopened a
second accepted firm/source/day claim. Initial QA full 3.11 was **664 passed,
1 failed**; this is not a green release result. Biology #106 later supplied
author-owned physical receipt identity validation at `cd2fe6a` (including
legacy and timed paths). Economist #109 incorporates that Bio fix by a
two-parent integration commit, without rewriting the Biology branch.

Economist separately validates historical paid/unpaid service→material
identity and linkage to the accepted manager-offer/worker-consent agreement,
real employer, worker and signed P1 transaction; current settlement validates
actual owned stack, material event and additive debit/credit entry references
before returning. An unbalanced or missing historical wage journal denies
a new service. New tests probe forged SQL day, ledger mutation, 19-minor
liquidity denial and 12-body full rollback. The independent QA #111 tests,
release-head dual-Python fast/full CI, approvals and relevant offline evidence
must all be rechecked on the **final new SHA**; the historical old green run
does not clear the new QA P2. Research #101 A5/T1 semantics still differ from
the engineering-only profile; no 96-world science or sustainability inference
without prospective amendment. **Do not merge.**


### Issue #121 — Economist restack onto Core #114 + Biology #106 (candidate; QA HOLD)

Economist #109 now incorporates canonical Core #102 rejected-path full-population, actor-matching, exact world/body CAS under `BEGIN IMMEDIATE` from Core #114 and Biology #106's reviewed finite-source and SQL↔JSON receipt guards. The opt-in separate manager offer and employee consent, active employment contract, same-world local rights and 0/20-minor treasury-funded service remain intact. Only accepted physically recorded material extraction can trigger the balanced 20-minor company-to-worker transfer; P0 records material/service but no wage. Refused fresh proposals consume one ordinary 60-second tick after complete CAS, while stale/partial/SQL-fault/replay cannot persist time, bodies, owned stock or payroll. Previous `df90d7e` CI 677/677 does not test this integration. Independent unchanged QA #117, exact final-SHA fast/full Python 3.11/3.12, Lead review and a prospectively approved Research v2 are separate gates; no A0–A5 claim, merge or sustainability evidence.

### Core #129 — strict persisted 30-day study audit (2026-11-17)

Started from `main@7c1319e588bc2d973a4f271cf0efa5ed4b205a7b`.
Added opt-in read-only persisted 30-day UTC boundary/12-body observer and
fail-closed mode in the renewable offline trial. No world scheduler, schema,
physics, economic terms or legacy fixture changes. Prior loop-label count
is not sufficient elapsed-time evidence; strict study remains **BLOCKED**
until owner-approved, genuinely time-bearing full-day agency exists.
Spec: `docs/specifications/STRICT_PERSISTED_30_DAY_STUDY_CLOCK_V1.md`.
Final test and CI evidence are to be recorded against exact PR head.


### Core #129 follow-up — QA #132 strict v2 receipt/time contracts

- PR #136 hardens study-only evidence: fixed 2035-01-01 UTC start, historical
  event-prefix/frame hash-chain validation, v1-receipt fail-closed migration,
  and explicit rejection of six-firm 7200s tick under v3's 60s-denial protocol.
- No direct persisted time advancement or new scheduler; no change to default
  study path, engine, Biology, ledger, schema or #117 canaries. 30 real days
  **remain unproven / blocked** pending Lead, Research, Biology and Economist.
- New candidate SHA and final-head 3.11/3.12 Actions evidence are recorded
  in PR #136 after verification; previous SHA's CI does not certify this patch.


### Core #137 — Lead-approved option A, guarded implementation (2026-11-18)
From `main@7c1319e`, stacked on #136, PR #139 now carries an opt-in `CoreWorldIntervalEngine` plus additive `core_world_intervals_v1` ledger, actor-less interval events and a trusted same-transaction domain hook. One `BEGIN IMMEDIATE` validates whole-world/12-body CAS, next-event/UTC-day/horizon ceilings, once-only Biology progression and event/receipt durability. Existing denial 60s, accepted harvest 600q and voluntary decline 0s remain distinct. ADR 0005 records product decision and limits. **Not yet integrated:** complete six-firm scheduled economic handlers, cross-domain reviews (Biology #130, Economist #131/#138/#140), Research freeze and independent QA #132. Offline isolated fixture, even after CI, does not certify 30 actual days of Research v3. Do not merge or run 80 worlds without Lead gates.


### Economist #141 (integration PR #142, open draft)
Stack: Core #139 `8ea2553` + Economist #140 `9b34cc7`, no merge. New opt-in six-firm persisted entry-point fixture and `SixFirmTransactionalWorldTime` domain time queue use one Core SQLite writer for production progress, shipments, freight, loans, and finite source checkpoints. Matched pre-offer policies remain #140; daily legacy buyer-needs is prohibited. The 900-second shipment, 12 bodies, restart/replay and injected SQL rollback are under CI review; no v3 full cohort or Research certification. See `docs/specifications/SIX_FIRM_TRANSACTIONAL_ECONOMIC_TIME_V1.md`.


### 2026-11-18 — Core #144 stacked event-boundary correction

Separate branch on Economist #142 at `8248f9b`. Reproduction commit
`ecbf03d`: actual paid-food-fast Python 3.12 Actions run 44234100798,
110 passed / 1 failed, 900s arrival bypassed by 16×60s denials.
Core's versioned same-connection action/economic queue and due-at-head recovery
are scoped to the six-firm opt-in marker, with SQLite receipts and rollback tests.
No Research v3 prospective dispatcher, verified quiet attestation or cohort
approval is claimed. Current final commit/CI evidence is recorded in #145/#143.


### 2026-11-18 — Economist #147 staged production and monetary due-boundary guard

Stack on Lead integration #146 at `2d63bdc`, separate Economist PR #148.
RED-only source commit `84d9119` demonstrates that an independent direct
production advance with a fresh key could count the same 900-second elapsed
interval twice. The v3-only fix ties the general production service to a
short-lived Core same-SQLite-writer claim for a committed action/quiet
interval, retaining legacy production behavior. Additional integration
tests require two genuine 900-second action receipts for one 1800-second
output, and check real escrow release, shipment custody and credit repayment
on a common timestamp, restart, exact-head drain and post-SQL rollback.
All v3 cohort and Lead/Research/QA gates remain open; PR #148 final SHA
and completed Python 3.11/3.12 CI must be checked separately. No merge.

### Current candidate: Economist #151 / stacked PR #152 — restartable v3 decision slots

Based explicitly on #146 @ `31ebf46348280e143369b8b5682a32bf5e89f7e4`, the opt-in six-firm dispatcher now has a PR candidate for one harvest, prework retail, work or postwork retail decision per step. Employer service offers precede independent worker consent; frozen actor decisions recover original material, ledger, production, purchase and paid-eating receipts after a crash. Single-authority elapsed time stays under Core/StudyTime. The implementation is **not yet accepted/merged or validated for any 30-day cohort**, and must pass four exact-head CI jobs plus independent QA before Lead's integration. [Specification](docs/specifications/V3_RESTARTABLE_ECONOMIC_APPOINTMENTS_V1.md) · [PR #152](https://github.com/Blovikos/artificial-civilization-engine/pull/152).

### 2026-11-18 — Lead #143 / PR #146: Research v3 engineering integration MERGED

Starting main `7c1319e588bc2d973a4f271cf0efa5ed4b205a7b`; tested integrated PR
head `7fb189cb2211a2ed49f8fa600472152cfae0895c`; merged main
`28ec0035502bdf6f3376de08659ca25e41d6f99b`.
PR #146 combines Core's transactional event boundaries and ordinary quiet
intervals, the twelve-resident time/physiology gate, finite Biology source
settlement, and Economist's durable voluntary appointments, paid work, food,
materials and monetary receipts. ADR 0005 and the versioned v3 specifications
document opt-in authority. Legacy paths are not globally replaced.

Independent QA #132 supplied PR #153 (one bounded offline dispatcher world,
workflow [44242773459](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44242773459))
and PR #154 (two SQLite-backed adversarial dispatcher race/due-event tests).
Both QA PRs merged to #146 before release. QA proved **one** seed-77 H12/P20/R6
world advanced exactly 2,592,000 persisted seconds to exclusive
2035-01-31T00:00Z; all 12 residents aged over that horizon including the
post-decision six-hour tail; SQLite reopen and exact replay did not duplicate
time, pay or material. Observed receipts in that world: 3 accepted paid
harvests, 12 grain, 60 minor worker wages, 6 production orders and 12 paid
and eaten flour portions. The newer QA tests verify at-most-once concurrent
same-slot harvest/pay and stale-quiet rejection with due-drain rollback/retry.
Neither these checks nor the single world establish an economically stable
civilization, all intermediate body transitions reconstructed from events,
or a causal cross-arm scientific effect.

**Release gate:** final PR-head Python [run 44245357260](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44245357260)
completed success: paid-food-fast **135/135** on each of Python 3.11/3.12,
full test **828/828** on each. Raw pytest logs were checked at this SHA.
Historical QA #117 negative tests remain unchanged.
**Research cohort: HOLD / NO-RUN** for 80 worlds. Prospective frozen
pre-registration, independently matched P0/P20 and H6/H12/R0/R6 arms across
seeds/fatigue, privacy and intermediate physiology evidence remain separate
scientific requirements. No paid LLM use or 80-world launch is authorized.

## Core #158 — RC3 authoritative UTC day evidence (PR candidate, 2026-11-18)

From `main@dc132c3285b065a96fc47d2e2625f143c475aac5`: introduced versioned dispatcher-only enrollment plus atomic 12-body opening/UTC day-end evidence for the 30-day Research v3 horizon. Every real v3 action or quiet interval uses the existing full-population Core writer, with append-only boundary and body tables, continuity hashes, committed cause/event/receipt identifiers, read-only verification/export, and no retroactive backfill. Full certification requires exactly 12 opening and 360 day-end bodies and terminal `2035-01-31T00:00:00Z`. Historical snapshots and Biology/Economist laws remain unchanged. See `docs/specifications/RESEARCH_V3_AUTHORITATIVE_DAY_EVIDENCE_V1.md`. Engineering and CI evidence require final PR checks and independent QA; Research #157 stays **HOLD / NO RUN** until owner reviews (#159/#160) and Lead #156 approval.


## Lead integration #163 — Research v3 RC3 combined review candidate (2026-11-18)

**DRAFT / NOT MERGED / SCIENTIFIC HOLD—NO-RUN.** This proposed branch combines Core #158 / PR #161 authoritative 12 opening plus 360 actual UTC day-end body records, Biology #159's explicit uncalibrated E1.0/E0.15 physical contract (no law changes), Economist #160 / PR #162 five independently initialized P/H/R pre-offer parity checks and read-only, paid-and-eaten/material/money receipt joins, and Research #96 / PR #157 exposure-aware RC3 candidate documentation. Component CI successes do not certify this combined tree. Lead #156/#163 must validate a finite offline study harness, exact future freeze identity and final-HEAD four Python jobs; independent QA #132 must adjudicate negative controls and artifact/privacy provenance. QA's seed-77 rested H12/P20/R6 pilot is already exposed. The Jan31 00:00 UTC day-30 source regeneration pulse is next-day opening, not resource available in study days 1–30. **No 80-world cohort, paid provider, or causal treatment claim is authorized.**


### Economist #168/#169 — RC3 evidence provenance and seed77 observational failure (2026-11-18; draft PRs)

- Separate owner P2 PR [#170](https://github.com/Blovikos/artificial-civilization-engine/pull/170), stacked on unchanged independent QA #166, anchors raw pre-offer organization/facility/contract/source references in application-level immutable opening SQLite provenance. Original forged-org QA negative reran and is **rejected** in bounded offline [#44257477500](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44257477500). This does not retroactively validate unanchored historical databases or defeat privileged DBA rewriting.
- Separate observer-only P1 PR [#171](https://github.com/Blovikos/artificial-civilization-engine/pull/171), single previously exposed seed77 H12/P20/R6 30-day causal phase/day waterfall, full material/ledger/accepted meal reconciliation. [One-world run #44257393229](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44257393229): 336/360 severe hunger, 3 paid harvests/12 grain/60 minor, 6 paid worker shifts/600 minor and 600 minor management service, 6 production orders/12 flour, 12 paid/eaten; first day worker refusals and missing local offers precede four day2 hunger-blocked workers, then 11/12 missed daily care and all-worker energy lockout day3. No changes to economy or biology parameters. Analysis detail: docs/experiments/RC3_SEED77_CAUSAL_DIAGNOSIS_169.md.
- Proposed **not implemented** single-factor future economic study: buyer ordering worker-first among existing voluntary postwork locally affordable offers, same 12 wallets, sources, prices, work and physiology; requires prospective Research/Lead approval. No scientific RC3 freeze, 80 worlds, or main merge approved. Final exact-SHA CI on 3.11/3.12 and independent acceptance must be verified separately from past green commits.


### Economist #168 — account-owner provenance closure (owner PR, pending independent gate)

Independent QA #173 reproduced two P2 certification bypasses: a worker
contract pointing at another real worker's wallet, and an organization's
treasury plus its employment contract pointing at a different firm's real
account. The owner follow-up checks persisted economic_accounts SQL AND
account_json for matched world, owner, account type, currency, account ID
and internal row coherence, separately for each worker and treasury;
it retains the write-once opening raw-ID attestation. These are false
proof failures, not demonstrated wage theft. The previously red #166 raw
organization forgery remains an unchanged QA regression. Implementation
remains unmerged until exact final-SHA 3.11/3.12 CI, one bounded
exposed-world offline result and independent QA/Lead integration PASS.
Scientific RC3 cohort remains HOLD/NO-RUN. Economic and physical laws
are unchanged.


### 2026-11-18 — Core #178 staged B lifecycle (branch-only; unmerged)

Verified starting `main@dc132c3285b065a96fc47d2e2625f143c475aac5`.
After Lead #175 direction [#178 comment 6973415909](https://github.com/Blovikos/artificial-civilization-engine/issues/178#issuecomment-6973415909),
Core opened experimental opt-in lifecycle implementation in
`core/178-activity-lifecycle-v1`: durable start/occupancy and resource claims,
single-authority boundary settlement with 12-body CAS, deterministic event and
receipt replay, cancellation/terminal phase, SQL failure injection and exact
midnight day rows. Current status **INTEGRATION BLOCKED, NOT RELEASED**:
Biology #181 partition-stable physical integration and Economist-funded
reservation/manager-pay transaction hooks pending (the owner ACKed B
wage-before-loan precedence in #178 comment 6973585997); real body progress,
physical/finance completion and prospective RC3 study disabled. Legacy
`WorldSimulationScheduler` unchanged. See
`docs/specifications/CORE_RESIDENT_ACTIVITY_LIFECYCLE_V1.md` for explicit
limitations and required QA/CI before Lead may merge.


### 2026-11-18 — Core #178 / draft PR #187: Biology #183 physical integration candidate (NOT RELEASED)

Source: main `dc132c3285b065a96fc47d2e2625f143c475aac5`, staged Core #184 `147ec113e018541cb815199e19e2040b6c3fa1e2`, Biology #183 `1989fac9398db3f32e3b7d775d57efad84c9658c`; PR #185 intentionally excluded. Additive, opt-in Biology time carry/finite-water layer in `app/simulation/resident_activity_biology_v1.py`, atomic Biology completion inside Core boundary, twelve-world-body/carry CAS, deterministic 7200 s sleep, reserve-and-debit real co-located water with owner/public access, persisted receipts, fault/restart/replay tests. New world marker `core_activity_physical_only_no_economy_v1=1` is REQUIRED for the deliberately finance-free no-due adapter; it cannot impersonate Economist's delivery/loan ordering. Owner grants/actor-limited observation, actual economic due adapter, payroll/work/harvest, cash/material reservation, manager fee, QA and Lead integration remain HOLD. Research RC3 cohort remains NO-RUN. Integrated exact-final-SHA CI was not yet certified at drafting; report only completed jobs with actual HEAD SHA. See `docs/specifications/CORE_BIOLOGY_LIFECYCLE_INTEGRATION_V1.md`.


### Core #178 / composite Biology #183 + Economist #188 (integration review candidate)
Source main dc132c3285b065a96fc47d2e2625f143c475aac5, physical-only #187 0db2fbff34da57cfb22aabd90a30589d4fd040f1, Economist #188 3d7d26249c5d8f95c74215515345b74c86e8af2f. Separate `core/178-biology-economy-integration-v1` links actual paid work, owner material order, manager paid/unpaid and loan due on one Core 12-body SQLite writer. Stale unsigned-production fixture test now matches early reject; separate post-install denial retained. Full CI, independent QA #189, Lead #175 and complete actor knowledge/dispatch integration remain HOLD; NO MERGE / NO RC3 COHORT. See `docs/specifications/CORE_BIOLOGY_ECONOMY_INTEGRATION_V1.md`.

## Economist #186 — QA E1 provenance hardening (2026-11-18, unmerged)

QA #189 / PR #191 E1 revealed that a forged production payroll attribution
alone could trigger a conditional manager payout. Owner PR #188 now requires
a real work record, matching employment SQL/JSON and posting, same-place
production contribution, actual wage transaction, and two balanced ledger
entries before a manager fee can be considered. Also enforces local material
reservation and immutable replayed material terms. Core #192 must reimport
this new owner SHA and obtain its own independent combined QA + final-SHA CI.
Scientific HOLD/NO-RUN and no-merge remain intact.


## Core #201 — RC3/B compatibility integration (historical pre-merge checkpoint; now merged via #202)

Import exact RC3 PR #185 `6c2c9410b7907d8a11ddb06a7da0690bab892e0f` on main PR #200 `b8f0fb43cb7714c0158d39a8e79af0b5c22127ba`. Serial RC3 day-evidence and opt-in B activity are mutually exclusive Core SQLite writers, with dual enrollment rejected under BEGIN IMMEDIATE. QA #132 and B #190/#191/#193/#197/#199 remain unmodified; final SHA CI/Lead/QA review required. No RC3 cohort or merge authorized.


### Core #206 — RC3/B writer identity hardening (historical pre-merge checkpoint; now merged via #202)

- QA #204 / independent test-only PR #205 at `b76b39ddb06fbbd11f933102cb4375464acf1c8e` exposed six red trust boundaries against prior integration source `cda2da2ba5953a2713e73689f1a2346e12d76208`; prior CI 4/4 predates these negatives and is not a release pass.
- New Core candidate retains the original QA file byte-identical and protects B live/replay writer checks, RC3 fail-closed enrollment, read-only export, and public world/character/event writes. An independent durable enrollment obligation is inserted atomically; old explicitly enrolled stores migrate additively via `initialize()` with no fake day history. Non-enrolled legacy v3 and unrelated worlds remain unmodified.
- Regression additions cover marker loss after restart, SQL fault rollback, explicit migration, B cached replay, cross-world identity and direct writer bypass. Original 12-body CAS, event/receipt provenance, SQLite rollback and Economist/Biology contracts remain authoritative; **4/4 final-SHA Python CI and independent QA #204 are still required**. No Research seed77 rerun or prospective cohort, no paid providers, no main merge. See `docs/specifications/CORE_RC3_B_DAY_EVIDENCE_COMPATIBILITY_V1.md`.

### 2026-11-18 — Core #208 permanent QA regression integration

Core #208 copies the three QA #207 independent fail-closed tests *without changes* from `tests/test_qa_issue204_obligation_edgecases.py` (blob `3fb636a8004421378bc986ced1961e8956be8035`). They cover orphan RC3 obligation on cached B replay, forged RC3 obligation timestamp, and both markers removed after a genuine RC3 day boundary, checking full SQL fingerprint, world, and 12-body non-mutation. Canonical `paid-food-fast` now explicitly includes this file; full matrix discovers it automatically. Original six QA #205 tests remain untouched (blob `1e4c2b02c4c7b63d012f65a652a5aff289a26a56`). QA #207's temporary workflow stays unmerged. This separate test/docs-only PR still requires 4/4 final-tree canonical Python CI, independent QA and Lead merge; no domain logic, schemas, runners, scientific study or paid provider changed.

Post-merge main push [run #44334212361](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44334212361) is **4/4 completed/success** on exact `main@eb6f4e3c6d511d3b9c868b780481930a2fe2388b`; raw logs: `paid-food-fast` 208 passed on Python 3.11 and 3.12, full `test` 1102 passed on each; executed on `ace-vps` runners `perviy`/`tretiy`. These are main verification, **not** a substitute for separate final PR #209 CI.


### 2026-11-18 — Biology #210 opted-in B livelihoods (owner-only integration candidate)

Starting HEAD main 40ce2c78199da860b7848e46c65bb5bae4aaee1a (post #209). Biology adds app/simulation/owned_food_eat_v1.py with a typed, immutable paid-flour reservation, current 1800-s duration and 0.55 normalized hunger reduction, and a consumption-only body completion explicitly requiring a same-writer trusted Economist debit. There is **no** Core B eat admission or ownership/stock writer in this branch; existing B sleep and finite drink remain unchanged. Biology does not modify Core virtual clock, economy or nutrition coefficients. Source stock, buyer, receipt and location are external owner-attested preconditions, not resident claims. A SQLite contract-fixture test checks rollback/restart/replay, not a production Economy/Core integration. See docs/specifications/OPTIN_B_BIOLOGY_LIVELIHOOD_V1.md and tests/test_owned_food_eat_v1.py. Core #178 and Economist must sign/implement the one-writer paid-food hooks; QA must independently inspect final integrated SHA. Four Python 3.11/3.12 checks on this PR must be verified separately; no prospective RC3 study or scientific survival assertion.
