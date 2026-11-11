# Direct Communication v0

## Scope

This increment adds a minimal direct-message path with three guarantees: messages are explicit domain records, delivery is bounded by shared physical location, and recipient memory plus message history are persisted atomically.

## Delivery rules

- Sender and recipient must belong to the same world.
- A character cannot message itself.
- Both characters must occupy the same location.
- Empty or whitespace-only messages are rejected.
- Message content is stored verbatim, with a 4,000-character limit.
- Successful delivery creates a `SocialMessage` and a recipient memory with source `reported` and the sender's identity.
- The recipient's memory ID and message record are committed in one SQLite transaction with the recipient snapshot.

## Current limitations

This is direct, instantaneous, co-located communication. There is no sound propagation, language barrier, attention, interruption, delayed delivery, private channel, group chat, or sender-side memory yet. The engine does not interpret message text or turn it into a structured claim. A reported message is not automatically true.
