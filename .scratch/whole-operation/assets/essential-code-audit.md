# Essential-code audit

Findings for [Audit what code is essential](../issues/02-audit-what-code-is-essential.md), read at
commit `c1683caa` on 2026-12-22. Input to
[Decide rebuild or refactor](../issues/09-decide-rebuild-or-refactor.md). Nothing here retires anything.

## Answer

**The claim needs the cost model, the stock state, the reorder loop, the yard and dock, an unload
rule, a put-away rule and the pick walk. All of that is already in `Warehouse/` and `Inbound/`.**
It needs almost none of `Optimization/`: only the batch loop, now inside one 1,773-line function,
and a sum of hours by department.

**The current code does not yet test the claim.** This matters more than its size:

- The unload rule scores put-away travel plus expected pick time (`Inbound/gain.py:540-587`). It
  has no term for an empty shelf, for receiving time, or for put-away handling, which the simulator
  does charge by height (`Warehouse/operations/putaway.py:98`).
- Leaving availability out was a decision: it "was weighed against it and lost"
  (`Optimization/Performance_Evaluations/core/quantities.py:410`). It is reported as `missed_share`.
- Unload time has no dock travel (`Inbound/unload.py:8-20`), so trailer order changes unload hours
  only through reorder feedback (`quantities.py:555`). A "receiving optimises locally" policy has
  little labour of its own to save in this model.

**Lean: a small new core, about 1,500 executable lines (estimate; range 1,150 to 1,800), with the
existing engine as its answer key.** First, though, build a thin in-memory driver over the existing
engine. The answer key does not exist in callable form without it, and it tests the refactor option
at the same time.

**What would change the lean, towards refactoring:**

- the thin driver takes a few hundred lines and gives trustworthy hours per department;
- the spec keeps both channels, affinity and most placement families, so the core grows towards the
  roughly 5,500 lines the claim uses today;
- the two cannot be made to agree without copying the engine's small rules one by one.

**Towards the new core:** the objective, the declared-by-ratios warehouse or the clock changes
enough that the old engine is only a partial answer key.

### How this was checked

- **Verified by reading code:** every `path:line` below, unless marked inferred.
- **Verified by running:** line counts (a tokenizer script: lines holding code, without comments,
  blanks or docstrings) and import closures (importing modules under Python 3.11).
- **Not run:** no test, simulation or tiny example. Statements that something is callable come from
  signatures and from the tests that call it.
- **Inferred:** the verdicts, the estimate, and anything labelled so.

## 1. Verdicts

"Raw / exec" is total lines / executable lines. "Not needed" means not needed for this one claim.

### Packages

| Package | Raw / exec | Verdict | Evidence and what else it serves |
|---|---|---|---|
| `Warehouse/kernel` | 896 / 274 | **needed** | One price expression for pick, put and unload (`cost_model.py:103`), crew clocks (`crew_clock.py:80`), the day (`timeline.py:129`). |
| `Warehouse/operations` | 313 / 99 | **needed** | `put_cost` (`putaway.py:98`). |
| `Warehouse/layout` | 870 / 558 | **needed but oversized** | Bins, units and fit rules. The size tiers, forward-pick bins and three unit classes serve realistic catalogues and the fulfillment channel. |
| `Warehouse/catalog` | 1,070 / 605 | **needed but oversized** | `Order`, `Demand` are needed. `Affinity_Store.py` serves co-purchase placement and the correlated batch sampler. |
| `Warehouse/picking` | 1,714 / 972 | **needed but oversized** | One pick loop is needed, two exist (`Pick.py:453`, `fast_pick.py:59`); one sampler is needed, three exist (`Workload_Builder.py:340`). The extras are the reference loop and past result eras. |
| `Warehouse/inventory` | 5,335 / 2,357 | **needed but oversized** | Holds stock, reorders and the put-away drain; also zoning, sizing and the optimal-layout solver. |
| `Warehouse/placement` | 2,857 / 1,728 | **needed but oversized** | The claim needs two or three put-away rules; the grid offers 17 (`strategies.py:320-339`). The rest are the original placement study. |
| `Warehouse/generation` | 3,487 / 2,368 | **not needed** | Generates, plots and stores catalogues for every campaign. A ratio-declared warehouse needs a short generator. |
| `Inbound` | 4,658 / 1,929 | **needed but oversized** | The yard, doors, unloading and the choice of what to unload. The two-channel parts serve the coupled site dock. |
| `Optimization/simdriver` | 7,182 / 3,748 | **needed but oversized** | The only production batch loop. The rest serves sweeps, resume, process pools and sizing. |
| `Optimization/simconfig` | 4,262 / 2,276 | **needed but oversized** | Closed forms for travel, crews, fill and coverage. The claim needs predicted hours and crew sizing. |
| `Optimization/metrics` | 1,338 / 642 | **needed but oversized** | Per-task time is needed. Aisle metrics, lift scores and the bin log serve the viewer and replay. |
| `Optimization/config` | 3,127 / 1,313 | **needed but oversized** | 67 command-line flags on `run_simulation.py`; the claim needs a handful of parameters. |
| `Optimization/persistence` | 4,560 / 3,103 | **not needed** | Full event history for replay, viewer and re-analysis. The claim needs hours per department per day. |
| `Optimization/runschema` | 2,961 / 1,739 | **not needed** | Finds files across run-tree versions; serves the archive. |
| `Optimization/Performance_Evaluations` | 12,912 / 7,242 | **not needed** | Figures, tables and statistics for the site. The hours sum is small and worth copying (`common/frames.py:403`). |
| `Optimization/gpu` | 555 / 383 | **not needed** | Dormant by decision; its README says it has no consumer. |
| `Optimization/*.py` entry points | 4,741 / 3,016 | **not needed** | Sweeps, what-if comparisons, channel rollup, the two-phase funnel. |
| `Schema` | 2,683 / 1,351 | **not needed** | Database versions, so old runs stay readable. |
| `Diagnostics` | 2,882 / 1,493 | **not needed** | Audits and replay of finished runs. |
| `Visualization` | 3,341 / 1,977 | **not needed** | The run viewer. |
| `scripts`, `docs` Python | 3,008 / 1,871 | **not needed** | Archiving, publishing and the site. |
| `context` | 3,287 / 2,310 | **not needed** | Architecture docs, guards and memory. |

### Modules over 500 raw lines

| Module | Raw / exec | Verdict | Evidence or what it serves instead |
|---|---|---|---|
| `Optimization/persistence/Picking_Data.py` | 3,195 / 2,040 | not needed | Table definitions, writers and readers for the run databases (`:180-988`). |
| `Optimization/simdriver/strategy_runner.py` | 2,925 / 1,437 | needed but oversized | Holds the loop order the claim needs (`:2898-2909`), amid logging, checkpoints and rows. |
| `Warehouse/placement/Assignment_Functions.py` | 2,718 / 1,656 | needed but oversized | About 590 exec lines are older whole-wave versions, builders and load-based rules that the strategy grid does not import (`strategies.py:20-41`); tests use most of them as oracles. |
| `Warehouse/inventory/Inventory_Management.py` | 2,286 / 996 | needed but oversized | Drain (`:1521`), put cost (`:1475`); also zoning (`:777`) and affinity state (`:502`). |
| `Warehouse/generation/generate_inventory.py` | 1,549 / 1,014 | not needed | Catalogue generation, storage and plots. |
| `Optimization/simconfig/equilibrium.py` | 1,453 / 761 | not needed | Checks that a finished calibrated run was in balance. |
| `Optimization/simdriver/workunits.py` | 1,405 / 721 | not needed | Plans jobs, resume and channels for sweeps. |
| `Optimization/run_simulation.py` | 1,323 / 880 | not needed | Command line and run set-up; `main` is 867 raw lines (`:453`). |
| `Diagnostics/receiving_report.py` | 1,246 / 494 | not needed | Reconciles recorded receiving against the run. |
| `Visualization/readers/base.py` | 1,150 / 755 | not needed | Viewer queries. |
| `Inbound/receiving.py` | 1,128 / 475 | needed but oversized | The standing-dock drain (`:645`), generalised to several channels. |
| `Optimization/config/sim_config.py` | 1,124 / 486 | not needed | Turns settings and flags into one nested dict. |
| `Optimization/simdriver/era_coverage.py` | 1,094 / 611 | not needed | Solves stock, floor and bins together. Ratios may replace it; ticket 05 decides. |
| `Inbound/gain.py` | 1,069 / 542 | needed but oversized | The closest thing to the claim's decision (`:927`). Also holds three pricing adapters and a two-channel provider. |
| `docs/macros.py` | 1,001 / 646 | not needed | Site page macros. |
| `Warehouse/inventory/inventory_reorder.py` | 893 / 350 | **needed** | Reorder position, order-up-to and phase order (`:555`, `:836`). |
| `Optimization/simconfig/staffing.py` | 891 / 428 | needed but oversized | Crew size from load (`:650`), expected reorders (`:587`). |
| `Performance_Evaluations/core/quantities.py` | 840 / 448 | not needed | Metric registry for figures; its definitions are worth reading. |
| `context/arch/extract.py`, `render_html.py` | 831 / 607, 612 / 484 | not needed | Generated architecture docs. |
| `Warehouse/generation/generate_affinity.py` | 818 / 543 | not needed | Co-purchase data. |
| `Optimization/runschema/preflight.py` | 763 / 490 | not needed | Detects a moved output tree. |
| `Optimization/metrics/Simulation_Analytics.py` | 763 / 418 | needed but oversized | Batch and task time (`:239`, `:318`). |
| `Warehouse/inventory/inventory_planning.py` | 754 / 403 | not needed | Sizes a warehouse from stock levels. Same caveat as `era_coverage.py`. |
| `Visualization/precompute.py` | 752 / 503 | not needed | Viewer cache. |
| `Performance_Evaluations/core/requests.py`, `core/context.py` | 748 / 358, 745 / 377 | not needed | Data requests for figures. |
| `Optimization/run_analysis.py` | 741 / 440 | not needed | Draws the figures for a cell. |
| `Performance_Evaluations/common/chartkit.py` | 725 / 380 | not needed | Chart layout. |
| `Warehouse/picking/Workload_Builder.py` | 714 / 383 | needed but oversized | Tasks (`:514`) and drain order (`:432`); three samplers. |
| `docs/experiments/ingest.py` | 702 / 391 | not needed | Copies results to the site. |
| `scripts/archive_cells.py` | 674 / 470 | not needed | Moves finished cells to bulk storage. |
| `Warehouse/picking/Pick.py` | 652 / 365 | needed but oversized | `PickConfig` and the readable reference loop. |
| `Performance_Evaluations/common/frames.py` | 627 / 314 | not needed | Except `_wdf` (`:403`), which defines hours by department. |
| `Optimization/runschema/schema.py` | 617 / 426 | not needed | Run-tree declaration. |
| `Optimization/simconfig/fragmentation.py` | 617 / 370 | not needed | Predicts partly filled bins, for sizing. |
| `Optimization/persistence/sim_semantics.py` | 616 / 586 | not needed | Column descriptions. |
| `Optimization/run_whatif_labor.py` | 614 / 429 | not needed | Labour across cells; pick time only (its header). |
| `Optimization/simconfig/coverage.py` | 611 / 310 | needed but oversized | Closed-form fill rate (`:437`): the only existing maths of pick availability. |
| `Optimization/config/whatif_config.py` | 595 / 204 | not needed | Campaign definitions. |
| `Diagnostics/replay_run.py` | 576 / 308 | not needed | Exports a run to a dashboard. |
| `Warehouse/generation/generate_profile_suite.py` | 568 / 438 | not needed | Batch catalogue generation. |
| `Inbound/transit.py` | 562 / 242 | **needed** | Trailers in transit and the standing yard (`:307`). |
| `Optimization/run_restock_selection.py` | 540 / 298 | not needed | Phase-one ranking for the inbound funnel. |

`Optimization/simconfig/expected_travel.py` is under the bar at 308 exec lines but is **needed**: it
predicts pick hours in closed form, which the "no run without a predicted effect" rule depends on.

## 2. Assumptions that shape everything downstream

| # | Assumption | Where | What it costs | What breaks without it |
|---|---|---|---|---|
| 1 | **One process per policy arm**, spawned fresh for each job | `supervisor.py:100` | Every argument must be picklable and every parent setting re-sent. The loop has no in-process entry point that skips databases and logging. | Parallel sweeps and memory release. A small core can run arms in one process. |
| 2 | **The database is the result**: one SQLite file per arm, written at checkpoints | `Picking_Data.py:180-988`; `strategy_runner.py:2562` | 3,103 exec lines of persistence, rows built throughout the loop, about 500 GB a sweep (project instructions; not measured here). | Resume, viewer, replay and re-analysis without re-simulating. |
| 3 | **The run tree is a versioned contract**, with matching contracts for databases and catalogues | `runschema/schema.py:63`, `:78`; `Schema/` | About 3,100 exec lines plus committed shapes and drift tests. A new column goes through a pipeline. | Reading archived runs. A core that writes one flat results file needs none of it. |
| 4 | **Global mutable config with several seams** | `settings.py`, `sim_config.py`, `run_simulation.py:235`, `run_analysis.py:462`, `workunits.py:470` | Five edits per new knob; missing the worker payload silently restores the default (memory `config-knob-has-five-seams`). | What-if cells, which rewrite config (`cells.py:190`), and resume. An explicit parameter object replaces it. |
| 5 | **The batch is the unit of time**: all replenishment, then all picking | `strategy_runner.py:2898-2909`; phase order `inventory_reorder.py:836` | Put-away and picking never overlap, so waiting on a shelf within a day cannot appear. Bins emptied by picking return next batch. | Every recorded number. For the claim it is a modelling choice to make on purpose. |
| 6 | **Work is priced per aisle visit**: no travel between aisles or puts, none at the dock | `expected_travel.py:16-23`; `Inbound/unload.py:8-20` | Little coupling between departments through distance, so global-versus-local gaps may be understated (inferred). | The closed forms, which match these rules exactly. |
| 7 | **A missed pick is carried, not lost** | `strategy_runner.py:2192-2197`, `:2429` | A stock-out costs labour only as an extra visit, sometimes none if it merges with the next day's line (inferred). Availability therefore needs its own measure or price. | Crew sizing on demanded units. |
| 8 | **Channels are separate leaves**, each with its own manager, clock and file; coupling is added above | `workunits.py:1193`; `Inbound/receiving.py:116`; `putaway_pool.py:72` | Coordinators, owner routing, site views and a second path through the runner. | Independent channel sweeps, old result layouts. One warehouse with a zone attribute is simpler. |
| 9 | **Byte-identity when a feature is off** | Project instructions, section 2; `Tests/unit/*equivalence*.py` | Old paths stay as oracles: two pick loops, three samplers, whole-wave placement. 95 lines of production code mention it (text count). | Comparability with archived runs. A new core has no archive, so it needs only determinism. |
| 10 | **Hidden global state**: class-level id counters and the shared random generator | `Aisle_Storage.py:10`, `Order.py:57`, `inventory_common.py:471`, `strategy_runner.py:1344-1361` | Two warehouses in one process interfere unless the caller resets both. | Archived seeds. A core should pass its generator in. |

## 3. Where the engine and the harness are entangled

**Imports are clean in one direction.** No file in `Warehouse/` or `Inbound/` imports
`Optimization` (text search). `Warehouse/catalog` and `Warehouse/generation` do import `Schema`
(`Affinity_Store.py:14-16`), and the inventory manager imports the affinity store, so importing the
engine loads four `Schema` modules. Importing `strategy_runner` loads 86 project modules plus pandas
and matplotlib; importing `Inbound.receiving` loads 27 and neither library.

**The entanglement is in assembly and state:**

1. **The working system exists only inside the runner.** `_build_leaf` (`strategy_runner.py:1050`)
   is 1,773 raw / 854 exec lines. It does logging, loading, sampling, building, stocking, crews,
   dock wiring, scoring, databases, the loop and the summary.
2. **The loop is a closure over that function.** `_step` (`:2013`, 626 raw lines) rebinds 51
   distinct outer names through `nonlocal` (`:2017-2026`). Clocks and carried demand sit beside wall
   timers and row buffers, so the loop cannot be called or tested alone.
3. **Collaborators are attached to the manager after construction.** It starts with empty slots
   (`Inventory_Management.py:273`, `:289`, `:310`, `:317`) that the runner fills
   (`strategy_runner.py:1543`, `:1591-1594`, `:1627`, `:1655`, `:1685`). Order matters: stocking
   must happen before the dock is attached (`calltree_scenarios.py`, comment in `build_assets`).
4. **The unload rule needs a harness-built bundle.** `_gain_bundle_for` (`strategy_runner.py:205`)
   passes engine functions and live aisle dictionaries into `Inbound`, because the import rules
   forbid a direct call. It supports 5 of the 17 placement rules and raises on the others.
5. **Placement builders are harness code that reads private engine state.** `strategies.py` binds
   `mgr._aisle_sku_sets`, `_aisle_idx_sets` and `_aisle_demand_sum` 16 times each into closures.
   Those dictionaries must be cleared in place, never replaced.
6. **The recorder replaces engine methods at run time** (`bin_recorder.py:112-114`, `:190-192`).
   Bin history and the conservation check depend on that patch.
7. **`Inbound` calls private manager methods without importing them**: `leaf._tick_batch`,
   `_fire_reorders`, `_release_arrivals` (`receiving.py:944-955`), and `mgr._index`
   (`space.py:238-249`). The import rules pass; the coupling remains.
8. **Domain maths lives in the harness.** Expected travel, crew sizing and fill rate are in
   `Optimization/simconfig/`, in three modules that describe themselves as pure.
   Importing any of them also runs the pick-config registry (`simconfig/__init__.py:16`).

**Large functions doing several jobs, besides `_build_leaf`:** `run_simulation.main` (867 raw
lines), `build_shared_assets` (372, `sim_assets.py:65`), `plan_warehouse` (355,
`inventory_planning.py:340`), `_prepare_channel_run` (341, `workunits.py:206`) and
`SiteReceiving.receive` (256, `receiving.py:645`).

## 4. Candidate answer keys

**No existing test or function I found returns unload, put-away and pick hours together for an
in-memory warehouse.** The three-department sum is built from database rows (`frames.py:403`) and
checked end to end through databases (`Tests/e2e/test_production_hours_e2e.py`).

| Candidate | Gives | Standalone difficulty |
|---|---|---|
| `put_cost`, `unload_cost`, `per_pick` (`putaway.py:98`, `unload.py:100`, `cost_model.py:103`) | Seconds for one action | **Easy**: plain numbers in. Exact checks in `test_putaway_timing.py:42` and `test_per_item_charge.py`. |
| `DeferredPickSimulation` on hand-built tasks (`Tests/unit/test_pick_stream_lockstep.py`) | Pick time per task, from two loops | **Easy**: no database or manager. Travel split in `test_travel_decomposition.py`. |
| `expected_travel` (`:270`, `:415`) with `test_expected_travel.py` | Closed-form pick hours | **Easy to moderate**: needs orders and a geometry; the test builds both by hand. |
| `Tests/unit/test_standing_yard.py:64-131`, `test_site_receiving.py:329-358` | Yard, doors and unload seconds on a two-aisle warehouse | **Moderate**: small helpers, but they skip put-away and picking. |
| `test_gain_plan.py:460-510`, `:703` | Unload order against a naive re-solve, and one real drain | **Moderate**: the first uses stub bins; the second needs `_gain_bundle_for`. |
| `Tests/integration/test_receiving_phase.py:42` | Receiving seconds in a stocked warehouse | **Moderate**: built on the next row. |
| **`calltree_scenarios.build_assets` and `run_meso` (`:177`, `:304`)** | The whole loop in memory: stock, reorder, receive, put away, pick | **Best starting point.** 139 exec lines together, optional receiving and put-away crews. |
| `Tests/e2e/test_standing_yard_e2e.py:103-121` | One arm through production code, on a generated 250-SKU catalogue | **Hard**: run tree, databases and patched config. The final arbiter. |

**What `run_meso` lacks:** it returns wall-clock timings, not simulated hours; it has no standing
yard or unload rule; it drops unmet demand instead of carrying it; and it builds `BatchConfig`
without naming a sampler, so it uses `v1`, not production's `v3` (`Workload_Builder.py:74`,
`settings.py:74`). The hours themselves are reachable: `mgr.receiving_seconds`
(`Inventory_Management.py:1254`), `mgr.putaway_seconds`, and task durations from
`extract_task_stats`.

**Suggested key, in order:** (1) the price functions, number for number; (2) one pick task; (3) one
dock drain; (4) a `run_meso`-style driver with yard, carry and hours; (5) one end-to-end arm.
Compare policies on one fixed demand script, because the two samplers will not draw alike.

**A caution:** agreement shows the core copies the old rules, not that the rules are right. Several
past defects were shared by both pick loops (memory `pickers-over-picked-until-planned`). Keep
hand-computed cases as an independent check.

## 5. Smallest core: an estimate

**About 1,500 executable lines, range 1,150 to 1,800. This is an estimate, not a measurement.** I
judged each part's size against the executable lines that do the same job today.

| Part | Today, exec lines | Core estimate |
|---|---:|---:|
| Prices for unload, put and pick | 164 | 80-110 |
| Bins, units and packing | 619 | 120-200 |
| SKUs, demand and daily order lines | ~380 | 100-160 |
| Stock position, reorder and arrivals | ~600 | 150-220 |
| Yard, doors and receiving crew | ~1,000 | 150-250 |
| Unload rules: joint, plus a local one per department | 542 | 120-200 |
| Put-away queue, crew and two or three rules | ~600 | 100-160 |
| Pick tasks, walk and unmet demand | ~480 | 120-180 |
| Day loop, carry, conservation check, hours by department | ~250 | 120-180 |
| Parameters, repeated seeds and one results file | n/a | 80-150 |
| **Total** | | **1,140-1,810** |

"~" marks a sum of selected functions; the parts overlap slightly.

**It includes** one site, one process, fixed seeds and flat output. **It excludes** tests, the
closed-form predictions (perhaps 300 to 600 more, by comparison with `expected_travel.py` and
`staffing.py`), figures, affinity, zoning, resume and a second channel (perhaps 100 to 200 more).

**Cross-check.** Keeping today's code and dropping only what the claim does not touch leaves about
5,500 exec lines: `Warehouse/` without `generation/`, plus `Inbound/`, is 8,524, less affinity,
zoning, sizing, the optimal-layout solver, spare samplers and loops, most placement rules and the
two-channel code. So the realistic choice is roughly 1,500 new lines against roughly 5,500 kept
lines plus a new driver, **not** 1,500 against 38,800.

**Where it is most likely wrong:** the yard and the unload rule. Their present size comes from edge
cases such as split shipments, trailers left part-unloaded overnight and unload order within a day.
If those matter to the claim, expect the top of the range or above.

## 6. Strongest argument against the lean

**The engine is already separate, and its small rules were expensive to learn.** It has no import
from the harness, `run_meso` already drives most of it in memory, and hundreds of tests cover its
details. The real tangle is one function in the harness. Lifting the loop out of `_build_leaf` may
cost less than a new core plus the work of making the two agree, and would keep every idea live,
which the user has asked for.

I still lean to the new core because the claim needs a different objective, a different way to
declare the warehouse and perhaps a different clock (section 2, rows 5 to 7), and each of those
changes cuts across the engine's byte-identity discipline. That is a judgement. The thin slice
should settle it.

## 7. Not determined

- Whether the joint rule beats local rules by a detectable amount, or by how much a stock-out raises
  labour hours. Tickets 06 and 08.
- Whether `run_meso` passes today with receiving on. Not run.
- How long a new core takes to agree with the engine.
- Which edge cases in the yard change the answer, and which only change a record.
