# Ubuntu VPS CI for ACE

ACE's offline routine CI runs exclusively on two dedicated Ubuntu VPS
runners, not on a developer's laptop.

- EPYC `ace-vps`: fast focused Python 3.11 and 3.12 matrix.
- Ryzen `ace-heavy`: full Python 3.11 and 3.12 matrix and opt-in or PR
  long-horizon economic studies.

Both matrices run concurrently with one another. Each version runs
serially on its own VPS, using four pytest-xdist workers and
`--dist loadfile` to avoid oversubscription and increase SQLite
module-level isolation. Workflow setup uses bash, checkout, the pip
cache via `actions/setup-python`, and `python -m pip install -e ".[dev]"`.
No Git-for-Windows setup or PowerShell is required.

The extensive stress suite remains manual; smaller specifically selected
30-day economic research protocols can run in PR CI. Never infer
experimental success from a skipped workflow or a still-running job.
No paid LLM secrets or calls are necessary for ordinary CI.

Inspect the job runner labels and completed GitHub Actions results
before merging. If jobs remain queued, verify both Ubuntu runner services
and the `linux`, `x64`, `ace-vps` / `ace-heavy` labels instead of
falling back to generic `self-hosted`.
