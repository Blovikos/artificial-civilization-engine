# ACE Ubuntu self-hosted GitHub Actions

## Dedicated runner routing

ACE uses two **logical Ubuntu runner roles** (not necessarily two physical
servers):

- `[self-hosted, linux, x64, ace-vps]`: focused and full Python 3.11/3.12
  pytest checks.
- `[self-hosted, linux, x64, ace-heavy]`: long-running offline research,
  not ordinary full pytest.

For Issue [#94](https://github.com/Blovikos/artificial-civilization-engine/issues/94),
the operator reports **both runner processes on one VPS with 8 vCPU / 16 GiB
RAM**. Treat this as a *shared physical capacity budget*, not two independent
machines. GitHub job assignments confirm the logical roles but do not prove
physical co-location or the actual available CPU/RAM; see the evidence and
verification steps below. Physical runner names do not have to match labels.

Each Python matrix uses `max-parallel: 1`, but **that limit is per job matrix**,
not a global cap across fast, full, research and independent workflows. The
currently observed single `ace-vps` registration serializes individual
fast/full jobs; the separately registered `ace-heavy` runner can run concurrently
and compete for the same reported physical CPU/RAM. Focused pytest uses
`-n 4`; full pytest uses `-n 2`. Avoid adding workers or assigning both
roles to one registration until VPS capacity has been measured. Full CI on
both Python versions remains required to merge code, and documentation-only
PRs still skip both self-hosted matrices.

Legacy Windows PowerShell setup and Git-for-Windows PATH steps have been
removed. Every relevant workflow runs ordinary Ubuntu `bash`, uses
`actions/setup-python` for the target interpreter, installs `.[dev]`, and
stores scenario reports under `runner.temp`. Paid RouterAI experiments
remain on manually authorized GitHub-hosted `ubuntu-latest`, not self-hosted.

## Documentation-only changes

The Python tests workflow still starts for pull requests and pushes to
`main`. A lightweight GitHub-hosted job checks the complete Git diff.
Changes limited to `docs/**`, `README.md`, and `PROGRESS.md` skip both
self-hosted matrices. A change outside those paths keeps the normal matrices
eligible. If the base revision cannot be compared, the workflow uses the
normal test route. Offline studies retain their own *specific mechanism* code-path and manual triggers; shared trial plumbing alone does not trigger every historical long study.

[Python tests workflow](../.github/workflows/tests.yml)

## Verification is part of development

Do not presume a new runner has matching labels simply because it was
installed. For changes that require Python tests, inspect which runner picks up each
job and ensure it reports Linux. A queued job may mean a busy/offline runner or unavailable labels;
it is **not test success**. A cancelled, skipped, failed or still-running
matrix cell is also not a pass. Require successful **fast and full 3.11 and
3.12** checks on the final candidate SHA before merging. An offline long-run experiment is successful only after its
actual workflow concludes green and artifacts are available.

Never run CI or economic stress tests on the user laptop.

## Superseded pull-request runs

The fast/full Python matrix and automatically triggered offline economy research workflows use a concurrency group keyed by workflow name and PR number. A new PR commit cancels superseded jobs for **that same PR and workflow**, preventing old 30-day simulations from monopolizing `ace-heavy`. This does not cancel another PR, a manually dispatched research cohort, or post-merge `main` verification (`cancel-in-progress` applies only to `pull_request`). Code and workflow changes require successful Python 3.11/3.12 checks on the final PR head. Require completed research evidence when the change triggers an offline study.

## Parallel research seeds

The opening flour pull-request study and household reserve study run seeds
77 and 88 as two processes on High CPU. Each process has its own output
directory and SQLite databases. The job requires both processes to exit successfully. The opening flour workflow's manual seed selection
still runs the selected seed. Pytest worker limits remain four per job.

Historical benchmark on the **former 4-vCPU High CPU host** (not a
measurement of the newly reported shared 8-vCPU VPS): a 30-day household
reserve benchmark took 123 seconds serially and 67 seconds concurrently.
The two concurrent Python processes each peaked at about 63 MiB RSS. The comparison excludes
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

## Issue #94 — historical routing evidence, current host pending (2026-11-17)

Source revision: [`0895e27e`](https://github.com/Blovikos/artificial-civilization-engine/commit/0895e27e346f5dba24d6e6648c0d40b73ed1ee64).
**Operator update:** the previous hosting subscription expired and the former
VPS stopped; two self-hosted runner processes have since been installed on a
**new** 8-vCPU / 16-GiB VPS. Do **not** attempt to restore the old host.

The job API confirms the following **historical pre-migration assignments**.
It does not identify the new registrations, their labels, or whether they
are currently online. Do not use historical IDs or successes as evidence
that the new VPS is working:

| Runner ID | Runner name | Job labels | Role |
| --- | --- | --- | --- |
| 24 | `vpslowperf` | `self-hosted, linux, x64, ace-vps` | Fast and full tests |
| 25 | `vdshhighcpuperf` | `self-hosted, linux, x64, ace-heavy` | Offline studies |

Both historical registrations belonged to runner group `Default`. [PR test run 43995704066](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43995704066)
completed four successful jobs: focused 38 passing tests on each Python
version, full 590 on each. Its full Python 3.11 job ran 01:28:18–01:30:20
UTC on runner 24. [Offline run 43995703883](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43995703883)
completed on runner 25 during 01:28:32–01:30:25 UTC: the roles **overlapped**
in real **historical** execution. Job logs name different machines,
`msk-1-vm-7q4o` and `msk-1-vm-av0v`; these old hostnames do not establish
anything about the new VPS. Confirm both current runner services and their
own work/temp directories on the new host.

**The historical post-merge main check is not green.** At `0895e27e`,
[main run 43996470091](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43996470091)
has focused Python 3.11 success, full Python 3.11 failure after exactly
ten minutes, full Python 3.12 cancelled, and focused Python 3.12 queued.
The failed job stopped reporting while `Run tests` was active; the job
log endpoint did not provide a terminal pytest traceback. An interrupted
runner or lost heartbeat was previously a hypothesis. The operator
subsequently identified **expiration of the old hosting** as the reason
the former runners stopped. This older run cannot diagnose the new VPS.
Do not treat the successful historical PR or stopped historical main run
as a new-host acceptance check, and do not restart the old server.

**New-host live evidence is emerging (17 November, 05:14 UTC).**
The [research run 44022646260](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44022646260)
assigned `real-food-capacity` to **new runner 27, `vtoroy`**, and
[run 44022929635](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44022929635)
assigned that same requested `ace-heavy` job to **new runner 26,
`perviy`**. Both job logs report **machine `aleksejvag-vps-3`**,
with independent work roots:
`/home/runner/actions-runner-1/_work` (27) and
`/home/runner/actions-runner/_work` (26). Thus both runner processes
**did start jobs on the new common machine**, and both matched jobs that
requested `[self-hosted, linux, x64, ace-heavy]`. This does not prove
8-vCPU/16-GiB availability, CPU/RAM isolation or completed studies.
The cited heavy runs were later `cancelled` as newer commits to that PR
replaced their runs; do not count them as success or as evidence of a
crashed runner.

Meanwhile the corresponding Python workflows
[44022646194](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44022646194)
and [44022929642](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44022929642)
had `ace-vps` cells queued without any assignment, then cancelled when
superseded. This suggests a **possible missing/mismatched `ace-vps`
registration label**, not a confirmed outage: job `labels` show
requirements, **not the full set of labels on each runner**. Check
both registration records directly before altering labels or blaming
resource pressure. The admin runner-list endpoint is not exposed by the
connected GitHub client, so current `online/offline` statuses and full
label sets remain unverified.

The earlier [docs-only run 44022180951](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44022180951)
and [44022468295](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/44022468295)
had successful lightweight scope checks and `skipped` self-hosted jobs,
and cannot be counted as new-host probes. No self-hosted smoke or paid
workload was dispatched **by this audit**.

### Read-only verification on the VPS / GitHub

With an account authorized to administer repository runners, inspect
**Settings → Actions → Runners** or use:

```bash
gh api repos/Blovikos/artificial-civilization-engine/actions/runners \
  --jq '.runners[] | [.id, .name, .status, .busy, ([.labels[].name] | join(","))] | @tsv'
```

On the actual VPS (no secrets or privileged modifications), check both
runner service units and their CPU, memory and disk limits:

```bash
hostname; nproc; free -h; df -h /; uptime
systemctl list-units 'actions.runner*' --all
ps -eo pid,comm,pcpu,pmem,rss --sort=-pcpu | head -n 20
```

Confirm from the hosting control plane whether both service processes
are on **one host**, and that they use distinct work/temp directories.
Inspect **new host** services and their journals, and do not conflate
these with the former host's 01:34–01:44 UTC interruption. Never publish
tokens or private data. If either runner is offline, diagnose heartbeat,
CPU/memory pressure, OOM, disk, network and permissions **before** any
restart. Once new registration, labels and healthy service processes
are confirmed, use a small trusted self-hosted probe on each label,
then verify all four Python jobs complete with `success` on a current
candidate SHA; `queued`, `cancelled`, and `skipped` are not acceptance.

### Scheduling and risk decision

Recommended assignment, **subject to checking current labels on both
new registrations**: ensure exactly one of the two processes (for example
`perviy`) has `ace-vps`, and the other (`vtoroy`) has `ace-heavy`;
remove the opposite custom role label from each registration to avoid
misrouting. This is a runner-registration setting, **not** a reason to
change `runs-on` in repository workflows. GitHub allows editing labels
on existing registered runners through Settings → Actions → Runners →
runner name → Labels; avoid modifying labels during active study jobs. Existing PR-specific `concurrency` cancels superseded
work of the *same workflow and PR*; it must not cancel independent PRs
or manual research. Research workflows have narrow code-path triggers.
Some studies run two seeds as distinct Python processes inside one job,
so the actual simultaneous process count can exceed the two runner jobs.
There is **no global CPU/RAM quota** enforced by GitHub Actions across
these two roles. Do not increase xdist fanout or launch several manual
long experiments on the shared VPS before recording peak CPU, RSS,
available RAM/swap, disk and queue latency under a representative
overlap. The old four-vCPU benchmark is not a current 8-vCPU baseline.
