# V3 restartable economic appointments — Economist #151

**Status:** opt-in six-firm engineering adapter, stacked on [#146](https://github.com/Blovikos/artificial-civilization-engine/pull/146) at `31ebf46348280e143369b8b5682a32bf5e89f7e4`; not a certified RC2 cohort or an economic equilibrium result. Scope: [#151](https://github.com/Blovikos/artificial-civilization-engine/issues/151), [RC2 §10](../experiments/PROTOCOL_MATCHED_VOLUNTARY_TIMED_HARVEST_V3.md).

## Integration and authority

`SixFirmTimeFixture.dispatcher().step()` processes **one** head transition or one private/public economic decision. The frozen UTC opening windows are care 06, harvest 08, prework market 10, work 12, postwork market 18. Within harvest/work use public manager IDs (not random organization IDs). Within each market: six sellers independently choose listings or no action, then H6/H12 invited individual buyers make a local purchase decision, then those same individuals may eat **only already paid and personally owned** flour. There is no guaranteed willingness, production, sale or nourishment. Uninvited residents retain their real bodies, wages and world-time effects.

The new `v3_economic_slot_plan` is an immutable (world, phase, ordinal, actor, organization, operation) schedule. It is not mutable market or physical truth. The persisted `v3_economic_slot_intents`, `v3_economic_worker_consents` and `v3_economic_slot_results` identify one decision and its terminal result; they do not mint money, stock, wages or time. The manager's bounded local source/own stock observation precedes a real `HarvestCompensationEngine.offer`; only **after the offer** the separate worker sees an actual fee-bearing proposal and makes a fresh voluntary decision. A signed acceptance does not equal a harvest. Terminal manager-no-offer, worker-declined, missing source, missing work, unaffordable/local-market refusal, missed opportunity and committed events are distinguishable.

The adapter reuses `EnterpriseEngine.decide/post_offer/purchase`, `OrganizationEngine.start_production`, the employment validator, `VerifiedManagerServicePay`, `HarvestCompensationEngine.offer/accept`, `TimedRenewableHarvestAuthority`, and `SimulationEngine.step` with **the dispatcher’s single `StudyTime` same-writer economic event hook**. Reserved inputs need genuine production; output and worker wages are committed by the action gateway. Manager fees are attributable only to a verified paid completed order and may fail for lack of treasury cash. Cash remains integer minor units and transfers must balance; source yields, purchase receipt IDs and stock ownership remain domain-controlled. Ordinary intervals remain Core-owned. P0/P20 changes only offered service fee, H6/H12 changes invitations, not who experiences time.

## Recovery order

For each (world, local UTC day, phase, ordinal), persist the actor choice **before** performing any domain side effect. An action may commit and advance the world to a later head before the terminal slot result is inserted. On restart:

1. Check the terminal decision receipt; exact repeat returns the same result.
2. If only an intent survives, reuse its original action ID and original proposed head; do not resample the provider, issue a second source offer, invent a new market choice, or move the action to a later head.
3. Recover committed effects from `action_results` + physical harvest/payment receipts, `organization_production_orders` reservation key, `enterprise_offers` key, `enterprise_purchases`/double-entry transaction, and `household_food_consumption`. Each is authoritative; journal rows describe the already existing operation.
4. When no authoritative effect exists after a legally closed window, finalize a distinct missed result; no deferred wages, second stock, or invented elapsed time. Keep previously frozen no-offer/declined outcomes, not a fictitious missed refusal.
5. One call finishes one slot. A time-bearing action returns to the authoritative persisted head, where Core due events must settle before another resident invitation. On process restart reconstruct the public slot plan from the frozen fixture; reject a changed plan.

No legacy daily hunger remainder is used to simulate the missing day. No free food, second SQLite clock, cross-world stock, self-paid manager harvest, global optimal market broker, or 80-world cohort is introduced.

## Negative and causal regression matrix

Focused tests target immutable H6/H12 plan on restart, P0 vs P20 harvest with precisely one `600q` action and material + zero/20-minor wage receipts, offer/accept crash, worker refusal after actual offer, production reservation crash before payroll/output, one compensated work replay, purchase after payment before decision journal, local purchased flour followed by one 1800-second authoritative meal, terminal manager no-offer, receipt replay with equal account balances and no second clock progress. The existing Core and six-firm suites independently cover event-boundary freight escrow, repayment, midnight/cutoff and transaction rollback.

**Uncertified beyond this PR:** no proven 30-day viability, no legal bankruptcy, no independent QA signoff or authorization to run Research v3. A green CI is required on this PR's final exact SHA, for focused and full pytest on both Python 3.11 and 3.12. Lead owns all-population scheduler and combined QA; the Economist adapter does not replace it.
