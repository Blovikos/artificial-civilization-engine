# RC3 independently initialized raw-opening reference provenance v1 — Issue #168

**Status:** Engineer-owned P2 remediation candidate. Research freeze remains **HOLD / NO-RUN**. Works only for fresh, specifically opted-in RC3 six-firm fixtures. Does not authorize 80-world runs or alter domain laws.

## Threat and trust boundary

The public matching hash intentionally ignores random raw per-database UUIDs. A valid matching hash and source-ID set comparison alone **cannot** attest raw organization, facility, employment contract, source, or the manager/worker pairing; QA #166 supplied a red forged-organization counterexample.

At the genuine opening, the validated pre-offer manifest first checks the authoritative SQLite organization, facility, employment, membership, ledger, source, world and public job slot values. The fixture **then** writes one append-only rc3_opening_reference_attestations_v1 row (world ID, contract version, matching SHA, reference JSON, attestation SHA) *before* day-0 ecology or any economic action. Its SHA-256 covers the version, world ID, matching digest and complete raw reference list. SQLite UPDATE/DELETE guards forbid ordinary observer edits. Reopen only accepts an identical pre-offer attestation; elapsed worlds without one are **unverified**, never reconstructed from final registries.

The read-only joined exporter checks the independently anchored exact raw references; the real Core day-zero world hash; the canonical public six job slots; the persisted 6-firm dispatcher harvest/work/list mappings; and current same-world organizational ownership, facility/locality, employment worker/manager/treasury/currency, finite source identity/location/recipe/opening-stock/capacity/renewal. The immutable opening attestation proves the *historical* identity; current registries are additional consistency checks, not an interchangeable historical source. Report only a digest of the raw attestation, not the UUIDs.

## Required negatives / no silent fallback

Forged arbitrary IDs, same-world swapped IDs, foreign/missing rows, swapped organization/facility/contract relationships, mismatched manager or worker, missing binding, altered dispatcher plan, and retroactive attestation fail closed. Genuine separate-arm random UUIDs **must not** be compared for equality. Invalid opening matching is never legalized by recomputing a manifest hash.

No new money, production, inventory, meals, bodies or hours arise from the provenance record. It is not a second economic ledger, time authority or actor-visible knowledge feed. Replayed exporter calls are read-only. Existing QA #166 negative assertion remains unchanged.

**Limits:** SQLite append-only guards protect against application-level writes, not a privileged DBA who explicitly drops database triggers and rewrites all provenance together; no independently signed external log is claimed. Old worlds without the pre-offer row cannot receive a retroactive PASS. One known-exposed seed77 engineering world does not validate prospective scientific inference; the causal/physiological protocol remains unratified.

## Verification and integration

Source baseline main dc132c3285b065a96fc47d2e2625f143c475aac5; Lead #164 3629077d2f4bdc3d14fe77ce35dfdd7013769c73; QA #166 b00b3a8584effbaeebf16b8cdb5d0827c6a60dda. Economist #168 is a separate PR stacked on QA #166; Lead must integrate and QA #132 independently rerun the unchanged formerly-RED one-world control. Final SHA 3.11/3.12 fast+full CI and bounded ace-heavy actual 12+360 body/paid meal proof are mandatory before acceptance. No merge to main without QA signoff.

## P2 owner-account follow-up — #168 / independent QA #173

A historical raw-ID attestation does not prove that a later contract still points
to the worker's own wallet or that an organization's treasury is owned by that
organization. The read-only verifier looks up each worker_account_id and
treasury_account_id by actual primary key in persisted economic_accounts. For
each, independently verify the indexed SQL columns AND the account JSON agree
on account ID, world, owner ID, type (character / organization), currency,
balance and overdraft flag. Compare worker owner to raw reference worker,
treasury owner to raw reference organization; require contractual currency
and treasury linkage. Missing rows, foreign worlds, swapped real IDs, wrong
type/currency, stale SQL/JSON registry fail closed. Never use the mutable
closing registry as a replacement for the initial write-once historical binding.

Acceptance: retain unchanged #166 forged-organization and #173 two
cross-account QA negatives; cover missing/foreign/mismatched SQL rows,
changed account JSON, independent five-arm opening, and SQLite reopen.
All checks are observer-side reads. No payroll transfer, economic policy,
physics, clock, or historical world mutation occurs.
