# Handoff: the whole-operation map, ended 2026-12-24

The user ended this map ("this repo is a mess. We need to end this wayfinder map and I'm going to make a new one"). This is what the next session needs; the tickets hold the rest. The new map is the user's to define:
nothing below decides it.

## 1. What the user wants

In their words, 2026-12-24:

> I know the placement rules matter. The puts rule will matter too because the majority of the cost per item is the pick cost in an environment of many palletized skus. Three Inbound will also matter for stock availability and the
> difference in packing times is a localized difference, at best. The issue is mathematically modeling a warehouse labor hour performance between parallel, concurrent workers in different departments against the bin location differences
> given the expected value of the labor cost of placement.

So: an equation for the expected labour cost of a bin, how it adds up over departments that work at once, and from it the split of staff, worked out by a formula and not given as an input.

**Do not**
- ask again whether placement matters; it is settled
- start comparisons of rules before the model is agreed (said many times); the first experiment was planned and never run
- take the crew as an input to vary
- add tests or scripts that do not serve the design; the user has objected to that repeatedly

## 2. State of the code

`develop` at `f780dade`, pushed. On top of it, **uncommitted and not finished:**

| change | files | state |
|---|---|---|
| goods stacked in rows and layers | new `Optimization/operation/stacking.py`, used by `packing.py` and `small.py`; new `Tests/unit/test_operation_stacking.py` | written; its 13 tests pass |
| the store buys by the full pallet what sells one within 60 days (`pallet_days`) | `small.py`, `stock.py`, `day.py`, `units.py`, `experiment.py` | written; no tests of its own |
| busy site made usual: 0.096 store and 4.9 fulfillment lines an item a day; the first site kept as `small.SLOW`, which nothing uses yet | `small.py` | done |
| model page, tickets 28 and 29, map | `.scratch/whole-operation/` | drafts |

**Tests with these changes:** four fail.
- `test_operation_experiment`, the pinned usual values: old numbers, and `pallet_days` is missing from the list
- `test_operation_stocking`, two: the store's level is now whole pallets, 124 where the test adds up 26; and fewer units are stocked in all than when fulfillment stocks half of them. Not looked into
- `test_operation_confirm`, one: a formula check is no longer judged. Not looked into

Passing: day, shared, compare, results, units, both channels. **`test_operation_labour` was stopped before it finished**, so whether the labour equation still matches the full site with stacked goods is not known. The code map, the quick gates and the rest of the unit tests were not run on these changes.

To drop them: restore the changed files and delete the two new ones. To keep them: settle the four failures, run `test_operation_labour`, and refresh the code map as `CLAUDE.md` says.

## 3. The packing mistake

`Warehouse/layout/Storage_Primitive.py` lays the units of every pallet and bin in ONE ROW, and has since May. A pallet takes 12 cubes of 4 in where 1,728 fit. No correct function existed to call: the inbound packer uses the same one.
Trailers fill their pallets by volume, and the goods are then repacked in rows.

- **Every simulation and experiment in this repo rests on it,** experiments 1 to 9 included, and so do all numbers on this map before `stacking.py`. Packs were far too small, so goods were put away too often.
- **No test caught it** because the tests took what fits from the packer. `Tests/unit/test_palletizing.py` states it as fact that 50 cartons of 8 x 8 x 6 do not fit one pallet; 288 do. The labour equation agreed with the full site to 0.2% while both used it. Agreement between two parts of this code
  says nothing about a real warehouse.
- The older simulator and that test were left alone. Other physical assumptions (cart loads, lift, walking) have not been worked out by hand from plain sizes. That was offered and not begun.

With layers and buying by the pallet, naive put, units only, 500 items, one seed:

| | one row, busy site | now, busy site | now, first site |
|---|---|---|---|
| units on a store pallet | 6 | 32 | 20 |
| store units that move on pallets | 71% | 94% | 76% |
| store units missed | 4.05% (short run) | 1.80% | 0.69% |

1.80% missed in the store does not meet the 99% that was planned for. Not raised with the user yet.

## 4. The model, as far as it got

[The labour cost of a bin](assets/labour-cost-of-a-bin.md), a draft the user has seen in outline and not agreed to. Its numbers are from before the packing was mended.

**Sections 1 and 2** (one pack in one bin; adding up). With one-way aisles, how far along the aisle a bin lies costs nothing; its height and what else is picked in the aisle do. Checked under the naive put: the picking said for a pack when it was put away was 2% high in fulfillment and 12% high in the store.
A reviewer of these sections was stopped before reporting.

**Section 3 (departments at once) is wrong as written.** A reviewer showed, on the site before the change:
- **Work left over** needs two more terms: goods that become ready late are left even on a slack day, and a load begun before the end is finished. For one putter:
  `left(t+1) = max(0, max(left(t) + W(t) - H, late(t)) - o)`. `late` is the largest, over the moments `a` at which loads become ready, of (work ready at `a` or later) less (`H - a`); `o` is the sum of s^2 over twice the sum of s, for the loads' seconds s. It came within a minute or so of the site in fulfillment
  and is rough in the store.
- **Hours do depend on the crew once goods wait:** fulfillment's orders are then picked in the store, and hours rose 1.5% with its putters 95% busy.
- **Prices for a full department** prove a plan best only one way. For whole bins the best plan may be one no price picks; prices then give a lower bound.
- **Splitting staff by work** holds only if one busy share suits every department and workers can be divided. Otherwise a plan fits if and only if the sum of `W_d / r_d` is within `C H`, and each department needs a margin for its swings: put-away in fulfillment swings far more (1.68 h a day, spread 0.69) than picking (1.26, spread 0.08).
- **Waiting and missed units:** misses rise from the first day of waiting, and faster than in proportion. Held 0, 1, 2, 3, 5 and 8 days, fulfillment missed 0.07, 0.17, 0.33, 0.63, 1.6 and 6.6%.
- Pickers have no end of day here, so they never leave work over; and an aisle has one picker, so the longest aisle must fit.

## 5. What is there to build on

Under `Optimization/operation/`, whose `README.md` lists every file. Built and tested before the packing change:
- the whole site day by day (`small.py`, `day.py`), and the same without bins (`units.py`)
- the labour equation for the naive put or any rule for bins (`labour.py`, `places.py`)
- task times as equations (`Optimization/simconfig/tasks.py`)
- experiments as files, saved results that replay (`experiment.py`, `results.py`)
- formulas against runs, and strategies against each other, with intervals (`confirm.py`, `compare.py`)

`~/warehouse-experiments` holds the 500-item goods (`goods/p40`) and the description of the experiment that was never run. That description fits only the code at `f780dade`. The two data folders named in `.env` were not found on this computer.

## 6. Decisions of the user that may still hold

Hours are sums of task times, and workers in parallel are not a cost. Fewest missed units first, then fewest hours; neither channel worse. Every aisle one-way. Designed task times are kept. Unfinished work carries to tomorrow; goods shelved today are picked from tomorrow. Only bins get a solver. 40 repeats; intervals and no fixed
percentages. The low, usual and high of each input: [ticket 21](issues/21-give-every-input-its-variation.md). Everything else, with dates: [the map](map.md) and its tickets.

One rule was added without the user's say, though they were told: in `compare.py` a line that is higher on average and cannot be judged stops a "win".

## 7. Tickets left

Open: 07, 11 to 16, 28. Claimed and not finished: 08, 27, 29. None was closed to end the map. 12 to 15 (environment, tests, CI, the slow hook) do not depend on the model.

## 8. For the user to settle first

1. Keep or drop the uncommitted work of section 2.
2. What the new map is for, and whether it stays in this repo.
3. Whether the older simulator, its experiments and the site pages are kept as they are, marked as resting on the packing mistake, or removed. Until now the rule was that nothing is retired.
