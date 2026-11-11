# Exercise & Physical Adaptation v0

## Scope

This package adds a small deterministic exercise loop for inhabitants who already have an explicit `physical_condition` profile:

- completed strength or endurance exercise is represented as an action with a duration and intensity;
- exercise adds a separate, persisted acute-fatigue value and a pending training stimulus;
- exercise consumes some normalized energy in addition to ordinary time-based need changes;
- fatigue recovers over elapsed simulation time;
- pending stimulus is gradually converted into small changes to the corresponding modeled capacity;
- strength stimulus may add a small amount of skeletal muscle mass, bounded by unallocated body mass;
- every inhabitant in a world tick receives fatigue recovery and adaptation over the same elapsed world time;
- state transitions are committed through the existing atomic simulation transaction.

Characters without an explicit physical-condition profile cannot perform this modeled exercise action. The system does not invent body measurements or capacities.

## Exercise action

Action type: `exercise`

Parameters:

- `exercise_type`: `strength` or `endurance`;
- `intensity`: number greater than 0 and at most 1; defaults to 0.5;
- `duration_seconds`: integer from 1 second to 6 hours.

Training stimulus is `intensity × duration_hours` and is accumulated separately for strength and endurance. Acute fatigue increases by `intensity × sqrt(duration_hours) × 0.25`, capped at 1. The normalized energy cost is `min(0.5, intensity × duration_hours × 0.15)`. Ordinary time-based needs advance for the action duration first; exercise energy cost and new fatigue/stimulus are then applied at completion.

These formulas are intentionally simple simulation parameters. They are not estimates of calories, metabolic expenditure, training zones, or real-world fatigue.

## Recovery and adaptation

For elapsed time in hours:

- acute fatigue is multiplied by `exp(-0.12 × hours)`;
- the fraction of each pending stimulus converted during the interval is `(1 - exp(-0.04 × hours)) × (1 - acute_fatigue_after_recovery)`;
- strength capacity increases by 0.01 per converted strength-stimulus unit;
- endurance capacity increases by 0.012 per converted endurance-stimulus unit;
- skeletal muscle mass increases by 0.015 kg per converted strength-stimulus unit, limited by the body's remaining mass after modeled skeletal muscle and fat.

Capacity values remain normalized to [0, 1]. Muscle mass never grows beyond total body mass. Pending stimulus decreases by the amount converted. Adaptation is gradual and recovery-linked; it does not occur as an immediate reward at the moment exercise is performed.

The current capability assessment applies an additional acute-fatigue penalty. Baseline capacity and current effective capability remain separate.

## World-time semantics

The acting inhabitant's prior fatigue and pending stimulus are advanced over the action duration. Other inhabitants included in the same world step receive the same elapsed-time recovery/adaptation. A completed exercise then adds new stimulus and fatigue to the actor. This preserves the scheduler's shared virtual-time model.

Adaptation changes are recorded as `PHYSICAL_ADAPTATION_UPDATED` events when modeled capacity or muscle mass changes at the event's reporting precision. Exercise itself is recorded in the action event payload.

## Explicit limitations

This is not a validated exercise-science or medical model. It does not model:

- exercise selection, sets, repetitions, external weights, movement mechanics, muscle groups, or technique;
- individual training history, age/sex-specific response, genetics, sleep quality, nutrition timing, or overtraining;
- real energy expenditure, heart rate, oxygen uptake, aerobic/anaerobic pathways, or strength in physical units;
- injury, pain, illness, or recovery impairment;
- fat loss/gain, body-weight energy balance, or body recomposition;
- diminishing returns, plateaus, detraining, or adaptation interference between exercise types.

The constants are provisional, transparent tuning values intended to test state flow, persistence, and causality. They must not be interpreted as physiological predictions. More detailed models should be introduced only with explicit assumptions and evidence.
