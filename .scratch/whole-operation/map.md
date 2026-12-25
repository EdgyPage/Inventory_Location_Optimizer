# Whole-operation labour

Label: wayfinder:map

**ENDED by the user, 2026-12-24.** Work no ticket from here; a new map takes its place. What to carry over: [the handoff](HANDOFF.md).

## Destination

**A working, verified what-if report on the whole operation**: move any input and see the
labour hours, their split between departments and the missed units, each with an error range. Closed-form
equations give the answers, closed-form optimization finds the best settings, and the simulation confirms
the equations. Start from [the design principles](design-principles.md).

**Redrawn 2026-12-23 to include the build, the experiments and the reports.** User: "I feel like we're making moves but
staying in place. ... I want to align on design principles, reactor and create new code to support it, then set up
the experiements to run, measure in reports". In order:

1. **Principles:** one page, agreed.
2. **Refactor and build:** one working path in this repo (packed, bin chosen, put away, picked, hours added up), with
   the naive put and one assignment function, starting from
   [the first slice](issues/08-prototype-the-thin-slice.md). **Now, and before any experiment:**
   [the expected labour cost of a bin, across departments that work at once](issues/29-model-the-labour-cost-of-a-bin.md).
3. **Experiments:** the other assignment functions against the naive put, pallets and small goods apart, starting from
   [the rules for bins](issues/28-compare-rules-for-bins.md).
4. **Reports:** hours by department, missed units, and where choosing a bin paid.

A ticket not needed by the current step waits. Nothing is retired by waiting.

**Motivation, not a hypothesis** (user, 2026-12-23): the suspicion that departments which each optimize alone
do not reach the best whole. The solvers compare the two as a baseline, whichever way it comes out.
Redrawn from the first destination, which was built to test that claim.

## Notes

- **Charter, settled while charting (2026-12-22), binding on every ticket:**
  - **Whole-operation hours lead.** The central claim is the one above. The earlier recommendation
    that a staffing split lead was replaced by it; the split stays in play as a consequence.
  - **Nothing is retired yet** (user). The inbound campaign, both channels and every policy family
    stay live as candidates. No ticket here closes, deletes or supersedes one of them except by
    putting it to the user.
  - **The warehouse is declared by ratios** -- turnover, order lines per SKU per day, days of stock,
    dock limit -- and SKU count and demand follow from them.
  - **No experiment runs unless the maths predicts an effect large enough to detect.**
  - **Refactor in this repo**, settled 2026-12-23; the slice is the first piece of the real build.
  - **Tooling is split.** Now: a pinned environment, tests chosen from the import graph, basic CI,
    the slow end-of-turn hook out. After the redesign: shards, nightly runs, phased builds.
- **Execution override: ON for the four tooling tasks** (12 to 15), **the equations parser, and since 2026-12-23 the
  build, the experiments and the reports.** Decisions still come before the code that rests on them.
- **This map was first charted from a checkout that stopped at 2026-09-12.** On 2026-12-22 the 361
  missing commits were merged (`9c0bb4f8`) and the facts below rewritten. The earlier statement that
  the inbound sweep never ran was wrong. Fetch and compare with the remote before charting or auditing.
- **The user's decisions of 2026-09-23 that still bind here** (memory
  `unloading-order-is-the-turnover-lever`): put-away runs in arrival order, give or take a few, so
  unloading order is the way to get fast goods into good bins; more than one picker in an aisle is not
  simulated now, so demand stays below that ceiling.
- **Standing rules that bind the maths:** staffing constants are closed-form expectations, never
  measured by a calibration run; a finished run is only a one-time check of a formula's residual
  (memory `no-calibration-simulations`). Size every crew on demanded units (memory
  `nothing-is-lost-under-the-era`); that rule holds for the calibrated era, as this map declares no
  crew.
- **Starting facts, at `9c0bb4f8`:**
  - Unit tier: 3,667 passed, 1 skipped, 0 failed on Python 3.11, in 4 processes, slowest 222 s. Six
    quick gates pass. No other test tier was run on the merge.
  - The default `python` is 3.13 with no scipy, pandas, matplotlib or pytest; 3.11 has them all.
  - The architecture stop hook took 53 s when run alone, before the merge.
  - Agent files name model aliases, not dated model ids, so none is pinned to an old model.
- **What the campaign and its follow-up measured** (2026-09-20 to 24, all with STAFFED crews; k is
  demand as a multiple of the reference). Sources:
  [Experiment 9](../../docs/experiments/experiment-9/index.md),
  [churn synthesis](../aisle-churn/whiteboard/S13-synthesis.md),
  [the 400k confirmation](../aisle-churn/whiteboard/S16-400k-confirmation-measured.md),
  [what an order can win](../aisle-churn/whiteboard/S17-velocity-aware-order.md).

  | finding | size |
  |---|---|
  | unloading order at reference demand, 400,000 SKUs, ten rules | picking hours within 0.15% (put-away hours per rule were not totalled); what differs is trailer waiting |
  | picks an inbound decision can reach in 40 days (the fresh-bin law) | about 8% store, 24% fulfillment |
  | where order starts to move picking labour | only past dock load 1: k = 2.31 at 400k, 29.6 on the 40k grid |
  | last in, first out against first in, first out, at 400k | 0 of 8 arms significant at load 0.85 and 0.96; 5 of 8 at 1.07, all cheaper, 0.4% to 0.9% |
  | order of whole trailers below the gate | wins nothing at any demand; order WITHIN a trailer wins about 0.07% at k = 1, 0.7% at k = 10 (predicted from run data, not simulated) |
  | placement rule on the store | -1.1% at k = 1, growing to about -1.9% near k = 10 |
  | ceiling from one picker per aisle | store k = 12.8 on the 40k grid, 10.1 at 400k |

  The laws behind these are in `Optimization/simconfig/models/` and were checked against runs.
- **Three warnings about reading them under this map's objective:**
  - Hours alone flattered a rule that left goods off the shelf. The forecast rule left about 4 to 6 more
    order lines a day unservable (the recorded "170 to 250 a batch" weights each empty SKU by its lines
    in the whole 40-day script); charging for them cut its lead from 0.143% to 0.118%. Not every smart
    rule did this ([facts](assets/hypothesis-facts.md)).
  - Past the gate, goods wait days and about 200 trailers were never unloaded by day 40. Those hours
    were not charged, so the gain above may shrink or vanish once unfinished work is charged.
  - Order matters only when the dock cannot keep up, and a dock that cannot keep up cannot also keep
    every unit on the shelf. The hypothesis answers this with one planned spell and time to recover.
- **The dock figures above are one ratio.** k = 2.31 and 29.6 are both a dock load of about 1, because both
  sizes had four doors ([facts](assets/ratio-facts.md)).
- **The direction, in the user's words** (2026-12-23; the Destination above follows it):
  "transitioning this simulation work to confirmation of cllosed form performance evaluations where these
  desicions nad equations in every part of the operation can be confirmed by simulation and otherwise modeled
  by closed form optimization equations that take in to account variance at every nummeriical input eg how
  long it takes to swap carts, how long it takes to pick in some aisle, how many paralel workers, etc. The
  result could be a verified whatif report that slides through every parameter to calculated labor hour costs
  and labor splits between departments. this is a much stronger direction for the extensive computation engine
  that's already built besides drifting in to guided grid search for the sake of grid search."
- **The simulation is there to test the maths** (user's direction, 2026-12-23): predict with the calculator
  first, then run. A run may refute a formula, never tune it.
- **Costs are to be composed from small actions** (user, 2026-12-23), so that tasks share parts and each part is
  tracked. The data model is expected to be a larger share of the project than first planned.
- **Every number must be traceable by code** (user, 2026-12-23): to its equation, its inputs, their sources and
  whether a run confirmed it, the same way every time. Assumptions are fine when the trace shows them.
- **Where the formulas stand** ([stocktake](assets/formula-inventory.md)): of 44 needed, 5 are confirmed, all on
  today's rules; 10 were compared with a run and missed or were weakly tested; 13 were checked only in rough
  models; 5 are written but unchecked; 11 are missing.
- **Practices borrowed from EDA_Helper and SQL-Composer** (`origin/dev` of each, 2026-12-21): test
  levels `near` / `standard` / `full` with `near` read off the import graph; one test registry;
  shards balanced by measured file seconds; a nightly for what a push leaves out, and a test that
  push plus nightly cover everything; expensive fixtures cached under a fingerprint of their
  sources; a green suite's fingerprint skipping an unchanged scope; tickets with `## Files` and
  `## Comments`, built one fresh agent per phase; one drift review per push, not per turn; one hook
  dispatcher; models named by alias.
- Skills: `grilling` + `domain-modeling` on every grilling ticket; `codebase-design` on 08, 09, 19 and 22;
  `prototype` on 06, 08 and 18.
- Prior maps: [inbound-optimization](../inbound-optimization/map.md),
  [department-calibration](../department-calibration/map.md), [site-dock](../site-dock/map.md),
  [phase-2-campaign](../phase-2-campaign/map.md), [inbound-throughput](../inbound-throughput/map.md),
  [aisle-churn](../aisle-churn/map.md), [architecture-deepening](../architecture-deepening/map.md).
- Glossary: root `CONTEXT.md`. Tracker conventions: `docs/agents/issue-tracker.md`.
- Research findings are written to this map's `assets/`, as the prior maps do, rather than to a
  pushed `research/` branch: this repo does not push unless asked.

## Decisions so far

<!-- one line per closed ticket: gist + link -->

- [Survey models of integrated warehouse labour](issues/01-survey-integrated-labour-models.md): no
  published test of the claim; gains appear only where departments compete for a scarce resource, and the
  store's rate is not a plausible site average. Its own ceilings (0.5% store, 3% fulfillment) are
  replaced by the measured shares in Notes.
- [Audit what code is essential](issues/02-audit-what-code-is-essential.md): the evidence now favours
  extending the existing in-memory driver (about 200 to 320 new lines, estimate) before any new core
  (about 1,400); availability, a crew-free dock limit and a charge for unfinished work are missing.
- [Define the whole-operation objective](issues/03-define-the-whole-operation-objective.md): keep
  goods on the shelf first, then the fewest necessary hours across unloading, put-away and picking; no
  crew is declared, the dock limits unloading, and unfinished work is charged.
- [State the local-versus-global hypothesis](issues/04-state-the-hypothesis.md): against the best
  department rules, a cross-department policy must miss fewer units for no more hours during one planned
  dock spell, and one department's hours must pick the wrong winner; ties refute, and the demand level
  where it starts to hold is predicted first.
- [Choose the ratios that define a warehouse](issues/05-choose-the-scaling-ratios.md): six ratios and three
  warehouses from today's demand to a parts site, 99% planned availability, a dock normally 75% busy that
  halves for 10 days; items small enough for both channels are shared, and unloading decides who gets them.
- [Model the system's limits and steady states](issues/17-model-the-limits-and-steady-states.md): shelves bind
  before the dock at today's demand, 75% dock load recovers in about 10 days, and the claim can hold on
  misses in a rough model; [a calculator](assets/limits-calculator.html) now states what the simulation is
  to test. Labour hours are still missing.
- [Design the seam between departments](issues/19-design-the-seam-between-departments.md): departments pass
  lists and report tasks to one place that adds up the time; one pass gives the answer; the user's department
  table from Staffing_Optimizer is the overview, where interactions attach later.
- [Model the cart swap](issues/18-model-the-cart-swap.md): swap time is built from walking, climbing, drop and
  collect; how full carts get follows from pick sizes; fulfillment swaps cost about 8% more of its picking hours
  than the fixed charge, the store 3% less; [a calculator](assets/cart-swap-calculator.html) shows it.
- [Design the core modelling module](issues/22-design-the-core-modelling-module.md): equation, model, report line,
  page; a number exists only with its trace; the simulator charges from the equations; old results need not
  match; an equations parser is built now.
- [Compose costs from actions](issues/23-compose-costs-from-actions.md): eight actions build every task; times are
  designed, not measured, and must agree with each other; pallets move as a group, packing depends on shape and
  weight, unloading is not modelled; trailers empty last in, first out, so earlier policy comparisons need redoing.
- [Derive the hours for every department](issues/06-derive-the-predicted-effect.md): about 1,033 hours a day at today's
  demand if goods are scattered over random bins, about 650 if a putter keeps each cart together; the starting
  point is the naive put, so the difference is what choosing bins costs put-away and must earn back in picking;
  [a calculator](assets/hours-calculator.html) shows every department. Digging through a cart is still to be added.
- [Choose the solvers](issues/20-choose-the-solvers.md): only bins get a solver, through the assignment functions, which
  must weigh the putter's walking and digging against the picker's time; bins are chosen when a pallet or full
  cart is packed; the move to the aisles is a cost set to 0; no function is picked until they are written as equations.
- [Decide rebuild or refactor](issues/09-decide-rebuild-or-refactor.md): refactor in this repo and add new code beside it;
  no second engine.
- [Design how the formulas are confirmed](issues/10-design-the-experiment.md): errors and differences are reported with intervals, no fixed
  percentages; 40 runs, 130 days for a formula and 360 for a strategy; fewer hours with unclear misses is a trade-off, not a win; churn is
  calculated from the inputs, item by item.
- [Choose which items fulfillment stocks](issues/26-choose-which-items-fulfillment-stocks.md): every eligible item is sold in both
  channels, but fulfillment stocks it only where a filled bin saves more picking than it costs to fill; short shelves go to the
  most time saved for each bin a day; fulfillment's order lines are 1 to 2 units.
- [Generate items sold in both channels](issues/25-generate-items-sold-in-both-channels.md): the store sells every item, fulfillment every
  one that fits its bins, each with a demand of its own in both; orders are drawn one by one, so a fast item can be in many a day.
- [Give every input a value, a spread and a certainty](issues/21-give-every-input-its-variation.md): 16 things to vary, one at a
  time, each with an assumed low, usual and high; for missed units least stock and the spread of units on a line matter most, for hours
  demand and aisle length; every aisle is one-way; the crew is not varied, as a formula is to work out the split of staff.
- [Write the assignment functions as equations](issues/24-write-the-assignment-functions-as-equations.md): tasks are composed
  from actions in code; the naive put and a lowest-total rule for putter and picker are built on them; none of the 18
  existing functions counts the putter's time.

## Not yet specified

- **The split of staff between departments**, moving as the work does: a formula is to work it out from the work (user, 2026-12-24). Until then
  a fixed crew stands in that holds nothing back at 500 items. It starts from the last part of
  [the labour cost of a bin](issues/29-model-the-labour-cost-of-a-bin.md).
- **What the store channel is for** beyond its own sales. It sells every item, and stores what fulfillment does not
  stock or runs out of; whether it is a second regime worth sweeping is for the experiments step.
- **Later tooling** -- shards, nightly, fingerprinted fixtures, phased builds. Waits until the redesign is done,
  as the Notes say; the suite stays, since nothing is retired.
- **Who the evidence is for**, and what they must see to believe it: the site, the reader personas
  and the narrative. For the reports step.
- **The published archive** -- which existing results still stand beside a redesigned model.

## Out of scope

- **A full matrix of interaction effects between departments and processes.** The user wants the seam between
  departments designed so that it can be added "at a later date, but not now" (2026-12-23). That includes taking handoff
  time out of the task times and finding where interaction effects and staffing settle against each other. The
  user's `Staffing_Optimizer` repo holds first versions: slower work as a backlog grows, and a full area holding
  back the one before it.
