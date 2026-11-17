# ACE Ubuntu self-hosted GitHub Actions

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
