# Goal-Directed Navigation v0

## Purpose

Allow an inhabitant to make progress toward a destination goal when it is not directly adjacent, using only its own learned spatial knowledge.

## Behavior

Active goals are considered in descending priority order. For each goal with a destination:

1. If the destination is a currently visible exit, move directly to it.
2. Otherwise, if the destination is a previously visited location, run breadth-first search over the character's recorded exits and move one step along a shortest known route.
3. If no known route exists, continue to the next goal; normal frontier exploration remains available afterward.

Neighbor ordering is deterministic. The planner reads only `known_location_ids` and `known_exits`, never the authoritative map's unobserved connections. The action executor still validates the selected move against current world state.

## Limitations

This is deterministic shortest-path routing on a small learned graph. It does not handle uncertain routes, changing geography, travel costs, route preferences, planning around hazards, or multiple simultaneous subgoals.
