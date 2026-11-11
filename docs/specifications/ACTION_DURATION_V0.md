# Action Duration v0

## Rules

- Every committed simulation step advances the world clock by the duration of the attempted action.
- The default duration for an action without a specific timing rule is the world's `tick_duration_seconds`.
- A wait action consumes one default tick.
- A move action may define a route-specific duration in the current location's `properties.travel_durations_seconds` mapping. The mapping key is the destination location ID and the value is a positive integer number of seconds.
- If no route-specific duration is configured, movement uses the default tick duration.
- Invalid duration configuration rejects the movement. The rejected attempt consumes one default tick.
- Observation and proposal belong to the action start time. A completed movement event and its experienced memory are timestamped at completion.
- A failed database commit does not publish the new clock or character state.

## Example

```python
Location(
    location_id="room",
    name="Room",
    properties={
        "exits": ["garden"],
        "travel_durations_seconds": {"garden": 600},
    },
)
```

The move from room to garden takes ten simulation minutes. The engine remains independent of wall-clock speed.

## Limitations

- Durations are currently static world rules, not calculated from distance, speed, terrain, health or transport.
- Actions complete atomically; there is no in-progress action state or interruption yet.
- No concurrent actors or event scheduler are implemented.
