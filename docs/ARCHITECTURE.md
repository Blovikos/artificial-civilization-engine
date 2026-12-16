> **Lead #263.** [Role-level paid access](experiments/B_FOOD_ACCESS_263.md) adds an optional 20/100 management fee comparison on renewing worlds. Existing settlement and snapshot formats retained. No survival claim.

> **Lead #261, opt-in grain pair, pending review.** Repeated mill orders from finite paid field services, bounded recovery and a matched regeneration control. [Design and limits](experiments/B_GRAIN_CYCLE_261.md). No population result.

> **Lead #259 – finite retail experiment (stacked on #258, unrun, HOLD).** Opt-in B portion worlds use a separate manager offer after paid completion. Core keeps action time and settlement. No schema change. See [design](experiments/B_MILL_RETAIL_259.md).

> **B30/B90 signed observer composite v1 — Lead PR #246 integration gate (2026-11-19):** A caller-owned SQLite `PRAGMA query_only=ON; BEGIN` transaction supplies Core v1 time coverage, Biology v2 effects and Economist read-only ledger/material/food truth on one consistent snapshot. The new Core borrowed-connection preflight rejects no transaction, writable connection, prior DML and other-database identity; it never ends or mutates the caller transaction. Economic offer and signed purchase terms are checked against SQL identity and owner ledger. These are observer/certifier guards, not modifications to authoritative world state, scheduling, money, nutrition or access. Core #251 and Economist #252 were separately CI green; integrated candidate requires new 4/4 and independent QA #228 before merge/science.

> **Lead #237 B30/B90 integration rebased on main@e17dcf97 (2026-11-19; HOLD):** Candidate observer invokes Core UTC v1, Biology v2 and Economist economic auditor under a shared SQLite read snapshot. Borrowed connection needs active query-only transaction and same-store DB identity validation; economic offer seller SQL/JSON and signed listing identity must fail closed before approval. This is not an autonomous writer or scientific result, and remains unmerged pending Core/Economist ACK, exact-head CI and independent QA #228.

> **CORE #241 RC3/V3 read-path optimization (PR #243; independent QA pending):** `StudyDispatcher.step` reads world and 12 persisted characters in one short read-only SQLite transaction rather than 13 separate connections. `next_slot(connection, world_id)` rereads durable care/economic journals **on every invocation**, evaluates every historical day and phase in chronological order, and fails closed on earlier gaps or absent economic plans; it does not cache the slot across transactions. Existing Core write transactions, full-population CAS, virtual clock, event/evidence ordering, rollback and recovery remain authoritative and unchanged. The opt-in B dispatcher and owner domain laws are not touched. See `docs/performance/CORE_241_RC3_DISPATCH_PROFILE.md`.

> **CORE #212 B LIVELIHOOD INTEGRATION CANDIDATE (PR #218, NOT MERGED):** Signed Biology #210, Economy #211 and Cognitive #215 constraints are bound in the existing ResidentActivityLifecycleV1 transaction, not a new scheduler. Actor-private, allowlisted observations produce only versioned explicit offline-fixture proposals; immutable Core starts, full-population CAS, one BEGIN IMMEDIATE and one virtual clock govern 12 independent overlapping actions and exact due completions. Owner economy performs real extraction/work/payroll, local sale and authenticated food debit; Biology separately applies finite water/rest/hunger relief and post-passive harvest exertion. Failed or vanished durable livelihood enrollment cannot silently fall back to paid B. Evidence remains engineering-only until 4/4 exact-SHA CI plus independent QA. See docs/specifications/OPTIN_B_RESIDENT_LIVELIHOOD_DISPATCHER_V1.md.

> **PROPOSED B ECONOMY OWNER BOUNDARY (#211, PR #214; not main):** EconomyBLivelihoodOwnerV1 runs only in Core's existing BEGIN IMMEDIATE. A signed accepted paid harvest holds source capacity plus employer cash, completes material and wage through existing Biology/harvest-compensation owners. A local enterprise purchase now optionally shares that writer; personally held paid food has separate stock claims, a guarded in-writer debit and an exact trusted debit payload for Biology #210 to credit hunger only at completed physical due. Proposal-order factor worker_first is opt-in; manager_first remains default. Current production B still requires Core #212 admission/time/actor consent and Biology #210 body integration; this is not a full economy dispatcher, automatic ingestion or scientific acceptance.

> **CURRENT RC3/B architecture status (2026-11-18, supersedes pre-merge notes):** Lead merged [PR #202](https://github.com/Blovikos/artificial-civilization-engine/pull/202) including Core #206 into **main merge SHA `eb6f4e3c6d511d3b9c868b780481930a2fe2388b`**, exact tested source `d7434b412a2daaff28fcb7b6a9dabeb9eadf1e49`. [source 4/4 CI #44324758555](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44324758555) completed 4/4 (208 focused and 1102 full tests on each Python 3.11/3.12); QA #204 reported [scoped engineering PASS](https://github.com/Blovikos/artificial-civilization-engine/issues/204#issuecomment-6982179512) including three new #207 negatives ([independent QA 4/4 #44328069550](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44328069550); 211 focused and 1105 full each). RC3 serial day evidence and opt-in B overlap have **mutually exclusive authoritative SQLite writers** across enrollment, replay, transition and export. Accepted B does **not** include automatic actor-private provider access, full same-head multi-actor admission, `eat`/`harvest` or every due/food integration. Research `science_freeze.ratified=false`; prospective RC3 cohort remains **HOLD / NO-RUN**. One already-exposed seed77 world yielded **336/360 severe-hunger person-days** and **12 paid-and-eaten person-days**: diagnostic engineering evidence, not survival, sustainability or causal inference. Older pre-merge HOLD paragraphs are historical checkpoints. Post-merge main push [run #44334212361](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44334212361) is **4/4 completed/success** on exact `main@eb6f4e3c6d511d3b9c868b780481930a2fe2388b`; raw logs: `paid-food-fast` 208 passed on Python 3.11 and 3.12, full `test` 1102 passed on each; executed on `ace-vps` runners `perviy`/`tretiy`. These are main verification, **not** a substitute for separate final PR #209 CI.


> **Historical pre-merge Core #206 candidate (superseded by accepted PR #202):** One authoritative SQLite transaction now checks current exclusive writer not just during installation: B live/CAS/receipt replay refuses RC3 markers, RC3 action/quiet/due refuses missing enrollment against a separate durable obligation, and read-only day export rejects a mixed B marker. Public single-world/body/event writes are forbidden after either enrollment (including original stored world on character relinking). `core_v3_day_evidence_obligation_v1` is additive and migrates only earlier explicit enrollment rows, not generic serial worlds or missing day records. Historical seed77/biology/economy laws and virtual-time semantics do not change; source older than #206 has a confirmed six-negative QA HOLD. See Core spec and Issue #206.

# Architecture Overview

> **2026-11-18 accepted bounded engineering contract, Lead #175:** Core #192 `15a65316...` + signed Economist #198 `82325b9...` + immutable independent QA #199 `034d143...` passed scoped QA #189 (11 new independent negative cases; QA full 1000/1000 on Python 3.11/3.12, 4/4 CI). Opt-in B alone owns clock, all 12 world/body CAS, Biology carry and finite drink, Economist cash/material reservation, real paid work/production/fee and same-head finance settlement in one SQLite writer. Owner's duplicate-aware event-origin classifier is authoritative; only actor-only event JSON corruption can preserve independently valid work while refusing manager fees; mixed/duplicate/binding damage rolls back the whole boundary. This does **not** ship a general autonomous actor-private provider, full simultaneous admission, `eat`/`harvest`, all due classes, or validated 30-day survival. Historic draft/HOLD sections below describe earlier source states; integration with RC3 PR #185 is a separate gate.

**Document status:** Foundational draft  
**Version:** 0.1

## 1. Architectural approach

Begin with a **modular monolith**: one application and one deployment unit, divided into logical modules with explicit responsibilities and dependency boundaries.

Do not begin with microservices, distributed queues, Kubernetes, or a multi-node simulation. Those add operational complexity before there is evidence that the prototype needs them.

The architecture should preserve the option to separate components later without requiring that separation now.

## 2. Logical subsystems

These are conceptual boundaries, not a requirement to create seven services.

### World Engine

Owns the authoritative simulated environment:
- world clock and simulation ticks;
- locations, spatial relationships, and objects;
- resources and environmental conditions;
- world rules and valid state transitions;
- authoritative consequences of actions.

### Biological Engine

Owns body-related state and processes:
- age and life stage;
- physical measurements and individualized growth profiles;
- optional body composition and physical capacity state;
- explicit exercise exposure, acute fatigue, recovery, and coarse physical adaptation;
- physiology and health;
- biological needs and constraints;
- development, reproduction, aging, and death.

The initial prototype may use a very small subset. Biology is distinct from personality and cognition.

### Character Engine

Owns the persistent individual model:
- identity;
- current body and psychological state references;
- stable and changing traits;
- needs, preferences, and dispositions;
- beliefs, goals, habits, and relationships.

It should not become a single prompt containing the entire character.

### Cognition Engine

Owns information processing:
- perception and attention;
- memory encoding and retrieval;
- interpretation and inference;
- deliberation and planning;
- learning and reflection.

A language model may support selected operations, but the cognition pipeline and its inputs/outputs belong to ACE.

### Society Engine

Owns shared social structures and rules:
- interpersonal and group relationships;
- families and organizations;
- roles that arise through social processes;
- norms, institutions, law, and governance;
- economic interactions and collective activity.

It provides mechanisms and constraints; it must not assign a scripted social destiny to inhabitants.

### History & Event Engine

Owns:
- event definitions and ordering;
- event consequences and provenance;
- persistent history;
- snapshots and restoration metadata;
- experiment branches and run identifiers.

### Observer & Control

Owns developer-facing inspection and experiment controls:
- population and world statistics;
- individual histories and relationship inspection;
- event timelines and decision traces;
- pause, save, restore, clone, and reset;
- explicit administrative interventions and audit records.

Observation and intervention must be separate operations.

## 3. Simulation cycle

The initial conceptual cycle is:

1. **World event:** an event occurs or becomes relevant to an inhabitant.
2. **Perception:** determine what the inhabitant could perceive from their location, senses, attention, and circumstances.
3. **Interpretation:** classify the experience and estimate its meaning and uncertainty.
4. **Memory:** store an appropriate trace with provenance.
5. **Deliberation:** retrieve relevant memories, beliefs, needs, goals, and relationships; form candidate responses.
6. **Validation:** check the proposed action against permissions, capability, resources, world rules, and current state.
7. **Execution:** apply the valid action through deterministic world logic.
8. **Consequences:** generate resulting events and update affected state.
9. **Persistence:** record state changes and event history.

Not every event requires an LLM call. Routine state updates should be ordinary code. Model calls should be reserved for operations where semantic interpretation or flexible reasoning provides measurable value.

## 4. Authority boundaries

The world state is authoritative. LLM output is an untrusted proposal.

A model may propose:
- an interpretation of an observation;
- a memory summary;
- a belief update candidate;
- a goal or plan;
- a communicative response;
- a candidate action.

A model must not directly:
- edit arbitrary world state;
- grant itself capabilities;
- invent observations;
- bypass resource or physical constraints;
- execute external real-world actions.

All state changes pass through domain logic and validation.

## 5. Individual knowledge and memory

Memory records should preserve provenance. At minimum, distinguish:

- `experienced`: the inhabitant directly experienced the event;
- `observed`: the inhabitant perceived the event without necessarily participating;
- `reported`: another source communicated the information;
- `inferred`: the inhabitant derived a conclusion;
- `system_record`: developer/system metadata, not automatically available to the inhabitant.

Useful memory metadata may include timestamp, source, confidence, emotional significance, retrieval cues, and whether the information has been corrected or superseded.

The simulation must not confuse the observer's global event log with an inhabitant's personal memory.

## 6. Decision and action pipeline

Keep four concepts separate:

1. **Capability:** can this inhabitant technically perform the action?
2. **Permission:** is the action allowed under the applicable rules?
3. **Motivation:** does the inhabitant want or intend to do it?
4. **Execution:** can it be completed in the current world state?

A candidate action should be represented as structured data, validated, and only then executed. Failed validation should produce an explicit result rather than silently changing the world.

For future external integrations, this becomes a strict Action Gateway with allowlists, rate limits, human approval where required, audit logs, and a kill switch. The first prototype has no external action execution.

## 7. LLM provider abstraction

Define an internal interface between ACE and model providers. The rest of the application should depend on ACE's interface, not on vendor-specific SDK types.

The interface should eventually support:
- structured input and output;
- model/provider identification;
- timeout and retry policy;
- token and cost accounting;
- request/response logging with appropriate data controls;
- deterministic test doubles;
- provider capability metadata.

Avoid tying the domain model to a specific provider's message format. Do not make core state transitions dependent on a successful model call.

## 8. Persistence

Start with SQLite. Keep persistence behind repository interfaces so storage can be changed later if scale and concurrency require it.

Persist at least:
- world and character identifiers;
- authoritative state;
- event history;
- memory records;
- simulation time and run metadata;
- schema/version metadata for migrations.

Save/restore is a core correctness property, not a convenience feature.

## 9. Initial implementation stack

- Python: application and simulation logic.
- Pydantic: validation and structured domain data.
- SQLite: initial persistence.
- pytest: automated tests.
- A provider adapter: optional LLM integration after the deterministic loop exists.
- VS Code, Git, and GitHub: development workflow.

Potential later additions: PostgreSQL, vector retrieval, FastAPI, TypeScript, and a 2D/3D visualization layer. None is required for the first vertical slice.

## 10. Initial dependency direction

Prefer dependencies flowing inward toward domain concepts:

- domain models and rules should not import vendor SDKs;
- World Engine should not depend on a particular LLM;
- Character and Cognition logic should not directly write arbitrary database records;
- observer tools should query simulation state rather than becoming its owner;
- persistence adapters should serialize domain state, not define its meaning.

## 11. First vertical slice

The first implementation should be small enough to understand end to end:

- one world;
- one location;
- a few objects or resources;
- one inhabitant;
- a small set of event types;
- one perception path;
- a minimal memory store;
- one decision interface (initially deterministic or a test double);
- action validation;
- state update and event log;
- save and restore.

The prototype should be testable without paid API calls. LLM integration can be added behind the same decision interface after the state and event loop works.


## Inventory and resource exchange

The experimental economy layer includes stackable resource records, explicit units, carried-versus-stored location semantics, direct co-located handovers, and partial-quantity local offers. Carried inventory follows character movement inside the same persistence transaction. Monetary settlement and resource quantity/ownership changes are atomic. See [Inventory & Resource Exchange v0](specifications/INVENTORY_RESOURCE_EXCHANGE_V0.md) and [Economic Foundations v0](specifications/ECONOMIC_FOUNDATIONS_V0.md).

## Employment and labor

The labor foundation stores local job postings, voluntary applications, skill-gated hiring decisions, employment contracts, and explicit work records. Payroll is settled from the employer's character wallet to the worker's wallet using balanced integer-minor-unit ledger entries. Work accrual, payroll, and work-record persistence share one SQLite transaction. This is not yet an autonomous job-search or work-decision loop. See [Employment & Labor Foundations v0](specifications/EMPLOYMENT_LABOR_FOUNDATIONS_V0.md).
\n\n## Organization employment and productive work\n\nAn organization may act as the treasury-backed employer for an authorized founder/manager. Job decisions still have identified character actors; work remains an authoritative simulation action. Work, treasury debit/worker credit, ledger, organization production contribution, reserved-input consumption, output creation, virtual time, physiology and event records share one SQLite transaction. Private worker cognition is not transferred to the organization. See [Organization-Integrated Employment & Productive Work v1](specifications/ORGANIZATION_INTEGRATED_EMPLOYMENT_V1.md).\n

## Autonomous enterprise operations

A location-bounded enterprise marketplace sells organization-owned stock to other organization treasuries or character wallets. Seller listings and production reservations share the same stock capacity. Sales, purchase records, buyer inventories, ledger transfers, seller inventory and event records commit inside one SQLite transaction. Optional provider-independent organization decisions receive only organization records and locally visible offers and go through the same validation gates. Ledger-derived accounting and explicit liquidity assessments are observational and deterministic respectively. See [Autonomous Enterprise Operations v0](specifications/AUTONOMOUS_ENTERPRISE_OPERATIONS_V0.md).\n

## Supply chain and inter-facility logistics

Production input plans compare recipe requirements against physically available, unreserved facility stock; inbound shipments are separately accounted for and cannot start production before arrival. Manager-initiated transfers use only routes in that manager's learned map and verify each edge against authoritative world topology. Dispatch removes local stock into a persisted in-transit record; a virtual-time scheduler atomically delivers cargo to a receiving facility, with idempotent replay. Local shortages can trigger bounded purchases through the existing enterprise marketplace. See [Supply Chain & Logistics v1](specifications/SUPPLY_CHAIN_LOGISTICS_V1.md).


## Inter-enterprise contracted remote freight

An identified seller manager reserves organization stock in a remote trade agreement. An identified buyer manager explicitly prepays the seller price and separately specified carrier service fee into dedicated economic escrow. A legitimately employed carrier driver must be present at origin and know the authoritative route; dispatch withdraws stock into contract custody. Due virtual-time settlement creates buyer-owned stock and disburses escrow to seller/carrier atomically; pre-dispatch default refunds the buyer. Resource reservations are unified with active local offers and production orders. No provider receives a global map or private cognition. See [Remote Trade & Freight v1](specifications/INTER_ENTERPRISE_FREIGHT_V1.md). Full-world stress protocol: [Civilization Integration Experiment v1](experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md).
\n\n## Enterprise financing and bounded operating policy\n\nOrganizational credit is an explicit bilateral loan agreement and actual balanced lender-to-borrower treasury disbursement. Deterministic due installments are serviced on world ticks and mark missed payments as default rather than creating overdrafts. Independent strategy providers receive only local enterprise request context and feed proposals through authoritative validation. See [Enterprise Credit & Strategy v1](specifications/ENTERPRISE_CREDIT_STRATEGY_V1.md).\n

## Headless civilization experiment and optional model adapter

The experiment runner uses existing SQLiteStore, WorldSimulationScheduler, EnterpriseEngine, FinanceEngine, FreightEngine and SupplyChainEngine. It initializes a scenario via audited domain operations, persists daily metrics, independently audits ledger completeness and money/stock invariants, and reconstructs state from SQLite halfway through. Offline mode is default. The optional OpenRouter adapter implements the existing EnterpriseDecisionProvider boundary, receives only EnterpriseRequest and sends structured proposals through the same validators. Model continuation data remains in memory only, never in durable actor records. Credentials are environment-only. See [Nemotron runbook](experiments/OPENROUTER_NEMOTRON_RUNBOOK.md).


## Experiment v2: authoritative staffing and recipe accounting

A scenario-level deterministic opportunity provider (not hidden omniscient cognition) uses persistent employer/worker contracts, actual observed co-location and local stock availability to propose work actions through the real SimulationEngine. Work, wages, physiology and production stock conversion share normal transaction boundaries; independent daily audit reconciles aggregate stock changes against each completed recipe's declared inputs/outputs. The existing WorldSimulationScheduler remains responsible for normal inhabitant ticks and optional enterprise/loan/freight services. See [Civilization Integration v2](experiments/CIVILIZATION_INTEGRATION_V2.md).


## Bounded individual day plans from committed evidence

An opt-in `PrivateLivelihoodPlanner` consults only one resident's private intention and evidence memories or their location-scoped firsthand shortage observations. It commits a frozen `(world, actor, day)` plan for restart/replay stability. Recovery, household and work schedulers may read that advice, but only validated sleep, purchase and payroll actions mutate the world. An observer can count aggregate plan types but never expose the plan table to other actors' provider contexts. See [Private Livelihood Plans v1](specifications/PRIVATE_LIVELIHOOD_PLANS_V1.md).


## Auditing actor-local resource constraints without creating authority

The opt-in harvest-feasibility journal records real manager-local resource and personal condition snapshots only at actual harvesting opportunities and in the same observational transaction as the actor-choice checkpoint. Recovery from a committed harvest but missing checkpoint reports unknown historical opportunity details, rather than fabricating personal state. Aggregate reports never become another actor's decision input. An explicit workers-first voluntary recovery order tests timing within the existing serial-world-time model: it does not invent simultaneous sleep or bypass the authoritative sleep, harvest, cash and resource services. [Specification](specifications/HARVEST_READINESS_AND_RECOVERY_ORDER_V1.md).


## Observer-only work-to-food gate sequence

An optional read-only snapshot is taken at real per-workplace decision time. Only anonymized day-level counts of active contracts, matched facilities, co-location, company payroll cash, production permission, free recipe stock, parallel capacity and physiological readiness are retained. No observation authorizes payroll or work, and a fully ready worker can refuse. Real output, market and household purchase/meal stages continue through their existing authoritative services. Aggregate observer reports never enter other residents' or enterprise providers' contexts. [Specification](specifications/WORK_FOOD_EXECUTABLE_PIPELINE_AUDIT_V1.md).


## Same-day paid nutrition and actor-private risk observation

The paid household scheduler can offer an independent evening meal after settled local purchases. Every accepted meal still goes through the existing `SimulationEngine.step` authority and transactional one-meal-per-resident/day ledger, with an afternoon-specific deterministic action ID for restart-safe replay. Real action time affects all inhabitants; no private food or hunger is invented. A separate two-phase observer aggregates only counts of personally owned paid stock, reachable affordable offers, hungry worker readiness and existing energy restrictions. It never grants cross-actor knowledge to decision providers. [Same-day paid nutrition v1](specifications/SAME_DAY_PAID_NUTRITION_V1.md).


## Observer-only shared-clock care and explicit invitation scheduling

Real individual care actions advance everyone through one committed world interval. The opt-in `CareClockAudit` samples worker bodies immediately before and after the existing authoritative steps, counting anonymous actor/bystander exposure and work-gate crossings, without persisting private per-person snapshots or adding information to any provider. A scenario-only daily rotating invitation order changes *when* a voluntary care decision is offered, not whether one occurs or how long it lasts. Multi-actor overlap remains a future architecture decision and must settle all validated action effects and world time transactionally. [Specification](specifications/SHARED_CARE_CLOCK_AND_ROTATION_V1.md).


## Deterministic retail ordering as a causal scheduling variable

The basic household scheduler offers each individual a private purchase turn against *current* locally listed goods, cash and hunger. The default actor order is stable and sorted, meaning identical starting conditions and role-dependent income can induce repeated queue advantages. The optional workers-first **research-only** purchase order changes solely the order in which these genuine voluntary decisions are offered. A separate read-only receipt observer emits aggregated manager/worker completed purchases; IDs and wallets never enter the output or other agents' contexts. This probes food-market allocation and the observed day-five work cliff, not hidden money creation or any change in purchase authority. [Protocol](specifications/DAY_FIVE_FOOD_PURCHASE_PRIORITY_V1.md).


## Local material reserve as an individual, executable production plan

A production manager's renewable-source harvest is individually proposed from personally visible body condition, local source stock, and their own firm's **local** resource balance. A target input reserve is a policy parameter, never a grant. The scenario can experimentally request an anticipatory 12-batch (=24 units for these recipes) local goal; the ordinary manager provider can decline under severe hunger, exhaustion or low initiative, and the existing authoritative renewable engine verifies extraction, organization access and repeat-safe receipts. The independent audit can count co-occurring stock and bodily gates without revealing private manager snapshots to any agent. See [measured fixture and experimental protocol](specifications/EARLY_LOCAL_HARVEST_AND_WINDOW_AUDIT_V1.md).


### Time-bearing extraction action gateway (Core v1, opt-in)

An `harvest_renewable` proposal now has a dedicated typed
[time-bearing harvest gateway contract](specifications/TIME_BEARING_HARVEST_GATEWAY_V1.md).
The trusted domain injection computes duration and authorizes local material
settlement; the ordinary `SimulationEngine.step` advances one shared clock and
all resident bodies. `SQLiteStore.commit_step` performs source debit, owned
inventory credit, causal material event, snapshots, private memory and result
in one optimistic-snapshot-checked SQLite transaction. **All new harvest
attempts, even refused/malformed/missing-authority, require full pre-step
population and identical in-transaction world/population CAS**; a valid refusal
retains the ordinary 60-second rejection tick for every resident, whereas
a stale/partial snapshot aborts it. Accepted domain settlement may include
the Economist's authorized in-connection payroll without another clock or
commit. Replay is immutable and read-only. Existing instant harvest
remains a separate legacy path until Biology/Ecology and Economist supply and
review a compliant production adapter. This does not introduce concurrency and
does not depend on PR #88's experimental overlapping sleep.


### Biology & Ecology: proposed opt-in timed renewable harvest (#97)

The staged Biology adapter (stacked on Core #102; **not yet main**) uses `TimedHarvestAuthority.authorize/settle` to validate finite world sources, preflight body feasibility and transfer harvested stock to organization-owned inventory inside Core's single SQLite step. The legacy `RenewableResourceEngine.harvest()` remains instant; both flows use the same in-connection finite transfer. The scenario must explicitly configure a virtual calendar anchor and per-resource physical parameters. Core owns the clock, action idempotency, global inhabitant progression, final body effects and transaction; Biology does **not** write a second body snapshot or commit time itself. Core has accepted the narrowly typed, trusted `labor_intensity` authorization addition for this stacked adapter. The Biology guard now validates each persisted regeneration checkpoint day (0 through `last_advanced_day`), day-zero no-growth and bounded daily flows, in addition to source conservation. The same guard executes on preflight and in the single settlement transaction so a corrupted aggregate-equivalent day journal cannot mint owned inventory. Generic rejected-action ticks remain a distinct Core behavior. See [the v1 Biology specification](specifications/TIMED_RENEWABLE_HARVEST_BIOLOGY_V1.md). No payroll, wage contract, health validation claim or automatic regrowth is implied.

Core #114 is now an ancestor of this Biology stacked candidate: all **new**
harvest requests, including preflight-denied, malformed and missing-authority
actions, require actor-matching, complete same-world population snapshots.
The same serialized world and every resident are compared under Core's
`BEGIN IMMEDIATE` before any committed accepted or refused step. An ordinary
committed refusal advances **one** normal 60s world tick and all bodies without
harvest exertion, resource credit or wage; stale/partial/SQL faults abort with
no persisted effects. Biology's exact ordered regeneration checkpoints and
indexed SQL-to-JSON harvest receipt identity are checked at preflight and
again within that one transaction. PR #106 stays Draft pending Economist and
independent QA; this integration is not part of `main`.

## Opt-in contractual paid finite-source extraction — Economist #98 (proposed)

A distinct worker-service agreement is offered by an active local firm's
authorized manager and independently accepted by its contracted nonmanager
worker. The manager never becomes a paid employee simply by holding office,
and cannot create a contract paying themselves. An ordinary production
employment contract is necessary but not sufficient to authorize resource
extraction. Actor-facing decisions use visible local source and the firm's
own stock; no global firm inventory or coworker wallets are exposed.

The authoritative proposed route is:
`manager offer → worker harvest choice and acceptance →
Core harvest_renewable → Bio physical/source revalidation →
finite natural source debit + actual organization-owned grain stack →
Economist in-connection 0/20 minor worker fee →
Core world/body/clock/action/replay commit →
contracted production → locally offered flour → independently paid and
consumed meals`. One Core transaction spans harvest ownership, ledger
and physical outcomes; later production and retail have separate existing
validated receipts. Refusal, depleted source, insolvent treasury, bodily
limits and unused offers remain legitimate failed paths. Earlier legacy
instant manager harvest remains opt-out and unpaid. Cross-domain changes
and Research #101 physics require owner acceptance; this is not
production rollout or approved preregistered A0–A5.

### Draft #98 economic service provenance after QA #111 (unmerged)

The opt-in paid time-bearing harvest has distinct manager offer and
nonmanager-worker acceptance backed by employment/membership, co-located
organization/source/facility, and a real employer treasury. Biology #106 owns
finite-source receipt-index audits on both instant and timed paths; Economist
#98 additionally joins each accepted service to its physical `harvest_id`,
action, accepted agreement, stock ownership and double-entry wage transaction,
including replayed and historical same-firm/day service records. Core #102 owns
the single serial world clock, full population persistence and transactional
rollback; neither Biology nor Economist creates an independent action clock.

This stacked draft keeps the preexisting grain→workshop→local
sale→household purchase→time-bearing paid eating chain intact, with no
guaranteed buyers or survival. See
`docs/specifications/PAID_HARVEST_ECONOMIC_HANDOFF_V1.md`.
The Research #101 physics/rejection-path contract mismatch remains open;
QA and Architect approval, dual-Python final SHA CI and compatible offline
evidence are required before merge.


### Combined Core/Biology/Economist CAS and payroll boundary (Issue #121; unmerged)

The canonical Core #102 rejected-path CAS fix from #114 now precedes both accepted and denied new timed harvest requests: actor-matching complete population snapshots, full-world and all-resident serialized snapshot equality inside the same `BEGIN IMMEDIATE`, and one ordinary 60s rejection interval only when that precondition is valid. Biology #106 remains responsible for finite source, physical feasibility, canonical indexed-versus-JSON harvest identity, and locked material settlement. Economist's existing worker-specific consent/employment authority and signed 0/20-minor service ledger operate *inside that same settlement* after the physical transfer. No second payroll clock, second harvest transaction, guaranteed supply or private actor state exposure is introduced. Stale/partial/replay/SQL error cannot create a second wage or persistent physical action. This stacked integration requires independent QA #117 before main release.

## Strict research virtual-clock gate (Issue #129; opt-in, not a world scheduler)

The 30-day paid-harvest offline experiment may enable
`app/experiments/strict_study_clock.py`. It checks persisted world and the
full 12-body population at exact UTC day boundaries, and refuses to fabricate
unearned calendar time or charge a legacy daily needs remainder.
Evidence is an external observer receipt, not a world event or commit.
The existing serialized Core engine and domain services remain the sole
time/body authority; the old experiment defaults and SQLite schemas are
unchanged. A boundary audit cannot independently prove every intermediate
action duration or physiology debit. See
[contract](specifications/STRICT_PERSISTED_30_DAY_STUDY_CLOCK_V1.md).


### Strict research clock v2 (Core #129 / QA #132)

The study-only `StrictStudyClock` is a read-only persisted 12-body/UTC-boundary
observer, never an alternative scheduler. Its v2 receipts bind checkpoint
frames to insertion-ordered SQLite world-event prefixes and a local frame hash
chain, while a fixed 2035 epoch and 60-second Research-v3 denial-tick gate
fail closed before offers on incompatible fixtures. No core clock/body commits,
schema migrations or replay paths are introduced; event-prefix validation is
not event-sourced historical state reconstruction. Details:
`docs/specifications/STRICT_PERSISTED_30_DAY_STUDY_CLOCK_V2.md`.


### Research v3 Core quiet-time authority (opt-in, ADR 0005; #137)
Lead approved a bounded ordinary *non-action* interval (maximum 3600s) for a fully verified quiet period. The existing `WorldSimulationScheduler` may explicitly invoke `CoreWorldIntervalEngine` only with a trusted `TransactionalWorldTimeHooks` event/domain adapter and world opt-in. One SQLite `BEGIN IMMEDIATE` validates the complete 12-resident/world CAS, clips to the earliest due event/UTC midnight/horizon, applies ordinary Biology progression to twelve exactly once, settles time-coupled domain effects in the **same** transaction, and persists actor-less interval event plus durable replay receipt. No offer/decline becomes an action or a 60s denial; no fake sleep/wages/food. Existing action dispatch and legacy databases remain unchanged. The present six-firm experiment lacks a signed-off comprehensive economic event/settlement adapter; **Research v3 is not certified runnable**. See `docs/decisions/0005-opt-in-causal-quiet-world-intervals.md`.


### Opt-in v3 economic time hook (#141)
`app/simulation/six_firm_transactional_time.py` implements Core `TransactionalWorldTimeHooks` for the six-firm `renewable_trial(transactional_world_time_setup=True)` fixture. Core stages its end-world snapshot **inside** the same writer before domain settlement so existing validated services can read its virtual clock; any error rolls back all world/body/stock/ledger/events. No other clock, automatic labor, or legacy post-commit scheduler is enabled for this opt-in path. See the [economic time contract](specifications/SIX_FIRM_TRANSACTIONAL_ECONOMIC_TIME_V1.md).


## Core #144 — event boundaries on transactional v3 actions

A six-firm v3 snapshot explicitly names its versioned domain-time adapter.
`SimulationEngine` accepts the same-writer adapter through DI; `SQLiteStore`
checks its world/DB/version under full-population `BEGIN IMMEDIATE` CAS and
refuses due-at-head or crossing actions. At an exact action/delivery tie, action
effects and deterministic economic settlement share one transaction and a
per-action receipt. All committed actions advance the economic adapter's
elapsed-time progress. `WorldSimulationScheduler.run_due_events` drains an
already-due exact-head event with no new world seconds or body effects, including
after SQLite reopen. A past-head event is a blocked historical inconsistency,
not permission to backdate. Quiet intervals still require trusted prospective
attestation; see `SIX_FIRM_TRANSACTIONAL_ECONOMIC_TIME_V1.md`.


### Economist #147 — authority at general production's service boundary

The six-firm v3 adapter is not the only caller of the historical
`ProductionEngine.advance_world`. For opted-in economic-v3 worlds, elapsed
production seconds therefore require Core's short-lived same-writer claim,
not merely a SQLite connection, fresh idempotency key or caller timestamp.
The claim is scoped to one validated action/quiet interval and is removed
even on exceptions. Core snapshots, production progress, reserved inputs,
freight escrow, loan transfers, twelve bodies and receipts remain in the
single existing transaction; restart never reuses an in-memory authority
claim. Legacy worlds retain their original independent production API.
This is an in-process enforcement boundary, not authorization to run
Research v3 or a substitute for verified prospective dispatch.

### Opt-in v3 economic appointment adapter (#151; stacked PR #152)

The persisted six-firm dispatcher enters `app/experiments/v3_economic_slots.py` for one economic decision per `step()` (harvest, prework shop/list/eat, worker production, postwork shop/list/eat). Immutable per-world slot order and actor decisions are receipts, not authoritative balances; only existing harvest, production, enterprise, payroll, and action gateway services mutate money/material/clock. Time-bearing paths share `StudyTime`/`TransactionalWorldTimeHooks` in the same Core writer. Intent is persisted before an offer/reservation/purchase/action; restart must recover the original domain receipt using the same key. A worker's service consent is recorded separately **after** the manager's real offer. See [v3 appointment contract](specifications/V3_RESTARTABLE_ECONOMIC_APPOINTMENTS_V1.md). This is not a full population scheduler or a certified research run.

### Engineering-integrated v3 dispatcher — main merge 28ec0035 (2026-11-18)

Lead integration PR #146 incorporates the Core causal-time writer, trusted
same-transaction due-event settling, opt-in six-firm transactional domain-time
hook, and Economist's persisted single economic appointment dispatcher.
Only validated Core/domain operations mutate authoritative world snapshots,
12 bodies, company stock, payroll and paid food. Quiet intervals are bounded
by due events, UTC midnight, and the fixed experiment horizon; stale
authorization fails closed, with SQL rollback and idempotent restart/replay.
Independent QA PRs #153/#154 were included before release. Concurrent calls
for the same harvest slot commit at most once; an obligatory event inserted
after a quiet-head check blocks an invalid time increment.

The accepted scope is **engineering integration**: one fully persisted
30-day H12/P20/R6 dispatcher trace was audited, and Python 3.11/3.12 fast
and full tests passed at PR head `7fb189cb` in Actions 44245357260.
Research-v3 causal identification, comprehensive intermediate body-history
reconstruction, and the 80-world cohort remain unapproved; observer evidence
does not confer write authority or establish scientific conclusions.

### RC3 opt-in day-end history (Core #158)

The v3 StudyDispatcher explicitly enrolls an opening 12-resident world into a versioned, additive SQLite day-evidence contract. Existing Core action/quiet `BEGIN IMMEDIATE` writers append UTC-boundary body rows together with world/12 snapshots and domain receipts; due-at-head zero-second drains do not create a second clock or body sample. The read-only exporter verifies 12 opening + 360 day-end bodies, real UTC boundaries, chain/causal identifiers and terminal snapshot equality, refusing missing historical evidence. Ordinary older simulations and legacy `StrictStudyClock` observer proofs are not migrated or backfilled. Details and limitations: `docs/specifications/RESEARCH_V3_AUTHORITATIVE_DAY_EVIDENCE_V1.md`.



### Lead #163 read-only joined RC3 engineering evidence

`app/experiments/rc3_study_evidence.py` binds five canonical independent pre-offer fixtures to one **already completed and known-exposed** real StudyDispatcher world. It validates the exact opening world hash against Core's 12-person authoritative opening boundary, requires 360 real UTC day-end bodies and full Jan31-exclusive clock, calls Economist's committed six-source/finance/work/purchase+eat auditor, and emits 360 study-local pseudonymous person-days with actual day-end needs and genuinely bought-and-eaten flags. No world writes, new scheduler, private cognition or inferred unit-level grain→meal lineage. It refuses unexposed future seeds while Research RC3 remains unratified. The Jan31 day-30 renewal is labeled as next-day opening, never within-window production. This is only a **finite engineering evidence assembler**, not an authorized scientific run, a complete cohort runner or independently QA-verified export. Regression: `tests/test_rc3_study_evidence.py`. QA #132 must independently test a bounded complete world on the final integrated SHA and raw artifacts before merge.


### RC3 observer-owned historical reference provenance and diagnostic boundary (#168/#169; draft)

The cross-arm pre-offer matching SHA intentionally excludes independently generated raw database UUIDs. At the original validated six-firm pre-offer setup, Economist PR #170 adds a distinct application-immutable raw handle attestation, written before first ecological or economic actions; the read-only joined exporter fails closed when it is absent/forged or when source, job, membership-linked organization, facility, contract and immutable dispatcher identities conflict with persisted SQLite. It returns only attestation hash, never private or globally omniscient actor context. This metadata is **not** a second SQLite authority, virtual clock, ledger, license to invent future source history, or an external cryptographic trust anchor against DBA rewrite. Older worlds without that opening attestation remain unverified.

P1 #169 adds a **separate read-only observer** on actual StudyDispatcher slot outputs: phase-level before-decision physiology, locally observable offers and affordability, worker bodily gate statuses, durable real consent/refusals, Core day-end 12-person hash chain and receipts for finite ecological flows, wages, production, purchases and meals. The observer cannot modify actions, providers or snapshots or serve its global findings to a resident. The sole Core full-population writer remains authoritative for clock, bodies, transactions, and rollback. The fixed seed77 diagnosis is a historically exposed engineering failure, not an independently preregistered prospective hypothesis effect.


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


## Staged opt-in overlapping resident lifecycle (Issue #178, NOT RELEASED)

An additive Core-only `ResidentActivityLifecycleV1` gateway is under review:
versioned durable action starts, exclusive per-actor occupancy, capacity-checked
claims, one SQLite writer, exact all-12 world/body CAS, deterministic boundary
receipts, cancellation, restart/replay and daily midnight evidence. It is not a
new scheduler: legacy `WorldSimulationScheduler` and serial `commit_step`
remain unchanged. Product activation is deliberately blocked pending
partition-stable Biology #181 integration and Economist-funded reservations
and atomic owner receipts. Economist has ACKed completion-before-due
precedence for B; actual payroll/loan settlement remains blocked. No real
sleep or work completion is claimed. See [Core lifecycle v1](specifications/CORE_RESIDENT_ACTIVITY_LIFECYCLE_V1.md)
and proposed [ADR #174](https://github.com/Blovikos/artificial-civilization-engine/pull/174).


### Core #178 experimental Biology lifecycle integration (draft PR #187, 2026-11-18)

The opt-in `core_resident_activity_lifecycle_v1` can use `BiologyPhysicalTimeAdapterV1` to advance every resident exactly once per shared UTC interval with world+all-12 snapshot/carry CAS and a single SQLite writer. Biology-compliant, preauthorized 7200 s sleep and finite millilitre water complete before discrete due callbacks in that same writer, with persisted origin/resource/physical receipts, cancellation without reward, restart/replay and no change to unflagged serial worlds. `BiologyNoDueV1` is restricted to explicitly physical-only worlds and does not settle any real economic due. Financial dispatch remains disabled until owner #186 and integrated QA. This is an unreleased integration candidate, not an event-sourced global observer or a production RC3 runner.


#### Experimental B Core/Biology/Economy transaction bridge (#178)
The opt-in Core `ResidentActivityLifecycleV1` retains authority over one virtual clock, world/12-body CAS and one SQLite writer. `resident_activity_economy_v1.py` binds trusted Economist #188 wage escrow, actual production/payroll/manager receipt, and due-finance writer to partition-stable Biology #183 and Core #187. This is a reviewed *candidate*, not default-world behavior or merged B scheduler; see `docs/specifications/CORE_BIOLOGY_ECONOMY_INTEGRATION_V1.md`. Provider knowledge and unimplemented domains remain release gates.

### Economist Core-B manager-pay provenance gate (unmerged #186)

The conditional management fee is a single-writer settlement following
committed work and production. Attribution metadata is not payment authority:
the domain writer verifies employment registry/job, work record, physical
contribution, wage transaction and balanced ledger legs, with all checks in
the same transaction that may post the manager fee or an immutable no-fee
receipt. Material claims stay on-site and SQL/JSON provenance is reconciled.
Core owns time/actor authorization, not a second ledger writer.


### Core #201 — incompatible writer enrollment fails closed

RC3 v3 day evidence runs only inside serial action/quiet Core SQLite commits. The B activity lifecycle uses its own exclusive writer; no B day snapshots count as RC3 evidence. Enrollment to RC3 rejects installed B; B installation rejects enrolled RC3, both under BEGIN IMMEDIATE. Existing persisted snapshots are untouched and the underlying signed domain adapters remain unchanged. See `docs/specifications/CORE_RC3_B_DAY_EVIDENCE_COMPATIBILITY_V1.md`.

### Post-merge RC3/B writer and QA retention (#208)

Core #208 copies the three QA #207 independent fail-closed tests *without changes* from `tests/test_qa_issue204_obligation_edgecases.py` (blob `3fb636a8004421378bc986ced1961e8956be8035`). They cover orphan RC3 obligation on cached B replay, forged RC3 obligation timestamp, and both markers removed after a genuine RC3 day boundary, checking full SQL fingerprint, world, and 12-body non-mutation. Canonical `paid-food-fast` now explicitly includes this file; full matrix discovers it automatically. Original six QA #205 tests remain untouched (blob `1e4c2b02c4c7b63d012f65a652a5aff289a26a56`). QA #207's temporary workflow stays unmerged. This separate test/docs-only PR still requires 4/4 final-tree canonical Python CI, independent QA and Lead merge; no domain logic, schemas, runners, scientific study or paid provider changed.


### Biology #210 — owner-backed food physiology, prospective B integration

The accepted B writer already commits all-12 partition-stable physical time, finite source-backed drink and 7200s completion-only sleep. New Biology-only opted-in owned_food_eat.v1 (docs/specifications/OPTIN_B_BIOLOGY_LIVELIHOOD_V1.md) defines an immutable one-unit purchased flour reservation and a body completion receipt linked to a same-transaction Economist material debit. Opt-in world property biology_owned_food_contract is not Core admission; Core remains fail-closed for eat until approved owner callbacks, durable reserved stacks and authentic SQL/JSON purchase evidence are integrated into its one SQLite writer. Nutrition and duration reuse existing paid-flour values; legacy snapshots and RC3 day evidence retain their own contract. No free food, cash, time or body recovery exists. Owner-unit tests and a transactional fixture are not end-to-end production evidence; independent QA and full final-SHA CI remain required.
