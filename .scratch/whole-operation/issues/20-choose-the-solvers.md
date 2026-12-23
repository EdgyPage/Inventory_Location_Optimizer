# Choose the solvers

Type: grilling
Status: open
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
