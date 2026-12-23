# Design the core modelling module

Type: grilling
Status: resolved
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

**Direction from the user, 2026-12-23:** "Take some inspiration from our current mapping, if it's useful, of raw
data to data artifacts such as graphs. we basically reinvented from first principles api calls based on versions
and I anticipate this type of mapping structure can be a useful way to map functions, equations, an equations
parser, to a reporting structure. This is a medium effort, but I want determinism, replicability, and honesty in
reporting deep code simulations with lightweight modeling."

So: a **medium** effort, not a large framework; **light** models, with the simulation as the deep part; and look at
how `Schema/`, `Optimization/runschema/` and `Optimization/Performance_Evaluations/` map data to figures.

**Backwards compatibility, from the user, 2026-12-23:** "The direction of this repo sound slike it's going to change
so drasticaly that I'm not particularly worried about backwards compatability."

- **Dropped for the redesign:** matching old results digit for digit. The simulator may charge straight from the
  equations and the duplicate cost functions may go.
- **Kept, since it is a different thing:** the same code and inputs always give the same number, and each report
  names the exact code that made it.
- **What it costs:** with one statement of a task time there is no second copy to catch a slip in it. Keep a few
  hand-worked examples per equation as the check.
- `CLAUDE.md` still states the old byte-identical rule for everyone. It is unchanged until the user asks.

## Answer

Resolved 2026-12-23 with the user. Design, interface, checks and limits:
[The core modelling module](../assets/core-module-design.md).

**Shape:** equation -> model -> report line -> page. The equation file `Warehouse/kernel/closed_form.py` grows, and
one new file above it records where each number came from.

- **An equation is written once.** The number, the printed formula, the simulator's charge and the slider page's
  JavaScript come from it. Its id comes from its own content; a changed equation is a new claim with a new id
  and never replaces the old one quietly.
- **A report line holds a trace,** never a bare number: equations, every input with its source, the result, the
  code version and the seed. **A page prints only report lines.**
- **Nothing is filled in silently.** A missing input is refused.
- **Each equation says who can test it:** a run, real timings, or nobody because it is arithmetic; and where it
  holds. Outside that range no number is shown.

**Decided**

1. **The simulator charges its times straight from the equations.** Duplicate cost functions go. Each equation
   carries a few hand-worked examples, since no second copy remains to catch a slip. A run cannot confirm a task
   time, and the report says so.
2. **An equations parser is built now** (user, over the recommendation: "let's buid out an equations and maths
   parser now. I think we'll need it later."). It reads text into the same equation objects, so there is still
   one form of each equation, and prints them back as text.
3. **An input with no stated range** does not block the number; it is listed beside it.
4. **First check against a run:** the number of cart swaps under the one-continuous-cart rule, after changing the
   simulator to follow it.
5. **The byte-identical rule in `CLAUDE.md`** changes when the build starts, not before.

**The parser is built, 2026-12-23:** `Optimization/simconfig/equation_text.py`, tests in
`Tests/unit/test_equation_text.py`. Text in, the kernel's equation objects out, and back again; every equation the
repo states survives the round trip, and random arithmetic equals Python exactly.

Building it found two faults in `Warehouse/kernel/closed_form.py`, both fixed. Brackets on the right of a sum or
product were thrown away, so `1 + (1e20 - 1e20)` gave 0. And a sum over rows let a column the equation never
named replace an outer value. Nothing in the simulator charges from these objects yet, so no result changed.
Text does not yet carry an equation's test kind or the range it holds in; those come with the rest of the module.
