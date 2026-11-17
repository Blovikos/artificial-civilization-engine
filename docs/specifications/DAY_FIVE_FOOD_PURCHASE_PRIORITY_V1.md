# Day-five food buyer order and endogenous production cliff v1

## Evidence and hypothesis

The [unmodified 30-day seed-77 physiology-supply workflow](https://github.com/Blovikos/artificial-civilization-engine/actions/runs/43983257265)
retains genuine local wages, private paid food, and finite stock. Day 1–5
work is 3/2/2/2/2 without fatigue and 2/1/1/1/1 with fatigue. On day 6
each of three workers is bodily unavailable, new production and purchases
stop, and both economies remain blocked through day 30. Last purchased
flour is *consumed* the following morning; that does not create a new sale.

The scenario's management fee is 20 minor RUB per verified completed shift.
The ordinary local retail flour quote is 95 minor RUB. Five shifts therefore
permit a manager's **first** affordable flour purchase after wages have
settled. Under the original lexically sorted afternoon household turns,
manager IDs precede worker IDs. Food-producing firms emit one physical flour
unit per completed shift. A plausible endogenous sequence is that managers
purchase their firm's scarce food first on day 5, workers cannot purchase
their next morning's meal, and on day 6 physically hungry workers cannot
work. This hypothesis must be confirmed by **real purchase receipts
grouped by role**, not post hoc assumption from a graph.

Importantly, `opening_world_cash_minor=0` is a zero-net double-entry ledger
total; treasury balances are positive and the system funding account
offsets them. The worker refusal is not proof of zero liquidity. Regenerated
natural sources do not imply harvesting: managers voluntarily choose
harvest quantity zero when local company stores already exceed their target.
The failing food economy may have leftover grain yet no labor to mill it.

## Single change: legal purchase opportunity order

In the opt-in `afternoon_purchase_order='workers-first'` treatment,
residents are offered their *own* postproduction paid retail opportunity in
worker-first order, instead of default sorted ID order. No buyer is given
any manager's wallet, need, private knowledge or hidden future plan. Each
private choice still queries actually available offers and funds at their
turn and the ordinary `EnterpriseEngine.purchase` performs the real
transaction, stock reservation and ledger updates. Workers are not forced
to buy; managers retain their own purchase opportunities and may buy if
any stock remains.

The baseline is unchanged `'sorted'`, and the new policy is restricted to
individual, timed postwork paid-food economies with no early purchase
window. The opt-in `afternoon_purchase_role_audit=True` observer counts
confirmed purchased flour by purchaser's **role only** per day. This
observer is intentionally restricted to a single after-work market window:
early and post-payroll alternative window checkpoints are different
protocols and must not be mixed into one afternoon receipt count. Private buyer IDs never enter any public summary and the
observer cannot influence the next participant's proposal.

## Matched diagnostic protocol

```bash
python -m app.experiments.afternoon_food_priority_study \
  --output food-priority-results --days 30
```

Compare eight independent SQLite worlds: 2 seeds (77/88), both initial
fatigue conditions, and sorted vs workers-first paid purchase invitations.
Opening resources, all manager fees, prices, hunger thresholds, explicit
paid meals, production rules, world time and finite sources remain identical
within each pair. Report work/purchase end days, personally consumed food,
role receipts, last-ten-day production, severe hunger and conservation.

This is a controlled *scheduling contrast* in a narrow deterministic
fixture, not an ethical recommendation to privilege any class permanently
nor proof of general economic sustainability. A positive result will
identify purchase ordering as a causal intervention in these matched
worlds, while leaving open inventory sufficiency, production rates, work
health thresholds and other populations.

## Verification

Unit tests cover buyer-order validation and unchanged default ordering;
six-day real economies verify receipt reconciliation, baseline cliff and
funding/stock invariants. Full GitHub Actions Python 3.11/3.12 and the
independent 30-day matched experiment must finish successfully before merge.
