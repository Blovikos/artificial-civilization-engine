# ACE dual-runner GitHub Actions routing

## Registered servers and safety

- Existing EPYC Windows VPS: runner `VDSWIN2K22`, verified from successful GitHub Actions jobs with the `ace-vps` label. Intended for fast tests.
- Dedicated High-CPU Windows VPS: runner `dedik`, configured by the owner with `ace-fast` and `ace-heavy`. Intended for full tests and long economic stress.
- The `self-hosted`, `windows` and `x64` labels are GitHub runner default labels. Both Windows runners must retain them. If installed using `--no-default-labels`, configure the missing labels before running.
- **Do not add `ace-vps` or `ace-heavy` to the laptop runner.** It must not match any of the jobs below. Leave any unlabelled laptop runner idle.
- GitHub Actions uses the conjunction of all labels in `runs-on`; the runner display name is not a scheduling label.

## Actual scheduling policy

`.github/workflows/tests.yml`:
- `paid-food-fast` -> `[self-hosted, windows, x64, ace-vps]` (EPYC) for both Python 3.11 and 3.12.
- `test` -> `[self-hosted, windows, x64, ace-heavy]` (dedik) for both Python 3.11 and 3.12.
- Both jobs are independent: **no `needs: paid-food-fast`**. GitHub queues fast and full jobs immediately, so EPYC and dedik can execute in parallel.
- Each machine runs its two Python versions serially (`max-parallel: 1` per job) to avoid 8-way pytest oversubscription on 4 vCPU.
- Both jobs are required for CI success. Full tests may finish even when fast fails; this is an intentional scheduling tradeoff.

`.github/workflows/economic-stress-selfhosted.yml`:
- Manual, no-LLM long experiments -> `[self-hosted, windows, x64, ace-heavy]` (dedik).
- The manual stress matrix stays serial for predictable RAM and CPU usage.

No generic `runs-on: self-hosted` remains in these Windows jobs. Separately authorized manual paid-LLM workflows use `ubuntu-latest`, never a private runner or the laptop.

## Idle capacity and priority

Fast and full are deliberately **independent**. EPYC is assigned both fast versions, dedik both full versions. The second runner is not available for fast spillover while it is reserved for heavy tests, even if temporarily idle. This is static dedicated routing, not a cross-workflow priority or load-balancing scheduler. GitHub cannot preempt a running job to give another job priority.

## Verification

After branch PR is opened, inspect the GitHub Actions job details. Both fast Python 3.11/3.12 jobs must show `VDSWIN2K22`; both full jobs must show `dedik`. Require successful Python 3.11 and 3.12 for both jobs before merging. If any job is queued despite an online runner, inspect that runner's effective labels and service state; never change back to a generic `self-hosted` target to make the queue move.
