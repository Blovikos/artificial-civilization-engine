# #129 — Strict persisted 30-day study clock v1 (Core/Research interface)

Status: **historical v1 contract, superseded for new receipts by v2** (`STRICT_PERSISTED_30_DAY_STUDY_CLOCK_V2.md`). Existing v1 receipts cannot be silently upgraded into v2 evidence. Research v3 treatment remains **BLOCKED**.
Baseline: `main@7c1319e588bc2d973a4f271cf0efa5ed4b205a7b`.

## Problem / evidence

`app/experiments/renewable_economy.py` formerly equated 30 loop labels
with 30 24-hour periods. At day start, if the virtual clock was early, the
driver directly set `world.simulation_time = scheduled` and called
`store.save_world` (unearned persisted seconds). Separately
`advance_buyer_needs(..., already_elapsed_seconds=...)` could charge
physiology for a missing part of a day even though the world clock had not
advanced via a Core action. Paid harvest/care/food consumes shared serial
time and may overflow or skip day boundaries. No 30-label report proves
actual 30-day elapsed time or 12-body accounting.

## Contract

`app.experiments.strict_study_clock.StrictStudyClock` is a **read-only
observer/guard**, not a concurrent or alternative scheduler. The experiment
enables it with `strict_persisted_clock=True` (Python API; CLI
`--strict-persisted-clock --timed-harvest-fee-minor 0|20` together with
the explicit six-firm fixture). The legacy default remains unchanged.

- Fixed UTC start `2035-01-01T00:00:00+00:00`, exclusive end
  `2035-01-31T00:00:00+00:00`, 30 windows × 86,400 s.
- `read(expected_world)` opens one consistent SQLite read transaction and
  validates `world_snapshots`, exactly the expected 12
  `character_snapshots`, their worlds/identifiers, UTC and integer second
  precision. In-memory world is checked against persisted snapshot; it is
  never used as the evidence clock. A one-way digest covers the 12 bodies,
  and their ages are exported for differential auditing (not provider input).
- `checkpoint(day, "start"|"end", world)` requires exact expected
  persisted boundary; rejects early, late, skipped and overflowed periods
  and out-of-order checkpoints. `certify(world)` requires 60 ordered
  checkpoints plus the actual persisted final UTC instant.
- `preflight_seconds(day, duration, world)` checks current persisted time
  before a prospective time-bearing action and blocks crossing the day or
  horizon. The paid harvest study uses conservative **maximum 3600 s**
  (6 × 600 s) before creating a service offer. This conservative veto can
  block a shorter otherwise legal harvest; it does not constitute an
  authorization, a denial tick or a Biology rule change.
- `require_fully_charged_day` refuses legacy daily needs catch-up unless
  exactly 86,400 seconds have *already* elapsed through world time in that
  day. The strict runner then **skips** the legacy buyer-needs checkpoint
  entirely: that helper emits a misleading full-day activity event even when
  its computed hunger increment is zero. It never charges or restores a body.
- Failures raise `StudyClockBlocked(code, detail)`; the run cannot produce a
  successful `renewable-report.json`. The optional
  `strict-clock-audit.json` is an observer receipt containing world ID,
  boundaries, elapsed seconds, tick, twelve body digests, checkpoint order,
  and explicit BLOCKED reason. A duplicate identical checkpoint is
  read-only. On restart the receipt is accepted only if the last full
  persisted frame still agrees; a crash between Core commit and observer
  receipt yields `receipt_gap`, not reconstructed or invented history.

No additions to `WorldState`, SQLite schema, production, world scheduler,
paid harvest authority, actor action/result/event contracts or default
snapshot format. No time advances without the existing authoritative
`SimulationEngine.step`. No new food/money or forced sleep/wait proposals.
All providers remain optional; deterministic path works offline.

## Transaction, replay and limitations

Core owns begin/commit/rollback and full-population CAS. The gate **never**
calls `save_world`, mutates actor bodies, creates actions, or treats an
observer receipt as an authoritative commit. Receipt writes are atomic
filesystem replacement, but **not** part of Core's SQLite transaction:
if receipt is lost after a real action, research must stop and independently
reconcile; it must not grant missing day credit.

This is intentionally a **boundary integrity proof, not event sourcing**.
`ActionResult` does not persist a universally authoritative action-start
timestamp and duration for all mechanisms; actor body snapshots lack a
universal needs last-charged timestamp. Therefore an observer alone cannot
prove uninterrupted causal coverage or exactly-once physiology between all
checkpoints. Existing domain/Core tests and per-action receipts remain
necessary; do not advertise a boundary proof as full paid-physics proof.
Cross-day actions in unrelated care/food paths may be discovered *after*
their Core commit by the fail-closed boundary; preventing all such commits
requires a validated study preflight hook on **every** domain action gateway,
with domain-owner consent. Do not roll back a legitimate earlier commit
because a later observer discovers an invalid research interval.

The current autonomous study driver has no owner-approved non-synthetic way
to use the remainder of a 24-hour day while advancing all 12 bodies.
Consequently the strict mode is expected to BLOCK on
`unearned_physiology`, `missing_authoritative_time` or another precise
guard failure; 30 published loop labels and their revenue/hunger totals
cannot be upgraded into 30 observed days. There is **no approved 30-day
treatment** yet. Research #96 / Lead #128 must first define the legal
voluntary actions and boundary transitions, or revise the protocol.

## Validation, compatibility, rollback

`tests/test_strict_study_clock.py` covers missed/late days, final cutoff,
cross-day preflight, stale/missing/foreign residents, receipt crash/reentry,
Core accepted 12-body commit/replay, SQL rollback and injected Core fault,
and a strict integration fixture that must fail without claiming a report.
Existing QA #117, Biology, Economy and old 30-day tests remain unchanged.

Only opt-in runner plumbing and an additional read-only module are added;
default `renewable_trial` retains historical semantics (its report is *not*
strict-clock evidence). Schema migration: **none**. Rollback: disable
`strict_persisted_clock` or revert the PR; no SQLite migration necessary.
Do not run paid LLM or 80 full study worlds until independent QA and
owner/Lead signoff, with successful full final-SHA CI on Python 3.11/3.12.
