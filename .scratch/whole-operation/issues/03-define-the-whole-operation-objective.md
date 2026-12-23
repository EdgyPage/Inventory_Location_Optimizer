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
ablation levels go to [Design the experiment](10-design-the-experiment.md). Whether a missed unit is
re-offered or lost goes to [State the local-versus-global hypothesis](04-state-the-hypothesis.md).

Follow-up, 2026-12-22, for the user to settle with
[Derive the predicted effect of a policy](06-derive-the-predicted-effect.md): point 8 charges unfinished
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
