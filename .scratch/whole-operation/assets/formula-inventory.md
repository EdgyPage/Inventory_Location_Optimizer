# Which inputs and formulas a verified what-if report needs

Stocktake of 2026-12-23 at `94a19d57`, serving the redrawn destination of [the map](../map.md). Four readers,
each checked by a second that tried to refute it, then combined. The count of 44 formulas is one way to group
them. Rechecked separately: `expected_swaps` undercounts cart swaps when pick volumes are uneven, using the
repo's own `cart_step` and different random picks. The other figures were not all re-derived.

**Bottom line**
- The direction is workable, but the report is not close to "verified" yet. Of 44 formulas it would need, 5 are confirmed. All 5 were confirmed on today's rules, not on the planned warehouses.
- The first report is held up mainly by pricing split lots, turning misses into hours, and the cart swap. The simulator also has to match three assumptions the formulas make.
- Cart swaps matter most in fulfillment picking, at about 35% of pick time. The present formula undercounts them.

**Labels:** [code] read in the repo, [recorded] from an earlier run, [calc] calculated, [toy] small seeded check that is not the simulator, [inferred].

**Two kinds of variation**
- **R** is randomness from task to task or day to day. It averages out over a longer run.
- **U** is not knowing an input's true value. It never averages out. No formula carries U today.

**Scale, today's demand at 400,000 items**

| Department | Hours a day | Basis |
|---|---|---|
| Put-away | about 396 | recorded, one run |
| Unloading | about 149 | formula value |
| Picking | about 320 | inferred: ten times S06's 40,000-item day |

These come from different runs, so use them only for relative size.

## 1. Inputs that matter

| Input (value now) | Formula it enters | Variation: today, then needed | Status |
|---|---|---|---|
| **Order lines per day** (589 store, 2,903 fulfillment) | Multiplies almost every count | R: spread of 1/3 store and 1/4 fulfillment, in travel only. Needed in every daily spread, where it dominates. U: none | Input declared; effect on spread toy only |
| **Units per line** (mean about 10.5) | Handling, misses, reorder size, cart fill | R: assumes a narrow (Poisson) spread. A wider spread with the same average raised planned 1% misses to 2.5-4.8% [toy]. Needs its own slider | Toy only |
| **Sales skew** (75% of lines on top 20% of items, about 21% on top 1%) | Stock, misses, dock mix | U: large, no source. The generator does not produce this skew now | Unchecked |
| **Item weight and volume** | Handling = weight term + volume term, times height factor | Item to item: carried. U on coefficients and on the 1.5 weight power: none | Task cost confirmed; store daily total 12.5% low |
| **Fixed and per-item pick time** (15 s, 10 s; 0.5 s) | Height factor x (fixed + units x per-unit) | R changes spread, not the average. U passes straight through | Task cost confirmed |
| **Walking and lifting speeds** (picking; put-away 2 and 4 ft/s) | Distance x seconds per foot | None. Enter seconds per foot: a 20% spread in speed adds about 4% to average time | Put speeds uncalibrated; travel is 56% of put-away hours |
| **Aisle length, height, lane rule** | Farthest bin (two-way) or full lane (one-way) | Design choices | Store travel +4.9%; fulfillment comparison invalid (section 2) |
| **Items ordered together** | Aisles opened per day | Formula assumes independence | 0% fulfillment, +16% store |
| **Cart capacity** | Swap count | R in pick volume carried with the wrong sign. U: none | Current formula wrong; replacement toy only |
| **Cart swap time** (300 s, 240 s fixed) | Swaps x time per swap | None. Needs R and U on each part | Toy only (section 4) |
| **Packs per lot** (about 3.2 store, 2.0 fulfillment) | Put-away trips, unload work | R carried. Must average over possible splits, since packs jump in whole steps | Confirmed for unsplit lots; split lots missing |
| **Put-away fixed time** (7.5 s, 5 s) and **unload fixed time** (same) | Per trip, per pack | None. Both are derived from the pick values, so they move together | Confirmed at task level |
| **Destination bin** | Average put-away travel and height | Random placement only. Ranked rules put 5-15% cheaper | Random confirmed; ranked uses data from the run it is checked on |
| **Order-to-shelf delay** (1.77 days) | Misses, stock, reorders | R fully carried. U: a median 50% longer gives 1.2-1.7% missed instead of 1% [calc] | Roughly consistent with runs, not a clean test |
| **Planned availability** (99%), **coverage** (10 days) | Stock level per item | Choices | Arithmetic confirmed; 99% never run |
| **Share of items both channels sell** (57%), **shared popularity** (0.7 assumed) | Store shortfall, channel split | U: large on popularity, no source | Toy only |
| **Dock seconds per unit** (12.1 small, 112.5 large) | Dock load, unload hours | Averages of one catalogue. They fall as lots grow, so they are not constants | Unchecked with shared items |
| **Ordinary dock load** (0.75) | Backlog, recovery, spell misses | Very curved. Uncertain by 0.04, a 10-day recovery becomes 6.6-15.2 days (10-90%) | Toy only |
| **Spell depth, length, frequency** (half, 10 days, none stated) | Backlog and extra misses | Fixed today. Ranges raise misses per spell 1.1 to 4 times, depending on the range | Toy only; frequency missing |
| **Fulfillment shelf space** (1, 1.7, 2.4 times) | Misses when stock does not fit; repacks | Overflow frequency not modelled | Unchecked, partly missing |
| **Parallel lanes** (25, 20 pickers) | Finish time only | R in task length sets the finish time | Toy only |

## 2. How much is confirmed

This is my grouping of 44 formulas. A different grouping would shift the totals, not the picture.

| Status | Count | Formulas |
|---|---|---|
| **Confirmed, on today's rules** | 5 | Cost of one task; daily put-away and unload hours with random placement; stock-level arithmetic; reorders fired; dock becomes unstable at load 1 |
| **Compared with a run, but missed, weakly tested or used the run's own data** | 10 | Pick handling; pick travel; aisles opened; present swap count; present miss law; delay law; dock load from declared inputs; yard wait; saving from ranked put-away; trailers per day |
| **Toy only** | 13 | Corrected swap count; where swaps happen; swap time; corrected miss law; stock for 99%; store loss from the receiving rule; spell backlog and recovery; spell misses; daily spread of hours; time per aisle visit; finish time; waiting at swap points; spread of daily dock work |
| **Written, unchecked** | 5 | Site balance; dock seconds with shared items; shelf space; misses at fixed shelf space; cost of one extra put-away trip |
| **Missing** | 11 | Hours for split lots and extra packing; hours for store-to-fulfillment moves; hours caused by misses; reorder lots under the planned stock rule; ranked put-away without run data; put-away cart swaps; repacks when shelves are full; ordinary-day dock backlog; charge for goods left in the yard; whole-operation total by department; uncertainty bands |

**Three cautions on "confirmed"**
- **Task cost** mostly means the formula equals the simulator's own function. It says nothing about a real warehouse.
- **Daily put-away and unload hours** matched one run within about 0.2%, after weighting by the items that run handled. Another run missed its 2% band on the store by 0.6 to 1.6 points. That was blamed on item mix but not re-checked.
- **Pick totals hide cancelling errors.** Fulfillment was 3.9% low overall, from travel +14%, swaps -14% and handling -5.6% [recorded]. The travel figure is itself faulty: the recorded 93 s per visit is less than the 100 s needed to walk one lane. The measuring function books the exit walk as "other" [code].

## 3. Gaps, in the order to close them

**A. Before any hours can be trusted**
1. **Make the simulator match the settled rules.** It needs picks applied in one fixed order with one continuous cart, reorders that follow demand, and a dock limit in seconds. It also needs shared items. Without these a run cannot confirm the formulas.
2. **Fix the swap count and model swap time** (section 4). Use a separate new function. The present one also counts pallets for trailers, so editing it in place would change trailer and staffing numbers.
3. **Write the reorder-lot law for the planned stock.** The present law is exact only for items with no transit allowance.
4. **Price a split lot.** For each possible split: packs in each channel x (travel + fixed time) + handling, plus extra packing. Needs decisions 4 and 5.
5. **Turn misses into hours.** At 1% of units missed, about 2.7% of lines fall short and over 90% of those are part-filled [toy]. So roughly 2.5% of lines need a second visit. Needs the return-visit cost and a put-away term.
6. **Price same-day moves.** The present 67 s per unit is one number for something that varies about threefold with items per move.

**B. To finish the first report**

7. **Add the daily dock backlog.** Calculate it day by day. It is near zero at 75% load and climbs steeply above 90%.
8. **Charge goods left in the yard.** Needs a rule for which channel they are assumed to go to.
9. **Assemble the totals** by component, department and channel, with R and U bands. Needs a low, likely and high value for each input.
10. **Run the first confirmation.** Use small runs compared on the orders each run actually drew, then a few at 40,000 items and two or three at 400,000.

**C. Can wait, if the report says so**

11. The 9% store handling error, ranked put-away without run data, repacks on full shelves, and finish time across departments.

A first report limited to random placement and enough shelf space avoids most of C. The store handling error stays, and must be shown.

## 4. The cart swap model

**In plain terms.** When the next pick does not fit, the picker takes the full cart to a swap point, drops it, collects an empty one and returns to the same bin.

**How many swaps**
- Swaps per day = bin visits x chance that a pick does not fit.
- The chance comes from the long-run pattern of how full the cart is, calculated from the spread of pick volumes. It is a small numerical calculation, not a fit.
- The present formula assumes a new cart opens with an average pick. It actually opens with the pick that did not fit, which is larger than average.

My check, 300,000 visits per case [toy]:

| Average pick, share of cart | Spread (sd / mean) | Present formula | Simple correction | Cart-fill calculation |
|---|---|---|---|---|
| 5% | 0.5 | -1.3% | 0.0% | -0.1% |
| 13% (closer to the store; corrected 2026-12-23, fulfillment picks average 5%) | 0.82 | -8.5% | +0.2% | 0.0% |
| 25% | 1.5 | -20.2% | +6.1% | 0.0% |
| 40% | 1.5 | -15.6% | +35.2% | -0.1% |

The simple correction is volume / (cart - E[v²]/2E[v]). It is good only for small picks. This bias points the same way as the recorded 11% and 14% shortfalls, but is not proven to be their cause.

**How long one swap takes**

Swap time = walk in the lane + climb down and up + walk to the swap point and back + drop + collect + waiting

- **Two-way aisle:** the lane walk is 2 x distance from the mouth.
- **One-way aisle, picker must follow the lane direction:** at least 2 full aisle lengths, wherever the swap points are. An earlier draft said one length; that was wrong.
- **One-way aisle, picker may walk back without a cart:** 2 x the distance to the nearer end, with swap points at both ends.
- Average over where swaps really happen, since bulky items trigger more of them.

**Average and spread of a day's swap time**
- Average = swaps x average swap time. The spread of swap time does not change average hours if it is unrelated to the count.
- Variance = swaps x variance of one swap + variance of the count x (average swap time)².
- Variance of the count must include the day-to-day swing in order lines.

**Check of the assembled day** [toy], fulfillment-like, about 965 swaps. The parts are illustrative: 30 s drop, 45 s collect, a swap point within 4 aisles, no climbing or waiting.

| Rule | Per swap | Hours a day | Daily spread, lines fixed | Daily spread, lines varying |
|---|---|---|---|---|
| Follow lane direction | 299 s | 80 | 1.4 h | about 20 h |
| May walk back without cart | 149 s | 40 | 0.7 h | about 10 h |
| Today's fixed charge | 240 s | 64 | - | - |

Formula and toy agreed within 0.3% on hours and 3% on spread. That tests the arithmetic only, because the toy drew its counts from the same formula. The lane rule alone doubles swap hours, so it matters more than fine tuning.

**Effect on hours:** each extra 60 s per swap adds about 9% to fulfillment pick hours and 1.7% to store pick hours [calc].

**Simulator check still needed:** run the one-cart rule. Compare the swap count first, then seconds per swap, then the total. The count must not change with the number of pickers.

## 5. What cannot be closed form

| Part | Why | Instead |
|---|---|---|
| Which channel gets a shared item, and in what order | Each choice changes the stock the next choice sees. The weight protecting the store has no formula | Calculate the simple department rules. Show the cross-department gain as a simulated result, beside an upper limit |
| Ranked placement over time | Good bins run out | Day-by-day calculation from starting bins, labelled as such |
| Dock load near or above 1 | The steady-state answer goes to infinity | Day-by-day backlog; show the chance of crossing the limit |
| Items ordered together | Independence overstates store aisles by 16% | Count pairs in the order script, which is an input, or show low and high cases |
| Finish time with few long tasks | The simple form failed badly at a few tasks per lane [toy] | Direct calculation of the schedule; show the longest aisle as the floor |

A day-by-day or cart-fill calculation is still a prediction made before the run. A curve fitted to runs is not, and breaks your rule.

## 6. How the report should show range and error

**One badge per output**
- **Confirmed:** inside the tested range, under the same rules.
- **Extrapolated:** outside the range, or far from any tested point.
- **Not yet checked:** toy or arithmetic only.
- **Limit crossed:** dock over 1, shelves full, or an aisle over one day. Show the limit, not an hours figure.
- **Refuted:** greyed out, with the failed prediction kept visible.

A total takes the worst badge among its parts. Shade the tested range on every slider.

**Two bands, never merged**
- **Day-to-day (R):** how far one day may differ. Use the 40-day average for planning.
- **Not knowing the inputs (U):** draw all inputs from their ranges together, recalculate, and show the middle 90%. Use the same draws for every department and policy, so splits and differences stay correct.
- Show the formula's own error from confirmation as a third, separate number.

**What counts as confirmed.** Set the band before running, then compare the interval for run minus formula. Wholly inside is confirmed. Wholly outside is refuted. Straddling is unresolved. "No significant difference" is never a pass. Judge components before totals.

**Compare on the orders each run drew.** Otherwise a 2% test on a 1,200-item store needs roughly 900 runs, because a few heavy items decide the result [calc]. Test the demand formula separately.

## 7. Main risks

1. **"Verified" will mean "matches the simulator", not "matches a warehouse".** Put-away speeds, swap parts and skew have no real-world source. No run can fix that.
2. **The formulas may be too coarse to choose a policy.** Policy gaps are 0.4-0.9%, and a 2% band is wider than that. The report can show hours and splits well before it can rank close policies.
3. **Today's evidence does not cover the planned warehouses.** Shared items, 99% stock, demand-driven reorders and split lots have never been run.
4. **Missing walking makes some choices look free.** The simulator charges no travel between aisles or from the dock. A fulfillment area 2.4 times larger would show no extra put-away walking.
5. **Some constants already came from runs:** 8% pack loss, door-time spread 0.45, the 1.02 load ratio, and the receiving-load line from the 400,000-item follow-up. Each breaks your no-fitting rule until derived or declared.
6. **Uncertainty may swamp the answer.** In one worked example, modest input doubts gave about 10% either way. That is honest, but it may disappoint.
7. **Scope creep.** "Every parameter" can become the new grid search. Most time inputs only multiply counts, so one set of counts covers them once decision rules stop reading prices.

## 8. Decisions this raises

1. **May a picker without a cart walk against a one-way lane?**
   - (a) No: at least two aisle lengths per swap.
   - (b) Yes, with swap points at both ends: about a quarter of that walk on average.
   - (c) Empty carts are brought to the picker: no walk for the picker, but someone else's hours are charged.
2. **What are the swap parts?** Number and position of swap points, drop time, collect time, each low, likely and high.
   - (a) Your own figures.
   - (b) Published time standards.
   - (c) Marked guesses, with wide bands.
3. **What happens when a pick does not fit?**
   - (a) Swap first, leaving space unused, as now.
   - (b) Fill the cart, then swap: a rough check suggests a quarter to a third fewer store swaps.
   - Also, a pick larger than a whole cart counts as one swap today. Keep that, or charge several?
4. **What handling time does a shared item get in put-away and picking?** Unload time is already fixed per item.
   - (a) One time wherever it goes.
   - (b) The channel's own time. This can make fulfillment look about seven times cheaper per item in put-away.
   - (c) Report both.
5. **How is extra packing charged when a pallet is split?**
   - (a) Full unload price for every resulting pack, as repacks are charged now.
   - (b) A smaller declared time per extra pack.
   - (c) Nothing, stated openly.
6. **Do put-away carts also need swapping?**
   - (a) No: put-away stays free of swaps, and the report says so.
   - (b) Yes: same model, own values.
7. **Does waiting at a swap point count as hours?** It depends on the number of pickers, which you ruled must never change cost.
   - (a) Finish time only.
   - (b) Assume enough swap points that nobody waits, with a warning.
   - (c) Count it, as an exception to the rule.
8. **Which missing walks should be added?** Return to the mouth of a store aisle, between aisles, and dock to aisle.
   - (a) None.
   - (b) Only the swap walk, which leaves swaps priced more fully than ordinary picking.
   - (c) All, which ends comparison with earlier runs.
9. **How close must a formula be to count as confirmed?** One suggestion: 2% of each department's hours, 0.1 point of misses, 5% of finish time, 10% of recovery days.
   - (a) Accept these.
   - (b) Tighter, with many more runs.
   - (c) Looser, for a sooner but blunter report.
10. **What if no formula works?**
    - (a) Show upper and lower limits only.
    - (b) Show simulated points with their interval.
    - (c) Allow a curve fitted to runs, badged as such. This relaxes your rule.
11. **What does the first report cover?**
    - (a) Today's rules and unshared items: soonest, but not the question you are asking.
    - (b) Shared items, random placement, enough shelves.
    - (c) Everything, including ranked placement and full shelves.
12. **How often does a dock spell happen?**
    - (a) A yearly frequency from you, which allows yearly totals.
    - (b) None: report per spell only.
