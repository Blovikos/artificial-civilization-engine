# ACE Ubuntu self-hosted GitHub Actions

## Dedicated runner routing

ACE uses two Ubuntu self-hosted runner label sets. The ordinary VPS
`[self-hosted, linux, x64, ace-vps]` runs **both the focused checks and the
full Python 3.11 / 3.12 pytest matrix**. The High CPU runner
`[self-hosted, linux, x64, ace-heavy]` is reserved for costly offline
research, not ordinary full test jobs. Physical runner names may differ from
the labels after reinstall.

Each Python matrix uses `max-parallel: 1`. As the same VPS runner handles
both jobs, they naturally queue without oversubscribing that host; full pytest
uses two xdist workers rather than four on the ordinary VPS. Full CI on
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

On the 4-vCPU High CPU runner, a 30-day household reserve benchmark took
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

## VPS management security (Issue #104)

Both new-host runner services `perviy` and `vtoroy` are known as `actions.runner.Blovikos-artificial-civilization-engine.{perviy,vtoroy}.service`; the owner verified both are active under **the same Unix account `runner`**. GitHub's current private-repository plan does not enforce the attempted `main` branch protection. Therefore **do not install passwordless sudo capabilities for `runner`**: ordinary pull-request jobs could invoke them.

PR #103 proposes only **manual read-only** `inspect` / `inspect-ace-vps` via each existing label. Privileged management is deliberately separated into a new owner-only private `ace-infrastructure` repository with a dedicated `aceops` Unix account, repo-scoped `ace-ops` runner and exactly two allowlisted, root-owned service restart commands, contingent on a one-time trusted bootstrap. This independent management runner must never be registered to ACE itself. No SSH credentials or paid infrastructure are needed. See [VPS operator access](VPS_OPERATOR_ACCESS.md) and [Issue #104](https://github.com/Blovikos/artificial-civilization-engine/issues/104).

A merged read-only workflow and separate management repository do **not** prove live remote access. Record actual manual Actions job IDs, host/user mapping, limited sudo permissions, restart recovery, and overlapping CPU/RAM metrics before closing the issue.
