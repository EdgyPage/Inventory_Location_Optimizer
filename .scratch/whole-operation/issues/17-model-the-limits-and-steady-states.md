# Model the system's limits and steady states

Type: prototype
Status: resolved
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

## Answer

Resolved 2026-12-23 with the user, who accepted every recommendation. Prototype:
[the calculator](../assets/limits-calculator.html). Equations, test values and evidence:
[Limits and steady states](../assets/limits-equations.md). Labour hours are NOT in either.

**What the maths says** (today, slow commercial, parts site)

- **Shelves bind first at today's demand.** At 99% and an equal number of orders per item, fulfillment needs
  2.2, 2.3, 2.5 times today's space and the store 1.6 to 1.9. It follows the number of items, hardly their
  speed. On four doors the dock is at about 0.6, 2.2, 4.4, so at the parts site it is the worst limit.
- **The busiest aisle never binds** in these three warehouses.
- **It settles whenever dock load is below 1.** The top-off rule does not make the store drift; it leaves it
  short by a fixed amount, about 1.1%, 1.4%, 1.7 to 2.3% missed instead of 1%.
- **The spell:** backlog peaks at 2.5 days of dock work, recovery takes 10 to 11 days, 15 at the 90th
  percentile. At 0.85 load that is about 23 and 35 days. 0.75, half capacity and 10 days stand.
- **The channel choice does most of the work;** choosing pallets inside docked trailers adds almost nothing,
  since the doors hold 0.17 days of work against a 3.3-day backlog.
- **The first half of the hypothesis can hold on misses** in a rough model, from today's demand up. It is
  fragile: with stock placed by sales the store gain disappears, and the weight protecting the store has no
  formula and a narrow useful range.

**Decided**

1. **Stock placement:** the same number of orders for every item. Placing it where it sells is a comparison,
   reported with the note that the main choice favours the claim.
2. **Fulfillment shelf space is a seventh ratio,** tested at today's size, about 1.7 times, and about 2.4
   times (enough for everything).
3. **Moves from store to fulfillment:** the same day, before picking, only when fulfillment is short, with
   the labour charged.
4. **"Emptier shelf" is two department rules:** split in proportion to each gap, and even out the two gaps.
   The user's top-off rule is reported beside them.
5. **Unload time:** a shared item keeps the time it has today, wherever it goes.
6. **"Neither channel worse"** compares with the best department rule in each channel separately. [Design how the formulas are confirmed](10-design-the-experiment.md) sets
   what counts as a tie.
7. **Skew needs a second number:** the top 1% of items take about 21% of lines, beside 75% on the top 20%. No
   source was found; a flatter pattern is a comparison.

**Conditions the build must meet, or these formulas do not apply:** reorders follow demand, not picks as the
code does now; the dock limit is declared in seconds, since whole doors cannot give 0.75 at today's demand;
items wanting more than one line a day are capped by the present sampler.

**The user's next idea,** carried to [Design how the formulas are confirmed](10-design-the-experiment.md): "a calculator gives us something to test against. maybe the
simulationscan be used to test our mathematical models."

**Amended 2026-12-23** by [Compose costs from actions](23-compose-costs-from-actions.md): the dock equation in seconds (E4), doors held (E5) and every rough comparison of
unloading rules need redoing with a limit in pallets and trailers emptied last in, first out. Backlog, recovery,
stock and shelf results do not depend on them.

**Amended 2026-12-23: no same-day moves.** User: "In cases where fufillment sells out but inventory is in the store, the pick shoud be directed to the store inventory in
the next batches. i want to be able to utillize the larger store inventory before triggering a fulfillment reorder." The pick goes to the store's shelf instead of the goods going to
fulfillment's, a day later, so moves and their line of hours fall away. As built: [the first piece](08-prototype-the-thin-slice.md). The formulas for misses and stock still assume
moves and a purchase for every unit taken; redo both before a run is checked against them.

**Amended again 2026-12-23** (the user agreed to four recommendations): the store fills fulfillment's shortage the same day, and
goods do also move, by the full cart, from what is left after the day's orders, to be picked from the next day. Moves have their
own line of hours. As built: [the first piece](08-prototype-the-thin-slice.md).
