# Self-hosted CI — legacy index

The former EPYC/Ryzen two-machine description was superseded. For current
routing and the pending three-CI-runner cutover, use
[ACE Ubuntu self-hosted GitHub Actions](DUAL_RUNNER_CI.md) and the executable
[Python test workflow](../.github/workflows/tests.yml).

Target: a single 16-vCPU / 32-GiB / 120-GB VPS, two ordinary
`ace-vps` registrations, one `ace-heavy` research registration,
and the separately isolated `ace-ops` management runner. This target
is **not confirmed deployed** until actual GitHub runner IDs/labels,
three simultaneous jobs, host pressure and final-SHA checks are verified.
