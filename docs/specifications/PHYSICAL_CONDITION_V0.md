# Physical Condition v0

## Scope

This package adds an optional, explicitly supplied physical-condition record and a deterministic assessment of current capability:

- skeletal muscle mass and fat mass are stored separately;
- baseline strength and endurance capacities are normalized from 0 to 1;
- current health, energy, hunger, thirst, and exercise-related acute fatigue constrain effective capability;
- assessment is read-only and does not alter baseline composition or capacity;
- body composition is validated against total body mass;
- all state is part of the character snapshot and survives SQLite persistence.

No body-composition values or capabilities are fabricated when the optional record is absent.

## State

`BodyState.physical_condition` contains:

- `skeletal_muscle_mass_kg`: explicit skeletal muscle mass;
- `fat_mass_kg`: explicit fat mass;
- `strength_capacity`: baseline normalized strength capacity;
- `endurance_capacity`: baseline normalized endurance capacity.

The sum of skeletal muscle and fat mass cannot exceed total body mass. Remaining mass represents other tissues and fluids; this v0 does not attempt to model them separately.

## Assessment

The assessment returns baseline capacities and effective current values. The acute modifier is:

`current_factor = health × (0.35 + 0.65 × energy) × max(0, 1 − 0.5 × max(hunger, thirst)) × max(0, 1 − 0.5 × acute_fatigue)`.

Effective strength and endurance equal their respective baseline capacities multiplied by this factor. This is an intentionally coarse, transparent rule. It is not a physiological law or calibrated prediction.

## Explicit limits

This package does not simulate training adaptation, muscle hypertrophy/atrophy, fat gain/loss, body-fat distribution, sex- or age-specific norms, strength in physical units, aerobic/anaerobic systems, VO2 max, injuries, disease, or task-specific biomechanics. It also does not infer capacity from appearance or from height/weight alone.

The model is a data and assessment foundation for later exercise, work, fatigue, and recovery mechanics.


Exercise-related fatigue, training stimulus, and gradual adaptation are specified separately in [Exercise & Physical Adaptation v0](PHYSICAL_ADAPTATION_V0.md).
