# Core #241 — RC3 30-day dispatcher performance evidence

Scope: opt-in serial RC3/V3 read path only. Baseline **main@299ceb5f29a613fcde308d48798e333982f8b790**, DevOps #240 already merged; Core PR [#243](https://github.com/Blovikos/artificial-civilization-engine/pull/243). No change to scheduler authority, domain laws, virtual-day horizon, SQLite schema, CI selection, economics, physiology, or research protocol.

## Design contract

- **Problem:** the same read-only `next_slot` traversal repeatedly asks SQLite about historical resolved care/economic opportunities, and `StudyDispatcher.step` opens separate SQLite connections for each of twelve persisted actors.
- **Invariant:** all 30 virtual days, 12 actors, every economic decision and due event, UTC action boundaries, 31 boundary records / 372 body rows (360 day-end), one clock, one Core writer, immutable slot plan and signed CAUSAL outputs. Rejected/missing plan, stale world/population, foreign actor, duplicate action ID, fault/restart/replay must fail closed.
- **API/transaction:** unchanged `next_slot(connection,world_id)` and `StudyDispatcher.step()`. Lookup still uses the caller's **live connection**, and rechecks chronological order and ordinal gaps. Economic rows are loaded lazily after the first care slot; no cache across calls or world IDs. `step` reads world and all twelve character JSON snapshots in one new **read-only BEGIN** transaction, then deserializes the same models. Every authoritative action/quiet writer retains the existing `BEGIN IMMEDIATE`, complete 12-body/world CAS, receipts and rollback. No nested BEGIN on a passed-in transaction; `next_slot` opens none.
- **Schema/migration:** none. Compatible with existing RC3 worlds and persisted journals. Unknown/missing historical journal rows are never interpreted as successful; all earlier gaps are consulted, including after restart. No changes to B overlap dispatcher or historic sequential scheduler.
- **Rollback:** revert this Core-only PR to restore original read strategy. Durable data remain identical; no migration or replay rewrite required.

## Direct measurements, no heavy studies

GitHub Actions two `ace-vps` runner registrations, full Python 3.11/3.12 `pytest -q -n 4 --dist loadfile --durations=15` after DevOps #240. This was **one controlled instrumented run before and after on the same 30-day seed=77/h=6/fee=0/regeneration=0 test**, per Python version, not three repeated samples. Profiling/tracing adds overhead; do not compare these times to unprofiled samples as if instrumentation were free.

| Measurement | 3.11 before | 3.11 after | 3.12 before | 3.12 after |
| --- | ---: | ---: | ---: | ---: |
| Instrumented 30-day pytest call (s) | 109.18 | 75.11 | 116.50 | 74.86 |
| `_run_until` wall (s) | 108.49 | 74.22 | 115.57 | 74.15 |
| `_run_until` CPU (s) | 103.12 | 65.90 | 109.02 | 67.55 |
| `next_slot` inclusive wall (s) | 26.70 | 15.25 | 28.69 | 16.01 |
| All SQL statements | 849,849 | 179,764 | 849,849 | 179,764 |
| SELECT statements | 814,870 | 139,875 | 814,870 | 139,875 |
| SQLite connects | 58,028 | 28,568 | 58,028 | 28,568 |
| Direct `load_character` calls | 31,042 | 1,582 | 31,042 | 1,582 |
| Dispatcher `step` / `next_slot` calls | 2,455 / 4,876 | 2,455 / 4,876 | 2,455 / 4,876 | 2,455 / 4,876 |

Evidence:
- Before instrumented profile [run #44458354691](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44458354691), SHA `4956822a3c0b2914c35e5b5e9b4c5d396bd36b33`, 4/4 completed/success. Job 3.11 `135338990464`; 3.12 `135338990371`.
- After instrumented profile [run #44459633916](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44459633916), SHA `333cd072e87dc22171fc206ca1dbdd9d860c796a`, 4/4 completed/success. Job 3.11 `135343044279`; 3.12 `135343044230`.
- Unprofiled base `main@299ceb5f` [run #44457372012](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44457372012) had 97.38s (3.11) / 102.86s (3.12) for this test; final unprofiled Core SHA must be independently checked. Baseline and Core branches have identical test parameters but actual CI host contention can vary.
- The fixture and evidence export measured around 0.5–0.7s and 0.02s, respectively; SQL operations and repeated resident loads dominate. Around 58k `sqlite3` connections and 295k `next_pending` calls existed before; the latter is reduced to zero in the new `next_slot` implementation without changing its separate public helper.
- SQL tracing is a statement-count proxy, **not actual disk bytes**. Actions SSD telemetry monitored mount, free bytes and inodes and job-owned temp cleanup. Peak RSS / physical I/O bandwidth were not instrumented in this comparison; no unsupported memory/I/O gain is claimed.

## Safety and acceptance

The preexisting real 30-day evidence test remains byte-for-byte unchanged in the final Core candidate. A new regression compares against the original lookup algorithm across 0/1/7/15/29/30 completed days, early gaps after SQLite reopen, uncommitted results and rollback, replayed action IDs, missing plans, and a paired one-day cloned-world run comparing world, bodies, financial balances, material quantities, result counts, and physical day evidence. The existing suite covers action/interval idempotency, stale world and 12-body CAS, SQL fault after day-end insertion, restart and evidence append-only enforcement.

The optimizations are observational/read-only, **not** event sourcing, new schedule semantics, biological or economic parameter changes. Final acceptance still requires 4/4 **completed/success on the exact final PR SHA** plus independent QA and Lead; a successful intermediate profile run is not a final gate. No scientific/80-world study was executed.
