# Actor-private economic experience and persistent intentions v1

## Goal

Give resident decisions *durable personal history*, not an omniscient transcript.
This extends the already bounded LLM work, harvest, household and recovery
proposal interfaces, without changing their input/output schemas, physical
authority, autonomy constraints or the deterministic offline default.

## Durable evidence and intention

`ResidentExperienceEngine.record_day(world_id, day, at, actor_ids)` executes
**after** the day's authoritative household, renewable-harvest and recovery
journals are committed. Only completed, personally attributable outcomes from
`household_choice_outcomes`, `individual_harvest_decisions`, and
`daily_recovery_decisions` are eligible. A purchase proposal alone does not
prove a sale. Harvester "declined" is not a successful extraction. Recovery
"ate" is explicitly a **public** meal, not purchased inventory. This stage
does not synthesize work/payroll memories from a mere accepted proposal.

A deterministic UUID identifies a memory by world, individual, virtual day,
journal source and recorded outcome. Memory inserts use `INSERT OR IGNORE`
inside one SQLite transaction, so a restart/replay cannot duplicate first-hand
experience. The `character_memories` store remains authoritative and only
the resident owner can retrieve each record.

A compact `resident_private_intentions` table persists the resident's current
**evidence-derived guidance** (food access, physical recovery or locally
available harvest), linked to the exact committed memory that justified it.
A focus survives quiet days and may be replaced when new real events occur.
This is *not* an independently generated free-form life goal and never
automatically commands a world action. It is an early longitudinal scaffold
for subsequent individual planning.

## Model boundary

The optional `RouterAIResidentProvider.attach_experience(engine, world_id)`
binds one world-specific personal memory reader. For every actor request it
retrieves no more than four recent, tagged, personally experienced economic
records and the owner's private persisted intention. The request includes
`personal_history` **only in the explicitly enabled memory mode**. It does
not include other characters' memories, private wallets, hidden event logs,
global simulation state or an observer's aggregate economic report.

The LLM's current bounded personal action proposal is still validated by
its ordinary local policy schema and executed by the existing transaction
authority. Historical experience never makes an absent offer, inaccessible
food, unowned inventory or unavailable physical action executable. Budget
limits, deterministic per-actor fallback and strict isolation across requests
are unchanged.

`renewable_trial(..., resident_provider=provider)` enables first-hand
post-day recording and attaches the private reader to participating providers
that implement `attach_experience`. Custom injected providers that do not
implement that method continue to work. The opt-in report adds a count of
newly created experiences, not raw identity-linked memories.

The manually authorized RouterAI scarcity workflow automatically uses this
opt-in mechanism when residents are enabled, without increasing the existing
firm/resident caps (maximum six requests each). Standard CI stays offline,
using deterministic stubs and real two-day economic settlement.

## Verification and limitations

Tests verify an actual two-day individual economy, committed material/financial
conservation, bounded private history on subsequent decisions, crash-replay
idempotence, unknown actor rejection and per-actor model-prompt context.
This does not yet implement belief revision, cross-domain goal arbitration,
long-horizon plan search or human-like autobiographical summarization.
Python 3.11 and 3.12 fast/full GitHub Actions must succeed before merging.

## First-hand food access and short-lived reserve planning

The opt-in `--learn-local-food-shortages` policy records a private observation
when a hungry resident carries no purchased flour and sees no active local
flour offer during an actual early shopping opportunity. Memory IDs include
the world, owner, location and virtual day. Replay cannot duplicate an
observation. Lack of cash and a declined proposal are distinct cases.

Two observations in the preceding three days at the resident's current
location allow the existing two-unit reserve policy to consider buying before
work. The rule expires as evidence ages. The policy still needs an actual
visible offer, money in the actor's own wallet, and a successful transaction.
The afternoon and meal policies continue to use their usual decisions.
The study reports only aggregate observations and successful purchases that
the reactive hunger or ownership gate would have skipped.

Run `python -m app.experiments.food_access_experience_study --output learning-study --seed 77`.
Matched 30-day worlds compare reactive households against this local rule at
both stocked flour quotes on seeds 77 and 88. The regression also verifies a
case where personally observed shortages change a later real purchase,
including persistence, locality, expiry and the shared purchase checkpoint.
