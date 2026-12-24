# Derive the hours for every department

Type: prototype
Status: resolved
Blocked by: 03, 05, 17, 18, 19, 22, 23

## Question

HITL. Do the existing formulas predict the effect under the new objective, and how large is it?

**Mostly built already** (revised 2026-12-22). `Optimization/simconfig/models/` holds laws for stock
levels, reorders, the share of picks inbound decisions reach, the dock gate, put-away and picking, and
a noise floor, each checked against runs in [aisle-churn](../../aisle-churn/map.md). This ticket checks
and extends them; it does not start over. What they were not built for:

1. **Necessary hours with no crew.** The dock law's capacity is the smaller of the receiving crew and
   the door teams. Restate it for a dock limit alone.
2. **One total.** Unloading + put-away + picking for the same work, with leftovers charged. First
   recompute the 0.4% to 0.9% gain past the gate that way: about 200 trailers were left unloaded.
3. **Availability.** Expected misses for each policy beside its hours. Known open gap: demand carried
   over from a shortfall is not in the reach law.
4. **Order that decides which DAY goods land.** The prize past the gate was measured, not derived.
5. **Where the saving lands.** Once everything is unloaded, unloading hours are the same in any order,
   and most goods placed in a run are picked after it ends. A plain total for the run can therefore tie
   or read noise; the campaign's ranking tool dropped it for that reason on 2026-09-19 and used the pick
   work still owed by the stock on the shelf. Say whether the total needs that term or a longer run.

Output: a rough calculator to react to, giving the predicted difference between two policies and the
run length needed to see it. If the data drive is attached, check it once against an archived run.

From [State the local-versus-global hypothesis](04-state-the-hypothesis.md): the main output is now the **demand level at which the cross-department policy starts to beat
the best department rules** on misses. Existing laws treat unloading order as interchangeable and say
nothing about misses during a spell, so this needs a new one. Compare against fastest-sellers-first as
well: a rough model tied with it at today's demand
([facts](../assets/hypothesis-facts.md)). If no level in the realistic range is predicted, that refutes
the first half before any simulation.

From [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md) and [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md), which now comes first and supplies the balances and limits: predict the effect of three
choices separately, which is trailer and pallet order, which channel gets a shared item, and placement. In a
rough model the channel choice did nearly all the work, and most of the fulfillment gain also came from
splitting better when ordering, so predict that control too. Predict against both department rules, at 99%
planned availability; the gain shrinks as that level rises. Hours have not been estimated for shared items.

From [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md), which answered part of this. What is left, in order:

1. **Hours.** Nothing yet says whether the cross-department rule needs more. Splitting goods adds put-away
   trips, about 0.2% to 0.4% of put and pick hours in one estimate; moves and longer walks come on top.
2. **The size of the lead,** as a formula with an error band, at three demand levels and three shelf sizes,
   with same-day moves. Only a throwaway model has it now.
3. **The weight that protects the store:** a closed form or a direct floor, not a tuned number.
4. **Where the lead starts.** The rough model shows it already at today's demand; lower demand is untested.

Add each to the calculator, so that it states every prediction the experiment will test.

From the worker-count amendment to [Define the whole-operation objective](03-define-the-whole-operation-objective.md): hours are sums of task durations, so the formulas need no worker
count. Cart swaps are a real part of pick hours and must follow the same cart rule as the simulation.

## Reframed 2026-12-23, by the redrawn destination

The output is now hours per department for any setting of the inputs, not one policy's lead. In order, from
[the stocktake](../assets/formula-inventory.md): the reorder lot under the planned stock rule; the price of a split lot; the hours a part-filled line
costs on its second visit; same-day moves; the daily dock backlog; goods left in the yard; then the totals by
department and channel. Decide here: the handling time of a shared item in put-away and picking, the charge
for extra packing when a pallet is split, and which missing walks to add (between aisles, back to the mouth,
dock to aisle). The lead of a cross-department rule moves to
[Choose the solvers](20-choose-the-solvers.md).

From [Design the seam between departments](19-design-the-seam-between-departments.md): task times already
include the handoff. Before adding a missing walk, such as dock to aisle, check that it is not part of what
the fixed task time was meant to cover.

From [Design the seam between departments](19-design-the-seam-between-departments.md): write each department's hours as tasks with a count, a duration and a spread, averaged over real packs
and lines and never worked out for an average lot. "Delay" means picking rounds missed before goods are on the
shelf; a one-day slip in that meaning broke the first comparison. Same-day moves are a fourth line of hours.

From [Model the cart swap](18-model-the-cart-swap.md): the cart swap formula is ready. It replaces the fixed charge everywhere that charge is used, not only
in picking time.

From [Design the core modelling module](22-design-the-core-modelling-module.md): write every hour as an equation in the module, with its test kind, the range it holds in and a few
hand-worked examples.

**Decided by the user, 2026-12-23:** a shared item takes "each channel's own" handling time in put-away and
picking. Its unload time stays the same wherever it goes, as settled before.

What to watch: the two channels' settings charge very different handling for the same small item. Over a long run
this should not favour a policy, because each channel receives what it sells, so the split does not change how
many units each handles (inferred from the site balance, not run). It can show through goods moved from store to
fulfillment, which are handled in both, and through stock left at the end of a run. Report those two apart.

From [Compose costs from actions](23-compose-costs-from-actions.md), which now comes first: write each department's hours as tasks made of actions, not as whole-task formulas.

From [Compose costs from actions](23-compose-costs-from-actions.md), now settled: the tasks and actions are listed there. Hours to derive are put-away (pallets as a group, other
goods item by item), picking, packing with the awkward test, moves, and cart swaps. Unloading is "not modelled".

**Decided by the user, 2026-12-23:** walking from the dock to an aisle and from one aisle to the next is "already
included" in the fixed times. Charge neither as its own walk.

- Walking inside an aisle and the cart swap's own trip are still charged.
- The start of a pallet move (30 s) stands where the fixed time stood, so it covers the same walk.
- A move from store to fulfillment is a store pick plus a fulfillment put-away, with no added walk between them.
- **What the report must say:** a larger building costs no extra walking between aisles. Fulfillment at 1.7 or 2.4
  times its size will look free on that count.

## Answer

Resolved 2026-12-23 with the user. Try it: [the hours calculator](../assets/hours-calculator.html). Equations, checks and
limits: [Hours for every department](../assets/hours-equations.md); to repeat it, [hours/](../assets/hours/README.md).

| hours a day, 2.4x fulfillment shelves | today | slow commercial | parts site |
|---|---|---|---|
| put-away | 554 | 1,842 | 3,949 |
| packing | 52 | 180 | 376 |
| picking | 308 | 858 | 1,630 |
| cart swaps | 111 | 376 | 793 |
| moves | 8 | 28 | 67 |
| **total** (unloading not modelled) | **1,033** | **3,283** | **6,815** |

**Decided by the user**

1. **Goods are put away from a loaded cart.** "They should be bringing a loaded cart with them." Carts hold only
   fulfillment items and store singletons; pallets go one at a time.
2. **Carts are sorted by type only.** "We are trying to measure if there is a value add in determining which bin an item
   should get to, so sorted carts violate that principle by 'knowing' what bins are free in certain aisles. [...] These
   are prohibitivey expensive to place on purpose. they are sorted by type ie furiture, electronics, etc, but no
   further." So the starting point is blind on purpose, and dear on purpose.
3. **Walking back out of a store aisle is not charged;** it is "baked in".

Defaults not objected to: each channel's put-away walks at its own speed; a pallet holding one item is still one move.

**What it shows**

- **Choosing bins is where the hours are.** If a cart's goods always had bins together, put-away would save up to 379,
  1,235, 2,680 h a day, about 37% to 39% of everything. That is a ceiling; free bins may not stand together.
- **Which trailer first does not change hours,** only which items are missed (small site only, before the cart rule).
- **The channel split changes hours by under 1%.** Topping off is cheapest and leaves the store missing most.
- **Fulfillment space:** 1.7 times is slightly cheapest at today's demand, 2.4 times at the other two.
- One more unit ordered costs about 127 s of work in the store and 86 s in fulfillment.

**How far to trust it:** an independent small warehouse agreed within 0.2% on the total before the cart rule, and carts
drawn trip by trip agree within 1% on walking after it. No simulator run was made. Moves ran 11% low in the first check.

## Corrected 2026-12-23: the starting point was read wrongly

User, 2026-12-23: "I meant that the carts are deliberately unorganized and unsorted to give the model something to
pick. When placing non-pallet items, the putter has to dig through a cart to find the item group. this is a new
feature and will have to be added as a cost (multiplicative cost of finding items in crowded sku cart that converges
to 0 overhead as cart empties) so the putter just puts things wherever to save putting time. This push and pull
between naive puts, which extends to palelts, vs optimized location binning is the essence of the project."

- **The starting point is the NAIVE put:** goods go wherever is easiest, pallets included, to save putting time. It is
  not goods scattered over random bins, as the Answer has it.
- **So the 379, 1,235 and 2,680 h a day are not a saving waiting to be won.** They are roughly what sending cart goods
  to scattered chosen bins would ADD to put-away over a putter who keeps a cart together. Read the "saved" row, the
  1,033 h total and "choosing bins is where the hours are" that way round.
- **The question is now:** does a chosen location earn back in picking what it costs in put-away?
- **Missing cost:** digging. Finding a particular item on a crowded cart takes longer, falling to nothing as the cart
  empties. It is not in any figure here.
- Packing, picking and cart swaps stand for goods placed at random. Naive puts will change picking too.

**Amended 2026-12-23: no same-day moves.** User: "In cases where fufillment sells out but inventory is in the store, the pick shoud be directed to the store inventory in
the next batches. i want to be able to utillize the larger store inventory before triggering a fulfillment reorder." The pick goes to the store's shelf instead of the goods going to
fulfillment's, a day later, so moves and their line of hours fall away. As built: [the first piece](08-prototype-the-thin-slice.md). The moves row of the hours table no longer describes the operation.

**Amended again 2026-12-23** (the user agreed to four recommendations): the store fills fulfillment's shortage the same day, and
goods do also move, by the full cart, from what is left after the day's orders, to be picked from the next day. Moves have their
own line of hours. As built: [the first piece](08-prototype-the-thin-slice.md).
