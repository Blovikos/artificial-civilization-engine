# ACE Ubuntu self-hosted GitHub Actions

## Hosted integration of #258 through #268

The `integration/ace-258-268` PR and the main push from the reviewed
`50256fda6b2d8eecf3fd1e05889e7fc450f40050` base use GitHub-hosted
Ubuntu 24.04 for the classifier and both Python matrices. The PR tests
its exact source revision. Verify that main still equals this base and
is an ancestor of the source before merging. The main push tests the
resulting merge commit. Hosted jobs have a dedicated disk and require
8 GiB available per job. Other branches and later main pushes keep the
shared VPS preflight and routing below.

`b-milling-access.yml` runs the eight seed-77 D30/D90 comparisons on
pushes to this integration branch, or by explicit dispatch. Only JSON
is archived. This replaces the per-branch workflow from #260 and does
not schedule experiments on subsequent main pushes.

## Focused-fast critical-path optimization — Issue #239 (PR candidate, 2026-11-19)

**Base SHA:** `5821af0df5ba777dcdb73435dfb1cd0687131611`. The canonical Python gate still requires
`change-scope` plus **four completed/success** Python jobs on the final PR
SHA: `paid-food-fast` and `test`, each on Python 3.11 and 3.12.
The two ordinary runner registrations `perviy` and `tretiy` share
`ace-vps`; the `ace-heavy` study routing is untouched.

### Evidence and baseline (real logs, differing source revisions)

| Run and source | Fast count / pytest sec (3.11, 3.12) | Full count / pytest sec (3.11, 3.12) | End-to-end |
| --- | --- | --- | --- |
| [PR #236 run 44420771869](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44420771869), `af602ec4` | 284 / 166.19, 167.92 | 1218 / 249.69, 253.60 | 8m18s |
| [main run 44423437794](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44423437794), `5821af0d` | 284 / 148.64, 157.34 | 1218 / 243.37, 247.43 | 13m44s, including ~6m before test jobs started |
| [Core PR #232 run 44440047025](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44440047025), `41834cc5` | 352 / 165.80, 168.98 | 1286 / 261.19, 257.69 | 8m11s |
| [PR #238 run 44443898737](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44443898737), `c6ed91a9` | 397 / 173.12, 167.59 | 1331 / 250.96, 246.54 | 8m08s |

The 3+ existing runs establish a *trend*, **not equal-SHA/equal-suite
statistics**: PR #232 and #238 add tests; the main push suffered substantial
runner queue time. Do not claim an exact speedup without comparing the PR
candidate to the corresponding source counts, queue and actual job logs.
All listed run conclusions were completed/success; individual job statuses
and runner assignments are verified from GitHub Actions logs.

Across those runs the specific
`tests/test_v3_day_evidence.py::test_one_bounded_offline_dispatcher_world_has_360_real_body_samples`
takes about 92–99s **per Python invocation**. In #238 it ran in both fast
(~97s / ~95s) and full (~97s / ~94s); it is a deterministic *30-day*
dispatcher + real-body evidence E2E, not a small fast smoke test.
`tests/test_local_adaptive_economy.py::test_90_day_stress_no_minted_cash_or_materials[2]`
and `tests/test_prework_paid_food.py::test_two_listing_windows_preserve_morning_sales_and_consider_after_work_stock`
also take about 20–22s in full pytest.

### First candidate run after fast selection (real job logs)

[PR #240 run #44447044374](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44447044374)
on exact SHA `f6e4b0cc294d74696ef4e4bbc8a69f229c341644` completed
**success**, with all five checks `completed/success`:
`change-scope` plus 4/4 Python jobs.

| Check | Actual runner | Pytest count / seconds | GitHub job |
| --- | --- | --- | --- |
| fast 3.11 | perviy | 283 passed / 67.60 | [135301668539](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44447044374/job/135301668539) |
| fast 3.12 | tretiy | 283 passed / 66.71 | [135301668503](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44447044374/job/135301668503) |
| full 3.11 | tretiy | 1218 passed / 242.88 | [135301668538](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44447044374/job/135301668538) |
| full 3.12 | perviy | 1218 passed / 247.11 | [135301668528](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44447044374/job/135301668528) |

Workflow created `02:49:07Z`, completed `02:55:48Z`: **6m41s**.
Compared with the 8m18s PR #236 run (284 fast / 1218 full before the
single fast deselection), this is **1m37s / 19.5% shorter** end-to-end,
but on a different SHA and with one intentional selection difference.
Compared against current-main push #44423437794 (same base test counts),
fast 3.11 pytest fell from 148.64s to 67.60s (54.5%) and fast 3.12
from 157.34s to 66.71s (57.6%). Full counts stayed 1218, with
242.88/247.11s on the candidate versus 243.37/247.43s on main.
The 30-day E2E still ran in full at 98.91s / 100.31s; no negative
or replay assertions were changed. Both runners reported `/dev/vda1`
ext4 and individual job-owned temp cleanup.

**Low statistical confidence:** one post-change workflow, with historical
references at different SHAs and changing external queue contention.
The 4–5 minute aspiration is **not achieved** on the measured two-slot
pool. The final docs-only follow-up commit changes the PR SHA, so its
own required 4/4 checks must be reconfirmed: the earlier green run
does not attest a later commit. No extra self-hosted listener, altered
`xdist` mode, or domain performance claim was introduced. Core/QA
handoff: [#241](https://github.com/Blovikos/artificial-civilization-engine/issues/241).

### Proposed change and safety boundary

The focused command uses exact pytest `--deselect` for **one** 30-day E2E
case, while continuing to collect all other tests in
`tests/test_v3_day_evidence.py` (including rollback/restart/integrity
negatives). Full `test` is unchanged and **still executes this E2E on
both Python interpreters**. The selection rationale is fast *signal* versus
full multi-day coverage; it is not a deletion, new skip marker, changed
expectation, shorter simulated world, or weakening of the canonical full gate.
If full tests do not run or fail, the PR is not accepted. Changing this E2E's
simulation/fixture internals belongs to Core/QA, not DevOps.

The existing `pytest -n 4 --dist loadfile` remains unchanged:
`loadfile` places tests of the same module together. Other distributions
(`load`, `worksteal`) may improve straggler balance but require controlled
equal-SHA/equal-suite trials *and* SQLite isolation / same-file concurrency
validation first; no unmeasured improvement or safety assumption is claimed.
Both matrix strategies keep `max-parallel: 2`; four jobs on two eligible
`ace-vps` listeners run in two waves. A third ordinary runner slot could
overlap focused/full work, but requires separate operator-approved registration
and measured shared-host CPU, RAM, I/O, free bytes/inodes, and contention before
selection. No additional runner, privilege, paid infrastructure or secret
access is introduced here.

**ENOSPC safety remains intact**: per-job block-backed `RUNNER_TEMP`
verification; capacity + inode checks; unique SSD `TMPDIR`, `--basetemp`,
30s disk snapshots and safe job-only cleanup. Preserve all of these, docs-only
classification, PR-only concurrency cancellation, `ace-heavy` segregation,
pip cache and offline-only tests. The first measured candidate run completed in 6m41s (not 4–5m); see
above. Repeat on the final documentation SHA before considering merge. Confirm final PR SHA, 4/4 job
conclusions, actual runner names, timestamps, durations and no SQLite
conflicts before Lead/QA merge consideration.


## Dedicated runner routing

**Migration target (not yet accepted):** one 16-vCPU / 32-GiB / 120-GB NVMe
Ubuntu VPS with three separate ACE CI runner registrations. **Two** share
`[self-hosted, linux, x64, ace-vps]` for focused and full Python 3.11/3.12
tests. **One** has `[self-hosted, linux, x64, ace-heavy]` for offline research.
The independent `ace-infrastructure` repo has an additional repository-scoped
`ace-ops` management runner under user `aceops`: four listeners on the
physical host, only three eligible for ACE CI.

Each ordinary Python matrix uses `max-parallel: 2`, and both
`paid-food-fast` and full `test` use pytest-xdist `-n 4 --dist loadfile`.
Only two ordinary runner registrations are eligible, so the two separate
matrices cannot collectively occupy more than two ordinary runner processes.
Each registration runs one Actions job at a time. Heavy workload parallelism
targets **up to six independent processes when the research protocol permits**
(no blanket `pytest -n 6` and no parallel writes to one SQLite DB).
This 4/4/6 allocation is the agreed baseline; only measured resource
contention justifies revising it. Green Online badges alone do not establish
successful parallel execution.

Legacy Windows PowerShell setup and Git-for-Windows PATH steps have been
removed. Every relevant workflow runs ordinary Ubuntu `bash`, uses
`actions/setup-python` for the target interpreter, installs `.[dev]`, and
stores scenario reports under `runner.temp`. Paid RouterAI experiments
remain on manually authorized GitHub-hosted `ubuntu-latest`, not self-hosted.

## Documentation-only changes

The Python tests workflow still starts for pull requests and pushes to
`main`. A lightweight `ace-vps` self-hosted job checks the complete Git diff.
This avoids a dependency on GitHub-hosted runner provisioning for the
canonical test workflow. The classifier executes only a checkout and Git diff;
it does not run Python tests, scripts from the PR, or paid providers.
Changes limited to `docs/**`, `README.md`, and `PROGRESS.md` skip both
self-hosted matrices. A change outside those paths keeps the normal matrices
eligible. If the base revision cannot be compared, the workflow uses the
normal test route. Offline studies retain their own *specific mechanism* code-path and manual triggers; shared trial plumbing alone does not trigger every historical long study.

[Python tests workflow](../.github/workflows/tests.yml)

## ENOSPC prevention for canonical Python CI (Issue #235)

The recovered #234 failure was not a scientific/test failure. During the
incident, `/tmp` was a **16-GiB tmpfs** at 100% usage, while the
`/dev/vda1` ext4 root volume had approximately **101 GiB free**.
A measured 16,807,754,676 bytes / 35,197 files accumulated under
`/tmp/pytest-of-runner` across earlier runs. This **aggregate is not
the measured peak of one job**. The #234 investigation archive at
`/root/ace-issue234-archive` is intentionally excluded from all cleanup.

The two ordinary registrations use different Actions temp roots in real
historical job logs: `perviy` uses
`/home/runner/actions-runner/_work/_temp`, and `tretiy` uses
`/home/runner/actions-runner-2/_work/_temp`. The logs alone prove the
separate paths, **not** their live mount types. The new CI preflight
runs `findmnt -T`, `df -hT`, and `df -i` on each actual assigned runner:
only writable block-backed `ext4`, `xfs`, or `btrfs` is accepted.
If an operator moves a runner's `RUNNER_TEMP` to tmpfs, the Python
job fails **before pip installation or pytest**. For the VPS,
the expected mount is the root SSD filesystem; verify the physical backing
with the hosting/provider and `lsblk` when investigating a host migration.

After checkout, before setup-python/pip, each canonical `paid-food-fast`
and `test` matrix job creates one mode-0700
`$RUNNER_TEMP/ace-ci-job-<run>-<attempt>-<job>-<random>` directory.
`TMPDIR`, `TMP`, `TEMP`, and `ACE_CI_TMPDIR` are exported through
`GITHUB_ENV` for all subsequent commands; pytest receives
`--basetemp="$ACE_CI_TMPDIR/pytest"` explicitly. The four jobs still
use Python 3.11/3.12, `-n 4 --dist loadfile`, the same focused/full
test sets, `max-parallel: 2`, `ace-vps`, and the existing docs-only
classifier. `ace-heavy` research routing is not changed. Each run
gets a unique path even across retries and overlapping runners, and
xdist workers share only that job's isolated pytest base. Each independent
research scenario must still isolate its world SQLite and output paths.

The preflight checks free **bytes and inodes** on the target mount.
The initial conservative, **provisional** floor is 16 GiB and
100,000 free inodes at job setup and again just before pytest;
these are guards for two concurrent ordinary jobs on the available
120-GB VPS, **not a proven per-job peak or an atomic reservation**.
A CI-only simulated negative check on the Python 3.11 focused job
raises the required free bytes to 1 PiB and verifies early rejection,
without filling any disk. Calibrate the thresholds from observed
two-job peaks and keep headroom for other jobs/workspaces.

The job logs contain `ACE_CI_MOUNT`, `ACE_CI_CAPACITY`,
`ACE_CI_SNAPSHOT` (before, every 30 seconds during pytest,
after pytest, before and after cleanup), `ACE_CI_LEGACY_TMP`, and
`ACE_CI_CLEANUP`. Snapshots show filesystem/inodes, the own temp
size, and whether `/tmp/pytest-of-runner` remains absent or unchanged.
At the end, an `if: always()` step verifies the job's ownership
marker, path directly under its own `RUNNER_TEMP`, non-symlink type,
UID and device, then deletes **only** that path using
`rm -rf --one-file-system`. No shared `/tmp`, archived evidence,
active other jobs, pip caches, reports, or runner workspaces are deleted.
If runner power/service or a hard kill prevents the cleanup step, the
directory can remain until confirmed safe manual recovery.

### Controlled orphan recovery (no unattended deletion)

On **the specific affected runner**, after checking that the relevant
Actions run/job has `completed` and no process is using its SQLite
files, use `bash scripts/ci_job_temp.sh stale-list` for a **dry-run**
list of only same-runner job-owned directories older than 48 hours.
Check their `.ace-ci-owner` markers and precise paths. For one
verified inactive candidate only, manually run:

```bash
ACE_CI_STALE_CONFIRMED_RUN_ID=<completed-run-id> \
ACE_CI_STALE_CONFIRMED_COMPLETED=yes \
  bash scripts/ci_job_temp.sh stale-remove '<exact-candidate-path>'
```

The helper rejects younger entries, cross-filesystem paths, unexpected
markers, other owners, and cleanup outside this runner's `RUNNER_TEMP`.
**Age alone does not prove inactivity**: verify GitHub status and open
processes first; do not schedule automatic cleanup/cron with runner
privileges. If disk is insufficient, check `findmnt -T "$RUNNER_TEMP"`,
`df -hT "$RUNNER_TEMP" /tmp`, `df -i "$RUNNER_TEMP" /tmp`,
and job-specific logs. Ask the server operator before any host
changes. Never delete archive #234 or arbitrary pytest/SQLite trees.

## Verification is part of development

Do not presume a new runner has matching labels simply because it was
installed. For changes that require Python tests, inspect which runner picks up each
job and ensure it reports Linux. A queued job is a label/service problem,
not test success. Require successful **fast and full 3.11 and 3.12** checks
before merging. An offline long-run experiment is successful only after its
actual workflow concludes green and artifacts are available.

Never run CI or economic stress tests on the user laptop.

## Superseded pull-request runs

The fast/full Python matrix and automatically triggered offline economy research workflows use a concurrency group keyed by workflow name and PR number. A new PR commit cancels superseded jobs for **that same PR and workflow**, preventing old 30-day simulations from monopolizing `ace-heavy`. This does not cancel another PR, a manually dispatched research cohort, or post-merge `main` verification (`cancel-in-progress` applies only to `pull_request`). Code and workflow changes require successful Python 3.11/3.12 checks on the final PR head. Require completed research evidence when the change triggers an offline study.

## Parallel research seeds

The opening flour pull-request study and household reserve study run seeds
77 and 88 as two processes on High CPU. Each process has its own output
directory and SQLite databases. The job requires both processes to exit successfully. The opening flour workflow's manual seed selection
still runs the selected seed. Pytest worker limits remain four per job.

Historical benchmark on a prior 4-vCPU High CPU runner (not a measurement on the new VPS): a 30-day household reserve benchmark took
123 seconds serially and 67 seconds concurrently. The two concurrent
Python processes each peaked at about 63 MiB RSS. The comparison excludes
job setup and artifact upload. [Benchmark](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43931287894).

## Avoiding research-workflow fanout

The historical offline study PR triggers deliberately watch their own study,
audit, and relevant focused tests instead of the shared
`app/experiments/renewable_economy.py` implementation. Changing a common
scenario or daily-care driver no longer launches eight unrelated 30-day
studies at once. Editing an individual study still runs that study. The
currently active experiment should keep its own separate PR workflow; it must
finish before its feature is merged. **All older studies remain runnable
through Actions → workflow → Run workflow**, including choosing a PR branch
when needed. For cross-cutting engine or simulator changes, explicitly launch
the relevant historical studies before declaring behavioral regressions absent.

The old workflows with no PR-group cancellation now include it; superseded
runs in the same workflow and PR are cancelled by *new* runs. Existing
pending runs created before this policy cannot be retroactively removed by
editing YAML; they may require cancellation in the GitHub Actions UI.

This is capacity routing, not a registration operation: a `paid-food-fast`
job completing on `ace-vps` proves the existing label works, but a newly
queued full job only proves correct scheduling once GitHub assigns it to
that Linux VPS and the actual matrix completes successfully.


## Three-CI-runner cutover acceptance (pending)

1. Coordinate an idle maintenance window after the current economics work.
   Preserve PRs and experiment reports; no mass research or paid LLM runs.
   Confirm `nproc`, `free -h`, `lsblk`, `df -h` and actual NVMe capacity
   after the hosting upgrade instead of assuming the advertised specification.
2. At repository Settings → Actions → Runners (or an authorized admin
   `gh api repos/Blovikos/artificial-civilization-engine/actions/runners`),
   record three current runner IDs, names, complete labels, online/busy flags.
   Two distinct registrations must have custom `ace-vps`; the third must have
   `ace-heavy` (all keep built-in `self-hosted,linux,x64`). Never use the user
   laptop or an unlabeled self-hosted fallback.
3. Confirm separate systemd units, runner credentials, roots, `_work` and
   `_temp` directories for all three. Each concurrently running world must
   have independent SQLite DB, output directory, and temp tree. Do not change
   seed 77/88, actor ordering, rules, or world state to enable concurrency.
4. Preserve `Blovikos/ace-infrastructure` management isolation: its `ace-ops`
   is a distinct repo-scoped service under `aceops`, not available to ordinary
   ACE PRs. The root-owned `ace-ops-controller` and restricted sudoers
   authorize **only** existing `restart perviy` and `restart vtoroy` targets.
   The new third CI runner **must not** acquire restart permissions without
   a separately reviewed security change; management of that service initially
   remains manual. Do not grant `runner` sudo, generic root commands, or
   credentials access.
5. Observe an actual three-job overlap: **two** ordinary jobs assigned
   simultaneously to **different ace-vps runner IDs**, plus **one** heavy
   offline job on ace-heavy. Collect run/job IDs, SHA, host, start/finish times,
   Python versions, aggregate CPU, peak RSS/RAM, swap/OOM, storage I/O pressure,
   SQLite busy/lock errors, and workflow timings. Compare equal workloads in
   serial and overlap; record the result before claiming improved throughput.
   Use `vmstat 1`, `iostat -xz 1` when present, `free -h`, `df -h`,
   systemd resource counters, and authorized OOM diagnostics.
6. Require completed **success** on the final SHA for both Python 3.11/3.12
   `paid-food-fast` and full `test`. A queued/in-progress/cancelled/skipped
   job is not success. Capture each assigned runner ID and Actions job URL.
7. Run the already deployed **owner-gated, main-only, manually dispatched**
   VPS Operator inspection and verify its unchanged `aceops` boundary.
   Historical successful `restart-perviy` is not proof of the third runner.
   Do not modify operator sudoers as part of ordinary CI scaling.

The `change-scope` classifier now uses the existing `ace-vps` Linux
self-hosted pool after GitHub-hosted pre-runner failures on canonical
PR #109/#124 (Issue #125). The underlying GitHub-hosted provisioning
reason was not exposed in available job logs; this is an operational
workaround, not a claim that billing, availability, or YAML was proven faulty.
**No ACE Python tests or studies are moved to hosted runners**. Docs-only
Python matrix skipping, narrowly scoped study paths, pip cache, and PR-only
supersession cancellation stay unchanged. Acceptance remains open until the
actual runner IDs, three-way overlap, resource readings and final-SHA CI
evidence are documented.
