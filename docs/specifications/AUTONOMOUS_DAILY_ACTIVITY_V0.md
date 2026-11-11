# Autonomous Daily Activity v0

## Purpose
Provide a provider-independent decision layer for choosing everyday activities and moving toward known destinations. This is a reusable activity primitive, not a complete labor market, economy, household model, or schedule optimizer.

## Environment contract
A location may expose an `activities` list in `Location.properties`. Each entry has:
- `activity_id`: unique within that location;
- `category`: extensible label such as `work`, `leisure`, `shopping`, `study`, or `household`;
- `name`: human-readable activity name;
- `duration_seconds`: positive integer up to 24 hours;
- `energy_cost`: optional normalized energy cost from 0 to 1.

Only the activity options at the inhabitant's current location are passed to its provider. Remote location activity catalogues are never disclosed. The inhabitant may propose moving to another location only if that destination is reachable through its own learned map; after arrival, local options can be considered on a later check.

## Decision flow
1. The optional daily activity scheduler observes one inhabitant's current needs, traits, active goals, active social motivations, learned spatial map, bounded personal memories, and current local activity options.
2. A replaceable provider chooses `participate`, `move`, or `no_action`.
3. `participate` must reference an activity currently offered at the inhabitant's location. The authoritative action executor rechecks the option and validates its duration and energy cost.
4. `move` must target a location reachable through the inhabitant's known map. The scheduler executes only the next route edge through the normal simulation engine, which validates the actual exit and travel time.
5. Successful activity participation emits `activity.completed`, consumes configured virtual time, advances physiological and biological systems, applies the configured energy cost, and is recorded by the ordinary action/memory/event pipeline.
6. Per-inhabitant cooldowns are persisted in SQLite. The scheduler is optional and can be attached to `WorldSimulationScheduler`.

## Agency and invariants
- The provider cannot directly mutate world or character state.
- No activity is assigned by a fixed role; the provider selects among environment-defined opportunities or does nothing.
- No remote activity catalogue or another inhabitant's private cognition is exposed.
- The provider cannot bypass movement validation, local availability, action duration, or persistence.
- Rejected and unavailable activities do not consume virtual time or apply energy costs.
- The scheduler is provider-independent; no LLM vendor is required.

## Current limitations
- Activity definitions are authored in the environment; autonomous creation of businesses, jobs, services, or new activity types is not implemented.
- `work`, `shopping`, `leisure`, and similar categories are labels, not complete economic systems.
- There is no money, purchase transaction, inventory exchange, wage, employer, employment contract, production, or resource output yet.
- Activities are atomic time-consuming actions, not interruptible multi-stage commitments or recurring routines.
- The scheduler is optional and experimental; world scheduling is still sequential rather than simultaneous.

These boundaries keep the activity-selection and action-validation foundation testable while later packages add economic and institutional consequences.
