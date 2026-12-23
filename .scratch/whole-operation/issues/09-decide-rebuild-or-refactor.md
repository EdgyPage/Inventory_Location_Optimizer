# Decide rebuild or refactor

Type: grilling
Status: resolved
Blocked by: 02, 08, 22

## Question

HITL. Does the project continue by growing a new core in this repo with the old simulator as its
answer key, or by refactoring what is there?

Decide on the audit's verdicts and the slice's result: what carries over untouched, what is
rewritten, what the answer key must agree on and to what tolerance, and when the old path may go.

From [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md): an independent check now exists, which weakens the strongest argument for a new core (a driver on
the engine cannot catch the engine's mistakes). Weigh that against the larger build that shared items need.

## Reframed 2026-12-23, by the redrawn destination

The question is now which simulator can confirm the formulas, and where the formulas, solvers and report
live in the repo. The report does not need the engine at run time.

From [Design the core modelling module](22-design-the-core-modelling-module.md): old results need not match, and the simulator charges from the equations. That removes the main reason the
engine was hard to change, so weigh the two routes again on that footing.

## Answer

Settled 2026-12-23, before the slice instead of after it. User: "I want to align on design principles, reactor and
create new code to support it". **Refactor in this repo and add new code beside it; no second engine.** Old results
need not match, which removed the main reason to start over, and the slice is now the first piece of the build. If the
slice shows the engine cannot follow the settled rules, this is reopened.
