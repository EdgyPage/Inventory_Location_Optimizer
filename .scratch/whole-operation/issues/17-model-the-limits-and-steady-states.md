# Model the system's limits and steady states

Type: prototype
Status: open
Blocked by: 05

## Question

HITL. Where are the limits of this system, where does it settle, and what does the optimization look like
inside those limits?

The user asked for this on 2026-12-23: "we should take effort to model the relationships mathematically to
determine the limits of the system such that equilibriums can be established. This will help parameterize the
optimization formula." Use "steady state": the glossary keeps "equilibrium" for the check on staffed crews.

Write everything in the six ratios of [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md), starting from the laws in `Optimization/simconfig/models/`.
Closed forms only; a finished run may check a formula once, never fit it.

1. **Balances.** Demand, picks, misses, reorders, arrivals and unloading, with one reorder and one count of
   goods in transit per item for the site, and separate shelves per channel.
2. **Limits.** Dock, busiest aisle, free bins, and scarce fulfillment shelves. Which one breaks first in each
   of the three warehouses? The channel choice must not be able to change dock load.
3. **Steady state.** Does the user's top-off rule return both channels to their planned level, or leave the
   store short? In a rough model without scarce shelves or later moves it left the store worse off.
4. **The store as storage.** When overflow moves to fulfillment, what the move costs, and how much stock 99%
   needs once store stock can back fulfillment up.
5. **The spell.** Backlog and recovery. First form: recovery days = spell length x (load - reduced capacity)
   / (1 - load), so it grows without end as load nears 1. Then expected misses during it.
6. **The optimization.** Fewest expected misses, then fewest necessary hours, neither channel worse, within
   the limits. Name the choices, what each may know, and which constraint binds.

It confirms or corrects 0.75 load, 10 days at half capacity and 75/20 skew. Still without a source: how far
the same items are popular in both channels, which moved the gain about threefold in the rough model.

Output: the equations with a rough calculator to react to, and a table of limits for the three warehouses.
