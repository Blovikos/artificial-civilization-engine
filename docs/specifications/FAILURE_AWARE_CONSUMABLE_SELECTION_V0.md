# Failure-Aware Consumable Selection v0

## Purpose

Use a small subset of structured action failures to prevent an inhabitant from blindly repeating an attempt that is still known to be invalid.

## Behavior

For eat/drink decisions, the policy checks personal experienced memories for a prior rejection of the same action against the same object due to `invalid_effect_configuration` or `invalid_duration`. It suppresses that candidate only when a fingerprint of the relevant current configuration matches the remembered context.

The fingerprint covers the consumable type, the applicable hunger/thirst effect value, and consumption duration. Quantity and location are checked independently by the current observation and candidate filtering.

If the relevant configuration changes, the fingerprint changes and the object can be reconsidered. This avoids treating a past failure as a permanent property of the object.

## Scope and limitations

This is a deterministic, narrow rule for consumable configuration failures. It does not interpret natural language, infer causes beyond the executor's failure code, generalize to other targets, or model confidence and forgetting. It is not a substitute for authoritative validation: the executor remains responsible for accepting or rejecting every action.
