# Endogenous food supply: opt-in physical capacity and paid livelihood v1

**Status:** implementation pending the two-Python CI and measured 30-day worlds. This is not evidence of food security.

## Existing physical constraint

The historical 12-resident/three-company fixture has only two flour enterprises. Each converts two real grain into one flour per actual completed work shift. Six workers and managers participate in this food subeconomy, but at most two new portions per day are producible even under flawless extraction, payroll and market activity. The early-harvest study established true finite extraction while showing that extra grain alone cannot sustain work or meals.

## Explicit capacity-feasible counterfactual

The opt-in `food_capacity_profile="balanced-mills"` creates three grain/flour enterprises instead of two flour and one ore company. Each firm initially **owns** 20 grain as a finite scenario endowment, and employs its local worker using the existing contract authority. The changed recipe consumes four real grain and produces two real flour per completed paid 100-second work shift. This is an explicit technology/infrastructure scenario, not free food.

Each local source holds four initial ecological grain units, has capacity eight and can regenerate between zero and four physical grain per day. A manager must *independently* propose extraction based on a private local 24-grain target, current inventory, energy, hunger and initiative; each completed harvest remains an actual ecological receipt. The source never directly produces flour.

Each of the six initial workers/managers receives 100 minor RUB by transfer **from their own organization's finite treasury**; this is a disclosed opening capital allocation rather than new world money. Workers receive the ordinary 100 minor wage only after completing a real paid shift. This particular fixture grants the manager 100 minor as a completed and actually wage-backed service fee; the historical fee remains 20. Firm sales are still voluntary stock-backed local purchases, with an initial 100-minor quote. No market choice or production outcome is forced.

The default historical simulation and tests preserve their original enterprise composition, 2:1 grain/flour recipe, 20-minor manager fee, ecological capacity six and 0–2 daily regeneration.

## Upper-bound feasibility, not a guarantee

Three possible work shifts times two flour each make an upper bound of six daily portions. Six participating company workers/managers could theoretically eat one portion per day. All three grain sources regenerating four units/day together supply 12 grain per day, the same as three genuine four-grain production recipes. The finite initial resources provide a start buffer.

The observer reports the upper bound **separately** from actual harvests, wages, completed production, local offered stock, paid purchases, meals, severe hunger and the last ten days. This is only a physical production ceiling: independent decisions, absence, energy loss, purchase order, affordability and the shared care clock can prevent it from being reached. One meal per person per day is not necessarily physiologically sufficient in the present abstract body model.

## Study

```bash
python -m app.experiments.livelihood_capacity_study --output livelihood-results --days 30
```

The 12-world study crosses seed 77/88, initial rested/fatigued workers and managers, and three conditions:

1. Historical two-mill scarcity with anticipatory harvest and workers-first retail.
2. Balanced three-mill production with real opening cash, but **zero** daily ecological renewal.
3. The same balanced production/cash setup with four-grain daily regeneration per ecological source.

The second-to-third contrast isolates genuine resource renewal. The first-to-second contrast deliberately changes multiple explicit initial conditions and therefore is **not** a single-variable causal attribution. Each world retains authoritative production/purchase/meal and inventory/ledger audits. The report includes anonymized daily outcomes, physiological work refusals and true source receipts.

## Exposed remaining limitations

- The current `RenewableResourceEngine.harvest` is an atomic resource transfer and **does not consume individual labor or shared virtual time**. Farm-labor opportunity costing remains a separate implementation requirement, and this experiment must not be characterized as a complete agricultural economy.
- Three firms employ six actors. Six additional residents exist in the world but are not part of the paid-food demand notices; a fully supported 12-person food cycle is **not** demonstrated.
- Each company proposes at most one production order per virtual day; source harvest is once per day. This is a configured capacity possibility, not an equilibrium.
- The shared virtual-time care scheduler remains serial. No free sleep, market settlement or food action is introduced.
- No success is scripted. A perfectly feasible ecology can still collapse because actors refuse, become hungry or lack wages.
- No production profitability, endogenous technological evolution or demographic sufficiency is assumed.

**Acceptance:** Python 3.11 and 3.12 Actions must complete successfully, and all 12 actual 30-day worlds must produce invariant-safe outcomes before any claims. If all worlds still collapse, the recorded next binding gate, not cosmetic price changes, defines the follow-up.
