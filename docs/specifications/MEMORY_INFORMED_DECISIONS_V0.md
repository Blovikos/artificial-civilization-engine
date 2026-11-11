# Memory-Informed Decision Making v0

## Purpose

Establish the first tested link between an inhabitant's own past experience and a present choice. This is deliberately a narrow behavioral experiment, not a general reasoning or personality model.

## Behavior

When thirst or hunger is high and more than one matching consumable is currently visible and available, the baseline decision policy:

1. Searches the character's persisted personal memories for a successful prior consumption record tagged with that object's stable ID.
2. Prefers a previously consumed object over an unfamiliar alternative.
3. Uses stable object-ID ordering when no candidate has prior consumption evidence or when candidates have equal familiarity.

The choice is still constrained by the current observation and authoritative world state. A memory never makes an absent, hidden, depleted, or unreachable object available.

## Provenance

After a successful `eat` or `drink` action, the resulting experienced memory stores tags identifying the consumed object, action type, and location. These tags let later decisions retrieve the specific experience without parsing free-form prose.

The action rationale states when prior experience influenced the choice.

## Boundaries

- Only successful consumption is recorded as familiarity evidence in this version.
- Familiarity is not a claim that an item is safe, healthy, preferred, or objectively better.
- The policy does not learn from failed actions, compare outcomes, infer taste, or generalize between similar objects.
- Other action categories are unchanged.
- The policy remains deterministic and rule-based; no LLM calls are made.

This is a small end-to-end proof that personal memory can affect a decision while preserving bounded knowledge and explicit provenance.
