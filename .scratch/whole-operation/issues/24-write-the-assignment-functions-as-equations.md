# Write the assignment functions as equations

Type: grilling
Status: resolved
Blocked by: 20, 22, 23

## Question

HITL. Which assignment functions are worth testing against the naive put, judged on paper first?

User, 2026-12-23: "we need to go through the modelling steps before we pick one to test against the naive fifo
putters." No simulation or comparison script here; the user wants the design settled before anything is measured.

1. **The naive put as an equation:** walking, stopping and handling, no digging, for a cart and for a pallet.
2. **Each existing assignment function in seconds.** Today they score bins in different terms (travel, demand, partner
   links), so they cannot be compared. Say where a weight, such as the partner reward in `rank_minlabor`, has no
   meaning in seconds yet.
3. **Walking and digging added to each,** so it can weigh the putter's time against the picker's. No function counts
   either today. Digging: `stop x (1 + dig x other goods still on the cart / cart size)`, dig = 1.
4. **Compared on paper:** what each considers, what it ignores, and where it should beat the naive put, for pallets,
   store singletons and fulfillment packs.
5. **The choice of which to test.** Nothing is retired by not being chosen.

Settled in [Choose the solvers](20-choose-the-solvers.md): when bins are chosen, that a cart is one load, the naive put, and
that moving goods to the aisles costs 0 for now.

- **To be judged here:** the user expects little payoff for small items unless fulfillment groups items likely to be
  ordered together. Say which functions do that and what it costs the putter.
- **To watch:** a cart holds about 14 packs, so a function that ranks the goods waiting together has far fewer to rank
  than when it saw the whole queue.
- **Also missing in the code:** the existing `fifo` draws a random bin, so the naive put needs its own function.

**2026-12-23:** the equations are written as working code with the repo's equation parser, not as a document, and feed
[the first slice](08-prototype-the-thin-slice.md).

## Progress

**2026-12-23: tasks are composed from actions in code,** `Optimization/simconfig/tasks.py`, on the equation parser. User:
"It sounds like a lot of this testing could be resolved by making the task composition and parser module". Pick, put
away, pallet, way out, packing and cart swap are each a list of actions; unloading refuses to give a time. A charge
can be stored with its equations, inputs and sources and recomputed from that alone, and hours are added up in one
place. Picking, put-away and the way out equal what the simulator charges today. `Optimization/simconfig/models/put.py`
prices a whole cart on top of it, naive or dug. The simulator does not use either yet, and nothing here chooses a
bin: the naive rule itself (nearest aisle, first free bin) comes with the slice.

- **A choice made in writing it:** digging lengthens the stop, so the height factor scales it like the rest of the stop.
- **For the user:** at dig = 1, digging for every item on a full fulfillment cart of 14 equal packs adds
  5 s x (13 + 12 + ... + 0) / 14 = 32.5 s in all. Opening one more one-way aisle costs 100 s of walking. So walking,
  not digging, is most of what a chosen location costs there. **Settled: "Keep it"** (user).
  dig stays 1, one number that can be raised later.

**Next:** the picking an assignment function saves, composed from the same tasks, so that each function can be stated as
which of these seconds it counts. A reading of all 18 functions was started and paused for this module.

**2026-12-23: the naive put and the picking of a pack are code.** `Warehouse/placement/naive.py` picks bins for one load
(nearest aisle, nearest bay, lowest shelf). `pack_picking` in `Optimization/simconfig/models/pick.py` gives the picking a
pack causes until its bin is empty: visits, each a pick, and the aisles opened for nothing else. It agrees with the
repo's own expected-day calculation when a slow item is added to a one-way aisle. Neither is wired to the simulator.

**Mixed sizes on a cart. Settled: "Finish each aisle" (user).** Every fulfillment aisle holds one bin size, and there are three.
Working strictly off the top means leaving for another aisle whenever the size changes. For a cart of 14 packs mixed
as today's put-away is (8% small, 58% medium, 34% large), with free bins near the front of each aisle and nothing
charged for weight or volume:

| way of working | aisles walked | time | of it digging |
|---|---|---|---|
| strictly off the top, as first agreed | 8.2 | 894 s | 0 |
| finish each aisle before leaving it | 2.7 | 359 s | 17 s |

The naive putter finishes each aisle, digging for what fits there; `way='top'` stays for comparison. Store singletons have one size, so it does not arise there.

**2026-12-23: all 18 functions are on one scale,** [the comparison](../assets/rules-on-one-scale.md). None counts the putter's time. In
fulfillment only which aisle, and how many, matter. Partners ordered together do save fulfillment aisles (17 to 20%
fewer opened in the repo's own earlier measurement, about 2% of picking time), as the user expected. 

**2026-12-23: both assignment functions are built.** Asked which bin the naive putter takes and which function to build
first, the user said "assignment functions should exist for both of these cases".

- **The naive put** takes the quickest free bin in the nearest aisle, near to what `tmin` looks for.
- **The lowest total,** `Warehouse/placement/least_labour.py`, is near to `rank_minlabor` with the putter's trip added. A
  pallet tries every free bin. A cart starts from the naive plan and changes it only when putter and picker together
  come out lower. Goods ordered together count through the chance that an aisle is already open.
- **Against every possible plan** of 120 made-up loads of four packs, it kept over 99.9% of the saving there was over
  the naive put. That says the search is good, not that the saving is real: both use the same estimates.
- **A pack's visits** are now `1 + (units - 1) / line`, which counts lines that run across bins.
- **Limits:** a 14-pack cart takes 1 to 3 seconds to plan, too slow for the full site; it does not weigh later goods
  that will want the same bin; neither function is wired to the simulator or run in one.

## Answer

Two assignment functions go into the first working path: the naive put and the lowest total of putter and picker
seconds. Both are code, priced from the task module, with the trail above. The existing 18 are
[on the same scale](../assets/rules-on-one-scale.md) and stay for later comparison. How much the lowest total saves is
found by [the first working path](08-prototype-the-thin-slice.md), not here.
