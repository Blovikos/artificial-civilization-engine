# ACE VPS operator — controlled GitHub Actions access

**Status:** Proposed, not operational. Review PR #103 and Issue #104. Baseline `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`. No server bootstrap has been verified.

## Scope and trust boundary

The manual-only `.github/workflows/vps-operator.yml` uses `workflow_dispatch` on `main`, restricted to `github.actor == github.repository_owner`. It never checks out a pull-request branch, takes a shell-command parameter, loads provider keys or gives generic `sudo`. The workflow requests only `contents: read`.

| Operation | Label used | Privilege |
| --- | --- | --- |
| `inspect` | `ace-heavy` | Read-only host/systemd snapshot, no sudo |
| `inspect-ace-vps` | `ace-vps` | Identical nonprivileged snapshot, independently runnable |
| `restart-ace-vps` | `ace-heavy` | Narrow root-owned helper for the *opposite* service |
| `restart-ace-heavy` | `ace-vps` | Narrow root-owned helper for the *opposite* service |

Each manual operation is individually selectable. Either inspection can be run without the other runner being online; a requested job cannot run if **its own** matching runner is unavailable. A restart on an offline opposite-role runner still requires a live initiating runner. Operations share a non-cancelling concurrency group; there is no open-ended repair shell.

**Observed label overlap:** the new runner `perviy` accepted `ace-vps` fast jobs while `vtoroy` accepted `ace-vps` full jobs *at the same time* (run 44023177112, 05:32–05:33 UTC); both also accepted `ace-heavy` jobs in earlier runs. Both use host `aleksejvag-vps-3`, with separate work roots `/home/runner/actions-runner/_work` and `/home/runner/actions-runner-1/_work`. Thus both matching roles are demonstrably schedulable on both registrations at those checkpoints. This **is not safe to rely on for cross-service restart routing**. Full current label inventory, Linux UIDs and exact unit names still require administrative verification.

**Important rollout gate:** GitHub's main-branch API snapshot reports `protected: false`. Protect `main` against unreviewed changes to operator workflows and require relevant reviews before granting any passwordless restart rights. A private repository and an owner-actor check are not sufficient privilege isolation. If protection cannot be enabled or untrusted pull-request code can run under a sudo-enabled runner account, remain in inspection-only mode.

## One-time owner checkpoint on the *new* 8-vCPU / 16-GiB Ubuntu VPS

Use the VPS provider console or an existing trusted administrator session, **not** a password or SSH private key sent to chat. Do not touch the retired VPS.

First, inspect without changing state:

```bash
hostname
nproc
free -h
df -hP / /home
sudo systemctl list-units --all --type=service 'actions.runner.*' --no-pager
sudo systemctl list-unit-files --type=service 'actions.runner.*' --no-pager
ps -eo user=,pid=,comm= | grep 'Runner.Listener' || true
```

In GitHub **Settings → Actions → Runners**, confirm both registrations are online and inspect all custom labels. Before enabling restarts, remove overlapping role selectors by assigning `ace-vps` only to its intended runner and `ace-heavy` only to its opposite runner (plus built-in `self-hosted`, `linux`, `x64` on each), unless a stronger reviewed scheduling isolation is implemented. Match the real runner names to exact systemd services. For **each actual unit name copied from the preceding output**, inspect:

```bash
sudo systemctl show --no-pager -p Id -p User -p LoadState -p ActiveState -p MainPID -p FragmentPath 'ACTUAL_UNIT.service'
sudo systemctl is-active 'ACTUAL_UNIT.service'
```

Confirm the two unit names are distinct and both run as non-root. Do not guess from labels, directory names or old runner IDs. Match each running process with the intended service; verify both are not writing to the same work/temp directory. The `inspect` workflow additionally prints the OS user and UID of its own job.

## Post-review, post-merge privileged bootstrap (optional)

Do **not** use any of these installation commands on an unreviewed PR checkout. First verify that PR #103 has been reviewed, approved, merged, and that the installed script bytes come from the **approved merged commit SHA** in a trusted checkout. Configure protected `main` and review the exact runner accounts before installing any sudoers rule.

1. Install the allowlisted helper outside the runner checkout and lock down ownership:

   ```bash
   sudo install -o root -g root -m 0755 scripts/ops/ace-runner-service /usr/local/sbin/ace-runner-service
   sudo install -d -o root -g root -m 0755 /etc/ace-runner-ops
   sudo bash -n /usr/local/sbin/ace-runner-service
   ```

2. Write the **real, distinct, previously verified systemd unit IDs**, one complete service name per file. The following are **templates**, not literal service names:

   ```bash
   printf '%s\n' 'ACTUAL_VPS_UNIT.service'   | sudo tee /etc/ace-runner-ops/ace-vps.unit >/dev/null
   printf '%s\n' 'ACTUAL_HEAVY_UNIT.service' | sudo tee /etc/ace-runner-ops/ace-heavy.unit >/dev/null
   sudo chown root:root /etc/ace-runner-ops/*.unit
   sudo chmod 0644 /etc/ace-runner-ops/*.unit
   sudo stat -c '%U %a %n' /usr/local/sbin/ace-runner-service /etc/ace-runner-ops /etc/ace-runner-ops/*.unit
   ```

   The helper pins `/bin/bash -p` (no inherited Bash startup environment), sets a fixed `PATH`, and calls the local systemd **system** manager. It refuses symlinks, non-root-owned or writable mappings, duplicate units, malformed names, root-running services, known same-service cgroups, **and any caller not running in the mapped opposite service's cgroup**. It uses only `systemctl restart` for the mapped unit; it cannot reinstall a runner, repair a label, or execute arbitrary commands. The cgroup guard is an accident-prevention check, **not** a security authorization boundary; it may fail safely if sudo execution is moved to an unexpected cgroup.

3. If the two runner jobs run under **different Unix accounts**, a trusted administrator may add exactly these per-account commands using `sudo visudo -f /etc/sudoers.d/ace-runner-ops`:

   ```text
   HEAVY_OS_USER ALL=(root) NOPASSWD: /usr/local/sbin/ace-runner-service restart ace-vps
   VPS_OS_USER ALL=(root) NOPASSWD: /usr/local/sbin/ace-runner-service restart ace-heavy
   ```

   Replace both user placeholders after verifying the actual service `User` and job UID. Then `sudo visudo -c`. Never copy the placeholders literally. Never grant `NOPASSWD: ALL`, wildcard `systemctl`, a generic shell or broad access to `.credentials`.

   **If both runner services use the same Unix account**, these two rules merge into **both restart capabilities for every process on that account**, including PR tests. Do not install them by default. An owner must explicitly accept that risk after protecting execution of untrusted workflows, or isolate management in a separate Unix account **and** prevent PR workflows from targeting its runner (e.g. an appropriately restricted runner group / protected approved workflow, where supported). A label alone is not an authorization boundary.

4. In GitHub, manually dispatch `inspect` and `inspect-ace-vps` on `main`, record run IDs and identities. Only after safe privilege setup dispatch **one** opposite-role restart. Check the exact service comes back online, that CI is assigned to the expected runner, and that the Actions job reports success. Do not repeatedly restart busy services or interrupt independent research.

## Completion criteria and limits

- Security review plus branch protection/PR trust boundary verified; exact `User`, `MainPID`, unit IDs and full registration labels recorded.
- Both independent inspection operations succeed from `main` (owner-initiated), without sudo.
- After approved bootstrap, one controlled cross-runner restart completes, with actual service recovery and job reassignment evidence.
- On final PR SHA, `paid-food-fast` and full `test` complete successfully on **both** Python 3.11 and 3.12. Draft-PR full-job skips, queued or cancelled jobs do not count.
- Measure overlapping `ace-vps` and `ace-heavy` CPU/RAM/disk pressure, not merely registration or YAML routing. Do not reduce xdist parallelism without measured saturation.
- Add any future label repair, service update or configuration operations only as separately reviewed allowlisted commands. No universal root shell, secrets in output, paid infrastructure changes, or unapproved provider API calls.

GitHub connector operations that edit PRs and review checks do not themselves dispatch manual workflows or manage GitHub runner registrations. An authorized operator must run the manual workflow through GitHub Actions UI or supported Work browser. Remote Actions access does not exist until the workflow is merged and executed by a live runner.
