# Actor-local harvest feasibility and voluntary recovery order v1

## Why this follows the 30-day livelihood comparison

The [30-day paired livelihood study](../experiments/ANALYSIS_PRIVATE_LIVELIHOOD_30DAY_SEEDS77_88.md)
formed many resident food-reserve plans but changed no real purchase or
employment outcome; each scenario registered zero new harvests and no work
or paid meals in its final ten days. These are **results**, not proof of
one causal mechanism. The next experiment must distinguish missing natural
stock, adequate organizational stock, physical inability, low initiative
and voluntary choice at the moment of a real harvest opportunity.

## The actor-owned opportunity audit

An opt-in `HarvestFeasibilityAudit` writes one immutable actor-local
decision snapshot per (world, source, organization, day), using fields
already present in the legitimate `HarvestOpportunity` supplied by the
harvest scheduler:

- personally accessible local natural quantity and own firm's local raw stock;
- own energy, hunger and initiative at decision time;
- proposed quantity, an exclusive descriptive primary reason and **all**
  co-occurring threshold barriers.

The baseline provider's gate thresholds are read without changing them:
source quantity zero, own stock at the manager's own finite local target (one or two recipe batches), energy below 0.2, hunger
above 0.95, and initiative below 0.12. A nonzero proposal is separately
classified, even if a custom provider would disregard one of these
thresholds. The audit is an **observer measurement**, not a claim that every
reason is an enforced world-level rule or a proven counterfactual cause.

Observation and the actor-choice checkpoint commit together after any
authoritative harvest. If a real harvest committed before a crash while
the observation journal did not, replay reconstructs only the known
committed quantity and labels the predecision snapshot **unknown**; it
must never guess historical energy, hunger, initiative or natural stock.
Duplicate decision checkpoints cannot create new materials or memories.

Only daily aggregate counts are added to public experiment reports.
The per-actor journal remains in SQLite and is **never included** in
enterprise or other resident provider contexts.

## Targeted finite local input buffer counterfactual

The first 30-day readiness-audit run recorded **90 out of 90** manager
opportunities at the existing two-unit own-stock target, so the baseline
could not justify a new harvest under its own policy even when ecology
renewed. Co-occurring severe hunger and fatigue were also present. This
observation motivated an explicit **second** counterfactual, rather than
removing bodily safety checks.

With `harvest_reserve_batches=2`, the decision provider receives the
verified current firm's own production recipe input requirement multiplied
by two (four units in the current scenario) as its desired local stock.
This is a legitimate fact known to the firm's manager, not a forecast of
another firm's needs or global inventory. The resident may still decline
due to severe hunger, low energy or low initiative. Harvest remains capped
by actually available local renewable source stock, the ten-unit proposal
limit, and the regular authoritative organization/source transfer. No
resources are created. A larger buffer can cause unused extraction or
ecological pressure; improved sustainability is not assumed.

The default remains one recipe batch (two units), preserving existing
deterministic behavior. New world-level intent is opt-in and measured
against the unchanged reactive baseline.

## An explicit timing counterfactual

In the default `sorted` recovery schedule, actors receive their own
voluntary care opportunity in deterministic character-ID order.
`recovery_order="workers-first"` instead presents all current workers'
individual care decisions, followed by current managers' decisions.
The policy can refuse rest; the order does not prescribe whether anyone
sleeps. All decisions continue through the regular authoritative
`SimulationEngine.step` and its real action duration; every inhabitant
ages and experiences bodily needs during each **elapsed** world interval.
Replay uses the preexisting deterministic action result IDs and cannot
double-sleep or refund elapsed time.

The counterfactual changes scheduling *without* making up energy, food,
resources or money. It does **not** implement simultaneous sleeping:
serial time remains a limitation of the current scheduler. Any apparent
benefit from the reordered care opportunities must be tested with actual
subsequent harvest receipts, paid work, and meals, not with a declaration
that managers felt rested.

## Reproduction and falsification

Run:

```bash
python -m app.experiments.harvest_recovery_order_study \
  --seed 77 --days 30 --output harvest-order-77
```

The matched study repeats sorted care, workers-first care, and a two-batch local input buffer on seeds 77 and 88,
with the original tired initial condition and a separate rested-initially
counterfactual. For each matched pair the initial endowment is identical.
The fixture uses the same finite public food (zero), local stock, paid
purchase, payroll, enterprise strategy and renewable natural sources
as the previous livelihood study.

Reports compare real harvest, production, food, severe hunger,
voluntary sleep counts, late-period results and reconciled firm cash.
They retain per-day grouped barrier counts and archived full trial reports.
An unchanged outcome is a valid null result. No improved welfare,
rest realism, or ecological sustainability is assumed in advance.

## Validation and remaining limitations

The regression suite checks multi-barrier classification, true authority
and idempotent harvest receipts, crash recovery with an explicitly unknown
observation, real sequential sleep time and replay, and a short matched
cash-conserving experiment. GitHub Actions runs full suites under Python
3.11 and 3.12 before any merge.

Human errors, personality, social opinions, simultaneous action scheduling,
medical health, and actor-driven institutional scheduling remain distinct
future milestones. Any future overlap of sleep actions must settle
individual physiology and global time atomically, rather than hiding
multiple rest actions inside a zero-time batch.
