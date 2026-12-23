# Derive the predicted effect of a policy

Type: prototype
Status: open
Blocked by: 03, 05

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
