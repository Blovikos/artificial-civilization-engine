# Committed flour supply phases and locality audit v1

## Reason for this stage

A completed 30-day matched no-public-food prework experiment (Actions #43375681844)
produced zero prework purchases, only five paid orders, 170 observed instances
of hungry buyers without a local listing, and six completed work units.
The cause is not established: output can be absent, reserved, not offered,
already sold, or located elsewhere. Total firm cash cannot distinguish them.

## Observer-only pipeline

The renewable experiment now inspects committed organization stock and actual
active enterprise offers at three causally ordered points per simulated day:
after needs and before prework shopping; after labor, production and listing;
after household purchases. Stock is *not* added to reservations or offers:
an offer is a claim on existing stock. Production and freight reservations
are subtracted from unlisted, unreserved units. Invalid over-reservation fails
the experiment rather than making invisible food.

Every phase reports only numeric totals: physical flour, remaining offered
flour, production-reserved flour, unlisted unreserved flour, active listing
count, and counts of locations with stock or offers. The summary counts
days without offers before prework and days with unlisted spare stock.
No actor, enterprise, stack, location identity, price, wallet, or individual
belief appears in this observer output or enters a proposal provider.
This feature does not post or repair offers or create physical resources.

## Verification

A real two-day zero-public-food scenario asserts the authoritative economy
still conserves cash and that phase counts are nonnegative, consistent and
ID-free. CI must complete for both Python 3.11 and 3.12, followed by an
actual matched 30-day rerun to establish when listings first disappear.

## Limits

These are snapshots, not causality claims. Active stock can be out of
the household's locality or unaffordable; an unlisted physical unit can
be the wrong firm's inventory, available only after the shift, or otherwise
inaccessible. A future controlled intervention must test any inferred
production/listing bottleneck without automatically granting money or meals.
