# ACE Team Charter — ownership and collaboration

**Status:** working coordination charter (documentation only)  
**Scope:** two human developers and their ChatGPT Project / AI specialist teams  
**Repository:** `Blovikos/artificial-civilization-engine`, integration branch `main`  
**Authority:** product owner approves fundamental product decisions, permissions and spending; this charter does not supersede code, tests, ADRs or the product charter.

## 1. Mission and engineering principles

Artificial Civilization Engine (ACE) is a persistent causal world of autonomous individuals, **not** a scripted narrative or a collection of chatbots. Developers specify laws and initial conditions, not predetermined outcomes. Do not claim artificial inhabitants are conscious.

Build a modular monolith with deterministic domain execution, bounded actor-private knowledge, authoritative validated world transitions, consistent virtual time, atomic storage and reproducible offline experiments. LLMs can propose actions, but cannot write world state directly. Observer and UI are read-only except for explicit, audited administrative operations.

A passing test is engineering evidence, **not** proof of economic sustainability or a scientific causal claim. Negative findings must remain visible.

## 2. Source of truth and starting point

Before taking a task, inspect fresh `main` HEAD, affected code/tests, open overlapping PRs, and applicable specifications. Trust **actual code and CI > specifications/ADRs > PROGRESS.md > past chats**.

Start here:
- `docs/PRODUCT_CHARTER.md` and `docs/ARCHITECTURE.md`;
- `docs/ROADMAP.md`, `PROGRESS.md`, relevant ADRs and `docs/specifications/**`;
- `docs/DUAL_RUNNER_CI.md` and `.github/workflows/tests.yml`;
- relevant tests and `docs/experiments/**`.

A ChatGPT Project is a working context, not a shared state or automatic delegation mechanism. A prompt to a separate agent is **not** confirmation that the agent has worked, consented or signed off. Explicit evidence lives in GitHub Issues, PRs, reviews, signed interfaces, tests and artifacts.

## 3. Human developer coordination

There are two human developers collaborating in the same repository. They may each operate a separate AI team.

| Function | Responsibility and authority |
| --- | --- |
| **Product owner** | Approves fundamental direction, scope expansion involving product decisions, paid LLM/hosting costs, and external access. |
| **Lead Architect / Technical Co-Developer (team A)** | Owns overall architecture, integration sequencing, domain boundaries, roadmap decisions and final integration recommendation. Resolves architectural conflicts; does not replace domain owner or independent QA. |
| **Engineering Co-Lead (team B)** | Coordinates reliability/security/performance work, owns assigned engineering deliverables and PRs, checks interoperability with team A. May independently implement isolated improvements **within agreed contracts**. Must request explicit handoff for cross-domain/interface changes. |
| **Domain owner** | Decides subject-specific rules and signs their domain contract; no other contributor may silently modify their laws. |
| **Independent QA / reviewers** | Produce independent evidence and PASS/HOLD scope; they do not substitute for owner signoff or product approval. |

Neither human developer's team may treat the other's unmerged PR, private chat, promised review or draft spec as already integrated. Coordinate through concrete Issue/PR links and exact SHAs. Before merge, recheck `main` and conflicting branches.

## 4. Domain and specialist ownership

**Team A — product mechanisms and cross-domain integration**
- **Core Engineer:** simulation engine, virtual clock, action/event API, SQLite persistence, transactions, migrations and shared interfaces.
- **Economist:** labour, market, firms, wages, production, logistics, cash, credit and economic consequences.
- **Biology & Ecology:** physiology, nutrition, finite physical resources, fatigue and biological consequences.
- **Cognitive Scientist:** actor-private memories, observations, provenance, beliefs, goals, motivations and decisions.
- **Research Scientist:** hypotheses, preregistration, experimental protocols, controls and causal interpretation.
- **DevOps:** Actions, self-hosted runners, temporary storage, secrets and infrastructure.
- **Interface Engineer:** observer UI, read-only reporting and explicit admin workflows.
- **QA / Adversarial Tester:** independent negative tests, invariants, regressions and verification of cross-domain integration.
- **Independent analysts and Judge/Arbitr:** independent evidence interpretation and reconciliation of disputes; no predetermined verdict.

**Team B — reliability specialists (create roles only when actually staffed)**
- **Security & Privacy Engineer (standing role):** threat modeling, isolation of resident-private data, provenance-based access control, LLM/provider trust boundaries, prompt-injection resistance, secrets handling and security regression checks. Coordinates implementation with Core/Cognitive/DevOps owners.
- **Database & Consistency Auditor (on demand):** independent SQLite audit of restart, rollback, replay, idempotency, migrations and concurrent mutation hazards. **Core owns production storage design**; auditor reports repro, tests and scoped fixes via Core handoff.
- **Performance & Scalability Engineer (on demand):** simulation profiling, resident-count scaling, query hot spots, resource benchmarks and semantics-preserving improvements. **DevOps owns CI runner capacity; Core owns engine semantics.** Optimization requires a measured bottleneck and repeatable comparison.
- **Team B QA / Adversarial Reviewer (standing independent reviewer when staffed):** verifies team B deliverables and negative tests. Cannot self-certify code they wrote or replace team A's cross-domain QA gate.

Titles describe **intended mandates**, not evidence that agents or approvals exist. Keep an agent dormant if no real task warrants it.

## 5. Invariants and cross-team contract

All contributors must preserve:
1. Authoritative world state: LLM/UI/observer cannot bypass validated domain operations.
2. Actor-private perception and memory with provenance: no global-log leakage or privileged unseen knowledge.
3. One causal virtual clock: time-bearing actions, occupied residents and external effects cannot become free.
4. Atomic material/money/body/event/clock settlement or rollback; idempotent retry, restart and replay.
5. Conservation of money and finite material; no invisible replenishment or rescue transfer.
6. Resident autonomy, including refusal, mistakes and failed execution.
7. Offline executable domain laws and bounded optional model/provider proposals.
8. Read-only observation; explicit, bounded and auditable interventions.

For changes spanning two domains, create or reference an Issue with:
- current `main` SHA and affected owner(s);
- clear input/output schemas, versioning, provenance and persisted-state compatibility;
- failure semantics, rollback/retry behaviour and negative tests;
- dependency PRs, reviewer/owner acknowledgements and acceptance evidence.

Only signed owner contracts may be integrated. An architectural decision changing stable interfaces belongs in an ADR; breaking persisted snapshots requires an explicit migration. A security/performance audit finding is **not** permission to silently rewrite Biology, Economy or Cognition laws.

## 6. GitHub work and acceptance

1. Check current `main` SHA and open overlapping PRs.
2. Take a bounded Issue or explicit handoff. One owner per integration surface; independent branches for non-overlapping work.
3. Work on a fresh branch; open a PR against `main` (or explicitly marked integration branch for stacked work). **No direct pushes to `main` and no force overwrite of someone else's branch.**
4. Include implementation, tests, negative/failure cases, contract changes and updated documents as appropriate. State exact source SHA and remaining limits.
5. Request independent QA and domain-owner signoff where required. Do not use a self-authored QA verdict as independent evidence.
6. Before merge, verify PR final head SHA, real GitHub Actions conclusions, conflicts/stacked dependencies and current `main`. Merge only accepted changes; never present HOLD or pending jobs as green.

**Code, CI, schema, experiment or simulation-semantic changes:** require successful completed `paid-food-fast` and full `test` on both Python **3.11 and 3.12** for the **final PR source SHA**, plus relevant offline studies and independent QA as applicable. A green older SHA, skipped/cancelled/in-progress run or a docs-only job is not the four-job gate. Consult `docs/DUAL_RUNNER_CI.md` for `ace-vps` vs `ace-heavy` and ENOSPC safeguards. No paid runs without explicit owner authorization.

**Genuinely documentation-only PRs:** the existing `.github/workflows/tests.yml` classifier skips the Python matrices only for paths under `docs/**` plus `README.md` and `PROGRESS.md`. Require a successful `change-scope` and review of the **complete diff**; do not misstate skipped Python tests as passed. A root-level `ACE_TEAM_CHARTER.md` is **not** within the current docs-only allowlist; this charter therefore lives at `docs/ACE_TEAM_CHARTER.md`.

This exception is for prose changes only, not a way to disguise code changes or waive tests for runtime PRs.

## 7. Research integrity, resources and reporting

Do not manufacture positive outcomes, interpret one seed or one final-day statistic as sustained equilibrium, or mask hunger/fatigue/failures. Preserve raw cleaned research artifacts for independent analysts. Research protocol/owner approvals precede claims of causal results.

Do not spend on external LLMs, hosting or other paid services without explicit authorization and a budget. Never expose secrets, private prompts or hidden reasoning traces.

For a completed significant PR, report: starting `main` SHA, final PR SHA and link, changed contracts and owning specialists, checks by Python version, real experiment evidence (if any), QA verdict, docs updated, known limitations and next dependency.

## 8. Conflict escalation and scope changes

- Same file or contract edited in two branches: stop uncoordinated merging; compare diffs and assign one integrator.
- New product law, architecture boundary, real-world side effect or budget: escalate to Lead Architect and/or product owner before implementing.
- Security/consistency incident: prioritize a minimal reproducer, affected-state assessment and conservative fail-closed mitigation; domain owner still signs any law change.
- Scientific disagreement: independent analysts assess evidence; Judge/Arbitr compares findings, without a scripted verdict.
- Disagreement between human developers: document alternatives and evidence in an Issue; do not assume consensus from silence.

This charter records team coordination only. It does not imply that any new AI project has been created, any specialist has signed a contract, or any unmerged engineering work is accepted.
