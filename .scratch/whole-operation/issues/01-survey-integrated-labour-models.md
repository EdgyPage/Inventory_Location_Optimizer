# Survey models of integrated warehouse labour

Type: research
Status: resolved

## Question

What do primary sources already offer for predicting whole-operation labour (unload + put-away +
pick) under a shared crew and finite dock doors, and for showing that departments optimizing
locally miss the global optimum?

Wanted: the closed forms or bounds worth borrowing (travel, slotting, dock sequencing, inventory
availability, crew sizing), the dimensionless ratios each is stated in, typical published ranges for
those ratios in real warehouses, and any counter-evidence that local optimization is good enough.
Each claim cites its source; anything not found is said to be not found.

Findings: `assets/integrated-labour-models.md`.

## Answer

Resolved 2026-12-22. Full findings, sources and read marks:
[Integrated labour models](../assets/integrated-labour-models.md).

- **Nobody was found to have tested the claim.** No source chooses what to unload by total labour
  hours, so there is no published effect size to aim at.
- **For it:** in one 13-month pallet study, relocation on top of good put-away raised the picking
  saving from 21% to 36% while the storage saving fell from 18% to 8%; the total moved only from
  19.7% to 20.1%.
- **Against it:** in the same study one simple put-away rule cut picking AND storage. The study also
  under-counts picking; doubling it makes the total gain about 5.6 points.
- **Consequence:** published gains appear where departments compete for one scarce thing (near
  locations, aisle access, dock time, crew hours). The hypothesis has to name which one binds.
- **The store section is not a plausible average site.** One line per SKU every 408 days matches only
  the slowest tail of a parts centre; fulfillment at 55 days resembles a slow parts operation.
- **Rough ceiling on the placement gain over 40 days:** about 0.5% of cost for the store and 3% for
  fulfillment, at equal SKU rates. Skew would raise both. Avoided shortages are not in it.
- **Time to effect scales with days of stock**, and put-away shows a gain before picking does, so a
  short run favours the department that moves first.

Checked on receipt: the 19.7% / 20.1% totals and the 5.6 points reproduce only if the relocation
moves themselves cost about 3.8 points, which the table does not show. The sources were not re-read.
Snippet-only figures (skew, industry benchmarks) and the fill-rate formula need checking before use.

Superseded in part, 2026-12-22: the survey's rough ceilings used this map's one-rate estimate. The
measured shares of picks an inbound decision reaches, about 8% store and 24% fulfillment over 40 days,
replace the 7% and 41% behind them. The published sources and their reading are unaffected.
