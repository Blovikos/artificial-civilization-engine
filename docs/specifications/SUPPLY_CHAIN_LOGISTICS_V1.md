# Supply Chain, Demand Planning & Inter-Facility Logistics v1

## Purpose
Connect **production input requirements → organization demand → local purchases → transport between organization facilities → actual input availability** without granting actors omniscient market knowledge or creating resources by fiat.

## Production-demand planning
- An authorized founder/manager can inspect the organization's stock at a specific active facility and compare it against a scenario-defined `ProductionRecipe` for a bounded number of desired batches.
- Available stock excludes quantities already reserved by pending production orders and active sales listings.
- In-transit quantities headed to **that same receiving facility** are accounted for separately; they reduce the outstanding procurement need but **cannot** be used to start production before physical arrival.
- The returned plan explicitly reports needed, available, inbound, and still-missing quantities per resource type and unit; it does not automatically create new stock, money or production orders.
- Optional `procure_local` attempts to close shortages using cheapest matching **locally listed** organization offers, the current treasury balance, and the existing atomic enterprise purchase gateway. Its actor must be at the receiving facility. It never browses undiscovered remote inventories.
- Procurement is a bounded decision, not a guaranteed best economic strategy. Price discovery and the choice of desired batch count remain external policy decisions.

## Organization logistics
- Authorized managers may dispatch a specified integer quantity of unreserved organization stock from an active origin facility to another active facility **of the same organization**.
- The manager must be physically present at origin. Every route edge must be both present in the manager's persisted learned-exit graph and valid in the authoritative world graph. No route is fabricated from global location information.
- A scenario-configured deterministic `shipment_seconds_per_edge` (default 3600 seconds) determines the due time for a proposed route. Shipments are not teleports: stock leaves the origin at dispatch, remains owned in a persisted in-transit shipment record, and only appears at the destination after arrival.
- Dispatch validates existing production and sale reservations and performs stock removal, shipment creation and dispatch event in one SQLite transaction.
- The optional world scheduler advances shipments after successful ticks, using the committed virtual time. A manually invoked `advance_world` is equally valid.
- Delivery atomically creates destination stock, marks the shipment delivered and emits a world event. Repeated delivery attempts do nothing; a disabled destination retains the cargo in transit rather than destroying it.
- Dispatch idempotency prevents a replay from removing stock twice. A reused key with changed route, quantity, or destination is rejected.
- A shipment does **not** automatically advance world time on dispatch. Existing world ticks provide passage of time.

## Boundaries and unresolved research
- This is **same-organization logistics**, not remote trade between sellers and buyers. Cross-organization purchases still require co-location.
- Transport has a coarse deterministic per-edge duration; no vehicle ownership, carrying capacity, road congestion, fuel, labor staffing, tariffs, weather hazards, insurance, losses, claims, or routing costs.
- Logistics planning depends on the manager's observed map; it does not reveal private worker cognition or unobserved remote stock.
- No automatic multi-stage recipe scheduler, optimal procurement routing, future price forecasts, debt obligations, or financial credit.
- Deliveries wait for an active destination facility, but rerouting, cancellation, liquidation, and failure-recovery policy still need design.
