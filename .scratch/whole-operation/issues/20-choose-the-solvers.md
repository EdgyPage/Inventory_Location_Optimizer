# Choose the solvers

Type: grilling
Status: resolved
Blocked by: 06, 19

## Question

HITL. How does the report find the best settings, for one department and for all together?

User, 2026-12-23: "I would like a cosed form optimization solvers for this." Whether departments optimizing
alone fall short of the whole is the motivation and a useful baseline, not something to prove.

- **What each solver may choose,** what it minimizes (fewest missed units first, then hours) and its limits:
  dock seconds, shelf space, one picker per aisle, neither channel worse.
- **Alone:** each department on its own hours, in turn. **Together:** all of them, with each handoff priced at
  what it costs the next department.
- **What has no closed form,** from [the stocktake](../assets/formula-inventory.md): which channel gets a shared item, and in what order, because each
  choice changes the stock the next one sees; and ranked placement as good bins run out. Options are upper
  and lower limits, a day-by-day calculation made before any run, or simulated points shown as such. A curve
  fitted to runs would break the standing rule.
- **Precision:** policy differences so far are 0.4% to 0.9% of hours, finer than a 2% band. Say what the
  solver may claim when two settings are closer than the error.

From [Design the seam between departments](19-design-the-seam-between-departments.md): alone and together use the same calculation and differ only in whose hours each department counts. The
price of a handoff is found by changing it by one pack and recalculating. Start "together" from the "alone"
plan, accept a change only when the recalculated total improves, try several packs at once, and use several
starts: in one hard test, one-pack steps stopped about 80% worse than the best plan while reporting success.
Never call a result the global best without a bound. The user's `Staffing_Optimizer` has the matching idea, a
column giving everything one unit of demand costs.

From [Compose costs from actions](23-compose-costs-from-actions.md): the choices are which trailer to work, which channel gets a shared item at packing, which bin, and later
moves. Re-run the comparison of rules before relying on which choice matters most.

From [Derive the hours for every department](06-derive-the-predicted-effect.md): **the bin a cart's goods go to is the largest choice by far,** worth up to 37% to 39% of all hours, against under 1%
for the channel split and nothing measurable for trailer order. The baseline is blind placement from carts sorted by
type only. A bin-choosing rule may know which bins are free; the cart may not be sorted in advance by that knowledge.
Put-away and picking both depend on the same bin, so this is also where solving departments alone and together could
differ. First question: how much of the ceiling survives when free bins are where past picks left them?

## The question, corrected 2026-12-23

User, 2026-12-23: "I meant that the carts are deliberately unorganized and unsorted to give the model something to
pick. When placing non-pallet items, the putter has to dig through a cart to find the item group. this is a new
feature and will have to be added as a cost (multiplicative cost of finding items in crowded sku cart that converges
to 0 overhead as cart empties) so the putter just puts things wherever to save putting time. This push and pull
between naive puts, which extends to palelts, vs optimized location binning is the essence of the project."

**The two sides:** a naive put is cheap for the putter and may be dear for the picker. A chosen location makes the
putter dig through the cart and walk further, and may save the picker time. The solver finds, for each pack or
pallet, whether the chosen bin is worth it. This replaces the note above that calls blind placement the baseline.
"Alone" for put-away IS the naive put.

**Settled with the user, 2026-12-23**

- **What a naive putter does:** walks into the nearest aisle for that type of goods and puts whatever is on top of the
  cart into the first free bin that fits, then the next. No digging. A pallet goes to the nearest, lowest free bin.
- **Digging:** the put-away stop time doubles on a full cart and falls evenly to normal as the cart empties. As an
  equation: `stop x (1 + dig x other goods still on the cart / cart size)`, with dig = 1. It is charged only when the
  putter needs a particular item, not when taking what is on top.
- **A chosen location can be reached two ways:** take what is on top and walk it to its bin (no digging, more walking),
  or dig out the goods for the aisle at hand (more digging, less walking). The solver takes the cheaper.

**The user's expectation, 2026-12-23, to be tested:** "I expect less of a payoff for small items unless we implement a
grouping strategy for fullfillment that clusters picks as they are likely to be batched together to save travel
times". So grouping is a rule of its own: keep items that are ordered together in the same aisles, and price what it
costs the putter to do that.

**Design decisions agreed with the user, 2026-12-23** ("Yes to all three")

- **What the solver produces:** both a rule a putter could follow and the best possible answer. The rule is the design;
  the best possible answer only shows how much the rule leaves behind.
- **Who gets directed:** each pack or pallet is judged by itself. It is directed only when the expected picking time
  saved beats the extra walking and digging; otherwise it is a naive put.
- **Pick batch:** the whole day's orders with one picker per aisle for version 1. Batch size is a setting to add later;
  smaller batches would probably make grouping worth more, and would change how picking works.

The comparison scripts are throwaway models on the same equations. They inform these choices and confirm nothing;
the simulator does the confirming.

**Measuring waits for the design, 2026-12-23.** User: "I don't want to get too distracted by running scripts if they
don't add value to our design at this stage. There's a major refactor behind our design here that might make moot the
testing." The comparison of naive puts with chosen locations, and the test of grouping, were stopped unfinished and
have no results. This ticket settles the design by discussion; how much each rule saves is measured on the refactored
code. The user's expectation about grouping stays open until then.

**When the bin is chosen, and the move to the aisle, 2026-12-23.** User: "There are assignment functions that should
be relevant for all three of these. bins are chosen when the freight is done being packed. smalls wait until there is
a fu grouped cart, pallets are available instantly. There is a real ife effect in moving both of these that I'm not
incorporating now, so design the seam as a cost and make the cost 0 for now."

- **The bin is chosen when packing is done,** not at the start of the putter's trip. A pallet is ready at once; small
  goods wait for a full cart, grouped by type.
- **Moving a pallet or a cart from packing to the aisles is its own cost at the seam, set to 0 for now.**

What the code has today (read, not run):

- **Timing:** the bin is chosen when the putter reaches the queue (`_stock`, `Inventory_Management.py`), for all
  waiting goods that share a bin type. The design moves this earlier and makes the pallet or the cart the unit.
- **Choosing for a set at once:** already there. `open_pool` shows a rule the free bins and, through `prepare`, the
  whole set of goods.
- **Grouping:** `rank_minlabor` rewards an aisle that already holds an item's partners, beside travel and height;
  `compaction` is built on partners alone. Neither reserves aisles.
- **Good bins:** `rank_sortmatch` gives the cheapest bin to the pack with the most picking work, and `rank_minlabor`
  serves costly items first. Both weigh only the goods waiting together, not what arrives later.
- **Missing:** no assignment function counts the putter's walking or digging. The put-away charge
  (`_cost_putaway`) is added after the bin is chosen.

**Agreed 2026-12-23, continued**

- **Small goods get their bins when the cart fills.** The cart is one load, like a pallet: its bins are chosen together
  and held until the goods arrive.
- **No rule is picked yet.** User: "we need to go through the modelling steps before we pick one to test against the
  naive fifo putters."
- **What a good bin is worth is the assignment function's decision.** User: "this is what's decided by the assignment
  functions." So the seam carries no separate price for a bin; this replaces the idea of one raised earlier.
- **Found in the code:** the rule named `fifo` draws a free bin at random (`_uniform_assignment`). It is not the naive
  put agreed above (nearest aisle, first free bin that fits), so the naive put needs its own function.

## Answer

Settled with the user, 2026-12-23. Where an earlier section differs, this holds.

- **Only the bin gets a solver in version 1.** It is chosen by an assignment function. Which channel gets a shared item,
  which trailer to unload and same-day moves follow simple rules: trailers empty last in, first out, and shared goods
  top off fulfillment with the rest to the store. A solver for them stays possible later. They can still change what
  is missed, so misses are reported for each.
- **The starting point is the naive put:** nearest aisle for that type of goods, first free bin that fits, putting away
  everything on the cart that fits an aisle before leaving it (changed the same day from "top of the cart first"); a pallet goes to the nearest, lowest free bin. The existing `fifo` rule draws a random bin; it stays as
  a second comparison because past runs used it.
- **When:** a pallet gets its bin when it is packed; small goods get theirs when their cart, grouped by type, is full.
  The bins are held until the goods arrive. Moving either to the aisles is a separate cost at the seam, 0 for now.
- **What is weighed:** an assignment function counts the putter's walking and digging as well as the picker's time,
  judges each pack or pallet, and leaves a naive put where a chosen bin does not pay. What a good bin is worth is
  the function's own decision; the seam carries no price for it.
- **What the report shows:** a rule a putter could follow, and the best possible answer as a yardstick, never called
  the best without a bound. Results closer than the equations' error are a tie.
- **A pick batch** is the whole day with one picker per aisle.
- **No function is chosen here.** [Write the assignment functions as equations](24-write-the-assignment-functions-as-equations.md) comes first, then the choice of
  which to test. How much any rule saves is measured on the refactored code, not before.

**Amended 2026-12-23:** same-day moves are gone. Once fulfillment has sold out, its orders are picked from the store's shelves in
the next batches (user). As built: [the first piece](08-prototype-the-thin-slice.md).

**Amended again 2026-12-23** (the user agreed to four recommendations): the store fills fulfillment's shortage the same day, and
goods do also move, by the full cart, from what is left after the day's orders, to be picked from the next day. Moves have their
own line of hours. As built: [the first piece](08-prototype-the-thin-slice.md).
