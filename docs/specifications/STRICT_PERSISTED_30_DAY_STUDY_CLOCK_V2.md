# #129 — Strict persisted 30-day study clock v2: QA #132 hardening

Status: **study-only opt-in, fail closed; Research v3 remains HOLD / NO-RUN**.
Baseline: `main@7c1319e588bc2d973a4f271cf0efa5ed4b205a7b`.
Supersedes *observer receipt validation* in `STRICT_PERSISTED_30_DAY_STUDY_CLOCK_V1.md` without changing world snapshots or domain APIs.

## Problem and invariant

QA #132 found that v1 accepted a UTC epoch other than the protocol's fixed
2035-01-01T00:00:00Z and trusted historical frame hashes without replay
validation. It also found that the six-firm trial configures a 7200-second
ordinary tick whereas Research v3 demands a 60-second *committed valid
harvest denial*. These are scientific validity and provenance blockers,
not grounds to invent virtual time.

## Study-only contract

- `StrictStudyClock(start=...)` accepts only the fixed UTC instant; offset
  cannot silently move the 30-day window. The exclusive endpoint remains
  2035-01-31T00:00:00Z, 2,592,000 seconds from start.
- The trial invokes `require_rejection_tick_contract` after the persisted
  day-zero start checkpoint. With a tick other than 60 seconds, it writes
  a **blocked v2 observer receipt** and raises `StudyClockBlocked(
  "rejection_tick_mismatch", ...)` before any time-bearing offer. It never
  rewrites the ordinary tick, forces a denial, sleeps actors, advances the
  calendar, or changes Biology accounting. Changing the generic Core tick
  requires Lead/domain approval and separate transactional tests.
- Each persisted frame includes `events_count` and `events_sha256`.
  These are a digest of the insertion-ordered `world_events` prefix read
  in the **same SQLite read transaction** as the world and twelve body
  snapshots. No event payload is exported to observer artifacts.
- Each observer checkpoint is sealed with `chain_sha256` over the prior
  link, day/phase and complete frame. Reopening the receipt verifies the
  fixed timestamp, exact typed frame fields, ordering, nondecreasing
  tick/event counts, every historical SQLite event prefix and every link.
  The latest full persisted frame must also match. Certification repeats
  the event-prefix checks and verifies the persisted observer file.
- Receipt protocol is `ace-strict-persisted-clock-v2`. **No implicit v1
  migration:** a v1 receipt fails `untrusted_receipt` and is retained,
  rather than given newly invented historical assurances. Existing
  SQLite schema, snapshots, action/event contracts, production scheduler,
  and default (non-strict) trial remain unchanged.
- A committed Core action between SQL commit and observer checkpoint
  produces a receipt gap on restart. Failed SQL and idempotent replay
  never receive new clock/body credits. Checks are read-only; receipt
  filesystem writes remain outside the authoritative SQL transaction.

## Evidence limits

The event-prefix hashes detect changes to recorded SQL event history and
ordinary accidental receipt edits. They are **not digital signatures**:
an attacker controlling both SQLite and the observer file can recompute
them. More fundamentally, `world_events` is not an event-sourced complete
world/body history; earlier frame body/world hashes cannot be reconstructed
from events alone. Thus these seals do **not** prove every intermediate
time-bearing action, nor all-twelve once-only physiology, without
transactional per-action evidence. A full historical causal attestation
requires a separately agreed, authoritative snapshot/action-duration
schema and domain/Lead review. The observer never writes authoritative
clock, body, cash, food or event state.

QA #132's separate H6/H12 physiology selector and P0/P20 causal-matching
gaps belong to Economist/Biology/Research and remain HOLD. No synthetic
full-day catch-up, automatic refusal, extra scheduler, 80-world run or
paid provider use is permitted. Legacy 30 loop labels remain non-evidence.

## Regression, compatibility and rollback

`tests/test_strict_study_clock.py` adds fixed-epoch negatives, changed
earlier frame, corrupted historical event prefix, v1 receipt rejection,
and mismatched rejection-tick fail-closed without elapsed time or body
debit. Existing immutable #117 QA canaries are untouched. Focused
`paid-food-fast`, full Python 3.11/3.12, and relevant historical offline
regressions must pass **on this new SHA** before PR integration. Rollback:
revert the study-only PR; preserve v1/v2 observer files separately and
do not claim restored receipts as authoritative history.
