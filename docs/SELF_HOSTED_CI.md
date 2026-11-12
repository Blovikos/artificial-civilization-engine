# Windows self-hosted CI for ACE

ACE's Python CI runs on a dedicated Windows Server 2022 VPS (`ACE-VPS`) with Python 3.11 and 3.12, sequentially per version to avoid competing for the VPS's 8 GB RAM.

## Routine pull requests and main pushes

`.github/workflows/tests.yml` runs the focused household/food/affordability gate, then the complete pytest suite. The complete suite uses four xdist workers (`python -m pytest -q -n 4 --dist loadfile --durations=15`) to test modest, controlled parallelism. Python version jobs have `max-parallel: 1`. The worker grouping keeps each test module on one worker; it does not guarantee freedom from shared global state. Both Python matrices must actually pass before a merge is considered validated.

The VPS runner must have Git for Windows Bash under `C:\Program Files\Git\bin`, Windows PowerShell, sufficient free disk, and a working network connection. Ensure the VPS has enough free disk space for SQLite experiments. `actions/setup-python` caches pip downloads using `pyproject.toml` as the cache key, but still installs the editable project; no speedup is guaranteed until benchmarked.

## Long stress suite (manual)

`.github/workflows/economic-stress-selfhosted.yml` contains the existing offline 2-day smokes and extensive 30/90-day economic stress cases. It runs only via **Actions → Long economic stress experiments → Run workflow**. It does not call a paid LLM provider. Select a trusted branch and ensure the VPS runner is online. This is intentionally excluded from routine pull requests and main pushes. CI performance and economic invariants must not be inferred from a job that was skipped or never dispatched.

## Performance and correctness

Four xdist processes are a benchmark trial on a 4-vCPU EPYC Rome VPS with 8 GiB memory. Compare actual wall-clock performance against the laptop and monitor RAM and disk I/O. Confirm SQLite/temp-file isolation and compare wall-clock time against the previous serial CI; some tests can fail or slow down in parallel. If that happens, revert the xdist command to serial, investigate the shared resource, and re-enable parallelism only after isolation is proven. Full experiments are kept sequential within each Python version and their artifacts retain independent scenario directories.

A self-hosted runner executes repository code with the runner user's privileges. Avoid running untrusted PR code or exposing paid-provider secrets. Keep laptop OS updates, limited runner permissions, and separate manual provider workflows.


## VPS-only runner selection

Both workflow files require `[self-hosted, windows, x64, ace-vps]`. In repository Settings -> Actions -> Runners, select the VPS runner and add the **custom label** `ace-vps`; runner **name** `ACE-VPS` does not automatically grant that label. Never give that label to the laptop runner (`BLOVIK`). If jobs wait in queue, check the label and the VPS runner service, not the laptop. This prevents CI from accidentally using the laptop even if it comes online.

The first benchmark should retain `python -m pytest -q -n 4 --dist loadfile --durations=15` on both Python versions. A queue is not evidence of tests passing; successful Actions checks are required.
