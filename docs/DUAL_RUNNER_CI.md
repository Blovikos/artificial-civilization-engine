# ACE Ubuntu self-hosted GitHub Actions

## Dedicated runner routing

ACE uses two Ubuntu runners. Focused tests target
`[self-hosted, linux, x64, ace-vps]`. Full tests and offline research target
`[self-hosted, linux, x64, ace-heavy]`. Runner names may change after
reinstallation.

The focused and full matrices run independently across the two runners.
Within each matrix, Python 3.11 and 3.12 run serially with `max-parallel: 1`
and four pytest-xdist workers per job. Offline studies share High CPU with
the full matrix.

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
normal test route. Offline studies retain their own code-path and manual triggers.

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

The fast/full Python matrix and offline economy research workflows use a concurrency group keyed by workflow name and PR number. A new PR commit cancels superseded jobs for **that same PR and workflow**, preventing old 30-day simulations from monopolizing `ace-heavy`. This does not cancel another PR, a manually dispatched research cohort, or post-merge `main` verification (`cancel-in-progress` applies only to `pull_request`). Code and workflow changes require successful Python 3.11/3.12 checks on the final PR head. Require completed research evidence when the change triggers an offline study.

## Parallel research seeds

The opening flour pull-request study and household reserve study run seeds
77 and 88 as two processes on High CPU. Each process has its own output
directory and SQLite databases. The job requires both processes to exit successfully. The opening flour workflow's manual seed selection
still runs the selected seed. Pytest worker limits remain four per job.

On the 4-vCPU High CPU runner, a 30-day household reserve benchmark took
123 seconds serially and 67 seconds concurrently. The two concurrent
Python processes each peaked at about 63 MiB RSS. The comparison excludes
job setup and artifact upload. [Benchmark](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43931287894).
