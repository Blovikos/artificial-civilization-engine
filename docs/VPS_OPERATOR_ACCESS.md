# ACE VPS access — read-only CI diagnostics and isolated management

Issue [#104](https://github.com/Blovikos/artificial-civilization-engine/issues/104), PR [#103](https://github.com/Blovikos/artificial-civilization-engine/pull/103). Validated baseline: `main@0895e27e346f5dba24d6e6648c0d40b73ed1ee64`.

## Risk decision

The owner confirmed that both current Ubuntu systemd runner services use the same Unix account, `runner`. The repository is private and GitHub reports `main.protected=false`; the GitHub plan's UI warns that branch protection is **not enforced** on this private repository without an upgrade. Branch-protection checkboxes are therefore not a reliable security barrier here.

Ordinary pull-request code can execute as `runner`. Passwordless `sudo` granted to `runner` would be usable by ordinary PR jobs, regardless of the `workflow_dispatch` actor guard. **Do not install `/etc/sudoers.d/ace-runner-ops` for `runner`, and do not install the historical `ace-runner-service` helper.** Its earlier proposed commands are deliberately removed from this PR.

No extra hosting is needed: use the current 8-vCPU / 16-GiB VPS. A **separate private repository**, **dedicated OS user**, and **repository-scoped management runner** are the security boundary for administrative actions. Adding a custom `ace-ops` label to an ordinary ACE runner is **not** isolation. Do not register the management runner to `artificial-civilization-engine` or any shared organization runner group.

## What PR #103 safely introduces

The manual `.github/workflows/vps-operator.yml` has two **read-only** options:

| Input | Selector | Prints |
| --- | --- | --- |
| `inspect` | `[self-hosted,linux,x64,ace-heavy]` | host uptime, CPU, RAM, disk, service identity and runner process counts |
| `inspect-ace-vps` | `[self-hosted,linux,x64,ace-vps]` | same bounded measurements on the ordinary runner |

Each job requires `main` and `github.actor == github.repository_owner`. No checkout, repository content access, secrets, arbitrary parameters, `sudo`, or restart. The selector only controls *which runner* performs inspection; it is not authority to change systemd.

**Confirmed host units supplied by owner:**

- `actions.runner.Blovikos-artificial-civilization-engine.perviy.service`
- `actions.runner.Blovikos-artificial-civilization-engine.vtoroy.service`

Both services were `active` and use `User=runner` in the owner's last systemd inspection. These are factual service identifiers, **not verified current label mappings**. The owner reports labels were corrected, but full live labels and post-change job routing still require validation. Their work roots were separately observed as `/home/runner/actions-runner/_work` and `/home/runner/actions-runner-1/_work`. Their actual shared CPU/RAM peak during concurrent jobs remains unmeasured.

After PR #103 is reviewed and merged, the owner can dispatch `inspect` and `inspect-ace-vps` from **Actions → ACE VPS inspect → Run workflow → main**. A PR alone does not expose manual dispatch on default branch. Record run IDs and confirm actual assigned runner names. An offline runner cannot execute its own diagnostic workflow.

## Separate privileged management (proposed, **not deployed**)

Create a new, owner-only **private** repository `Blovikos/ace-infrastructure` (or another uniquely named private repository, with all workflow guards updated accordingly). It must not automatically run untrusted PR, issue-comment, push, or issue-triggered code. Because free private repositories may not enforce branch protection, keep write/Actions dispatch access limited to the owner, use two-factor authentication, and review changes to the management workflow before pushing them to `main`.

Create a different Linux account `aceops` with a private runner directory. Register a **new, repository-scoped** GitHub Actions runner to that management repository only, with custom label `ace-ops`. Install it as a systemd service under `aceops`, not `root` or `runner`. Ensure `aceops` has no membership in `sudo`, `docker`, or runner's groups, no access to `runner` secrets, and distinct `_work`/`_temp` directories. Running three services on the same VPS does not require a third VM, though CPU/RAM impact must be measured.

Management workflow: **`workflow_dispatch` only**, `main` + owner + exact-repository guards, no checkout, no shell command inputs, no extra tokens/secrets. Allowlist: read-only `inspect`; `restart-perviy`; `restart-vtoroy`. Its root-owned helper is installed **outside any runner-writable checkout** on the host, with hardcoded exact service unit names above. Its `sudoers` file allows `aceops` only those two exact commands, and only after manual review of helper bytes, real Linux account, unit `User=runner`, and safe scheduling. If `aceops` or the new repo is compromised, these **two specific restarts** remain exposed; it is not unrestricted root, and this residual risk requires owner acceptance.

A management repo cannot magically recover an offline VPS: if the new management runner is offline, use the existing hosting console. Do not open SSH to the internet, copy passwords/keys into chat, or share runner registration tokens. Install the runner via GitHub's **Settings → Actions → Runners → New self-hosted runner** instructions inside the *new* repo, using the displayed one-time token only on the VPS.

## Acceptance and guardrails

1. PR #103 final head: Python `paid-food-fast` + full `test` succeed on both 3.11 and 3.12; audit actual runner assignments. Do not treat skipped, cancelled, queued or ongoing jobs as success.
2. After merge, two read-only inspections succeed from `main`; record IDs, host and OS UID.
3. Separately: management repository exists, `aceops` is nonprivileged and distinct from `runner`, its self-hosted runner is repository-scoped and not selectable by ACE's PR workflows.
4. Privileged install occurs only from an approved immutable copy; verify binary/script root ownership, directory permissions and narrow sudoers.
5. Before each restart, ensure the target runner has no unrelated job in progress; then prove one bounded restart, runner recovery and subsequent CI assignment. Keep audit logs.
6. Measure CPU and RAM during actual concurrent `ace-vps` and `ace-heavy` workloads; change worker counts only on measured evidence.

This decision supersedes the earlier same-account privileged design in the original draft of PR #103. Keep Issue #104 open until **real** default-branch diagnostics, management runner permissions, restart proof and capacity measurements are confirmed.
