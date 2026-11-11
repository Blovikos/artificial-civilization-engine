# Individual Spatial Knowledge v0

## Purpose

The world model contains authoritative geography. A character must not automatically receive that complete map. This feature introduces a separate, persistent record of what one character has directly observed.

## Current behavior

After each observation, the character:

- records the current location ID in `known_location_ids`;
- records the visible exit IDs in `known_exits`, indexed by the location where those exits were observed;
- does not receive the destination's name, description, objects, or exits merely because an exit points there.

A destination becomes a known visited location, and its exits become known, only after the character arrives and observes it.

Knowledge is part of the character snapshot and is committed atomically with the simulation step.

## Important distinction

An exit ID is a limited fact learned from the current location. It is not equivalent to knowing the destination's contents. The character's learned map is therefore not a copy of `WorldState.locations`.

## Deliberate omissions

- Route planning is a deterministic breadth-first search over directly observed exits only.
- Exploration selects the nearest known frontier (an exit whose destination has not yet been visited); ties are resolved by destination ID.
- No inference about unseen rooms or objects.
- No maps shared between characters.
- No uncertainty, mistaken beliefs, forgetting, or conflicting reports.
- No dynamic changes to exits.

These are future steps. This version establishes the epistemic boundary before adding exploration and resource-search behavior.


## Exploration policy v0

When no higher-priority physiological action or reachable active goal is selected, the baseline policy explores:

1. If a currently visible exit leads to an unvisited location, move through the lexicographically first such exit.
2. Otherwise, search the learned map breadth-first for the nearest visited location with an exit to an unvisited destination, then move one step along that known route.
3. If no frontier is reachable through the learned map, wait.

The route planner never reads exits from unobserved locations. The authoritative world still validates every attempted movement. This is a deliberately simple deterministic exploration policy, not general-purpose planning or human-like curiosity.


## Goal-directed navigation v0

For an active goal with a destination, the policy first uses a directly visible exit. If the destination is already a visited, known location, it can instead find a shortest route through the character's learned exits and move one step along it. Unknown locations and unobserved connections are never inspected. If no learned route exists, ordinary frontier exploration may still proceed, but it is not treated as progress toward that goal.
