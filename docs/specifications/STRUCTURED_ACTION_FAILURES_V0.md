# Structured Action Failures v0

## Purpose

Give rejected actions stable machine-readable failure categories so future decision logic can reason about outcomes without parsing prose.

## Failure codes

The current executor emits categories including world_mismatch, actor_mismatch, target_unavailable, target_missing, target_unreachable, wrong_consumable_type, resource_depleted, invalid_duration, invalid_effect_configuration, invalid_current_location, invalid_world_configuration, and unsupported_action.

Human-readable reason strings remain available for logs and inspection.

## Persistence and memory

ActionResult carries an optional failure_code. Rejection events include it, and the acting character's experienced memory receives a failure:<code> tag. Existing persisted results without this field remain readable because it is optional.

## Scope and limitations

This is a first taxonomy for the current executor, not a universal ontology of failure. Codes should be extended deliberately as new action types are introduced. A code describes why one attempt was rejected under the conditions at that time; it is not a permanent fact about the target.

The decision policy does not yet alter behavior based on these codes. That is the next milestone: use a specific, understood failure code to inform a choice only when the relevant current conditions still match.
