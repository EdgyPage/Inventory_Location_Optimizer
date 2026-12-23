# Essential-code audit

Findings for [Audit what code is essential](../issues/02-audit-what-code-is-essential.md), read at
commit `9c0bb4f8` on 2026-12-22. Input to
[Decide rebuild or refactor](../issues/09-decide-rebuild-or-refactor.md). Nothing here retires anything.
The first version read `c1683caa`, 361 commits earlier.

## Answer

**The claim needs the cost model, the stock state, the reorder loop, the yard and dock, an unload
rule, a put-away rule and the pick walk. All of that is in `Warehouse/` and `Inbound/`.** From
`Optimization/` it needs the batch loop, the closed forms for travel and load, and a sum of hours by
department.

**The code still does not test the claim.** Three gaps matter more than its size:

- The unload rule scores put-away travel plus expected pick time (`Inbound/gain.py:396`). It has no
  term for an empty shelf, receiving time or put-away handling.
- Nothing puts availability first, and nothing turns goods left in the yard into hours (section 2).
- Total hours barely depend on unloading order once everything is unloaded. The repo's own ranking
  tool dropped total site labour for this reason, after ten unload policies tied exactly
  (`Optimization/run_unload_ranking.py:16-23`).

**The lean has changed: extend the existing in-memory driver first, and write a new core only if that
fails.** The driver needs about 200 to 320 more executable lines (estimate). A new core needs about
1,400 (estimate; range 1,100 to 1,750), and needs the driver as its answer key anyway.

**What would change the lean back, towards a new core:**

- crew-free hours and a dock limit cannot be added without disturbing the engine's byte-identity rule;
- the driver's hours by department fail hand-computed cases;
- the spec wants a second, independent implementation as the evidence, or a warehouse the engine's
  planner cannot build from ratios.

### What changed since the first version

- **The in-memory driver now has a yard, doors, unload rules and the production sampler**
  (`Tests/calltree/calltree_scenarios.py:193`, `:421`). This is the main reason the lean moved.
- **`_build_leaf` was split.** Construction moved to `_build_arm`; the 51 rebound outer names are gone.
  The two functions together are longer than the old one.
- **A closed-form layer exists.** It can price all three departments without a crew, but not for a given
  unload policy (section 3).
- **The objective is settled**, which adds two requirements the code lacks: availability ahead of hours,
  and a charge for unfinished work.
- **The engine grew:** `Warehouse/` without `generation/`, plus `Inbound/`, went from 8,524 to 10,908
  executable lines. Much of the growth is speed work and the closed-form kernel.
- **Placement rules went from 17 to 18, and the unload rule now supports 8 of them, not 5**
  (`Optimization/config/strategies.py:363`, `:429`).
- **A config knob is now one record plus one flag**, not five or six edits (`sim_config.py:431`, `:445`).

### How this was checked

- **Verified by reading code:** every `path:line` below, unless marked inferred.
- **Verified by running:** line counts (a tokenizer script: lines holding code, without comments,
  blanks or docstrings) and import closures (importing modules under Python 3.11).
- **Not run:** no test, simulation or example. Statements that something is callable come from
  signatures and from the tests that call it.
- **Taken from the repo's own notes, not re-measured:** anything marked "recorded".
- **Inferred:** the verdicts, the estimates, and anything labelled so.

## 1. Verdicts

"Raw / exec" is total lines / executable lines. "Not needed" means not needed for this one claim.

### Packages

| Package | Raw / exec | Verdict | Evidence and what else it serves |
|---|---|---|---|
| `Warehouse/kernel` | 1,853 / 850 | **needed but oversized** | One price expression (`cost_model.py:103`), crew clocks (`crew_clock.py:80`), the day (`timeline.py:158`). 552 lines are the equation kernel, much of it rendering. |
| `Warehouse/operations` | 362 / 114 | **needed** | `put_cost` (`putaway.py:159`), `put_seconds_at` (`:112`). |
| `Warehouse/layout` | 870 / 558 | **needed but oversized** | Bins, units and fit rules. Size tiers and forward-pick bins serve realistic catalogues and fulfillment. |
| `Warehouse/catalog` | 1,027 / 576 | **needed but oversized** | `Order`, `Demand` are needed. `Affinity_Store.py` (235 exec) serves co-purchase placement and the correlated sampler. |
| `Warehouse/picking` | 1,727 / 980 | **needed but oversized** | One pick loop is needed, two exist (`Pick.py:466`, `fast_pick.py:59`); one sampler is needed, three exist. |
| `Warehouse/inventory` | 6,294 / 2,643 | **needed but oversized** | Stock, reorders and the put-away drain; also zoning, sizing and the optimal-layout solver. |
| `Warehouse/placement` | 4,459 / 2,384 | **needed but oversized** | Two or three put-away rules are needed; the grid offers 18. |
| `Warehouse/generation` | 3,471 / 2,332 | **not needed** | Generates, plots and stores catalogues. |
| `Inbound` | 6,583 / 2,801 | **needed but oversized** | Yard, doors, unloading and the choice of what to unload. The rest is two-channel routing and speed. |
| `Optimization/simdriver` | 10,615 / 5,093 | **needed but oversized** | The production loop. The rest serves sweeps, resume, process pools and sizing. |
| `Optimization/simconfig` | 5,507 / 2,976 | **needed but oversized** | Closed forms for travel, load, fill and coverage; crew sizing is no longer needed. |
| `Optimization/metrics` | 1,338 / 638 | **needed but oversized** | Per-task time is needed. The rest serves the viewer and replay. |
| `Optimization/config` | 4,439 / 1,832 | **needed but oversized** | The placement registry is used; the claim needs a handful of parameters. |
| `Optimization/persistence` | 5,184 / 3,262 | **not needed** | Full event history for replay, viewer and re-analysis. |
| `Optimization/runschema` | 3,176 / 1,790 | **not needed** | Finds files across run-tree versions. |
| `Optimization/Performance_Evaluations` | 13,942 / 7,869 | **not needed** | Figures, tables and statistics. The hours sum is worth copying (`common/frames.py:416`). |
| `Optimization/gpu` | 555 / 383 | **not needed** | Dormant by decision. |
| `Optimization/*.py` entry points | 6,371 / 4,031 | **not needed** | Sweeps, comparisons, the campaign funnel. |
| `Schema` | 3,173 / 1,522 | **not needed** | Database versions, so old runs stay readable. |
| `Diagnostics` | 2,895 / 1,498 | **not needed** | Audits and replay of finished runs. |
| `Visualization` | 3,478 / 2,017 | **not needed** | The run viewer. |
| `scripts`, `docs` Python | 3,357 / 2,064 | **not needed** | Archiving, publishing and the site. |
| `context` | 3,287 / 2,310 | **not needed** | Architecture docs, guards and memory. |

### Modules over 500 raw lines

| Module | Raw / exec | Verdict | Evidence or what it serves instead |
|---|---|---|---|
| `Optimization/simdriver/strategy_runner.py` | 3,941 / 1,853 | needed but oversized | Holds the loop order (`:3868`, `:3875`, `:3894`), amid logging, checkpoints and rows. |
| `Warehouse/placement/Assignment_Functions.py` | 3,467 / 1,864 | needed but oversized | At least 172 exec lines are whole-wave builders no production file names (text search); most of the rest is rules the claim will not compare. |
| `Optimization/persistence/Picking_Data.py` | 3,362 / 1,999 | not needed | Tables, writers and readers for run databases. |
| `Warehouse/inventory/Inventory_Management.py` | 2,315 / 949 | needed but oversized | Put-away drain (`:1482`), put cost (`:1436`); also affinity state (`:545`). |
| `Optimization/simdriver/workunits.py` | 1,579 / 808 | not needed | Plans jobs and resume. Its staffing derivation (`:1020`) shows how to price the three loads. |
| `Warehouse/generation/generate_inventory.py` | 1,574 / 1,016 | not needed | Catalogue generation, storage and plots. |
| `Inbound/gain.py` | 1,508 / 756 | needed but oversized | The closest thing to the claim's decision (`:987`). Three pricing adapters and four policies. |
| `Optimization/run_simulation.py` | 1,463 / 947 | not needed | Command line and run set-up. |
| `Optimization/simconfig/equilibrium.py` | 1,453 / 761 | not needed | Checks that a calibrated run was in balance. |
| `Optimization/config/sim_config.py` | 1,401 / 607 | not needed | Turns settings and flags into one nested dict. |
| `Inbound/receiving.py` | 1,391 / 620 | needed but oversized | The standing-dock drain (`:671`), generalised to several channels and three unload modes. |
| `Optimization/config/whatif_config.py` | 1,386 / 519 | not needed | Campaign definitions. |
| `Optimization/run_unload_ranking.py` (new) | 1,260 / 834 | not needed | Ranks finished campaign runs. Its header is required reading for ticket 06. |
| `Diagnostics/receiving_report.py` | 1,246 / 494 | not needed | Reconciles recorded receiving. |
| `Optimization/simdriver/era_coverage.py` | 1,102 / 614 | not needed | Solves stock, floor and bins together. Ratios may replace it. |
| `docs/macros.py` | 1,077 / 700 | not needed | Site page macros. |
| `Optimization/simconfig/staffing.py` | 1,060 / 514 | needed but oversized | Expected put-away and unload seconds (`:589`). Crew sizing (`:652`) is no longer needed. |
| `Performance_Evaluations/core/quantities.py` | 909 / 490 | not needed | Metric registry; its definitions are worth reading. |
| `Visualization/readers/base.py` | 903 / 577 | not needed | Viewer queries. |
| `Optimization/run_analysis.py` | 877 / 501 | not needed | Draws the figures for a cell. |
| `Warehouse/inventory/inventory_reorder.py` | 844 / 297 | **needed** | Reorder position (`:524`) and phase order (`:783`). |
| `Warehouse/kernel/closed_form.py` (new) | 840 / 552 | needed but oversized | Pick, put and unload prices as equations (`:807`, `:818`, `:833`); also LaTeX and graphs. |
| `context/arch/extract.py`, `render_html.py` | 831 / 607, 612 / 484 | not needed | Generated architecture docs. |
| `Warehouse/generation/generate_affinity.py` | 818 / 543 | not needed | Co-purchase data. |
| `docs/experiments/ingest.py` | 808 / 445 | not needed | Copies results to the site. |
| `Optimization/runschema/preflight.py` | 763 / 490 | not needed | Detects a moved output tree. |
| `Optimization/metrics/Simulation_Analytics.py` | 763 / 414 | needed but oversized | Batch and task time (`:239`, `:318`). |
| `Performance_Evaluations/core/context.py`, `core/requests.py` | 763 / 375, 739 / 345 | not needed | Data requests for figures. |
| `Warehouse/inventory/inventory_planning.py` | 762 / 404 | not needed | Sizes a warehouse from stock levels. Same caveat as `era_coverage.py`. |
| `Visualization/precompute.py` | 752 / 503 | not needed | Viewer cache. |
| `Warehouse/placement/frozen_tier.py` (new) | 737 / 407 | not needed | Makes the unload rule fast at full scale. |
| `Performance_Evaluations/common/chartkit.py` | 725 / 380 | not needed | Chart layout. |
| `Warehouse/picking/Workload_Builder.py` | 714 / 383 | needed but oversized | Tasks (`:514`) and drain order (`:432`); three samplers. |
| `scripts/archive_cells.py` | 672 / 453 | not needed | Moves finished cells to bulk storage. |
| `Optimization/runschema/schema.py`, `resolver.py` | 666 / 475, 551 / 242 | not needed | Run-tree declaration and lookup. |
| `Warehouse/picking/Pick.py` | 665 / 373 | needed but oversized | `PickConfig` and the readable reference loop. |
| `Inbound/transit.py` | 654 / 294 | **needed** | Trailers in transit and the standing yard (`:317`). |
| `Optimization/simconfig/coverage.py` | 644 / 333 | needed but oversized | Closed-form fill rate (`:470`): the only existing maths of pick availability. |
| `Performance_Evaluations/common/frames.py` | 640 / 317 | not needed | Except `_wdf` (`:416`), which defines hours by department. |
| `Optimization/run_whatif_labor.py` | 634 / 440 | not needed | Labour across cells; pick time only (its header). |
| `Optimization/persistence/sim_semantics.py` | 633 / 603 | not needed | Column descriptions. |
| `Optimization/simconfig/fragmentation.py` | 617 / 370 | not needed | Predicts partly filled bins, for sizing. |
| `Optimization/simdriver/workpool.py` (new) | 612 / 341 | not needed | One process pool for every cell of a sweep. |
| `Optimization/run_restock_selection.py` | 584 / 328 | not needed | Phase-one ranking for the inbound funnel. |
| `Diagnostics/replay_run.py` | 576 / 308 | not needed | Exports a run to a dashboard. |
| `Warehouse/generation/generate_profile_suite.py` | 547 / 419 | not needed | Batch catalogue generation. |
| `Optimization/config/settings.py` | 544 / 98 | not needed | Defaults. |
| `Optimization/config/strategies.py` | 541 / 290 | needed but oversized | The placement registry (`:363`). |
| `Optimization/simconfig/expected_travel.py` | 519 / 318 | **needed** | Predicts pick hours over any placement (`:435`). |
| `Warehouse/inventory/aisle_ledger.py` (new) | 513 / 200 | needed but oversized | Aisle totals, used by rules that balance aisles. |
| `Inbound/gain_cow.py` (new) | 504 / 188 | not needed | Copy-on-write views, for speed. |

## 2. The settled objective against the code

From the Answer in [Define the whole-operation objective](../issues/03-define-the-whole-operation-objective.md).

| Point | Supported now | Missing |
|---|---|---|
| **Availability first** | Misses are recorded by cause (`strategy_runner.py:3311-3313`) and reported as `missed_share` (`quantities.py:453`). Expected first-pass fill is closed form (`coverage.py:470`). | The unload rule ignores it: it "was weighed against it and lost" (`quantities.py:433`). No tool ranks on it first; the unload ranking only refuses to name winners when too much demand has no stock. `missed_share` counts a unit again each day it is re-offered (`throughput/missed.py:19`), so "on the shelf the day ordered" needs the once-only count in `equilibrium.py:506`. |
| **Fewest necessary hours, by department** | Hours are sums of per-item durations, not crew time: `Inbound/dock.py:226`, `Inventory_Management.py:1215`, `:1393`. Idle time is not in them. | Nothing in the engine or in `run_meso` returns the three together. |
| **No crew declared** | Partly. With no deadline, crew size changes when work finishes, not its seconds (inferred from the greedy clock, `crew_clock.py:80`). | A crew object is mandatory: see below. |
| **A daily dock limit** | Partly. `check_reorders(recv_deadline=...)` caps each day's unloading in seconds (`inventory_reorder.py:783`). | No limit in packs, pallets or trailers. `doors` limits how many are open at once, not how much per day: with no deadline the drain refills doors until the yard is empty (`receiving.py:1339`). |
| **Put away before the next day's picking** | The order holds: receive, put away, then pick (`inventory_reorder.py:831-840`). | A unit with no bin that fits stays queued. |
| **Unfinished work charged** | It is counted: standing trailers (`transit.py:609`), pieces not yet handed over (`:632`), daily standing work (`strategy_runner.py:1681`). | **No code turns it into hours.** Section 2.2. |

### 2.1 Can it run with no crew clock and a dock limit alone?

**Not as built, but a stand-in exists.** Four places refuse or go silent without a crew:

- a clock list below one worker raises (`crew_clock.py:49`), and so does a put crew (`Inventory_Management.py:1149`);
- a standing yard with no receiving crew is refused (`sim_config.py:1081`);
- with no dock object, receiving returns at once (`inventory_reorder.py:588`), so unload hours read
  zero rather than being measured;
- the production era sizes all crews, and the worker refuses any other size (`strategy_runner.py:866`).

**The stand-in:** one receiver, a `recv_deadline` as the day's dock limit in seconds, and no deadline
for put-away or picking. The crew is then only a counter. The last unload may run past the limit once.
`Tests/unit/test_gain_cow_equivalence.py:61` already runs four batches this way, with two receivers.
Because unload seconds are fixed per pack, a limit in seconds is the same for every policy.

### 2.2 Does anything charge goods left in the yard at the end?

**No.** Four things come close:

- standing trailers are written with an empty finish time, for the carrier's detention fee
  (`transit.py:609`);
- yard days past a free threshold break ties in the unload ranking (`run_unload_ranking.py:142`);
- planned demand with no stock is priced at the average line (`run_unload_ranking.py:259`). This covers
  picking only, and only as a score;
- the prices needed for a charge exist: `Dock.unload_seconds`, `put_site_pricer`
  (`expected_travel.py:490`) and `expected_pick` (`:435`).

Combining them is perhaps 50 to 80 executable lines (estimate).

## 3. The closed-form layer

**It can give one predicted unload + put-away + pick total today, with no crew. It cannot give a
different total for each unload policy.**

| Leg | Function | Varies with | Needs a crew? |
|---|---|---|---|
| Unload | `implied_reorders` (`staffing.py:589`) | Demand and lot sizes only; exact per pack | No |
| Put-away | same, with `put_site_pricer` (`expected_travel.py:490`) | The destination: average of a bin class, or the SKU's current bins | No |
| Pick | `expected_pick` (`expected_travel.py:435`; both drain orders in `models/pick.py:57`) | Any bin map supplied | No |
| Availability | `fill_rate` (`coverage.py:470`) | Stock levels and lead time | No, but it assumes no wait in the yard |

`staffing.derive` already holds all three loads per day (`staffing.py:773`, `:823`, `:833`), though no
code sums them, and it sizes crews on the way. It prices one average placement per channel
(`workunits.py:1131`), not a policy.

**What is missing is the step from an unload policy to a placement.** Give the layer a bin map and it
prices it; no formula says which bin map a policy produces. `models/churn.py` bounds the effect instead:

- `section_phi` (`:90`): the share of picks an inbound decision can reach at all;
- `rearrangement` (`:211`): the lowest and highest pick cost that any order of the same packs into the
  same bins can give;
- `frontier_shares` (`:128`): how long a ranked rule keeps finding good bins.

These are the right start for [Derive the predicted effect](../issues/06-derive-the-predicted-effect.md).

**Parts that assume a staffed crew or a shift:** the crew equations in `models/inbound.py:76-86`; the
site gate and door load in `models/dock.py`; `yard_wait` (`:80`); the busiest-aisle ceiling
(`overflow`, `:100`); and `solve_n` (`expected_travel.py:466`), which finds the demand that fills a
crew. **Crew-free:** `levels`, `reorders`, `pick`, `churn`, and pallets and trailers in `inbound`.

`Performance_Evaluations/closed_form/` compares predictions with a finished run for stock levels, the
fresh-stock share and the dock (`evaluation.py:9-22`). It does not predict or check hours.

Equations that mirror a simulator function are held equal to it by
`Tests/unit/test_closed_form.py:193` (not run here).

## 4. Hours for three departments in memory

**No function returns them, but every number is now reachable in one in-memory loop.**
`run_meso` builds the stock and runs reorder, receive, put away and pick, with optional yard, doors,
trailer leads and unload rule. It returns wall-clock timings (`calltree_scenarios.py:421`), and:

- unload seconds are at `mgr.receiving_seconds` and put-away seconds at `mgr.putaway_seconds`
  (`Inventory_Management.py:1215`, `:1393`);
- pick seconds are in the task rows it computes and discards (`Simulation_Analytics.py:318`).

**What it still lacks:** unmet demand is dropped, not carried; misses are not reported; the clock
advances by picking time, not by days (its own comment says yard fees cannot be read from it); and
there is no charge at the end. `Tests/unit/test_production_hours.py` tests the sum on made-up rows, and
`Tests/e2e/test_production_hours_e2e.py` tests it through databases.

## 5. Assumptions that shape everything downstream

| # | Assumption | Where | What it costs | What breaks without it |
|---|---|---|---|---|
| 1 | **One process per policy arm**, spawned fresh for each job | `supervisor.py:210` | Every argument must be picklable. | Parallel sweeps and memory release. |
| 2 | **The database is the result**, one file per arm | `Picking_Data.py:188`; `checkpoint_buffer.py` | 3,262 exec lines, and rows built throughout the loop. | Resume, viewer, replay, re-analysis. |
| 3 | **The run tree is a versioned contract**, with matching contracts for databases and catalogues | `runschema/schema.py:63`; `Schema/` | About 3,300 exec lines plus drift tests. | Reading archived runs. |
| 4 | **Global mutable config**, now declared once per knob | `sim_config.py:445`; still changed per cell in `cells.py:15` | Less than before; settings still travel through a process-wide dict. | What-if cells and resume. |
| 5 | **The batch is the unit of time**: all replenishment, then all picking | `strategy_runner.py:3868-3894`; `inventory_reorder.py:783` | No waiting on a shelf within a day. | Every recorded number. **It matches the settled objective.** |
| 6 | **Work is priced per aisle visit**: no travel between aisles or puts, none at the dock | `expected_travel.py:16-23`; `unload.py:8-20` | Unload hours cannot depend on order, so a "receiving optimises locally" policy has little of its own to save. | The closed forms, which match these rules. |
| 7 | **A missed pick is carried, not lost** | `strategy_runner.py:3323` | An empty shelf costs no labour; availability needs its own rank. | Ticket 04 decides. |
| 8 | **A crew exists for every department** | `crew_clock.py:49`; `sim_config.py:1081`; `strategy_runner.py:866` | Contradicts the settled objective; needs the stand-in in section 2.1. | Staffing results and shift ledgers. |
| 9 | **Channels are separate leaves**, coupled above | `receiving.py:142`; `putaway_pool.py:72`; `leaf_scope.py:68` | Owner routing, site views and a second path through the runner. | Independent channel sweeps. |
| 10 | **Byte-identity when a feature is off** | Project instructions, section 2 | Old paths stay as oracles; every change must prove it moves nothing. | Comparability with the archive. A new core has none. |

Hidden global state remains too: class-level id counters and the shared random generator
(`Aisle_Storage.py:10`, `Order.py:57`, `inventory_common.py:464`).

## 6. Entanglement, and what the refactors changed

**Imports remain clean in one direction,** with one new exception: two generators import a small
environment helper from `Optimization` (`generate_mixed_profile.py:57`, `generate_profile_suite.py:77`).
No engine module does. `Warehouse/catalog` still imports `Schema` (`Affinity_Store.py:14-16`). Importing
`strategy_runner` now loads 109 project modules (86 before) plus pandas and matplotlib; importing
`Inbound.receiving` loads 32 (27 before) and neither library.

All 24 tickets in `.scratch/architecture-deepening/` are marked resolved. Checked against the code:

| Tangle in the first version | Now |
|---|---|
| Working system exists only inside `_build_leaf` (1,773 raw / 854 exec) | **Partly fixed.** `_build_arm` (`strategy_runner.py:1725`, 894 / 402) constructs; `_build_leaf` (`:2621`, 1,142 / 467) steps. Construction still includes logging, databases and crews. |
| `_step` rebinds 51 outer names | **Fixed in form.** No `nonlocal` statement is left. State is in `ArmAssembly` (`:1528`, 84 slots) and `_step` (`:2863`, 673 raw) reads 55 of them, so it still cannot run alone. |
| Rows built here, written 700 lines away | **Fixed**: `checkpoint_buffer.py`. |
| Site coupling had no interface | **Fixed**: `leaf_scope.py`. |
| Unload rule needs a harness-built bundle; 5 of 17 rules | **Partly fixed.** Support is declared on each rule's record (`policy.py:59`), now 8 of 18. The runner still builds the bundle (`strategy_runner.py:292`), and the in-memory driver imports it from there. |
| Placement builders read private aisle dictionaries | **Mostly fixed**: they take one ledger (`aisle_ledger.py:152`). |
| Unload rule restated the put-away price | **Fixed**: both call `putaway.py:112`. The rule still leaves handling out, now by name. |
| A knob needed five or more edits | **Fixed**: one record plus one flag. |
| Put-away rescue steps had no seam | **Fixed**: `put_rungs.py`. |
| Collaborators attached after construction | **Unchanged**: empty slots at `Inventory_Management.py:269`, `:285`, `:290`, `:306`, `:313`, filled at `strategy_runner.py:2225-2342`. |
| Recorder replaces engine methods at run time | **Unchanged** (`bin_recorder.py:190-192`). |
| `Inbound` calls private manager methods | **Unchanged** (`receiving.py:1059-1069`, `space.py:249`). |
| Domain maths lives in the harness | **More of it**: `simconfig/` grew, though the equation kernel sits in `Warehouse/kernel`. |

**Other large functions:** `plan_warehouse` (355 raw, `inventory_planning.py:348`),
`build_shared_assets` (373, `sim_assets.py:53`), `_prepare_channel_run` (350, `workunits.py:212`) and
`run_simulation.main` (421, `:1039`, plus a 544-line parser).

## 7. Candidate answer keys

| Candidate | Gives | Standalone difficulty |
|---|---|---|
| `put_cost`, `unload_cost`, `per_pick` (`putaway.py:159`, `unload.py:112`, `cost_model.py:103`) | Seconds for one action | **Easy**: plain numbers in. `test_putaway_timing.py:42`, `test_cost_laws.py`. |
| The same prices as equations (`closed_form.py:807-833`) | A second form of each price | **Easy**: standard library only. |
| `DeferredPickSimulation` on hand-built tasks (`Tests/unit/test_pick_stream_lockstep.py`) | Pick time per task, from two loops | **Easy**: no database or manager. |
| `expected_pick` with `test_expected_travel.py` | Closed-form pick hours | **Easy to moderate**: orders and a geometry built by hand. |
| `Tests/unit/test_standing_yard.py:64-131`, `test_site_receiving.py:329-358` | Yard, doors and unload seconds in a tiny warehouse | **Moderate**: they skip put-away and picking. |
| `test_gain_plan.py:707`, `:941` | Unload order against a naive re-solve, and one real drain | **Moderate**: the second needs the runner's bundle. |
| **`build_assets` and `run_meso` (`calltree_scenarios.py:193`, `:421`)** | The whole loop in memory, including the yard | **Best.** 194 exec lines; needs the additions in section 4. |
| `Tests/e2e/test_standing_yard_e2e.py:121` | One arm through production code | **Hard**: run tree, databases, patched config. |

**Suggested order:** price functions; one pick task; one dock drain; the driver with hours and
carry; one end-to-end arm. Compare policies on one fixed demand script.

**Two cautions.** Agreement shows a copy follows the old rules, not that the rules are right, so keep
hand-computed cases. And a small case may not separate unload policies: recorded notes say the yard
held at most two trailers below about 100,000 SKUs with four doors, and that last-in-first-out against
first-in-first-out stayed inside the noise at 40,000 (memories `unload-key-does-not-rank-like-gain`,
`inbound-needs-churn-before-unload-order-matters`). A tight daily dock limit should create the
contention at small size; that is inferred and is the first thing to try.

## 8. Size: two routes, both estimates

**Route A, extend the driver: about 200 to 320 new executable lines**, on top of the engine.

| Addition | Lines |
|---|---:|
| Return hours by department; carry unmet demand; count misses once | 50-70 |
| Dock limit and crew-free settings | 10-40 |
| Charge for unfinished work | 50-80 |
| A joint unload rule with availability, and local rules to compare | 60-90 |
| Repeated seeds and one results file | 30-40 |
| **Total** | **200-320** |

**Route B, a new core: about 1,400 executable lines, range 1,100 to 1,750.** The first version said
1,500 (1,150 to 1,800). Dropping crews saves a little; the end charge adds a little.

| Part | Today, exec lines | Core estimate |
|---|---:|---:|
| Prices for unload, put and pick | 186 | 80-110 |
| Bins, units and packing | 619 | 120-200 |
| SKUs, demand and daily order lines | ~380 | 100-160 |
| Stock position, reorder and arrivals | ~600 | 150-220 |
| Yard and daily dock limit | ~1,130 | 110-200 |
| Unload rules: joint, plus a local one per department | 910 | 120-200 |
| Put-away queue and two or three rules | ~600 | 80-140 |
| Pick tasks, walk and unmet demand | ~480 | 120-180 |
| Day loop, carry, end charge, conservation check, hours by department | ~250 | 130-200 |
| Parameters, repeated seeds and one results file | n/a | 80-150 |
| **Total** | | **1,090-1,760** |

"~" marks a sum of selected functions; rows marked so were carried over from the first version, not
re-measured, except the yard. Both routes exclude tests, figures, affinity and a second channel.

**Lines route A keeps: about 6,500** (was 5,500). That is 10,908 less about 4,450 the claim does not
touch: most placement rules and their speed layer (about 1,900), the equation kernel (552), sizing (404),
spare samplers and loop (about 300), the optimal-layout solver (252), two-channel code (about 480),
affinity (about 200), and copy-on-write, zoning and lazy planning (about 380). The split is judgement.

**Where it is most likely wrong:** the joint unload rule. The present one is 910 exec lines, partly
because it must place goods virtually to know what each trailer is worth.

## 9. Strongest argument against the lean

**Route A keeps about 6,500 lines that few people can hold in their head, and every change must respect
its byte-identity rule.** It also cannot catch a mistake shared by the driver and the engine, because
they are the same code. A 1,400-line core would be readable end to end, would have no crew to work
around, and would be independent evidence.

I still lean to route A. The settled objective fits the engine's day better than expected, the missing
pieces are small, and the main scientific risk is not the code. It is that unloading order may move
total hours by less than the noise. Route A finds that out for about a fifth of the new code.

## 10. Not determined

- Whether a joint rule beats local rules by a detectable amount. Tickets 06 and 08.
- Whether the in-memory driver passes its tests today. Not run.
- Whether a tight dock limit separates unload policies in a small warehouse.
- Whether crew size really leaves total seconds unchanged when nothing is cut. Inferred from the clock;
  crew size could still shift which goods arrive in time.
- How long either route takes.
