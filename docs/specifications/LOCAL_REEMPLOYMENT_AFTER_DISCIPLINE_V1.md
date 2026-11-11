# Local Replacement Hiring After Contract Termination v1

## Motivation and causal link
Pre-committed work duties and their discipline were previously able to terminate a contract, but the job posting could stay closed and the occupation slot remained counted, blocking replacement even when employers and candidates were willing to hire.

## Authoritative transition
A single termination transaction now releases one occupied slot from the originating job posting. A full closed posting becomes publicly OPEN with one vacancy. Partially filled postings decrement their occupied count. Deliberately closed underfilled postings are **not** reopened. The same helper is used for voluntary quitting and disciplinary dismissal, so no divergent contract paths. Replayed termination cannot release a second slot because the contract must still be ACTIVE before a new termination; attendance decisions are one-per-day.

The replacement service sees only already local public vacancy terms and voluntarily listed local candidates' public skills; each candidate separately chooses whether to apply. The employer decides on an actual locally visible application; both steps use the existing EmploymentEngine with all its world, membership, job capacity, skills, currency, wallet and location validation. There are no synthetic hires, teleportation, backdated shifts or money transfer. Private disciplinary history, health, wallets and unrelated employers' records are NOT given to recruiters.

## Evidence and limits
Tests cover three precommitted unexcused absences causing dismissal, reopening of a genuine public job posting, separate employer and candidate decisions, replacement by a qualified local resident, unpaid terminated worker and ordinary voluntary quitting. The service is opt-in; next stage should link this into a deterministic paired 90-day experiment and expose genuine notices to autonomous local workers. Hiring a replacement does not imply that the economy will immediately recover. The employee's social reputation remains outside this financial/contract journal until a consent- and privacy-aware reputation mechanism is designed. No punitive monetary fines or retrospective wage forfeiture. Python 3.11 and 3.12 CI required.

## Company membership and actual production

A company contract acceptance now atomically grants the newly hired worker's organization membership if it does not already exist. Membership, contract, filled vacancy and labor events share the same authoritative SQLite hiring transaction. Without this step a nominal replacement could receive a wage but would be rejected from organization production for lack of membership. Replacements are tested by completing a real pre-existing production order via the normal paid SimulationEngine work action. Terminating a contract does not automatically revoke independently established organization membership; separate membership permissions remain an explicit governance concern.
