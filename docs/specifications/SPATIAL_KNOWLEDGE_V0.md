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

- No route planning over the learned map yet.
- No inference about unseen rooms or objects.
- No maps shared between characters.
- No uncertainty, mistaken beliefs, forgetting, or conflicting reports.
- No dynamic changes to exits.

These are future steps. This version establishes the epistemic boundary before adding exploration and resource-search behavior.
