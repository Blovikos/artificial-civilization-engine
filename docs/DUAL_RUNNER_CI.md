# ACE Ubuntu self-hosted GitHub Actions

## Dedicated runner routing

ACE currently uses one High CPU Ubuntu runner, registered with the labels
`[self-hosted, linux, x64, ace-heavy]`. Focused tests, full tests and offline
research use that label set. Runner names may change after reinstallation.

The focused matrix runs Python 3.11 and 3.12 with `max-parallel: 1`.
The full matrix starts after the focused matrix succeeds and also runs its
two versions serially. Each pytest job uses four pytest-xdist workers.
Offline studies share the same runner and can queue between test jobs.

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
