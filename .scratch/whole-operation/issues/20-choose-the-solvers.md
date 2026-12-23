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
