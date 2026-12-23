# Define the whole-operation objective

Type: grilling
Status: resolved

## Question

HITL. How do pick availability, picking time and whole-operation labour hours combine into one
objective for choosing what to unload?

This reopens a decision on purpose. On 2026-08-29
[Define the inbound objective](../../inbound-optimization/issues/10-define-the-inbound-objective.md)
made the objective expected future put + pick hours, and made on-shelf availability a reported
number, "never a target or selection metric", because demand already released is past work. The
claim of 2026-12-22 puts availability back in. Settle:

1. Is availability a constraint (fewest hours at a promised first-time completion), a price (a
   missed pick costs the hours of its re-offer), or a second axis shown beside hours?
2. That ticket dropped unload hours because ORDER does not change them. Does that still hold when
   the claim is about the whole operation and crews can shift between departments?
3. Is the number total worked hours, paid hours (idle included), or both?

From [Audit what code is essential](02-audit-what-code-is-essential.md): today's unload rule has no
term for an empty shelf, and a missed pick is carried to the next day, so a stock-out costs labour
only as an extra visit, if that. If availability is to matter, this ticket has to say what a miss costs.

## Answer

Resolved 2026-12-22 in two rounds with the user.

**Among policy combinations that keep goods on the shelf, the winner is the one needing the fewest
necessary hours: unloading + put-away + picking.**

1. **Availability comes first; hours second.** The aim is every ordered unit on the shelf the day it
   is ordered. User: "Ideally, we have 100% of orders covered. A rejected order is worth a lot more
   than wasted labor hours, generally." No price per miss is set. A combination that misses more may
   not win on hours.
2. **Lower availability levels are an ablation**, not the main condition (user). The 95% proposed in
   the discussion is one candidate level, not the target.
3. **No crew is declared in advance.** User: "get rid of the preemptive staffing. Simply measure what
   policies combined has the lowest amount of projected labor hours." Hours are what the work takes.
   Idle and paid time are not in the objective. Hours are reported per department.
4. **Unloading stays in the total**, even where order barely changes it.
5. **Nobody moves between departments**, and no shared-crew condition is planned.
6. **Picking time means labour hours**, not how fast an order finishes.
7. **The dock is what limits unloading.** A fixed amount comes through the doors each day, the same
   for every policy, set relative to arrivals. Without some limit every trailer is unloaded on arrival
   and there is nothing to choose. Everything unloaded is put away before the next day's picking.
8. **Unfinished work is charged.** Goods left standing and orders left unfilled at the end of a run
   add the calculated hours to finish them, so every policy pays for the same total work. The same
   formula predicts before the run what the run then measures.

**The fact that settled 1.** In the existing simulator a unit no bin can supply sends no picker; it
joins the next day's demand, where it can share a visit. An empty shelf therefore costs no labour and
can save some, so hours alone would reward starving the shelf.

**What this changes, and what it does not.** For this map it reverses two parts of
[Define the inbound objective](../../inbound-optimization/issues/10-define-the-inbound-objective.md):
availability as report-only, and unload hours left out. That ticket still governs the inbound
campaign, which is not retired. The calibrated crews also stay as they are there.

**Left open, on purpose.** Finite stock against random demand cannot promise exactly 100%, so the
stock level that serves as the main condition, how much difference in misses counts as "more", and the
ablation levels go to [Design how the formulas are confirmed](10-design-the-experiment.md). Whether a missed unit is
re-offered or lost goes to [State the local-versus-global hypothesis](04-state-the-hypothesis.md).

Follow-up, 2026-12-22, for the user to settle with
[Derive the hours for every department](06-derive-the-predicted-effect.md): point 8 charges unfinished
work but says nothing about goods already on the shelf that will cost more or less to pick after the run
ends. That is where most of an unloading choice's effect falls.

Correction, 2026-12-22: "the fact that settled 1" is too strong. Most misses are partial, so the picker
visits, takes what is there, and someone returns: a miss usually ADDS a little work, about 1% of pick
hours in all at today's stock (estimate). Hours alone reward an empty shelf mainly when a run ends
before the return visit. The decision stands, since the user put availability first on its own merits.

Follow-up, 2026-12-23, from [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md): the 100% aim is stated as the fewest expected missed units, with stock
planned for 99%. With shared items, "every policy pays for the same total work" is no longer automatic,
because the channel choice changes packing, put-away and later moves. Goods still in the yard have no channel
yet, so the charge for finishing them needs a stated rule.

## Amended 2026-12-23: what a worker count means

User: "Let's use our worker counts as a siulation of parallel processing instead of a direct labor hour
cost. this matches where we want to go with measuring hour commitments instead of simulating actuals."

A worker count says how many tasks run at once. It decides WHEN work finishes, never what it costs. Hours
are the sum of the task durations, not workers times the shift. This keeps "no crew declared": no count is a
staffing plan or a recommendation, and the engine's crew objects can stay as parallel lanes.

**Checked in the code and on small in-memory runs, 2026-12-23** (500 to 1,200 items, several seeds; the full
driver was not run). No task duration takes a worker count.

- **Put-away and receivers** are pure parallel lanes when nothing is cut off by the end of the day: hours,
  misses and bins were identical at 1, 4 and 16 workers.
- **Pickers are not yet.** Each picker starts the day with a free empty cart, and picks are written back
  picker by picker, which changes later placement. Pick hours fell up to about 2% from few to many pickers.
  Using the same count for every policy does NOT cancel this: with a binding dock it moved the gap between
  two unloading rules by 0.5 to 1.3 points, once reversing its sign, against effects of 0.4% to 0.9%.
- **With both fixed** (picks applied in one order, a cart rule that ignores the picker) every count from 1 to
  64 gave the same hours, units, misses and bins.
- **An end-of-day cutoff makes any count matter,** and can make hours look lower because work was not done.
- **Safe as hours:** `total_production_time`, `putaway_time`, `unload_time`, `production_time` (picking
  only, despite its label). **Not hours:** makespan, throughput, utilisation, workers times the day.

**Settled with the user, 2026-12-23**

- **No end-of-day cutoff** for put-away or picking. All the day's work is done, its hours counted, and the
  finish time reported. The dock's daily limit is the only cutoff.
- **Cart swaps:** "we need to model the time it takes to swap carts." The swap time becomes a modelled input
  with its own variation, not a fixed charge. How many swaps occur is still taken as one continuous cart
  through the day's aisles in a fixed order; the user did not object to that, and it is untested.
- **Variation in an input** is two separate things, shown separately: natural variation (one swap takes 3
  minutes, the next 6) and uncertainty about its true average, which gives results their error range.
- **Input values** start from today's settings, each marked "assumed" until a real measurement replaces it.
  The simulation confirms that the equations add up, not how long a real task takes.

## Amended 2026-12-23, by [Compose costs from actions](23-compose-costs-from-actions.md)

Hours are now put-away, picking, packing at the dock and moves from store to fulfillment. Unloading is a constant
that cannot be optimized, so it is shown as "not modelled". The daily dock limit counts pallets.

## Amended 2026-12-23: unfinished put-away carries over

User: "Yes, change the rule". This replaces "everything unloaded is put away before the next day's picking" and, for
put-away only, "no end-of-day cutoff". Goods can be picked only once they are on the shelf, and put-away not finished
today carries into tomorrow. Worker counts still never enter the hours, but they can now change what is missed, so
every comparison uses the same counts. Picking keeps no cutoff.
