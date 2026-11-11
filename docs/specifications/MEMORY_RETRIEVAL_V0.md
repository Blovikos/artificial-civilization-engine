# Memory Retrieval v0

## Purpose

Give the cognition layer a deterministic way to retrieve relevant records from one inhabitant's personal memory. Retrieval receives an explicit list of that inhabitant's memories; it does not query the authoritative world state or another inhabitant's private memories.

## Query contract

A `MemoryQuery` supports:

- `query_text`: lexical word matching against memory content, case-insensitive;
- `tags`: optional hard filter; a memory must contain at least one requested tag;
- `sources`: optional hard filter for provenance (`observed`, `experienced`, `reported`, etc.);
- `occurred_after` / `occurred_before`: optional inclusive time bounds;
- `limit`: maximum number of results, default 10.

Text matching uses normalized word tokens. A result must share at least one query token when text is supplied. Exact normalized phrase matches receive a small ranking bonus. Results are ordered by score, then recency, then stable memory ID.

Each `MemoryMatch` exposes the matched terms, matched tags, and score so callers can inspect why a record was returned.

## Boundaries and limitations

- This is lexical retrieval, not semantic search, vector search, or human-like recollection.
- It does not summarize, rewrite, consolidate, or forget memories.
- It does not automatically inject memories into decisions yet.
- It does not retrieve from the global event log or other characters.
- It is deterministic and makes no LLM/API calls.

The next integration step is to provide a bounded set of retrieved memories to the deliberation/decision interface, while preserving provenance and keeping irrelevant or inaccessible memories out of context.
