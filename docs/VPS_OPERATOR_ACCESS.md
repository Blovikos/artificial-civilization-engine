# ACE VPS operator — controlled GitHub Actions access

**Status:** Proposed, not installed/operational until reviewed and merged to `main` and one-time VPS bootstrap is performed. Source: `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`. Owner: DevOps; reviewer: Lead Architect; Issue #94.

## Purpose and current situation

Two self-hosted GitHub runners (previously observed as `perviy` and `vtoroy`) share one 8-vCPU / 16-GiB Ubuntu VPS. The full and focused Python 3.11/3.12 matrices require `ace-vps`; long offline workflows request `ace-heavy`. Recent Actions showed both new registrations receiving heavy jobs while ordinary jobs were queued. Verify CURRENT registration and labels; these observations are not proof of current settings.

Manual `.github/workflows/vps-operator.yml` supports three fixed operations, and only from `main` when the GitHub dispatch actor is repository owner:

- `inspect`: nonprivileged CPU, RAM, disk, runner process counts and unit names, on `ace-heavy`.
- `restart-ace-vps`: initiated by an `ace-heavy` runner, restarts only the root-configured `ace-vps` systemd unit.
- `restart-ace-heavy`: initiated by an `ace-vps` runner, restarts only the root-configured `ace-heavy` systemd unit.

The workflow has no `pull_request`, `push`, or issue-comment trigger; no untrusted source checkout; no shell input or secret printing; and only read access to repository contents. It does not provide arbitrary root shell, free-form package installs, GitHub label management, or OS reconfiguration.

**Limitation:** A normal ChatGPT GitHub connector can author PRs/issues but does not currently expose manual GitHub Actions dispatch. A user or authorized DevOps in ChatGPT Work with GitHub UI access can choose Actions → ACE VPS operator → Run workflow → main. Creating a GitHub issue does not itself execute a command on the server. GitHub authorization belongs to an account/App, not an isolated ChatGPT Project.

## One-time privileged bootstrap

After PR review/merge, use GitHub Actions → ACE VPS operator → inspect to discover real systemd service unit names. If `ace-heavy` is unavailable, use provider console; no CI workflow can power on its own offline runner.

A trusted administrator must perform this once on the VPS, from a trusted checkout of the merged SHA (never from an unreviewed PR):

1. Install root-owned helper: `sudo install -o root -g root -m 0755 scripts/ops/ace-runner-service /usr/local/sbin/ace-runner-service`.
2. Create root-owned unit mapping directory: `sudo install -d -o root -g root -m 0755 /etc/ace-runner-ops`.
3. Place the **actual**, distinct root-owned systemd runner unit names (not placeholders) into `/etc/ace-runner-ops/ace-vps.unit` and `/etc/ace-runner-ops/ace-heavy.unit` (one line per file). Use `sudo systemctl list-units --all --type=service 'actions.runner.*'` and `sudo systemctl cat ACTUAL_UNIT` to verify names; `sudo chown root:root /etc/ace-runner-ops/*.unit && sudo chmod 0644 /etc/ace-runner-ops/*.unit`.
4. Use `sudo visudo -f /etc/sudoers.d/ace-runner-ops` to add the following for the **real OS account** that runs the self-hosted jobs; if runner accounts differ, add a separate exact rule for each:

   `RUNNER_OS_USER ALL=(root) NOPASSWD: /usr/local/sbin/ace-runner-service restart ace-vps, /usr/local/sbin/ace-runner-service restart ace-heavy`

   Replace `RUNNER_OS_USER`, do not copy it literally. Check `sudo visudo -c`. Never grant `NOPASSWD: ALL`, a wildcard `systemctl`/shell rule, Docker socket access, or read access to `.credentials`.

The wrapper is not sourced from the workflow/repository at runtime: it is installed independently as a root-owned executable, accepts only the two exact roles, rejects untrusted/symlinked/group-writable mappings, validates runner service naming and refuses self-restart when detectable through its cgroup. This deliberately limits the harm if an ordinary PR test runs malicious code.

## Security and capacity notes

**Every process running under the trusted runner's Unix account can invoke these exact sudoers commands**, not only this workflow. Requiring owner-only dispatch is useful but not a security boundary against arbitrary code running in an existing self-hosted PR job. Protect repository access and branch/PR reviews. For stronger privilege separation, configure a dedicated management runner/group on a separate OS account and route operator jobs there. Keep service files and mapping files root-owned. Restrict the test runner from privileged secrets and arbitrary root.

`ace-vps` and `ace-heavy` should map to genuinely different runner instances. To prevent self-restart, operate one from the other; if both runner registrations carry both labels, the intended cross-runner dispatch may select its own target. DevOps must first verify or correct the mapping and labels. If `ace-vps` is offline, `restart-ace-heavy` queues; no magical recovery of an unavailable host exists.

Start with `inspect`. Then test one opposite-runner restart only after verified mapping, active status and privileged bootstrap. Check GitHub registrations and actual completed Python 3.11/3.12 fast/full jobs, plus CPU/RAM during overlapping workloads. Do not interpret a successful YAML parse or docs-only run as verified remote administration.

Any expansion to runner re-registration, label repair, package upgrades, firewall/OS/security configuration, or secrets management needs a *separately reviewed allowlisted action* in a PR, not generic user-supplied shell. Paid provider workloads are not part of this access channel.

## Acceptance

1. Security review of strict dispatch guards, root helper, file ownership and explicit sudoers.
2. Workflow is available on default `main`; first `inspect` run assigns a known live runner.
3. Real distinct systemd units and runner labels are verified; one cross-service restart is proven; GitHub jobs reassign correctly.
4. Full `paid-food-fast` and `test` Python 3.11/3.12 on final PR SHA, as well as measured concurrent resource usage. Queued/skipped jobs are NOT pass.
