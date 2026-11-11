# Physical Development v0

## Scope

This package adds an opt-in, deterministic physical-growth baseline:

- each character may have an individualized physical-development profile;
- height and body mass can be initialized from the profile at the character's current age;
- measurements progress along a smooth age curve toward individual adult endpoints;
- current health, hunger, and thirst moderate positive growth;
- updates for the acting inhabitant and all supplied inhabitants are persisted atomically with the world step;
- physical-development updates are recorded as world events.

Characters without an explicit profile receive no invented height or weight and are not automatically assigned physical characteristics.

## Profile

A character's BodyState.physical_development may contain birth_height_cm, adult_height_cm, birth_weight_kg, adult_weight_kg, and growth_end_age_days. The defaults are illustrative configuration values, not population averages or medical reference values. Each inhabitant can have different endpoints and a different growth completion age.

## Growth curve

The engine uses the smoothstep function p = x²(3 − 2x), where x = clamp(age_days / growth_end_age_days, 0, 1). Nominal height and weight are interpolated between the profile's birth and adult endpoints using this progress value.

For each elapsed simulation interval, the difference between the nominal endpoint values is multiplied by a condition factor:

growth_factor = health × max(0.1, 1 − 0.5 × max(hunger, thirst)).

The result is clamped so measurements do not exceed the configured adult endpoints. This is a deliberately simple proxy: it is not a validated nutrition model, does not calculate body composition, and does not model weight loss or adult weight fluctuations.

## Persistence and events

A biology.physical_development_updated event is emitted when a profiled character's measurements are initialized or changed. The payload records previous and resulting measurements and the applied growth factor. Actor and non-actor updates are committed in the same SQLite transaction as the world step.

## Explicit limits

This package does not implement sex-specific or population-calibrated growth curves, genetics, inheritance, puberty-specific physiology, prenatal development, body composition, BMI, hydration-related mass changes, adult weight regulation, muscle/fat distribution, strength, endurance, physical capability changes, disease, injury, metabolic disorders, clinical nutritional states, or changes to cognition, personality, or social behavior.

The model is an engineering scaffold for later research, not a claim of biological realism.
