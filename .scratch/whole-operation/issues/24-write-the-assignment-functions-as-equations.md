# Write the assignment functions as equations

Type: grilling
Status: open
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
