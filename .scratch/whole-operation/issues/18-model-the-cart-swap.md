# Model the cart swap

Type: prototype
Status: open
Blocked by: 03

## Question

HITL. How long does a cart swap take, how often does it happen, and how much do both vary?

User, 2026-12-23: "we need to model the time it takes to swap carts." Today it is a fixed charge of 300 s in
the store and 240 s in fulfillment, about 36% of recorded fulfillment pick time and 9% of the store's.

**Known**, from [the stocktake](../assets/formula-inventory.md):

- **The present count is wrong.** `expected_swaps` in `Optimization/simconfig/expected_travel.py` assumes a
  new cart opens with an average pick; it opens with the one that did not fit. It reads 8% low for
  fulfillment-like picks and about 20% low when pick sizes vary widely (rechecked with the repo's own cart
  rule). A small calculation of how full the cart runs was exact to 0.1%. The same function counts pallets for
  trailers, so correct each use separately and on purpose.
- **Time = walk in the lane + climb down and up + walk to the swap point and back + drop + collect.** In a
  one-way lane the walk is at least two lane lengths if the picker must follow the direction. That rule alone
  doubles swap hours.
- **Spread:** swaps x variance of one swap + variance of the count x (average time) squared. The count must
  carry the day-to-day swing in order lines.

**Decide:** may a picker without a cart walk against a one-way lane; where the swap points are; drop and
collect times; swap first or fill the cart first; how a pick larger than a cart is charged; whether put-away
carts swap too; and that waiting for a cart affects finish time only, since worker counts never cost hours.

Output: the formula in the calculator with sliders, for the user to react to.
