# Artificial Civilization Engine

**Artificial Civilization Engine (ACE)** is a research and engineering project exploring a persistent simulated world populated by autonomous artificial individuals and societies.

The long-term objective is a world in which inhabitants can perceive their environment, accumulate individual experience, form goals and relationships, make decisions, and collectively develop social, economic, cultural, political, and technological structures.

The developer defines the initial conditions and the rules of the world. The developer does **not** prescribe the world's history, social order, or destination.

## Project status

**Stage:** Small-community economy with remote trade, freight contracts, financed enterprise credit and bounded economic strategy  
**Version:** 0.1  
**Implementation status:** Persistent deterministic simulation, individual cognition, social and biological foundations, economic ledger, workforce scheduling, organizations, treasury-backed employment, and labor-driven production. Production LLM provider integration, physical carrier movement, realistic multi-creditor finance, sophisticated enterprise planning and comprehensive bankruptcy remain incomplete

This repository deliberately starts with a narrow technical foundation. The first prototype is an experiment, not a reduction of the long-term vision.

Run the current demo with `python -m app.main` after installing the project dependencies.

## Core principles

1. **Persistent world:** the simulation continues according to its own rules, whether or not it is being observed.
2. **Individual continuity:** each inhabitant has a persistent identity and an individual history.
3. **Bounded knowledge:** an inhabitant only knows what they could have perceived, learned, remembered, or inferred.
4. **Emergent society:** institutions and social structures arise from inhabitants' actions and interactions rather than being assigned as a script.
5. **Causal consistency:** actions have consequences governed by explicit world rules.
6. **Separation of concerns:** the world state, biological state, cognition, social systems, and observation tools are distinct logical subsystems.
7. **Model independence:** language models are replaceable cognitive components, not the source of truth for the simulated world.
8. **Inspectable experiments:** state transitions and important decisions should be observable, reproducible where possible, and auditable.

## What ACE is not

- Not merely a chatbot or a collection of role-play agents.
- Not a scripted story generator.
- Not a conventional game whose inhabitants exist only to serve a player.
- Not a claim that simulated inhabitants are conscious.
- Not a literal, atom-by-atom simulation of reality.

## Current individual livelihood experiments

ACE now supports an opt-in, deterministic, actor-private daily livelihood plan. Personally committed wages, actual sleep, and firsthand local food shortages can affect later choices without giving the plan authority over payroll, stocks, or simulated physiology. Try `python -m app.experiments.livelihood_plan_study --seed 77 --days 30 --output personal-plans-study` to compare reactive and planning arms; see [the specification](docs/specifications/PRIVATE_LIVELIHOOD_PLANS_V1.md). This is not a full human psychology simulator.

## First engineering milestone

Build a small, testable vertical slice:

`world event → perception → memory update → candidate decision → validation → state transition → event log`

Initially this may involve one inhabitant and a deliberately small environment. It must demonstrate continuity, bounded knowledge, persistence, and causal state changes before the project expands in scale.

## Repository map

- `docs/PRODUCT_CHARTER.md` — purpose, scope, principles, and non-goals.
- `docs/ARCHITECTURE.md` — logical architecture and simulation flow.
- `docs/ROADMAP.md` — staged development plan.
- `docs/decisions/` — architecture decision records.
- `app/domain/` — validated domain schemas for worlds, characters, memories, goals, beliefs, relationships, events, and action proposals.
- `app/persistence/` — SQLite snapshot, event, and personal-memory storage.
- `app/simulation/` — first vertical-slice simulation loop.
- `app/` — application code.
- `tests/` — automated tests for domain validation and persistence.

## Development philosophy

Prefer a small working system over a large speculative architecture. Keep boundaries clear, write tests for important invariants, and document decisions when they become consequential. Do not introduce distributed infrastructure, costly model calls, or premature optimization before the prototype demonstrates a need.

See [the product charter](docs/PRODUCT_CHARTER.md) and [the architecture overview](docs/ARCHITECTURE.md) for the current foundation.


## Simulation time

The current prototype uses a deterministic virtual clock. Each successfully committed simulation step advances the world by one minute by default. See [Simulation Time v0](docs/specifications/SIMULATION_TIME_V0.md).


## Action durations

Actions can consume different amounts of virtual time. Route-specific movement durations are configured in location properties. See [Action Duration v0](docs/specifications/ACTION_DURATION_V0.md).


## Physiological needs

The prototype tracks simplified hunger, thirst and energy values that change with simulated action duration. See [Physiological Needs v0](docs/specifications/PHYSIOLOGICAL_NEEDS_V0.md).


## Goal lifecycle

The prototype creates and maintains simple self-generated goals from urgent physiological needs, records goal lifecycle events, and persists goal state. See [Physiological Needs v0](docs/specifications/PHYSIOLOGICAL_NEEDS_V0.md).



## Individual spatial knowledge

Characters now maintain a minimal learned map based only on their own observations. Seeing an exit reveals its destination identifier, not the destination's contents or connections. A location's details and exits enter the character's knowledge only after they arrive and observe it. See [Spatial Knowledge v0](docs/specifications/SPATIAL_KNOWLEDGE_V0.md).


## Belief system

Characters now maintain a minimal evidence-grounded belief record from direct observations. Beliefs retain their supporting memory IDs and confidence, and repeated observations add evidence without duplicating the proposition. This is a provenance foundation, not yet natural-language inference or contradiction resolution. See [Belief System v0](docs/specifications/BELIEF_SYSTEM_V0.md).


## Belief revision

Beliefs about an object's current location are now structured and revisable. A later direct observation of the same object in another location supersedes the previous current-location belief while preserving its evidence and history. See [Belief Revision v0](docs/specifications/BELIEF_REVISION_V0.md).


## Personal memory retrieval

The cognition layer now has a deterministic, explainable lexical retrieval baseline with source, tag, time-range and result-count filters. It is not semantic recall and is not yet wired into decision-making. See [Memory Retrieval v0](docs/specifications/MEMORY_RETRIEVAL_V0.md).


## Memory-informed decisions

The baseline decision policy can prefer a currently visible consumable that the inhabitant successfully used before. The preference is grounded in personal memory tags and never overrides current visibility or authoritative availability. See [Memory-Informed Decision Making v0](docs/specifications/MEMORY_INFORMED_DECISIONS_V0.md).


## Learning from action outcomes

Characters now record rejected attempts as personal experienced memories, including the action, target, location, and rejection reason. This records an outcome with provenance; it does not yet mean the decision policy can interpret every failure or generalize from it. See [Action Outcome Learning v0](docs/specifications/ACTION_OUTCOME_LEARNING_V0.md).


## Structured action failures

Rejected actions carry stable machine-readable failure codes alongside human-readable reasons. Codes are included in rejection events and personal experience memories as a foundation for cautious failure-aware decisions. See [Structured Action Failures v0](docs/specifications/STRUCTURED_ACTION_FAILURES_V0.md).


## Failure-aware consumable selection

The baseline policy now avoids retrying a consumable after a remembered configuration failure when the relevant configuration is unchanged. It fingerprints the consumable type, effect value, and duration; if those fields change, the previous failure no longer blocks reconsideration. This is a narrow rule-based use of failure memory, not general reasoning or causal learning. See [Failure-Aware Consumable Selection v0](docs/specifications/FAILURE_AWARE_CONSUMABLE_SELECTION_V0.md).


## Goal-directed navigation

Characters can now route toward a known goal destination over exits they have personally observed, moving one step along a shortest learned path. Unobserved connections are never used. See [Goal-Directed Navigation v0](docs/specifications/GOAL_DIRECTED_NAVIGATION_V0.md).


## Learning from navigation failures

When a movement attempt is rejected because a remembered exit is no longer reachable, the character removes that specific edge from its learned map. A later direct observation can restore the edge, so the failure does not become a permanent blacklist. See [Learning from Navigation Failures v0](docs/specifications/LEARNING_FROM_NAVIGATION_FAILURES_V0.md).


## Social cognition

Characters can receive structured testimony as reported personal memories, compare claims with their current beliefs, and update source-specific trust from explicitly verified outcomes. Disagreement with a belief is not treated as proof of deception. See [Social Cognition v0](docs/specifications/SOCIAL_COGNITION_V0.md).


## Direct social communication

Inhabitants can exchange direct messages when they occupy the same location. Delivery creates source-attributed reported memory for the recipient and atomically persists the message, memory, and recipient snapshot. This is a communication primitive, not yet a model of hearing, attention, language, or dialogue. See [Direct Communication v0](docs/specifications/DIRECT_COMMUNICATION_V0.md).


## Conversation sessions

Direct messages can be grouped into persistent, location-bounded sessions. Sessions track participants and ordered turns and expose a bounded recent-message context window. They do not yet generate dialogue or model attention. See [Conversation Sessions v0](docs/specifications/CONVERSATION_SESSIONS_V0.md).


## Dialogue cognition interface

A provider-independent dialogue interface now lets a replaceable cognitive provider choose to initiate a conversation, reply within an active session, or take no action. Requests are grounded in the acting inhabitant's own bounded memories and recent session context; candidate data does not expose other inhabitants' private state. The interface is not yet connected to a production LLM or an autonomous world scheduler. See [Dialogue Cognition Interface v0](docs/specifications/DIALOGUE_COGNITION_INTERFACE_V0.md).


## Autonomous social scheduling

Inhabitants can receive periodic, persisted opportunities to consider social contact. The scheduler discovers co-located candidates, prioritizes an active conversation when its latest turn is addressed to the inhabitant, and delegates the choice to the replaceable dialogue provider. A character can still choose not to speak. The application runner must currently invoke the scheduler as simulation time advances. See [Autonomous Social Scheduling v0](docs/specifications/AUTONOMOUS_SOCIAL_SCHEDULING_V0.md).


## World simulation scheduler

A deterministic round-robin world runner dispatches one inhabitant action per tick. Action duration advances the shared virtual clock and physiological needs for all supplied inhabitants in the same SQLite transaction; optional autonomous social checks run at the resulting simulation time. This is sequential event-driven scheduling, not simultaneous action resolution. See [World Simulation Scheduler v0](docs/specifications/WORLD_SIMULATION_SCHEDULER_V0.md).



## Biological age progression

Biological age advances in fractional virtual days for every inhabitant included in a world tick. Life stages are derived from configurable age thresholds in `world.properties["life_stage_thresholds_days"]`; transitions are recorded as world events and committed atomically with the simulation step. The default thresholds are coarse experimental categories, not medical or developmental facts. See [Biological Age Progression v0](docs/specifications/BIOLOGICAL_AGE_PROGRESSION_V0.md).


## Physical development

Characters may carry individualized physical-development profiles with configurable birth and adult height/weight endpoints. The deterministic development engine advances measurements along a smooth age curve, with growth moderated by current health, hunger, and thirst. Profiles are opt-in; no physical measurements or growth assumptions are invented for characters without one. This is an experimental coarse model, not a validated human growth or nutrition model. See [Physical Development v0](docs/specifications/PHYSICAL_DEVELOPMENT_V0.md).


## Physical condition

An optional physical-condition record can represent skeletal muscle mass, fat mass, and baseline strength/endurance capacities. A deterministic assessment combines these capacities with current health and energy/need state to estimate current effective capability. The model is opt-in and does not invent body composition for characters without measurements. It is a coarse simulation abstraction, not a clinical or sports-science prediction. See [Physical Condition v0](docs/specifications/PHYSICAL_CONDITION_V0.md).


## Ownership awareness

Inhabitants form evidence-backed beliefs about the ownership of objects they can directly observe. Unowned objects are distinguished from objects whose ownership is simply unknown, and later observations can supersede earlier beliefs. This is a limited perception model: it does not yet simulate social recognition, disputed claims, requests, or negotiation. See [Ownership Awareness v0](docs/specifications/OWNERSHIP_AWARENESS_V0.md).


## Resource ownership

World objects can be unowned or explicitly owned by an inhabitant. A character may claim an unowned object in the same location or transfer an owned object to another co-located inhabitant. Successful ownership changes are event-recorded and committed atomically with the world snapshot; quantity and location are unaffected. This is an ownership primitive, not yet trade, money, theft, law, or a complete property-rights model. See [Resource & Ownership v0](docs/specifications/RESOURCE_OWNERSHIP_V0.md).


## Exercise and physical adaptation

Inhabitants with an explicit physical-condition profile can perform strength or endurance exercise. Sessions add training stimulus and acute fatigue, consume normalized energy, and produce gradual recovery-linked changes to modeled capacity; all inhabitants recover over shared world time. The parameters are coarse experimental tuning values, not validated physiology. See [Exercise & Physical Adaptation v0](docs/specifications/PHYSICAL_ADAPTATION_V0.md).


## Ownership requests

Inhabitants can create persistent, co-located requests to the current owner of an object. The request is delivered as a reported personal memory to the owner, but it does not transfer the object. The owner must explicitly accept or decline; acceptance transfers ownership and decline leaves it unchanged. Both participants keep separate personal memories, and the request plus its resolution are persisted atomically. Silence leaves a request pending. This is currently an explicit service API, not yet autonomous decision-making. See [Ownership Requests v0](docs/specifications/OWNERSHIP_REQUESTS_V0.md).


## Autonomous ownership responses

An optional owner-side decision provider can evaluate incoming ownership requests using the owner's own bounded context and choose to accept, decline, or defer. The provider cannot mutate world state; accepted decisions pass through the ownership service's validation and atomic persistence. The optional scheduler can run during world ticks and uses persisted per-owner cooldowns. No production LLM provider is enabled by default. See [Autonomous Ownership Responses v0](docs/specifications/AUTONOMOUS_OWNERSHIP_RESPONSES_V0.md).


## Social reactions to ownership outcomes

Ownership request responses can optionally trigger two independent, actor-specific social assessments. Each participant's provider sees only that participant's own traits, goals, relationship views, and recent memories, then proposes small directional changes to familiarity, trust, affection, and respect. There is no hard-coded rule that acceptance is always positive or refusal always negative. Both reactions, relationship snapshots, personal memories, and events are persisted in the same transaction as the request outcome. Without a configured reaction provider, no relationship values are changed. See [Social Reactions v0](docs/specifications/SOCIAL_REACTIONS_V0.md).


## Relationship Continuity v0

Direct messages record directional interaction history for both participants: first and last interaction timestamps, initiated-message counts, and received-message counts. Message delivery, both character snapshots, recipient memory, and the interaction event are committed atomically. These counters are descriptive history only: messaging does not automatically increase familiarity, trust, affection, or respect. Callers may provide a simulation timestamp; wall-clock UTC is used only when no timestamp is supplied. See `docs/specifications/RELATIONSHIP_CONTINUITY_V0.md`.


Direct communication can optionally use `SocialReactionEngine` to assess each participant's private interpretation independently. The provider sees the same message content but receives only the subject's own traits, goals, relationships, and recent memories. Reactions and private memories are committed atomically with delivery. The feature is opt-in; without a provider, no relationship scores change.


## Social Conflict v0

Direct-message interactions can optionally be assessed for conflict independently from each participant's perspective. A conflict episode is created when at least one participant perceives conflict; another participant may see the same exchange as ordinary disagreement. Each perspective stores subjective severity, stance, and private note. Only participants who perceive conflict receive a private conflict memory. Episodes and their identification event are persisted atomically with message delivery. Without a configured conflict provider, no automatic conflict detection occurs. This is an experimental perception interface, not a validated psychological model. See `docs/specifications/SOCIAL_CONFLICT_V0.md`.


## Conflict Dynamics v0

Active interpersonal conflicts can evolve through later direct interactions. Each participant independently updates their tension, may recognize a conflict later, and may maintain, resolve, or withdraw from it. The episode remains active while at least one participant still considers it ongoing; private notes and memories remain participant-specific. This is provider-driven and opt-in, with no automatic time decay or forced reconciliation. See `docs/specifications/CONFLICT_DYNAMICS_V0.md`.


## Social Motivation v0

Characters can maintain their own evolving social intentions, such as reconnecting with a particular person, seeking company, avoiding someone, or finding allies. Motivation kinds are extensible and provider-generated rather than hard-coded. Each character's motivations are reassessed from their own traits, goals, relationships, and recent memories; active records retain stable identities and can be explicitly completed or abandoned. The engine does not force social interaction or convert motivations into actions. See `docs/specifications/SOCIAL_MOTIVATION_V0.md`.


## Autonomous Social Initiative v0

Dialogue providers receive each actor's active social motivations and may cite one when proposing a message. The engine validates that the motivation is active, belongs to the actor, and—when target-specific—matches the selected recipient. The originating motivation ID is recorded on the interaction event. Motivations inform but never force contact; spontaneous dialogue remains possible. See `docs/specifications/AUTONOMOUS_SOCIAL_INITIATIVE_V0.md`.


## Social Opportunity Discovery v0

An inhabitant can consider visiting a socially relevant location using only its own learned map, active social motivations, relationship records, and bounded personal memories. Suggestions are validated against known reachable routes and known acquaintances. Discovery is a proposal only: it does not move the inhabitant or guarantee an encounter or response. See [Social Opportunity Discovery v0](docs/specifications/SOCIAL_OPPORTUNITY_DISCOVERY_V0.md).


## Autonomous Social Mobility & Encounters v0

An optional world-level social mobility scheduler connects actor-specific opportunity discovery to movement along personally known routes and a mutually assessed, location-bounded encounter. Each participant independently receives only their own traits, relationship view, and recent memories; a message is delivered only when both choose to engage. Movement uses the authoritative simulation engine and virtual time. The scheduler is opt-in and has a persisted per-inhabitant cooldown. This v0 performs one known route step per eligible check; it does not yet model continuous travel, physical visibility, hearing, crowd density, or non-message encounters. See [Autonomous Social Mobility & Encounters v0](docs/specifications/AUTONOMOUS_SOCIAL_MOBILITY_ENCOUNTERS_V0.md).


## Autonomous Daily Activity v0

An optional provider-driven scheduler lets inhabitants choose locally available work, study, leisure, shopping, household, or other environment-defined activities, move toward destinations on their personally learned map, or do nothing. Activity execution uses the authoritative action pipeline, consumes virtual time, advances physiology, records events and memories, and persists a per-inhabitant cooldown. Activity categories are extensible labels: this does not yet implement wages, purchases, inventory exchange, employers, production, or recurring commitments. See [Autonomous Daily Activity v0](docs/specifications/AUTONOMOUS_DAILY_ACTIVITY_V0.md).


## Economic foundations v0

Characters can hold currency-specific wallets backed by integer minor-unit balances. Explicit system funding and market purchases are recorded as balanced, append-only ledger transactions with idempotency keys. A character can list a whole owned object at its current location; another character physically present there can buy it, atomically transferring money and ownership. This is a transactional foundation, not yet firms, dynamic pricing, credit, or a complete market economy. Employment, wages, inventory, and production now have separate experimental foundations. See [Economic Foundations v0](docs/specifications/ECONOMIC_FOUNDATIONS_V0.md).


## Inventory and resource exchange v0

The experimental inventory layer stores stackable resources in integer quantities with explicit units, ownership, and physical locations. Carried stacks follow their owner during committed movement; listed stock remains stored at its market location. Inhabitants can hand over full or partial stacks, reserve quantities in local offers, and buy partial quantities with money and resource ownership settled atomically. Scenario provisioning is explicit and event-audited. Carrying capacity, weight limits, containers, spoilage, and autonomous market discovery are not implemented yet. See [Inventory & Resource Exchange v0](docs/specifications/INVENTORY_RESOURCE_EXCHANGE_V0.md).


## Production foundations v0

Scenario-defined recipes can reserve locally owned input resources and turn them into output stacks after a declared amount of virtual simulation time. Reservations protect materials from transfers and new market offers; cancellation releases them without consuming inputs. Optional facility requirements are checked at the production location. The optional production engine advances with world scheduler ticks and persists progress/completion idempotently. This is a production primitive, not yet labor-dependent production, machine capacity, or full industrial supply chains. See [Production Foundations v0](docs/specifications/PRODUCTION_FOUNDATIONS_V0.md).


## Employment, autonomous labor, and shift operations v0

Characters can post local vacancies with explicit wages, skill requirements, and optional recurring weekly schedules. Inhabitants independently consider vacancies, apply, evaluate co-located applicants, work, take unpaid breaks, or leave contracts. Scheduled contracts generate persistent shifts with attendance grace periods, missed-shift outcomes, bounded overtime, and continuous-work limits.

Work and breaks are authoritative simulation actions: virtual time advances by the actual duration, all inhabitants progress through normal physiology and biological aging, and occupational exertion adds coarse fatigue. Work records, contract accrual, shift totals, employer debit, worker credit, balanced ledger entries, events, and world/character snapshots commit in one SQLite transaction. Replayed action IDs cannot duplicate work or payroll.

The model remains experimental: weekly rosters do not include holidays or daylight-saving rules; overtime is paid at base rate; there are no taxes, benefits, leave, labor law, employer organizations, or automatic break enforcement. See [Autonomous Labor Participation v0](docs/specifications/AUTONOMOUS_LABOR_PARTICIPATION_V0.md) and [Labor Time, Shifts & Attendance v0](docs/specifications/LABOR_TIME_SHIFTS_ATTENDANCE_V0.md).


## Organizations & labor-driven production v0

Organizations are persistent economic actors with their own non-overdraft treasury accounts, founder/manager/worker memberships, location-bound facilities, and separately owned resource stock. Managers can provision audited starting stock and create production orders against scenario-defined recipes. Orders reserve inputs and advance only when active members physically present at the facility contribute labor; declared skills affect credited productive time through an experimental bounded coefficient. When required labor is complete, reserved inputs are consumed and organization-owned output is created atomically with the final contribution and events. Facility capacity limits simultaneous active orders, and cancellation releases reservations. This is an organization and labor-gated production foundation: it does not yet connect organization membership to the existing character-employer employment contracts or payroll. See [Organizations & Labor-Driven Production v0](docs/specifications/ORGANIZATIONS_LABOR_DRIVEN_PRODUCTION_V0.md).


## Organization-integrated employment and productive work

Organizations may now employ workers through manager-authorized job postings and pay wages from their own treasuries. An authoritative worker action may advance organization production and payroll in a single SQLite transaction, with validated facility, membership, skill, work time and production reservations. Subsequent enterprise operations add local procurement, sales and bounded insolvency assessment. See [Organization-Integrated Employment & Productive Work v1](docs/specifications/ORGANIZATION_INTEGRATED_EMPLOYMENT_V1.md).


## Autonomous enterprise operations

Organization managers can create local offers from production stock; residents or other organizations can buy quantities with audited, balanced treasury settlement. Offers reserve inventory against production inputs. Enterprises can record operating expenses, inspect ledger-derived cash flow, and move between active and policy-defined liquidity-insolvent states. An optional, provider-independent manager decision scheduler acts through validated world operations and does not expose inhabitants' private memories. See [Autonomous Enterprise Operations v0](docs/specifications/AUTONOMOUS_ENTERPRISE_OPERATIONS_V0.md). This is a bounded prototype, not yet a full market with credit or bankruptcy.


## Supply chain and inter-facility logistics

Organizations can plan recipe-specific resource shortages, purchase locally offered stock within treasury limits, and dispatch resource quantities between their own facilities over personally learned, authoritative world routes. Cargo exists as persisted in-transit stock until virtual-time arrival; deliveries and dispatches are transactional and idempotent. See [Supply Chain & Logistics v1](docs/specifications/SUPPLY_CHAIN_LOGISTICS_V1.md). This does not yet support remote inter-organization purchases or real vehicle transport.


## Remote enterprise trade and freight agreements

Independent organizations can negotiate remote, escrow-funded trade with identified carriers. Seller stock remains reserved until dispatch, a real carrier employee must be present and know a valid route, and buyer stock and merchant/carrier settlements occur only after virtual transit. Undispatched funded agreements default with automatic escrow refunds. This remains an abstract carrier assignment rather than physical vehicle/driver travel. See [Inter-Enterprise Freight v1](docs/specifications/INTER_ENTERPRISE_FREIGHT_V1.md). An eventual full-world experiment is specified in [Civilization Integration Experiment v1](docs/experiments/CIVILIZATION_INTEGRATION_EXPERIMENT_V1.md); it is not yet implemented or executed.
\n\n## Enterprise credit and operating strategy\n\nOrganizations can extend actual treasury-backed fixed repayment loans, service installments in virtual time, record missed-payment defaults, and repay arrears. A deterministic local inventory policy can buy stock or list surplus using only the same bounded requests as replaceable provider implementations. This is not yet a multi-creditor bankruptcy or sophisticated price-discovery model. See [Enterprise Credit & Strategy v1](docs/specifications/ENTERPRISE_CREDIT_STRATEGY_V1.md).\n

## Civilization experiment runner and optional OpenRouter Nemotron

A new headless experiment builds a 3-settlement world with parametrized population, enterprises and initial resources, advances the normal world scheduler, restarts from SQLite midway, and saves daily ledger/inventory metrics for independent audits. It runs without LLM calls by default. Optional `nvidia/nemotron-3.5-super-vl:free` decisions use OpenRouter's NVIDIA-only routing, reasoning continuation and explicit call/token budgets; credentials are read only from `OPENROUTER_API_KEY`. Start with the [experiment runbook](docs/experiments/OPENROUTER_NEMOTRON_RUNBOOK.md). This is an early integration harness, not a completed proof of self-sustaining civilization.


### GitHub Actions live Nemotron smoke

An opt-in **OpenRouter Nemotron live smoke (manual)** workflow is available from the Actions tab. It uses the repository's `OPENROUTER_API_KEY` Actions secret, tests a tiny 1-day scenario with strictly bounded API attempts, fails if no validated model response arrives, and uploads only sanitized metrics. It does not run automatically for PRs. Details: [Nemotron runbook](docs/experiments/OPENROUTER_NEMOTRON_RUNBOOK.md).


## LLM decision reliability
The OpenRouter adapter uses strict JSON decision parsing, a single optional bounded format-repair request, isolated transient reasoning continuation, and usage accounting for all attempts. Only validated proposals may reach the authoritative enterprise engine. See [LLM Decision Reliability v1](docs/specifications/LLM_DECISION_RELIABILITY_V1.md). The first real Nemotron live smoke passed on November 11, 2026 but produced only a `no_action` and one rejected response, not a successful commercial action.


## Civilization Integration Experiment v2 (staffed economy)

Use `python -m app.experiments.civilization --integrated-economy --days 90 --residents 40 --enterprises 8` to include actual employment contracts, staffed production, wage ledger transfers and market decisions alongside the existing ordinary world scheduler. This optional scenario enforces worker presence and resource/payroll constraints and audits stock changes against completed recipe inputs and outputs. The CI gate runs a short deterministic integrated smoke, **not** a completed 90-day scientific experiment. See [v2 experiment specification](docs/experiments/CIVILIZATION_INTEGRATION_V2.md).


### Integrated economy timing and Nemotron comparison

The integrated experiment now targets an **authoritative number of virtual days**, not a fixed count of agent actions: different actions advance virtual time by different durations. A manual, secret-backed [seven-day Nemotron comparison workflow](.github/workflows/civilization-nemotron-comparison.yml) runs matched deterministic and OpenRouter scenarios with the same seed and capped 3/5/10 model attempts. The real model is never called during PR CI. See [analysis of the first completed seed-77 long run](docs/experiments/ANALYSIS_SEED77_90D.md) for the previous 355-day timing confounder.


## Voluntary workplace attendance and enterprise economic intent

The integrated experiment can now propose **voluntary** workplace commutes from worker/manager livelihood context and each person's own learned routes. Movement, duration, knowledge and needs are mediated through the real simulation engine, never teleportation. Nemotron's replaceable enterprise provider also receives bounded cues from only existing local market offers and owned inventory to compare potential actions with doing nothing. See [work attendance specification](docs/specifications/VOLUNTARY_WORK_ATTENDANCE_V1.md).


### Finite food and water in the experiment

The integrated experiment now explicitly seeds finite public food/water at the three settlements and permits workers to meet urgent bodily needs via ordinary authoritative `eat`/`drink` actions before considering a commute. It records consumption and ensures public reserves never increase without provenance. The experiment remains an **endowed community** and not a resource-renewing self-sustaining society; see [work attendance specification](docs/specifications/VOLUNTARY_WORK_ATTENDANCE_V1.md).


**Measured livelihood field result (seed 77):** a seven-day finite-food/water scenario completed 16 paid production orders versus 8 in the earlier unprovisioned scenario, while recorded worker absence dropped from 44 to zero. There were still **zero commute attempts**, and manager absence became the main remaining work constraint. These are scenario results, not proof of a self-sustaining economy. [Read the paired field report](docs/experiments/ANALYSIS_LIVELIHOOD_SEED77_7D.md).


### Default OpenRouter model — Nemotron 3 Ultra (free)

As of November 11, 2026, ACE's optional OpenRouter integration defaults to `nvidia/nemotron-3-ultra-550b-a55b:free` rather than the historical Nemotron 3.5 Super VL model. The provider adapter stays replaceable and offline CI never calls external models. The model ID is recorded in experiment manifests; earlier smoke results continue to refer to the old model. See the [OpenRouter runbook](docs/experiments/OPENROUTER_NEMOTRON_RUNBOOK.md).


**Ultra endpoint diagnosis:** The first manual Nemotron 3 Ultra smoke returned two empty completions (no valid model decision). ACE now supports a single budgeted reasoning-disabled retry on empty output, with only allow-listed finish status and reported token-count telemetry. The feature is covered by fake-client tests; a successful real-provider rerun has not yet been verified. See [Nemotron runbook](docs/experiments/OPENROUTER_NEMOTRON_RUNBOOK.md).


### RouterAI paid provider (current)

ACE's optional enterprise LLM now uses **[RouterAI](https://routerai.ru)** at `https://routerai.ru/api/v1`, with **`qwen/qwen3-30b-a3b-instruct-2507`** as the inexpensive, non-thinking default. `--provider routerai --llm-model <MODEL_ID>` selects another paid model (including `google/gemma-4-31b-it` or `deepseek/deepseek-v3.2`) without modifying the engine. The old CLI option `--provider openrouter` is a compatibility alias to RouterAI; it no longer contacts OpenRouter. Supply a separate `ROUTERAI_API_KEY` only when intentionally invoking paid inference. Old keys and NVIDIA-only routing are not reused. Manual CI workflows choose the model and cap paid calls; all push/PR tests remain offline. See [RouterAI paid runbook](docs/experiments/ROUTERAI_PAID_RUNBOOK.md). Older Nemotron references are historical experiment notes, not the active default.


### Controlled Qwen vs Gemma enterprise evaluation

The optional [paired enterprise model benchmark](docs/experiments/ROUTERAI_QWEN_GEMMA_PAIRED_PROTOCOL.md) feeds **identical locally observed enterprise requests** to two RouterAI models on independent SQLite snapshots. Each decision undergoes real ACE authoritative market validation; output reports model validity, legal actions, listings/purchases, firm balance changes, latency and reported tokens, with no private reasoning or databases in artifacts. The benchmark's real API workflow is explicitly authorized and limited to five calls per model.


**Verified Qwen vs Gemma paired study (2026-11-11):** Both paid RouterAI models returned **5/5 valid, successfully executed enterprise decisions** on the same five actor-local observations. Qwen created three offers and bought grain/ore in two affordable cases; Gemma created five offers and bought nothing. All decision executions passed cash/material audit. This illustrates genuine policy divergence, **not proof of superior profits or long-run outcomes**. Further paid experiments require manual dispatch. See [full paired study](docs/experiments/ANALYSIS_ROUTERAI_QWEN_GEMMA_PAIRED_V1.md).


### Fourteen-day wage-funded local-market comparison

The [wage-funded demand study](docs/experiments/ROUTERAI_FORTNIGHT_WAGE_DEMAND.md) tests repeated Qwen/Gemma enterprise decisions in independent 14-day ACE markets. Workers receive **real wages** and publish anonymous local demand; real company listings are sold only through authenticated, transactionally settled purchases. The comparison checks ledger balance and conservation across company **and personally held** stock. Initial capital and raw goods are endowed; resulting cash contribution is **not** net profit. Purchasing goods does not yet physiologically consume them. Real API calls use explicit bounded, user-authorized workflow dispatch.


**Fourteen-day live wage-funded market results (2026-11-11):** On identical initial worlds, Qwen3 and Gemma4 each made 28 valid RouterAI decisions. Gemma's listings generated **8 real employee purchases worth 1,095 minor RUB**, versus Qwen's zero purchases; the firms paid 2,200 and 1,200 minor RUB in wages, respectively. Both scenarios remained cash-flow negative after wages, so this is **not a net-profit verdict**. Both passed account and inventory conservation. The paid push trigger has been disabled; future calls are manual only. [Read the full measured report](docs/experiments/ANALYSIS_ROUTERAI_FORTNIGHT_QWEN_GEMMA.md).


### Reserve-aware offers and paid household food

Enterprise managers receive their **own local available/unreserved stock** and the IDs of their own active listings, and may cancel/reprice those offers through the same transactional authority as normal listings and purchases. In the wage-funded scenario, a resident who has **actually purchased flour** can eat one personally carried unit when hungry. ACE atomically decrements owned food and bodily hunger, records a causal event and deduplicates repeat attempts. Conservation audits now account for real consumption as distinct from stocked goods. See [reserve-aware commerce specification](docs/specifications/RESERVE_AWARE_COMMERCE_AND_OWNED_FOOD_V1.md). This does not yet establish sustainable food production or net accounting profits.


### Two Windows CI runners

Fast regression runs in parallel: Python 3.11 on EPYC (`ace-vps`) and Python 3.12 on `dedik` (`ace-heavy`). The full offline Python 3.11/3.12 suite and manual long economy stress use the dedicated High-CPU runner via `ace-heavy`. Both preserve serial 4-worker pytest execution on a 4-vCPU runner and never use generic `self-hosted` targeting. See [dual-runner setup and troubleshooting](docs/DUAL_RUNNER_CI.md). An idle Ryzen fast-test overflow is not currently automatically scheduled; labels are eligibility, not priority.

### Matched local price and wage-cash-flow experiment

The opt-in offline `python -m app.experiments.local_price_experiment --output price-study --seed 77 --days 30 --baseline-price-minor 95 --treatment-price-minor 120` compares different **initial asking-price policies** while keeping matched finite resource, money, physiology and voluntary purchase/work rules. Retail authority and purchase validation remain unchanged; neither an apparent revenue gain nor conserved money proves long-term economic sustainability. See [the experimental specification](docs/specifications/LOCAL_PRICE_CASHFLOW_SENSITIVITY_V1.md).


### Multi-seed ecological price-robustness matrix

Run `python -m app.experiments.price_regime_matrix --output price-regimes --days 30 --seed 77 --seed 88 --regeneration 0 --regeneration 1` to compare actual paid-food, wage-backed market and liquidity outcomes under two matched price policies across both seeds and independent ecological regimes. The result reports exact treatment-minus-control differences and seed sign counts by regeneration, never claiming equilibrium or self-sufficiency. All world transitions still use authoritative ACE rules. [Study specification](docs/specifications/PRICE_REGIME_ROBUSTNESS_MATRIX_V1.md).


### Opt-in actor-local LLM enterprise decisions in renewable economy

The 2–90-day physical renewable scenario now accepts a replaceable `enterprise_provider` through the existing authoritative `EnterpriseEngine` boundary. Deterministic enterprise policy stays the default for reproducible offline CI; the **manually invoked** [live RouterAI economic workflow](.github/workflows/renewable-live-llm-manual.yml) allows 1–6 budgeted real firm proposals in a three-day scarcity market, with no free food, no private buyer wallets exposed, no unaudited financial transfers and no automatic paid calls on a PR or push. Full and fast CI now run **concurrently across EPYC and dedik**, each covering Python 3.11/3.12. [Specification](docs/specifications/LLM_RENEWABLE_ENTERPRISE_INTEGRATION_V1.md) and [CI routing](docs/DUAL_RUNNER_CI.md). This does not yet replace deterministic household or labor decisions with LLM cognition.


### Actor-private LLM residents: work, food, harvesting and rest

The renewable economy accepts an opt-in single shared-budget `resident_provider` across real work attendance, local ecological extraction, personally earned-wage food purchases and real physical recovery. Typed provider proposals use only the requesting resident's own observation and remain subordinate to authoritative ACE transactions; default policy is fully offline and deterministic. Manual [paid RouterAI economy workflow](.github/workflows/renewable-live-llm-manual.yml) now authorizes a separately bounded 1–6 firm and 1–6 resident requests, with no automatic API calls. Model errors and invalid proposals fall back to the existing actor-local deterministic policy and are counted in aggregates. See [resident LLM specification](docs/specifications/ACTOR_PRIVATE_LLM_RESIDENT_DECISIONS_V1.md). This is not yet persistent autobiographical planning or generalized social cognition.


### Longitudinal, actor-owned economic experience

Opt-in LLM residents now carry their own evidence-backed economic memories across virtual days. After authoritative local purchases, extraction and recovery journals commit, ACE records only verifiable first-hand outcomes with replay-stable IDs and maintains a durable, memory-linked private intention (food access, physical recovery or local extraction). Subsequent work, household, harvest and care prompts can consult at most four prior experiences **belonging to that exact actor**; no other wallets, global event log or raw observer report is injected. Memory changes no money, stock, hunger, authority or provider costs; deterministic fallback and offline CI are preserved. [Specification](docs/specifications/PRIVATE_RESIDENT_EXPERIENCE_AND_INTENTIONS_V1.md).


### Ledger-backed enterprise cash discipline

The renewable economy supports optional `--adaptive --firm-cash-discipline`: each firm receives a replay-stable **day-close** of its own realized sales, paid wages, other operating net, financing and reconciled treasury. A cautious replaceable policy can lower the firm's asking quote by five minor RUB following cash pressure and a period without actual sales. This is **not net profit or legal bankruptcy**: unknown input costs, outstanding obligations and opening endowments remain explicitly outside the signal. The actual market and payroll still use authoritative ACE transactions; firm observations never expose residents' wallets or another enterprise's treasury. [Specification](docs/specifications/ENTERPRISE_CASH_RESILIENCE_PRICING_V1.md).


### Real enterprise defaults and recoverable procurement/credit restrictions

A genuinely defaulted **borrower** is now blocked from taking new company credit or making discretionary company procurement, with checks inside the authoritative lending and purchase transactions. The firm can still sell owned inventory, receive legitimate revenues, pay workers and repay existing debt. Fully repaying every defaulted loan restores operations without creating cash or forgiving obligations. Enterprise decision providers see only aggregate **own** loan exposure, not another company's treasury or residents' wallets. Exact previously committed transactions remain replay-safe; loan default is not legal bankruptcy. See [contractual default and workout specification](docs/specifications/ENTERPRISE_DEFAULT_WORKOUT_CONTROLS_V1.md).


### Firm production restraint and real-cash recovery

In ACE, an actually defaulted unpaid enterprise loan now prevents **new production orders** in addition to new borrowing and discretionary company purchases. Managers (deterministic or replaceable LLM) can voluntarily pause or resume new production through typed, idempotent, authorized decisions. The policy is persisted and enforced in the authoritative order-creation transaction. Existing production orders, wages, held inventory, sales and existing debt do **not** disappear; actual debt repayment can restore capacity, but a voluntary pause still requires manager action to lift. No automatic bankruptcy, layoffs, credit creation or debt forgiveness. See [production continuity specification](docs/specifications/ENTERPRISE_PRODUCTION_CONTINUITY_V1.md).


### Autonomous own-cash crisis strategy (opt-in)

With `--adaptive --firm-cash-discipline --firm-crisis-management`, an enterprise can react to **two actual negative operating cash-flow periods** and a cash-pressure warning by proposing a voluntary pause on new production. It continues offering owned stock and adjusting local asking prices; after recent real sale receipts, two nonnegative cash-flow periods and relief of pressure, it can propose reopening. All manager actions use the existing authorized and replay-safe production controller; actual credit defaults independently prohibit new orders. No profits, debt repayments or consumer demand are invented. The stage remains model-provider-independent; no paid model calls are made by the default policy. See [recovery strategy specification](docs/specifications/OWN_FIRM_RECOVERY_STRATEGY_V1.md).


### Long-horizon, matched firm survival (30–90 virtual days)

A real economic research protocol now pairs a zero-public-food, wage-to-market baseline against its otherwise identical own-cash crisis-management treatment: `python -m app.experiments.firm_survival_study --output firm-survival --days 30 --seed 77 --regeneration-per-day 1`. The observer compares daily audited own-firm treasury closes, actual sales, paid meals, work, hunger, cash pressure, negative operating-cash periods and manager pause/resume events; no cross-world results are available to the agents. The new [offline long-run GitHub Actions study](.github/workflows/firm-survival-longrun.yml) executes a 30-day pair on PR changes and supports manual 30/60/90-day runs on the dedicated `ace-heavy` VPS. This is not a paid LLM test or evidence of universal profitability. [Specification](docs/specifications/FIRM_SURVIVAL_LONGITUDINAL_STUDY_V1.md).


### Wage → food circulation bottleneck audit

An observer-only [30–90-day scarcity/drought circulation study](docs/specifications/WAGE_FOOD_CIRCULATION_DIAGNOSTIC_V1.md) now partitions **actual actor-owned** pre-purchase opportunity into: not hungry, already holding paid food, no local flour listing, insufficient personal funds for local listings, or at least one genuinely affordable local listing. Daily summary correlates these categories with ordinary real completed work, physiological work refusal, unavailable production and paid sales; no artificially credited wages or free public food. Individual wallets are accessed for the owner's affordability observation but only anonymous aggregate counts are written, never provided to another actor or LLM. The [dedicated offline workflow](.github/workflows/wage-food-circulation.yml) compares actual 30-day drought and scarcity worlds on `dedik` and supports manual 60/90-day runs.


### Ubuntu-only ACE runners and matched physiology-to-food study

Both dedicated ACE self-hosted CI nodes now target **Ubuntu Linux**. EPYC `ace-vps` runs fast Python 3.11/3.12, while dedik `ace-heavy` runs full Python 3.11/3.12 and offline 30-day research. The two CI suites are independent; neither uses the laptop. See [Ubuntu CI routing](docs/DUAL_RUNNER_CI.md).

The next evidence-led economic stage records worker hunger/energy **before** real work opportunities, then pairs actual production, listing and paid-meal outcomes. A controlled [`initial_fatigue=True/False` 30-day study](docs/specifications/INITIAL_PHYSIOLOGY_SUPPLY_CAUSAL_PROBE_V1.md) changes no starting money, food, ecology or wage rules; it compares real bodily restrictions and economic circulation without treating observer reports as agent knowledge. Run `python -m app.experiments.physiology_supply_study --output physiology-study --days 30 --seed 77` or use the dedicated offline [research workflow](.github/workflows/physiology-supply-study.yml).


### Voluntary paid food before a shift

ACE households can now opt into `--prework-paid-market` (requires `--individual-households --paid-morning-care --paid-food-world-time` and the existing paid-care dependencies). A worker with real money and a previously listed, local flour offer may voluntarily purchase **before** work and independently eat via the existing time-consuming, personally owned food action. The morning transaction shares the household's same-day idempotency key and purchase checkpoint with afternoon trading, so no double charge or second purchase is possible. No wages, free food or physical recovery are invented. [Specification](docs/specifications/VOLUNTARY_PREWORK_PAID_FOOD_V1.md). A [real paired 30-day offline study](.github/workflows/prework-paid-food-study.yml) compares ordinary afternoon-only trade against opt-in prework access on Ubuntu `ace-heavy`.


### Executable work-to-food production gate audit

The opt-in [`work_food_pipeline_audit=True` observer](docs/specifications/WORK_FOOD_EXECUTABLE_PIPELINE_AUDIT_V1.md) counts actual pre-work contracts, local staffing, real payroll, own-firm recipe input reservations, production permissions and worker readiness without changing choices. Aggregate snapshots are connected to committed work, listings, locally affordable offers and genuine paid food. Reproduce the four-world 30-day observational comparison with `python -m app.experiments.work_food_continuity_study --output work-food-results --days 30` or use the [offline Actions study](.github/workflows/work-food-pipeline-study.yml). No favorable result is assumed in advance.


The [first completed 30-day work-food study](docs/experiments/ANALYSIS_EXECUTABLE_WORK_FOOD_30DAY_SEEDS77_88.md) found 30/30 late-period workplace attempts per world failed the worker bodily-readiness gate in all four matched worlds, with no completed shifts or paid meals during their final ten days. This is evidence about a current obstruction, not a proven unique cause or a successful intervention. [Python 3.11 and 3.12 CI](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43967259378): 569 passed on each.


### Voluntary same-day meals and nutrition-readiness observation

A resident may now opt to independently eat real, locally purchased flour **after** an afternoon purchase rather than retaining it until the next morning. `afternoon_paid_meals=True` runs an existing `eat_owned_flour` authoritative action with real elapsed world time, physiological updates for all inhabitants and the same one-paid-meal-per-day physical inventory constraint used by morning meals. It cannot fabricate food or cash, force meals, or bypass hunger and personal ownership checks. A companion read-only `nutrition_readiness_audit=True` reports only anonymous two-phase counts of private paid reserves, local affordable offers, approaching hunger limits and exhausted workers. [Specification](docs/specifications/SAME_DAY_PAID_NUTRITION_V1.md) · [Sixteen-world offline comparison](.github/workflows/same-day-nutrition-study.yml).


The [sixteen-world study](docs/experiments/ANALYSIS_SAME_DAY_PAID_NUTRITION_30DAY.md) found **no uptake** of afternoon meals in prework-first worlds. With real after-work shopping, afternoon meals occurred but reduced subsequent work and total nutrition while raising severe hunger in the matched 30-day fixture. This negative result is retained as evidence: additional voluntary choices must still account for shared, serialized time rather than inventing food or claiming better welfare.


### Real shared-clock care exposure and rotating voluntary recovery

An opt-in [serial care-clock audit](docs/specifications/SHARED_CARE_CLOCK_AND_ROTATION_V1.md) measures every instrumented real sleep or paid-food action's globally elapsed seconds, resulting worker-person time exposure, and crossings of the work-readiness thresholds. It reports anonymous aggregates only, never feeds global views to any resident or LLM, and makes no changes to physiology, payroll or inventories. A second opt-in policy, `recovery_order='rotating'`, rotates who receives the first *voluntary* rest opportunity each day, while retaining **all** serialized authoritative action duration. An [offline matched sixteen-world study](.github/workflows/care-clock-order-study.yml) compares sorted and rotating opportunities with and without same-day paid food. It does **not** implement parallel sleep or claim a beneficial effect before the study is measured.


The [completed sixteen-world care ordering study](docs/experiments/ANALYSIS_SHARED_CARE_CLOCK_ROTATION_30DAY.md) found no improved food or labor from daily rotation: in the initially fatigued, next-morning case completed shifts fell 8→3, paid meals 19→14, and severe hunger increased from 155 to 160 person-days per world. Other matched cases were unchanged. This motivates a separate, strictly validated transactional overlapping-sleep prototype rather than deleting elapsed time or forcing choices. [Python 3.11/3.12 Actions](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43979492833): 579 tests passed per version.


### Diagnosing the reproducible day-five food market cliff

An opt-in [afternoon purchase-order experiment](docs/specifications/DAY_FIVE_FOOD_PURCHASE_PRIORITY_V1.md) now tests whether the fifth-day drop in genuine paid meals/work follows from managers reaching the price of a single flour unit (five verified 20-minor fees against a 95-minor quote) and buying before employees in the existing lexicographically ordered retail queue. It compares the unchanged baseline with a voluntary worker-first postproduction purchase *opportunity*, backed by actual ledger and inventory operations, plus role-aggregated confirmed receipts. The [eight-world 30-day study](.github/workflows/afternoon-food-priority-study.yml) must complete before its outcomes can be claimed. Nothing gives workers free provisions, bypasses hunger policy or reveals private buyer data to other residents.


[Measured outcome](docs/experiments/ANALYSIS_DAY_FIVE_BUYER_PRIORITY_SEEDS77_88.md): in eight real worlds, verified manager purchases displaced all worker flour on day 5 under sorted ordering; offering workers voluntary turns first shifted the last work/purchase day to 10, but did **not** produce sustainable food or harvesting. This isolates a concrete deterministic allocation artifact and a later stock-renewal dependency without minting any money, food or forced choices.


### Real renewable extraction requires a timely private choice

A bounded [anticipatory local stock policy](docs/specifications/EARLY_LOCAL_HARVEST_AND_WINDOW_AUDIT_V1.md) raises the *optional* company-owned material target from one recipe batch to as many as twelve. Earlier 30-day harvest audits showed 90/90 zero harvest opportunities while owned raw input remained above the reactive target, usually with later manager hunger. A [paired sixteen-world investigation](.github/workflows/early-local-harvest-study.yml) now tests whether a real manager chooses to replenish local grain *before* becoming unable to act. Every harvested unit still requires a local finite source, personally feasible proposal, authorized inventory transfer and verified source receipt. The old defaults are unchanged; nutrition, markets and wages cannot be repaired by silently creating grain. The apparent duplicate totals from early/two-window/fresh-only flour configurations are not disconnected flags: their distinct manager decision, listing, and production-provenance paths have explicit regression tests.


The [measured anticipatory local harvesting study](docs/experiments/ANALYSIS_EARLY_LOCAL_HARVEST_30DAY.md) completed 16 actual 30-day worlds. Real extraction switched from 0 under the default one-batch target to 6–19 units in rested worlds using an explicitly larger input goal, but remained 0 for initially fatigued residents; food/work outcomes improved only slightly in the voluntary workers-first buying arm and still eventually collapsed. [Full Python 3.11 and 3.12 CI](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43989906050): 585 passed on each version. The default economy remains unchanged. The shortage is not a disconnected harvest API, and neither early harvest nor different listing windows create food without labor and ecological capacity.
