# Prototype one thin slice of a new core

Type: prototype
Status: open
Blocked by: 02, 04

## Question

HITL. Can the existing in-memory driver be extended to answer the claim on one small declared
warehouse, in a few hundred lines, and are its hours right?

Throwaway code, revised 2026-12-22 after [the second audit](02-audit-what-code-is-essential.md). Start
from `run_meso` in `Tests/calltree/calltree_scenarios.py`, which already has the yard, doors, unload
rules and the production sampler. Add only what one policy pair needs: hours per department, unmet
demand carried and each miss counted once, a daily dock limit without a crew, and a charge for
unfinished work.

- Use a warehouse small enough to check by hand, and check the hours by hand: the driver cannot catch
  the engine's own mistakes.
- Report how much was added, what fought back (byte-identity, the mandatory crew object), and whether
  the dock limit separates the two policies at all.
- If it does not come out small and trustworthy, that is the evidence for a new core.

From [State the local-versus-global hypothesis](04-state-the-hypothesis.md): the policy pair is one department combination against one cross-department policy, through a
dock spell with recovery. New pieces to expect: a per-day dock limit, a rule for the order inside a
trailer (the slot exists, only arrival order is built), put-away in arrival order, and shelf stock in the
unloading rule.
