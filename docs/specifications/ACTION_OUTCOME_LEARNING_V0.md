# Action Outcome Learning v0

## Purpose

Record the outcome of an inhabitant's own rejected action as personal experience, alongside the successful-action memories already supported by the prototype.

## Behavior

When an action is rejected, the simulation records an EXPERIENCED memory for the acting character. The memory contains:

- action type and supplied parameters;
- the rejection reason returned by authoritative action validation;
- the character's location at the time of the attempt;
- a reference to the corresponding ACTION_REJECTED event.

Structured tags identify the action, rejected outcome, location, and supported target identifiers (object_id or destination_id). The memory is committed atomically with the step.

## Knowledge boundaries

Only the acting character receives this memory. Other characters do not gain access to it automatically.

The memory records that an attempt failed under particular circumstances. It does not establish that the target is permanently unusable, dangerous, or invalid. World conditions may change.

## Limitations

- This version records outcomes; it does not yet classify failure causes into a stable taxonomy.
- The decision policy does not yet avoid or reinterpret actions based on rejected-action memories.
- Rejection reasons are currently human-readable executor messages, not a formal causal model.
- No LLM calls or semantic inference are involved.

The next learning milestone can use these contextual records to alter decisions cautiously, while checking whether the relevant circumstances still apply.
