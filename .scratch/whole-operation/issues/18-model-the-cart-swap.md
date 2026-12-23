# Model the cart swap

Type: prototype
Status: resolved
Blocked by: 03

## Question

HITL. How long does a cart swap take, how often does it happen, and how much do both vary?

User, 2026-12-23: "we need to model the time it takes to swap carts." Today it is a fixed charge of 300 s in
the store and 240 s in fulfillment, about 36% of recorded fulfillment pick time and 9% of the store's.

**Known**, from [the stocktake](../assets/formula-inventory.md):

- **The present count is wrong.** `expected_swaps` in `Optimization/simconfig/expected_travel.py` assumes a
  new cart opens with an average pick; it opens with the one that did not fit. It reads about
  9% low for the store, 1.5% low for fulfillment and about 20% low when pick sizes vary widely (corrected
  2026-12-23: the 8% first given here for fulfillment was measured on picks shaped like the store's). A small calculation of how full the cart runs was exact to 0.1%. The same function counts pallets for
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

## Answer

Resolved 2026-12-23 with the user. Prototype: [the calculator](../assets/cart-swap-calculator.html). Formulas, test
values and evidence: [Cart swap equations](../assets/cart-swap-equations.md).

- **Count:** swaps = cart loads picked / (1 - average space left), less half a cart for the empty start. The
  space left when the next pick does not fit is m(1 + c^2)/2, from the average pick size m and its spread c.
  Use the replay of the cart rule where picks are large or very uneven.
- **Time:** walk in the lane, walk to the swap point, climb, drop, collect, each with its own spread.
- **At today's demand:** fulfillment 878 swaps at 297 s, 73 h a day against 59 h under the fixed charge (+8% of
  its picking); store 170 at 187 s, 9 h against 14 h (-3%). Uncertainty is wide: 58 to 104 h in fulfillment.

**Decided**

1. **One-way lanes:** nothing goes against the flow during a swap. Other rules stay as options.
2. **Cart fill is a result, not a setting.** User: "I want the cartss to be as full as possible without
  overflow, so this will likely result in underutilization across the board. this can be modeled, but unsure how
  to actually predict without context of picking and worker order." It can be predicted from pick sizes: carts
  are about 97% full by volume when swapped in fulfillment and 90% in the store. In a check, sorting the picks by size moved the
  count by at most 1.4%, and sharing them over 25 carts by about 0.1%. This is by volume only; a separate
  setting for gaps between boxes stays at none until measured.
3. **Drop 30 s and collect 45 s,** marked assumed. No published time was found.
4. **Put-away carts are not charged for reloading.** That is a handoff, already inside the task times.
5. **Default, not objected to:** swap at the first pick that does not fit.

**For the slice to confirm:** pick volumes, then the count, then where swaps happen, then seconds. About 12% of
recorded fulfillment swaps are unexplained. Give picking its own count function, since `expected_swaps` also
counts trailer pallets.
