# Design the core modelling module

Type: grilling
Status: open
Blocked by: 18, 19

## Question

HITL. What is the one module that holds every equation, gives every number in the report, and says where each
number came from?

User, 2026-12-23: "So long as the final reprt architeture can site PRogRAMTIcALLY AND DETERMINISTIcAALY where
the number and equation came from, we should be ok to have assumptions in our distributiions. I thnk we're
drifting towards a core modelling module that works witht he simulation code to infer costs from stated
equations."

**Required**

- Every number in the report can be traced by code, not by hand: the equation, the inputs it used, each
  input's source ("assumed", measured, taken from settings), and whether a run has confirmed it.
- The same inputs always give the same number and the same trace. Anything drawn at random uses a fixed seed.
- Assumptions are allowed in any input or its spread, as long as the trace shows them.

**What exists:** `Warehouse/kernel/closed_form.py` already writes an equation once, computes it and prints it from
the same source, and names the simulator function it stands for so a test can hold the two equal. It does NOT
record where an input came from, carry a spread or an uncertainty, trace one number back to its inputs, or say
whether a run confirmed it. Few equations are tied to a simulator function so far.

**Settle**

1. **Who states the cost?** Today the simulator has its own cost functions and the equations copy them. The user's
   wording suggests the simulator should charge costs FROM the stated equations.
2. **What confirmation then means.** If both use the same equation for one task, the run cannot test that
   equation; they agree by construction. A run still tests everything around it: how many tasks, in what order,
   how full carts get, what is missed, how days link. Only real timings test a task time. The report must not
   call a task time confirmed by simulation.
3. **How it carries the seam's lists,** which are more than single numbers
   ([the design](../assets/seam-design.md)).
4. **Where it lives,** and what may depend on it.
5. **What a reader sees** when they ask "where did this number come from?"

Use `codebase-design`.
