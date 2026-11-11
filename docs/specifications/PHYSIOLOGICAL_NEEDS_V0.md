# Physiological Needs v0

## Scope

This is a deliberately small, deterministic first model of three continuously changing bodily needs. It is not a medical or scientifically calibrated human physiology model.

## State variables

All values are normalized from 0.0 to 1.0:

- `hunger`: 0 means satisfied; 1 means maximally hungry in this simplified model.
- `thirst`: 0 means hydrated; 1 means maximally thirsty in this simplified model.
- `energy`: 1 means fully energetic; 0 means depleted.

## Default rates

Rates are applied per simulated hour:

- hunger increases by 0.03;
- thirst increases by 0.05;
- energy decreases by 0.02.

These are prototype parameters, not empirical claims. `NeedsRates` allows them to be changed without changing the engine.

## Time semantics

The needs engine receives the duration of the attempted action in seconds. A ten-minute journey therefore advances needs by ten minutes, while a one-minute wait advances them by one minute. The values are clamped to [0.0, 1.0].

Needs advance on the private character copy before the atomic persistence commit. If persistence fails, the caller's live character state remains unchanged.

## Deliberate omissions

- Eating, drinking and sleeping actions.
- Metabolism, exertion, temperature, illness, injury and individual physiology.
- Threshold-driven behavior or automatic action selection based on needs.
- Scientific calibration of rates.

Those features should be added only after this time-based state update is stable.
