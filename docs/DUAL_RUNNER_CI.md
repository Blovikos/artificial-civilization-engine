# ACE Ubuntu dual-runner GitHub Actions

## Dedicated runner routing

Both dedicated ACE VPS runners now use **Ubuntu**, not Windows. All offline
routine workloads are restricted to labels, rather than generic self-hosted
machines:

- Fast focused tests on EPYC: `[self-hosted, linux, x64, ace-vps]`.
- Full Python tests and longitudinal experiments on dedik:
  `[self-hosted, linux, x64, ace-heavy]`.

The labels are a conjunction. Runner **names** may change after Ubuntu
reinstallation; do not use a machine name as an Actions scheduling label.
Verify the actual runner names and operating system in completed job
metadata. Do not route workloads to a laptop or use generic `self-hosted`
without a dedicated safety label.

`.github/workflows/tests.yml` launches fast and full matrices **independently**,
without `needs`. Each VPS executes Python 3.11 and 3.12 sequentially
(`max-parallel: 1`, four pytest-xdist workers per version) to avoid excessive
per-runner contention. The two VPS can run concurrently. Long studies also
use `ace-heavy` and therefore queue behind an already running full suite.

Legacy Windows PowerShell setup and Git-for-Windows PATH steps have been
removed. Every relevant workflow runs ordinary Ubuntu `bash`, uses
`actions/setup-python` for the target interpreter, installs `.[dev]`, and
stores scenario reports under `runner.temp`. Paid RouterAI experiments
remain on manually authorized GitHub-hosted `ubuntu-latest`, not self-hosted.

## Verification is part of development

Do not presume a new runner has matching labels simply because it was
installed. After each PR trigger inspect which runner picks up each
job and ensure it reports Linux. A queued job is a label/service problem,
not test success. Require successful **fast and full 3.11 and 3.12** checks
before merging. An offline long-run experiment is successful only after its
actual workflow concludes green and artifacts are available.

Never run CI or economic stress tests on the user laptop.

## Superseded pull-request runs

The fast/full Python matrix and offline economy research workflows use a concurrency group keyed by workflow name and PR number. A new PR commit cancels superseded jobs for **that same PR and workflow**, preventing old 30-day simulations from monopolizing `ace-heavy`. This does not cancel another PR, a manually dispatched research cohort, or post-merge `main` verification (`cancel-in-progress` applies only to `pull_request`). Each actual final PR head must still obtain successful fresh Python 3.11/3.12 results and completed research evidence before merge.
