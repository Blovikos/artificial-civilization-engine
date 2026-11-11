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

## Basic consumption and sleep actions

The simulation supports three explicit actions:

- `eat` consumes one available `WorldObject` whose `properties` contain `consumable_type: food` and a positive `quantity`. Optional `hunger_relief` defaults to 0.25; optional `consumption_duration_seconds` defaults to 300.
- `drink` works the same way with `consumable_type: water`. Optional `thirst_relief` defaults to 0.25.
- `sleep` defaults to eight simulated hours and restores 0.8 energy after time-based needs have advanced. The world can override these with `sleep_duration_seconds` and `sleep_energy_recovery` properties.

Food and water must be present in the character's current location. Consumption decrements the object's quantity. Effects are applied at action completion, after needs have advanced for the action duration. These are prototype rules, not calibrated physiology. The deterministic policy does not yet choose these actions automatically.

## Deliberate omissions

- Metabolism, exertion, temperature, illness, injury and individual physiology.
- Threshold-driven behavior or automatic action selection based on needs.
- Scientific calibration of rates.

Those features should be added only after this time-based state update is stable.


## Needs-driven action selection v0

The baseline deterministic decision policy now considers basic needs before goal-directed movement:

1. If thirst is at least 0.6 and visible water with remaining quantity exists, choose `drink`.
2. Otherwise, if hunger is at least 0.6 and visible food with remaining quantity exists, choose `eat`.
3. Otherwise, if energy is at most 0.2, choose `sleep`.
4. Otherwise, pursue the highest-priority active goal when its destination is a currently visible exit.
5. If none of these choices is available, choose `wait`.

Only objects included in the current observation are considered. The policy does not inspect hidden locations or infer that an unseen resource exists. If a need is urgent but no matching resource is visible, the policy can still pursue an active goal; it does not yet plan a search for resources.

This is a transparent baseline for testing the autonomous decision loop, not a complete model of human motivation. Thresholds and priorities are prototype rules and should become configurable and more nuanced in later iterations.
