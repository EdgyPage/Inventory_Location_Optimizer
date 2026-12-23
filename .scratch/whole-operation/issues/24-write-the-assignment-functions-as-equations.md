# Write the assignment functions as equations

Type: grilling
Status: claimed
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
