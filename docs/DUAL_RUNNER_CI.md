# ACE dual-runner GitHub Actions routing

## Registered servers and safety

- Existing EPYC Windows VPS: runner `VDSWIN2K22`, verified from successful GitHub Actions jobs with the `ace-vps` label. Intended for fast tests.
- Dedicated High-CPU Windows VPS: runner `dedik`, configured by the owner with `ace-fast` and `ace-heavy`. Intended for full tests and long economic stress.
- The `self-hosted`, `windows` and `x64` labels are GitHub runner default labels. Both Windows runners must retain them. If installed using `--no-default-labels`, configure the missing labels before running.
- **Do not add `ace-vps` or `ace-heavy` to the laptop runner.** It must not match any of the jobs below. Leave any unlabelled laptop runner idle.
- GitHub Actions uses the conjunction of all labels in `runs-on`; the runner display name is not a scheduling label.

## Actual scheduling policy

`.github/workflows/tests.yml`:
- `paid-food-fast` -> `[self-hosted, windows, x64, ace-vps]` (EPYC).
- `test` -> `[self-hosted, windows, x64, ace-heavy]` (dedik), after fast checks pass.
- Each Python 3.11/3.12 matrix has `max-parallel: 1` so a single 4-vCPU dedicated runner is never overloaded by both versions of the full `pytest -n 4` job at once.

`.github/workflows/economic-stress-selfhosted.yml`:
- Manual, no-LLM long experiments -> `[self-hosted, windows, x64, ace-heavy]` (dedik).
- The manual stress matrix also stays serial for CPU capacity and predictable RAM use.

The old generic `runs-on: self-hosted` is removed from these Windows jobs to avoid accidentally using the laptop. Other explicit `ubuntu-latest` paid/API/manual workflows are unchanged.

## Idle capacity and priority

Ryzen is **eligible** for fast tests via its `ace-fast` label, but the automatic fast workflow intentionally uses the stricter existing `ace-vps` label. This prevents a fast job from occupying dedik when a heavy job arrives. GitHub's built-in self-hosted scheduler cannot express an atomic rule 'route fast to Ryzen only when there are no queued heavy jobs', nor can it preempt an already running fast job. Implementing that requires a separate dispatch/queue controller with robust locking and cancellation policy; do not advertise idle-Ryzen fast spillover as implemented.

## Verification

After branch PR is opened, inspect the GitHub Actions job details. Fast jobs should show runner `VDSWIN2K22`, full tests runner `dedik`. Require successful Python 3.11 and 3.12 for both jobs before merging. If any job is queued despite an online runner, inspect that runner's effective labels and service state; never change back to a generic `self-hosted` target to make the queue move.
