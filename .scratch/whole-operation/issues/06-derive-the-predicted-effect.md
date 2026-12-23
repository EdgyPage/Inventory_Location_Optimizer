# Derive the hours for every department

Type: prototype
Status: open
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
