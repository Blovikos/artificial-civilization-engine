# Six-firm transactional economic time adapter (Issue #141)

**Status:** opt-in integration candidate, not a Research v3 cohort authorization. Dependency stack: Core #139 at 8ea2553 on Core #136, Economist #140 at 9b34cc7 on #135, base main 7c1319e.

## Authority

The real \`renewable_trial(transactional_world_time_setup=True)\` builds six firms, six real contracts, twelve bodies, natural sources, initial ledger-funded wallets and the #140 explicit public offer ordering policy. It returns a persisted fixture **before** the historical scripted day loop; it cannot turn that loop's direct calendar writes or \`advance_buyer_needs\` into a certified causal clock. No 80-world evaluation is started.

Only the trusted scheduler after determining **no eligible voluntary action** may authorize a quiet interval. \`WorldSimulationScheduler.run_quiet_interval\` delegates to Core \`CoreWorldIntervalEngine\`. Its \`BEGIN IMMEDIATE\` validates the persisted 12-body/world CAS, clips to the earliest due, UTC midnight, cutoff and 3600 seconds. Inside that same writer the end world snapshot is staged before \`settle_elapsed\` and all effects, bodies, events and receipts commit or roll back together. The caller's world/character objects update only after commit.

## Deterministic events

The adapter enumerates active general production progress (reserved stock -> output only upon actual completed order), organizational shipment arrival, freight arrival/escrow or strict post-deadline cancellation/refund, loan installments/default or strict post-expiry cancellation, and finite renewable-source day checkpoints. It sorts pending events by UTC time, service kind and immutable record ID and uses existing domain validators/receipts within the same connection. At a common boundary it dispatches production progress, shipment delivery, freight, finance, then renewable checkpoint; a next-interval market decision can observe resulting stock/cash. The six firms' **labor-gated** organization production needs real worker contributions and is never completed by idle seconds. No wage, resident labor, offer or purchase is fabricated. Post-event equal-price buying uses #140 \`PairedMarketOrder\`, only for genuine later voluntary purchases.

The 900-second example uses an authorized manager shipping two units of audited initial stock along a known real exit at configured 900 seconds/edge. A 3600-second quiet request commits 900 seconds, delivers exactly one received stack and one shipment event and changes zero money. Core holds all twelve bodies and receipt IDs. Replay of interval ID returns the identical receipt without new stock, time or events; a fault after the delivery SQL rolls the entire transaction back.

The adapter fails closed for unknown or omitted active services, missing trusted quiet attestation, legacy household daily-needs time writes, foreign worlds, overdue events, and invalid ecological day sequences. Market invitations, active offers and unexecuted worker decisions are **opportunities**, not preauthorized market transactions.

## Limits

This is integration evidence, not a claimed 30-day completed six-firm v3 run. Clock-active services must be explicitly inventoried when new domains are installed. A time action following a quiet interval still needs Core action preflight; no post-commit economic scheduler is permitted in opt-in mode. The historical non-v3 scheduling path is preserved. Research, Biology, Core and QA approvals remain independent gates.
