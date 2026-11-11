# Social Cognition v0

## Scope

This increment introduces three narrow mechanisms: receiving reported information, comparing structured testimony with current beliefs, and updating source-specific trust from verified outcomes.

## Social information

`SocialInformationEngine.receive` creates a personal memory with source `reported`, records the speaker ID, and tags the testimony and structured claim fields. It does not change world state or create a direct-observation belief.

## Testimony evaluation

`TestimonyEvaluator` compares a structured `SocialClaim(subject_id, predicate, object_value)` against current beliefs with the same subject and predicate:

- `corroborated`: at least one current belief has the same value;
- `contradicted`: current belief(s) exist, but their value differs;
- `unknown`: no relevant current belief exists.

This is not a truth oracle. A contradiction means the claim conflicts with what the character currently believes, not that the speaker is lying.

## Trust model

`TrustModel` maintains source-specific relationship statistics. Trust is the Beta(1, 1) posterior mean:

`(verified_testimonies + 1) / (testimony_count + 2)`

Only explicitly verified outcomes may be recorded. Duplicate testimony IDs are ignored. Trust is not yet automatically updated by testimony evaluation, because disagreement with a character's belief is not proof that testimony is false.

## Boundaries

- Claims are structured data, not extracted from natural language.
- No automatic communication protocol, range, hearing, language understanding, deception detector, or group reputation exists yet.
- The evaluator consults only the recipient's current beliefs, not the authoritative world.
- Verification is supplied by an external caller; this version does not decide truth independently.
- Trust is a simple source-specific estimate, not a complete psychological model.
