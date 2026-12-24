# Which formulas match today's rules

Gathered by an agent on 2026-12-24 at `bf6394d1` and checked against the code by a second one. "Corrected" marks what the second changed.

## Summary

**Of the 22 formulas as grouped here, 2 are ready, 13 need redoing and 7 are missing.** The report said 3, 11 and 6 of 20. Its main picture holds, but five rows needed real correction and two were left out. The grouping is a choice, so it cannot be compared with the stocktake's 44.

I read the code at bf6394d1 and changed nothing in the repo. I also did one naive run in memory, 40 days on the tests' made-up goods, to check what a run holds. It compared no strategies, and its figures are not findings.

| Status | Rows |
|---|---|
| Ready (2) | planned stock levels; packing hours (the law is there, but nothing adds it up yet) |
| Need redoing (13) | demand per item per day; order-to-shelf delay; lot and packs per lot; store misses; picks and bins per line; aisles opened; cart trips; cart swaps; bins filled and in use; dock wait; hours of picking, put-away and cart swaps |
| Missing (7) | average stock; fulfillment misses with orders filled from the store; moves; dock recovery; total by department; work left for the next day; digging |

**What I corrected**
- **Picks per line is not ready for the store.** The run picks the store's order and fulfillment's order for an item in one visit. The formula counts two.
- **Demand is not missing.** A closed form for units a day exists, but it ignores links between items.
- **Stock in hand can be worked out from the saved file,** as opening units plus packed less picked. It matched exactly on all 40 days. It includes goods on carts, so stock that can be picked still needs saving.
- **Bins filled a day is already predicted and saved** for shared items in fulfillment: 86.2 predicted against 89.7 in my run.
- **The 41 to 70 missed units are totals over three runs,** not the store's alone.
- **Added:** work left for the next day, and digging. About a third of fulfillment packs were dug for in my run, and no formula covers it.

**What stands**
- **Nothing is confirmed on today's rules.** The stocktake's 5 confirmed formulas were for older ones.
- **A run tests counts, not seconds,** because the formulas and the run use the same task equations. It cannot test planned levels either.
- **Not saved today:** planned levels, purchases and lots, order lines per item, stock that can be picked, units on part-filled carts, which aisle was used, and carts apart from pallets. So packs per lot cannot be checked from a file.
- **Dock recovery cannot be run yet,** because no setting reduces the dock for a few days.

**Build order by dependency (suggestion)**
1. Cart swap count, then its hours. Everything it needs is already in the file. The corrected formula gave 46.6 and 164.8 swaps against 46 and 165, but no band was set beforehand, so it still needs a proper check.
2. Save the missing counts before any runs meant to last, because runs from different code cannot share a folder.
3. Demand per item per day.
4. Lot, channel share and packs per lot, then bins filled.
5. Cart trips with digging, dock wait and work left over, then the order-to-shelf delay that uses them.
6. Average stock, store misses, then fulfillment misses and orders filled from the store. These affect each other and may need solving together. Packing hours follow. Moves are predicted as zero at the default setting.
7. Picks per line, with one combined visit in the store.
8. Where the naive put places goods, then aisles opened and distances walked. This is probably the hardest part and may need a day-by-day calculation.
9. Picking and put-away hours, then the total.
10. Dock recovery, if it stays in the first report.

**For the user to decide**
- How close counts as confirmed. Ticket 10 is still open, and the band should be set before any check.
- Whether a day-by-day calculation is acceptable where no closed form works, such as naive placement and the dock queue.
- Whether dock recovery, and moves at the `point` setting, belong in the first report.

## Rows

### 1. Demand reaching the shelves: chance an item is ordered on a day, and units taken in that visit

STATUS: redo. CORRECTED from 'missing': a closed form for units a day exists, lines x share x mean line (Optimization/simconfig/coverage.py:166 daily_demand). It ignores links between items, and that an order holds an item only once. The operation does not use it: it counts rates over 400 drawn days (Optimization/operation/small.py:165 usual_rates; visit size in Optimization/simconfig/models/load.py:45-58). No closed form gives the chance an item is ordered on a day under one-by-one orders. TESTABLE: little. Orders are drawn before the run, so this only checks the formula against the order generator.

**Where:** days[].ordered[channel], units only. Lines and units per item are not saved. They can be drawn again from the description, the catalogue and the same code (Optimization/operation/orders.py:93-110).

**Suggestion, not decided:** Extend daily_demand. Test it against the order generator, apart from the other checks.

### 2. Planned stock: level and reorder point for each item and channel

STATUS: ready. Code: small.py:207-218 on coverage.py:183-224. RULES: matches today's, including the store holding both channels' levels for an item fulfillment does not stock. CORRECTED: models/levels.py:77-110 is the same arithmetic for one channel only. It has no such sum, and it takes the line share, not the counted rate, so it cannot yet serve as the report's equation text for those items. TESTABLE: nothing. The run is built with this same function.

**Where:** Not saved. The record has stocking.sold, stocking.stocked and stocking.worth. small.build rebuilds the levels from the catalogue (channel.stock.levels).

**Suggestion, not decided:** Save the levels. Add the 'store covers fulfillment' sum to the equations.

### 3. Order-to-shelf delay

STATUS: redo. Code: one average, shelf_days + mean lead_days = 1 + 4/3 = 2.33 days (small.py:198). I checked this against the day order: it is exactly right when nothing waits. coverage.py:114 (transit_day_law) is for the older lognormal lead. RULES: no waits are included: yard, packer, FULL cart, putter. Small packs sit on a cart until the next pack does not fit (Optimization/operation/packing.py:110-125). In my own run (tests' made-up goods, 40 days, naive) an average of 111 store units and 20 fulfillment units sat on part-filled carts, against planned levels of 1,030 and 1,381. So the wait matters most in the store. TESTABLE: the waits. Transit is a declared input.

**Where:** No time per lot is saved. Indirect counts: pallets_in_yard, pallets_unpacked, loads_left, no_bin, finish_h. Units on part-filled carts are not saved.

**Suggestion, not decided:** Write it as transit + dock wait + packing wait + cart-fill wait + put-away wait. Save units on part-filled carts.

### 4. Purchase lot, its share to each channel, and packs per lot

STATUS: redo. Code: packs for a KNOWN lot are exact, from the packer itself (viable_storage_units, called at packing.py:128-129). The lot is a rough average: level - point + half a visit (small.py:220-226). The older law is models/reorders.py:53-116. RULES: that law has one channel, a check after each line, and stock at the line floor. Today the site buys once a night on two triggers (Optimization/operation/stock.py:239-258), fulfillment is topped off first (stock.py:123-129), and a lot cut across load pallets is packed in parts. TESTABLE: lot size, split between channels, packs per lot. The packing rule itself is shared, so it is not tested.

**Where:** Packs put: rows of 'put' and 'put pallet' (q is units in a small pack; pallet rows hold no units). Units packed per channel: dept 'packing', task 'pack', column times. That gives the channel split in total. Purchases and lots are not saved, so packs per lot cannot be checked.

**Suggestion, not decided:** Save one row per purchase and one per lot shared out: item, units, channel.

### 5. Average stock on the shelf

STATUS: missing. The levels give a ceiling, not the average held. CORRECTED: fragmentation.py:223 (SkuChain) is not limited to 'buying back every line'; it takes any reorder point. Its real limits are zero lead, one channel, each line apart, and it refuses an item with no stock_plan (fragmentation.py:110). It does not cover site buying, the delay, the store covering fulfillment, or debts. TESTABLE: yes.

**Where:** CORRECTED: more is in the file than reported. Units past the packer in a channel = opening units + units packed - units picked, less units moved out of the store (more for fulfillment). This matched the site's own count exactly on all 40 days of my run. It includes goods on carts, so it is stock in hand, not stock that can be picked. Opening units are the levels, which must be rebuilt (row 2). It is a channel total, not per item. days[].free_share x bins gives bins in use.

**Suggestion, not decided:** Save units that can be picked at the start of each day, per channel.

### 6. Units missed, store

STATUS: redo. Code: coverage.py:470 (fill_rate) with coverage.py:351 (_served_under_lead). RULES: older. Each channel alone, each line apart, one shared delay for all earlier lines (which overstates misses on fast items). Today the store also gives spare stock to fulfillment, buying waits for a reorder point, and a day's lines come together. ADDED: ticket 17's corrected form (E2 in assets/limits-equations.md) does not fit either; it caps an item at one line a day and assumes every unit taken is bought back. TESTABLE: yes, a pure count.

**Where:** days[].missed.store over days[].ordered.store, units, each counted once on the day first ordered. CORRECTED: ticket 26's 41 to 70 of about 70,669 units is added over three runs and is not the store alone.

**Suggestion, not decided:** Misses are rare at the usual settings, so settle the run length before setting a band.

### 7. Units missed, fulfillment, and fulfillment's orders picked from the store

STATUS: missing. fill_rate can only describe fulfillment's own shelf running short. Nothing predicts how often the store has spare stock then (stock.py:182-204). For items fulfillment does not stock, all their orders go to the store, so that part follows from demand and the stocking choice. Ticket 17's forms (E8, E13) assume moves before picking. TESTABLE: both counts.

**Where:** days[].missed.fulfillment, days[].ordered.fulfillment, days[].from_store. picked.store includes the from_store units; picked.fulfillment does not. from_store does not separate shortages from items never stocked there.

**Suggestion, not decided:** Predict three parts: orders for items not stocked, units short on fulfillment's shelf, and the share of those the store can fill.

### 8. Picks (bin visits) and bins per line

STATUS: redo for the store, ready for fulfillment. CORRECTED from 'ready' for both. Code: visits per pack = 1 + (units - 1) / units per visit (models/pick.py:246; stocking.py:89-98 turns it into stops a day per aisle). For the store it is not today's rule. The run serves the store's own order and fulfillment's order for one item in ONE take (stock.py:91), while stocking.py prices them as separate visits. It also assumes a pack is emptied before the next is begun; stock is drained smallest pack first, so a smaller new pack can break in. It needs rows 1, 4 and 7. TESTABLE: yes.

**Where:** dept 'picking', task 'pick', sum of column times. Units per pick: column q. Lines are not saved, so 'per line' needs the orders drawn again.

**Suggestion, not decided:** Use one combined visit for an item in the store. Report picks per item-day beside picks per line.

### 9. Aisles opened

STATUS: redo. Code: sum of 1 - exp(-visits) over aisles (pick.py:71), the fuller walk law (Optimization/simconfig/expected_travel.py:334), the even-spread version (stocking.py:107-110), and day_lift for linked items (orders.py:112). CORRECTED: visits per aisle are not only written for random goods; expected_travel also takes a given map of which item is in which bin, and pick.py:46 can drain smallest first. What is missing is the map the naive put leaves. It takes the lowest-numbered aisle with a free bin (Warehouse/placement/naive.py), and freed bins mix the picture over time. The store's aisles also serve from_store picks. TESTABLE: yes; it matters most in one-way fulfillment aisles, which are walked whole.

**Where:** days[].aisles_picked[channel]. For fulfillment it equals the 'way out' count in dept 'picking' (true on all 40 days of my run). Which aisle was opened is not saved.

**Suggestion, not decided:** Check the opening law first on the bin map a run really had, then the naive put's map apart from it. Both need visits by aisle saved.

### 10. Cart trips in put-away, and aisles walked on each

STATUS: redo. Code: packs per cart = cart size / average pack (stocking.py:83), which ignores the space left when the next pack does not fit; aisles per cart in stocking.py:138 (_together). The version with left-over space is only in the prototype (.scratch/whole-operation/assets/hours/equations.txt: put_loads, put_gap, rounds). RULES: the prototype scatters goods over random bins and sends at least one cart a day. Today a cart leaves only when full and the naive put finishes each aisle. _together fits while one aisle for each kind of bin has room. TESTABLE: carts and aisles per cart.

**Where:** Carts = days[].loads_put[channel] minus 'put pallet' rows (in my run the store had 228 loads, 216 of them pallets); loads_put also counts moved carts. Fulfillment aisle entries: 'way out' in dept 'put-away'. Store aisles per cart are not recorded.

**Suggestion, not decided:** Save carts and pallets as separate counts, and aisle entries for the store.

### 11. Cart swaps while picking

STATUS: redo. Code: expected_travel.py:426 (expected_swaps), known to run low because it assumes a new cart opens with an average pick. The corrected form, loads / (1 - gap) - 1/2, exists only in the prototype. RULES: the 1/2 is for a cart that starts each day empty. Today one cart per channel runs on from day to day (Optimization/operation/picking.py:6-7, 74-77), so at most it applies once per run. TESTABLE: yes; the number of pickers must not change it. ADDED: on the pick volumes of my run, loads / (1 - gap) gave 46.6 store and 164.8 fulfillment swaps over 30 days; the run had 46 and 165. This is one look with no band set beforehand, so it is not a confirmation.

**Where:** dept 'cart swaps', task 'swap', column times. Volume picked: 'pick' columns times x q x vol. Both are in the file already.

**Suggestion, not decided:** Best first formula to confirm. Leave expected_swaps alone, because models/inbound.py uses it for pallets. The notes trust the simple form only up to a gap of about 0.10; beyond that, replay the cart rule.

### 12. Bins filled, and bins in use

STATUS: redo. CORRECTED: a function does state bins filled a day, for shared items in fulfillment: units a day / units per pack (stocking.py:176), and the prediction is saved in the run file. On my run it gave 86.2 a day and the run had 89.7 (4% low, one run). Nothing is saved for the store or for items sold only in fulfillment. Bins in use: fragmentation.py:223 and :516, which assume zero lead and one channel, and leave out held bins, larger bins used when small ones are full, and bins that reopen the next day. TESTABLE: both.

**Where:** Filled: 'put' + 'put pallet' rows, in depts 'put-away' and 'moves'. Predicted: the last number in each stocking.worth row, for stocked items. In use: (1 - days[].free_share[channel]) x bins[channel]. Goods without a bin: days[].no_bin.

**Suggestion, not decided:** Do bins filled with row 4. Leave bins in use until stock (row 5) is done.

### 13. Moves from store to fulfillment: units, carts and hours

STATUS: missing. Only a rough figure (67 s a unit) and a prototype for a different rule exist. RULES: at today's default, store_keeps='level', nothing should move in the ordinary run of things (stock.py:31-32). This is an observation, not a proof: ticket 08 found 0 of 96,120 item-days, but before one-by-one orders and the stocking choice were built. My run under today's rules also moved nothing. At 'point' there is no formula. Only full carts move, except where some goods have no bin, and none is begun after the day ends. TESTABLE: zero at 'level'; units and carts at 'point'. Walk, stop and swap times are shared, so they are not tested.

**Where:** days[].moved in units. Carts: dept 'moves', channel store, task 'swap'. Hours: days[].hours rows with dept 'moves', in both channels.

**Suggestion, not decided:** Predict zero for 'level' now, as something a run can refute. Leave 'point' until the user wants to vary it.

### 14. Dock load and ordinary wait

STATUS: redo. Code: the limit is set when the site is built, (volume / pallet size + half a pallet) / dock_load (small.py:293-303). Waits: models/dock.py:80 (yard_wait), load at dock.py:46-68. Trailers: models/inbound.py:44; ADDED: pallets a day at inbound.py:35, which allows for left-over space but uses the swap law known to run low. RULES: dock.py is in doors, door teams, a receiving crew and seconds, and its 0.45 spread was measured from runs. Today the limit is pallets a day, trailers empty last in first out, and each night's purchases start a new trailer. TESTABLE: pallets a day (is the half-pallet allowance right?) and the queue.

**Where:** days[].pallets_unloaded, pallets_in_yard, pallets_unpacked. Arrivals = change in pallets_in_yard + pallets_unloaded. Average wait past the day of arrival = average pallets in yard / pallets a day. Trailers and wait per lot are not saved.

**Suggestion, not decided:** Calculate the queue day by day in pallets, as the stocktake proposes.

### 15. Dock recovery after a bad spell

STATUS: missing in code. The backlog and recovery equations are only in .scratch/whole-operation/assets/limits-equations.md (E10, E11). RULES: E10 is in days of dock work, so it should carry over to pallets; ticket 17's amendment says backlog and recovery do not depend on the change of unit. It holds only when the reduced dock is overloaded and the full dock is not. E11, extra misses, rests on the old miss law. TESTABLE: not today. The dock limit is one number for the whole run, and small.USUAL has no setting for a spell.

**Where:** Would be read from days[].pallets_in_yard, days until it is back to usual, and days[].missed.

**Suggestion, not decided:** Either add a spell (start, length, share of dock lost) to the settings, or leave recovery out of the first report. Ticket 10's stage 3 counts on it.

### 16. Packing hours

STATUS: ready, but no function adds it up yet. Code: seconds per unit from Optimization/simconfig/tasks.py:132 (PACK), times units packed, which over a long run equals units leaving each channel's shelves. CORRECTED: it needs row 7 (which channel's shelf serves) and demand, but not packs per lot, because packing is charged per unit. TESTABLE: units packed in each channel and the mix of awkward items. The 5 s an item and the awkward test are shared by both sides, so a run cannot test them.

**Where:** dept 'packing', task 'pack': times, with a, b, c, w. Hours: days[].hours.

**Suggestion, not decided:** Use this as the first full trace from report line to source, since it is the simplest.

### 17. Picking hours

STATUS: redo. Code: seconds to pick one unit (stocking.py:100-118), used to choose what fulfillment stocks and not to report hours. RULES: assumes goods spread evenly, aisles hit at random, and each fulfillment order picked in the store as its own visit, which the run does not do (row 8). Ticket 26, cart changes included: 4 to 7% high in fulfillment; in the store 8 to 20% low where it picks little and 3 to 16% high where it picks much. A unit test holds fulfillment only to within 20% (Tests/unit/test_operation_stocking.py:447). TESTABLE: picks, units, aisles, distance walked and height lifted. Speeds, stop, label and hand times (tasks.py:117) are shared, so they are not.

**Where:** Hours by action: days[].hours, dept 'picking'. Behind them: 'pick' columns walked, lifted, y, q, w, vol, and 'way out'.

**Suggestion, not decided:** Rebuild it from rows 7, 8 and 9 and compare walking and lifting apart from handling. A total alone can hide errors that cancel.

### 18. Put-away hours

STATUS: redo. Code: average seconds per unit (stocking.py:120-135). Exact seconds for a known trip are in models/put.py:53 and :85, but the run charges from the same function, so that is a shared time and not a prediction. RULES: stocking.py says nothing is dug for; the prototype scatters bins at random. Neither gives the naive put's distances. CORRECTED: ticket 26 found fulfillment 3 to 10% high, and the store's error range (20% low to 16% high) covers its putting too. TESTABLE: pallets and carts, aisles per cart, distance, height and digging. The pallet move (30 s + 1.5 s a foot) and the stop times are shared.

**Where:** dept 'put-away': 'put pallet' (walked, lifted, y), 'put' (walked, lifted, needed, others, q), 'way out' (fulfillment only).

**Suggestion, not decided:** Needs the naive put's bin positions (as row 9), carts (row 10), packs (row 4) and digging (row 22).

### 19. Cart swap hours

STATUS: redo, because of the count. Code: walk to the swap point in models/pick.py:217 and the task at tasks.py:138, both for today's rules. In stocking.py:117-118 the count is volume / cart size, so it runs low. TESTABLE: the count (row 11) and the height at which swaps happen. The walk to the swap point, drop and collect are shared; drop, collect and aisles per swap point are assumed values.

**Where:** dept 'cart swaps', task 'swap': times, walked, lifted. Hours: days[].hours.

**Suggestion, not decided:** Follows at once from row 11.

### 20. Total hours by department and channel

STATUS: missing in the live code. No function takes the settings and returns predicted hours. The only complete chain is the ticket 06 prototype (.scratch/whole-operation/assets/hours/model.py), for random bins, no digging and same-day moves before picking. Handoffs are priced at 0 and leave no line. Unloading is NOT modelled and must be shown as such, never as 0. TESTABLE: only as the sum of its parts.

**Where:** days[].hours rows are [dept, channel, action, hours]; Optimization/operation/results.py:370 adds them up. The run side is ready.

**Suggestion, not decided:** Build it last, as one function that returns every count beside the hours, so each count can be compared before the total.

### 21. Work left for the next day: pallets not packed, loads not put away, goods with no bin (ADDED)

STATUS: missing. The report named carry-over only inside the delay. No formula exists in the live code; the dock laws cover the yard only. RULES: packing and put-away carry over, picking never does (Optimization/operation/clock.py, putaway.py, packing.py). This is where worker counts can change misses, though not the cost of a task. At the usual settings it may be near zero: my run left nothing, but it was small. TESTABLE: yes, all three counts.

**Where:** days[].pallets_unpacked, days[].loads_left[channel], days[].no_bin[channel] (packs), days[].finish_h.

**Suggestion, not decided:** First predict when it is zero: a department's hours well under its workers x day length. Ticket 10 wants each run to show that worker counts did not shape the result.

### 22. Digging in the put-away cart (ADDED)

STATUS: missing. The report mentioned digging but not that it has no formula. stocking.py assumes none and the prototype leaves it out. The run charges it whenever a pack was not on top (naive.py, dug; tasks.py:121-125). In my run 1,113 of 3,218 fulfillment packs were dug for, and none in the store. TESTABLE: packs dug for and the goods still on the cart at that moment. The seconds are a shared input.

**Where:** dept 'put-away', task 'put': columns needed and others; action 'digging' in days[].hours.

**Suggestion, not decided:** It depends on the mix of bin sizes on a cart, so build it with row 10.
