# Prototype one thin slice of a new core

Type: prototype
Status: open
Blocked by: 02, 04

## Question

HITL. How small can a core be that unloads, puts away and picks for one small declared warehouse and
agrees with the existing simulator on it?

Throwaway code. Choose one path through all three departments, one policy pair and a warehouse small
enough to check by hand, and compare hours per department against the existing simulator. What
matters is what the slice had to know, where the two disagree and why, and how the size compares.

From [Audit what code is essential](02-audit-what-code-is-essential.md): start with a thin in-memory
driver over the existing engine that returns unload, put-away and pick hours. It is the answer key,
and its size is evidence for refactoring. `run_meso` in `Tests/calltree/calltree_scenarios.py` is the
nearest start; it lacks the yard, demand carry-over and simulated hours, and uses the v1 sampler.

From [Define the whole-operation objective](03-define-the-whole-operation-objective.md): no crew clock cuts the work here; the daily dock limit does. The existing engine cuts by crew
time, so the slice must say how it is made to run under a dock limit alone before it can be an answer key.
