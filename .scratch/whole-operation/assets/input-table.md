# Every input of the operation

Gathered by an agent on 2026-12-24 at `bf6394d1` and checked against the code by a second one. Since then `lines_cv` became `day_swing` (usual 0, chance alone) and `units_spread` was added (usual 1).
Every low and high is assumed, and none is agreed with the user yet. The runs quoted used the naive put on made-up goods.

## Summary

**Verdict.** The first report's count and grouping of inputs hold. Its reading of what drives missed units does not: it rested on one seed, and several of those changes were noise.

**How many.** There are 110 listed inputs: 30 settings in `small.py` and 40 task times for each of two channels. `landed_s` and `landed_delay_s` must match in both channels, so 108 can differ. The seed, strategy, goods and equation shapes also decide a run.

**How many only multiply counts (shown by code, naive strategy).** None of the 30 settings do; `warm` only changes the summary. The 40 task-time names split like this:
- **9 only multiply:** six for packing, two for digging, and `landed_s`. They need no new simulation while each day's work finishes on time and goods become ready in the same order.
- **10 multiply, but the stocking rule reads them:** six for cart changes and four for handoffs.
- **16 multiply, but the stocking rule and the naive bin choice also read them:** walking, lifting, time at the bin, and pallet moves.
- **1 changes counts directly:** `cart`.
- **4 are delays:** `shelved_delay_s` has no effect at any value.

So 35 of 40 only reprice recorded work if stocked items, bins and the day's schedule are held fixed. `swap_group` and `spacing_ft` also need the recorded walk worked out again.

**Natural variation now.** Four settings carry it: `lines_cv`, `lead_days`, `store_order_lines` and `ful_order_lines`. The goods add units on a line (a narrow Poisson spread) and which items are ordered. No task time, worker count or dock limit varies.

**What I corrected.**
- **True dock load is not below 0.75.** Part-empty last pallets use up the half pallet; it ran at 0.78 in my check.
- **`load_s` can change which items are stocked,** because the stocking rule reads it. The separate bin changes are rounding of exact ties, now confirmed.
- **The effects of `lines_cv` and `safety_days` on misses did not repeat** over 10 seeds.
- **Smaller points:** transit draws follow the trailer's number, planned rates are slightly biased by `unseen_orders`, and the site's `landed_s` uses the store's handoff pace.

**My check.** Naive strategy only, on 500 made-up items for 40 days, in memory. No strategies were compared and no repo file changed. It supports the code reading and is not a finding about the real goods.

**What matters most to missed units.** The usual run missed about 18 units in 40 days, nearly all of them the store's. Averages over 10 seeds:

| Change | Misses (17.4 at usual values) |
|---|---|
| `floor_lines` 1 / 4 | 300 / 0.4 |
| Wider spread of units on a line, two steps | store misses 34 / 90, from 17.7 |
| `lead_days` (1,2,4) | 24.4 |
| `dock_load` 0.95 | 23.6 |
| `safety_days` 1 / 4 | 17.5 / 17.3 |
| `coverage_days` 5 / 20 | 17.0 / 18.4 |
| `ful_lines` doubled | 17.3 |

- **Shown by code:** all of these can reach missed units.
- **Hinted by my check:** the stock floor and the spread of units on a line stand far above the rest. Transit and dock load come next, but their differences are small beside the swing between seeds (4 to 38 misses).
- **My judgement:** study those four first. Safety days could matter more for fast sellers or larger sites, where the floor no longer rules.

**What matters most to hours.**
- **Shown by code:** demand and units on a line drive nearly every count.
- **From my check (one seed, made-up goods):** fulfillment walking was about 28% of hours, handling by weight and volume 27%, fulfillment stops 19%, and packing 11%. The first report's goods gave 34%, 17%, 22% and 15%, so shares depend on the goods.
- **My judgement:** `ful_lines`, fulfillment `vx`, `stop_s`, `cart`, `aisle_bays`, `pack_s`, `coverage_days` and the store's weight formula matter most.

**For the user to decide (suggestions).**
- `lines_cv` of 0.1 looks low for the store: less than pure chance would give, and the older setting was 1/3.
- Three things cannot be set today: a wider spread of units on a line, a bad dock spell, and a surprise in demand or transit that planning did not expect.

Every low and high in the rows is assumed. Only the ranges for cart drop, cart collect, aisles to a swap point and usable cart share come from earlier notes, which also mark them assumed.

## Rows

### READ FIRST: how to read the notes

MULTIPLY = reprices work that already happened. COUNTS = changes picks, puts, trips, cart changes or walks. MISSED = can change units missed. CLOCK = the time matters only if work crosses the end of the day or changes the order loads become ready. 'Usual strategy' = naive bins, first trailer to arrive, aisle by aisle picks. Under the 'least' and 'share' bin rules the pick, put and digging times also choose bins. MY CHECK = naive strategy only, 500 made-up items (my own set, not the first agent's), 40 days, in memory; no strategies compared and no repo file changed. One-input checks used seed 1 and 100 days of history. Averages use 10 seeds. It tests code paths and is not a finding about the real goods.

**Where:** Optimization/operation/small.py; Optimization/simconfig/tasks.py; Optimization/operation/stocking.py; Warehouse/placement/naive.py

### Demand level: store_lines, ful_lines, items

store_lines 0.012 and ful_lines 0.7 lines/item/day; items 500 (all declared). About 6 store lines and 293 fulfillment lines a day (418 of 500 items are sold in both, ticket 25). Only the daily total varies, through lines_cv; there is no weekday, season or trend. Affects COUNTS and MISSED. Stock, building and dock are sized from the same rates, so capacity grows with demand. CORRECTED: demand level is not a strong driver of misses here. In my check, doubling ful_lines raised hours from 5.05 to 8.16 a day and left misses level (17.4 and 17.3).

**Where:** small.py USUAL, build; orders.py Customers.day; issues/25

**Suggestion, not decided:** ASSUMED: store_lines 0.006 to 0.024; ful_lines 0.35 to 1.4; items 300 to 1,000 (a size choice). Testing a demand surprise needs the building, stock and dock held fixed, which the code does not offer.

### Day-to-day swing: lines_cv

0.1 x (assumed). Natural variation NOW: each day's lines are one normal draw, at least 1, separately for each channel. Affects COUNTS and MISSED. For 6 store lines a day the spread is 0.6 line; pure chance (Poisson) would give 2.4. For fulfillment it is about 29 lines against 17 by chance. Older settings: 1/3 store, 1/4 fulfillment. One value serves both channels. CORRECTED: the first agent's one-seed rise in misses did not repeat. Over 10 seeds, misses averaged 15.8 at 0, 17.4 at 0.1 and 17.8 at 0.35.

**Where:** orders.py day; small.py; assets/cart-swap-equations.md section 2

**Suggestion, not decided:** ASSUMED: 0.05 to 0.35. Consider one value for each channel.

### Order size: store_order_lines, ful_order_lines

6 and 2 lines an order (assumed; ticket 25 says not yet put to the user). Natural variation NOW: 1 + a Poisson draw, and the day's last order takes what is left (store average 4.1). The day's total lines do not change. Affects COUNTS and MISSED through which items are ordered together. Also feeds the 'ordered on the same day' estimate that only 'least' and 'share' read. In my check store sizes 3, 6 and 12 gave 14.6, 17.4 and 13.4 misses: no clear direction.

**Where:** orders.py _more, day, day_lift; issues/25

**Suggestion, not decided:** ASSUMED: store 3 to 12; fulfillment 1.2 to 4.

### In the goods, not in USUAL: units on a line, popularity, size, weight, links, agreement across channels

Fixed by the catalogue and pinned by a fingerprint; extra to the 110. Units on a line carry natural variation NOW: max(1, Poisson), so the spread is narrow. Fulfillment averages 1.37 units (rate 1), the store about 10 (assumed, accepted by the user). Ranks agree at 0.7 (assumed). Affects COUNTS and MISSED. The spread cannot be set apart from the average. ADDED: I widened the spread in memory at about the same average. Store misses over 40 days went from 17.7 (0.7% of store units) to 33.8 with a random rate of variance 0.1, and to 90.4 (3.7%) with variance 0.3. This supports ticket 21, which calls it the largest omission (1% planned became 2.5 to 4.8% in a toy).

**Where:** Warehouse/catalog/Demand.py LineDistribution; Warehouse/generation/generate_inventory.py sell_in_both_channels; issues/21, 25

**Suggestion, not decided:** ASSUMED: average fulfillment 1.1 to 2.5, store 5 to 15; spread from Poisson to about 2 to 3 times Poisson variance (needs a new line law); rank agreement 0.3 to 0.9.

### Trailer transit: lead_days

1, 1 or 2 days, each equally likely, mean 1.33 (assumed). Natural variation NOW: one draw for each trailer. CORRECTED: the draw belongs to the trailer's number, so strategies share the same list of draws, but trailer 12 need not carry the same goods or leave on the same day in both runs. Affects MISSED directly, and COUNTS through stock levels, which use the mean. Order to pickable is planned at 2.33 days with shelf_days, against 1.77 in ticket 05. In my check, (1,2,3) gave 22.0 misses and (1,2,4) gave 24.4, against 17.4, although stock was planned for the longer mean.

**Where:** small.py build lead_days, _Plan.lead; receiving.py _new_trailer; issues/08

**Suggestion, not decided:** ASSUMED: low (1,1,1); high (1,2,4) or (2,3,6). A surprise in transit, with stock still planned for the usual mean, cannot be set today.

### Stock floor: floor_lines

2 lines (assumed). No variation; a choice. Sets the least level and reorder point for each item. Split from the other stock inputs because it stands alone. A usual store item sells about 1.2 units in 10 days, against a floor of about 20 units, so the floor and not the days sets store stock. In my goods about 83% of store items have a level just one unit above the reorder point. Affects MISSED most of any setting I tried: 1, 2 and 4 lines gave 300, 17.4 and 0.4 misses. Hours moved little (4.97, 5.05, 5.09).

**Where:** Optimization/simconfig/coverage.py line_floor, stock_levels; small.py _Plan.level

**Suggestion, not decided:** ASSUMED: 1 to 4 lines.

### Stock days: coverage_days, safety_days, shelf_days

coverage_days 10 (declared); safety_days 2 (assumed); shelf_days 1 (assumed, planning only: it slows no goods). No variation; choices. By the code all reach COUNTS and MISSED through levels and lot sizes. CORRECTED: at the usual values their effect on misses is small, because the floor rules the store and nearly all misses are the store's. Misses over 10 seeds: safety 1, 2, 4 days gave 17.5, 17.4, 17.3; coverage 5, 10, 20 gave 17.0, 17.4, 18.4; shelf_days 2 gave 15.2. Coverage does move hours: 5.34, 5.05 and 4.70 a day.

**Where:** small.py _Plan.level, lot; coverage.py stock_levels, pipeline_qty

**Suggestion, not decided:** ASSUMED: coverage 5 to 20 days; safety 0.5 to 4; shelf_days 0.5 to 2.

### Dock: dock_load, part_pallet

dock_load 0.75 x (assumed in the file; stands in ticket 17). part_pallet 0.5 pallets/day (assumed), added to daily volume when the dock is sized. No variation: one daily limit for the whole run, with no bad spell. Affects MISSED and COUNTS through late goods. CORRECTED: the first report said the half pallet gives slack, so true load is below 0.75. It does not. Each trailer's last pallet is part empty and uses it up: in my check the dock ran at 0.78 after the first 10 days. ADDED: when a full day's last pallet lands exactly at the day's end, no packer can begin it until tomorrow. Dock loads 0.6, 0.75 and 0.95 gave 15.1, 17.4 and 23.6 misses.

**Where:** small.py build; receiving.py unload; clock.py Crew.start; issues/17, 21

**Suggestion, not decided:** ASSUMED: dock_load 0.6 to 0.95; part_pallet 0 to 1. A dock spell (ticket 17: half capacity for 10 days) has no input yet.

### Workers and day: packers, putters, pickers, day_hours

packers 2 for the site; putters 2 and pickers 3 in each channel; day_hours 10 h (all assumed). No variation, such as absence. They never multiply hours. CLOCK: unfinished packing or put-away waits, so MISSED can change. Packers can also change which goods share a cart. Pickers only change finish times unless goods move between channels. ADDED: day_hours also spreads the pallet landings, so a shorter day brings pallets closer together. In my check packers 1 or 3 and pickers 1 changed no event. One putter, or a day of 8 or 5 hours, shifted a few put-aways and left misses the same. One pair of putter and picker counts serves both channels.

**Where:** clock.py; packing.py; putaway.py work; picking.py work; receiving.py unload

**Suggestion, not decided:** ASSUMED: packers 1 to 4; putters 1 to 4; pickers 1 to 6; day 7.5 to 12 h.

### Building: headroom, aisle_bays, aisle_levels, ful_aisle_in

headroom 1.25 x (assumed); aisle_bays 50 bays = 200 ft (declared); aisle_levels 10 (declared, store only); ful_aisle_in 72 in (assumed). No variation; design choices. Affect COUNTS (distances, heights, aisles opened), and MISSED through stocking or full bins. Aisles come whole, so headroom 1.1 and 1.5 changed nothing in my check. aisle_bays sets both the one-way walk and the walk to the cart point: 25 bays cut hours from 5.14 to 4.60 on one seed.

**Where:** small.py build_aisles, _Plan.racks; models/pick.py swap_inches

**Suggestion, not decided:** ASSUMED: headroom 1.05 to 1.6; bays 25 to 75; levels 5 to 10; fulfillment height 72 to 96 in.

### Rules for shared items: shared, stocks, ful_space, store_keeps, opening

shared 'fits'; stocks 'worth'; ful_space 1.0 x; store_keeps 'level'; opening 'naive' (all declared). Choices, no variation. Affect COUNTS and possibly MISSED. At 'level' nothing is spare in ordinary running, so no goods move (ticket 08). opening makes no difference under naive bins: confirmed. ful_space does nothing when stocks is 'all'. In my goods the 'worth' rule kept every shared item at the usual times, so 'worth' and 'all' gave the same run; ticket 26 reports about 410 of 418 on the real small site.

**Where:** small.py; stock.py; stocking.py; experiment.py ONLY_IF_SHARED; issues/08, 26

**Suggestion, not decided:** The word settings are choices, so they have no low and high. ful_space ASSUMED 0.4 to 1.0.

### Bookkeeping: days, warm, history_days, unseen_orders

days 40; warm 10; history_days 400 days (declared); unseen_orders 0.5 orders (assumed). warm only changes the summary. The history is a random draw from the same demand law, so planned rates carry sampling error. CORRECTED: they are not quite free of bias, because an item never seen counts as half an order. ADDED: sampling error applies to lines and days ordered only; the average units on a line is taken as known exactly. history_days and unseen_orders reach COUNTS and MISSED through stock levels and the dock. The seed is needed for every run and is not in USUAL.

**Where:** small.py usual_rates, summary, DEFAULTS; experiment.py _decides

**Suggestion, not decided:** ASSUMED: days 40 to 200; warm 10 to 40; history 60 to 730; unseen 0.25 to 1.

### Only multiply, group 1: packing

Same in both channels: pack_s 5 s; awkward_extra 1 x (so doubled); long_side 24 in; long_ratio 3 x; heavy_weight 50; pace_pack 1 x. All designed. No variation. MULTIPLY item counts already known. No bin or stocking choice reads them. CLOCK exception: they decide when packs are ready, so they can change which goods share a cart, which load gets a bin first, or leave a pallet for tomorrow. A fulfillment item fits a 16 x 16 x 18 in bin, so the 24 in test cannot fire there. Confirmed: 30% higher values left every event the same.

**Where:** tasks.py PACK, SHARED; packing.py work

**Suggestion, not decided:** ASSUMED: pack_s 2 to 15 s; awkward_extra 0.5 to 3; long_side 18 to 36 in; long_ratio 2 to 5; heavy 30 to 70; pace 0.8 to 1.3.

### Only multiply, group 2: digging and the landing handoff

dig 1 x and pace_digging 1 x (designed); landed_s 0 s, one value for the site (designed). No variation. MULTIPLY. The naive bin choice and the stocking rule both leave digging out. landed_s is charged but takes no clock time. ADDED: landed_s is multiplied by the STORE's pace_handoff; fulfillment's has no effect on it. Digging time matters to the clock only if put-away runs past the day. It does change bins under 'least' and 'share'. Confirmed: events unchanged.

**Where:** tasks.py PUT, HANDOFFS; load.py Prices.reach, digging; handoffs.py; day.py Site.values

**Suggestion, not decided:** ASSUMED: dig 0 to 3; landed_s 0 to 120 s a pallet; pace 0.8 to 1.3.

### Multiply, but the stocking rule reads them: cart change

drop_s 30 s; collect_s 45 s; swap_group 10 aisles; spacing_ft 15 ft store, 8 ft fulfillment (all assumed); pace_drop and pace_collect 1 x (designed). No variation. MULTIPLY the number of cart changes, which they do not alter. They reach COUNTS and MISSED by changing which items fulfillment stocks, or by the clock when goods move between channels. A saved run holds the distance already walked, so a new swap_group or spacing_ft needs that distance worked out again. Confirmed: picks and puts unchanged at 30% higher. A nearer cart point does not always shorten the one-way walk: the equation has a term that grows as the group shrinks.

**Where:** tasks.py SWAP, AISLE_SPACING_FT; models/pick.py swap_inches; stocking.py Shelf.pick

**Suggestion, not decided:** ASSUMED (issue 21 and the cart swap note): drop 10 to 90 s; collect 15 to 120 s; swap_group 4 to 40. My guess: spacing 10 to 20 ft store, 6 to 12 ft fulfillment.

### Multiply, but the stocking rule reads them: other handoffs

ready_s, shelved_s and picked_s 0 s; pace_handoff 1 x (designed, 'not modelled yet'), in both channels. No variation. At 0 they add nothing and pace_handoff does nothing. If set, they MULTIPLY loads, packs or picks and can shift the stocking choice. Confirmed: shelved_s at 5 s dropped one item from fulfillment. ready_s also applies to carts moved from the store.

**Where:** tasks.py HANDOFFS; handoffs.py; stocking.py Shelf._each; day.py _move

**Suggestion, not decided:** ASSUMED: ready 0 to 300 s a load; shelved 0 to 10 s a pack; picked 0 to 10 s a pick.

### Multiply, but the stocking rule and the naive bin choice read them: walking and lifting

vx 3 ft/s store, 2 ft/s fulfillment; vy 2 ft/s store, 4 ft/s fulfillment; pace_walk and pace_lift 1 x (all designed). No variation. Used by pick, put, pallet, way out and cart change. The balance of walk against lift decides the quickest free bin, so COUNTS can shift. Confirmed: events changed. Halving vx in both channels raised hours from 5.05 to 6.38 a day and gave no clear change in misses. Time goes as one over speed, so a 20% spread adds about 4% to average time (ticket 21).

**Where:** tasks.py ACTIONS, channel_values; configs/store.py, ful_calibrated.py; load.py Prices.reach

**Suggestion, not decided:** ASSUMED: vx 2 to 4 store, 1.5 to 4 fulfillment; vy 0.5 to 2.5 store, 2 to 5 fulfillment; pace 0.8 to 1.3. Better entered as seconds a foot.

### Multiply, but the stocking rule and (in the store) the naive bin choice read them: time at the bin

stop_s 15 s store, 10 s fulfillment; label_s 0.5 s; cw 0.58 store, 0.7 fulfillment; cv 0.7 store, 0.09 fulfillment; put_stop 0.5 x; put_label 0.2 x; pace_stop, pace_label and pace_hands 1 x (all designed). No variation. The store's height factor makes them part of the bin choice. In a 72 in fulfillment aisle the factor is always 1, so there they reach COUNTS only through the stocking rule. Confirmed: raising fulfillment's stop_s and cv changed no event, and raising both channels' did. The label times did not move any bin at 30%, though the code reads them.

**Where:** tasks.py PICK, PUT, channel_values; load.py Prices.reach

**Suggestion, not decided:** ASSUMED: stop 8 to 30 s store, 5 to 20 s fulfillment; label 0.2 to 3 s; cw and cv 0.5 to 1.5 times usual; put_stop 0.3 to 1; put_label 0.1 to 1; pace 0.8 to 1.3.

### Multiply, but the stocking rule and the naive bin choice read them: pallet move

load_s 30 s; load_s_per_ft 1.5 s/ft; pace_equipment 1 x (designed). Fulfillment packs never go on pallets, so its three values do nothing. No variation. MULTIPLY store pallets put away. Seconds per foot are part of the bin choice. CORRECTED: load_s is not neutral in principle. It adds the same to every bin, but the stocking rule counts it as store put-away cost, so it can change what fulfillment stocks. Separately, CONFIRMED: with the stocked items the same, load_s still moved bins, and rounding the bin times to 7 decimals removed that completely. So it is exact ties broken by floating-point rounding.

**Where:** tasks.py PUT_PALLET; stocking.py Shelf.put; load.py Prices.reach; naive.py quickest

**Suggestion, not decided:** ASSUMED: load_s 15 to 90 s; per foot 0.5 to 4 s; pace 0.8 to 1.3. A small fix so equal bins tie exactly may be worth making; that is for the user to decide.

### Not a time: cart

125,000 cu in store, 25,000 cu in fulfillment (designed). No variation. Changes COUNTS directly: cart changes, loads and which goods travel together. Also scales digging and enters the stocking rule. Goods wait for a full cart, so a larger cart can delay slow goods and change MISSED. In my check 70% of the usual size raised hours from 5.05 to 5.56 a day.

**Where:** packing.py fill_carts; picking.py _swap; stocking.py Shelf

**Suggestion, not decided:** ASSUMED: 0.70 to 1.00 of the usual size (cart swap note).

### Delays: landed_delay_s, ready_delay_s, shelved_delay_s, picked_delay_s

All 0 s (designed, 'not modelled yet'); landed is one value for the site. No variation. They never add hours directly. landed and ready can push goods past the day's end and change COUNTS and MISSED: one hour of either changed events in my check. picked moves only the pickers' finish time, and moves between channels. shelved is recorded and read by nothing, so it has no effect at any value: confirmed.

**Where:** handoffs.py hand_over; stock.py receive; day.py

**Suggestion, not decided:** ASSUMED: landed 0 to 2 h; ready 0 to 2 h; picked 0 to 0.5 h. shelved: no point varying it.

### Equation shapes in each channel (extra to the 110)

Hands, store: cw x weight^1.5 + cv x log2(volume). Hands, fulfillment: cw x ln(weight) + cv x ln(volume). Height factor: 1.0 below 96 in, 1.2 below 240 in, 1.4 above. Fulfillment aisles are one way, store aisles two way. No variation. Hands and height MULTIPLY and enter the choices like the times at the bin. One way changes walks. An experiment file holds them as text with no source.

**Where:** tasks.py Values.hands, height, lane; configs/store.py; experiment.py to_text

**Suggestion, not decided:** ASSUMED: store weight power 1.0 to 1.5; top height factor 1.0 to 1.8. The 1.5 power makes heavy items dear, so it is worth asking the user about.

### Fixed in the code, not inputs

Sizes of bins, pallets (48 in cube) and trailers (26 pallets), and how far the 'least' rule looks (8). ADDED: pallets land evenly through the day; trailers are unloaded last in, first out; the bin with the fewest units is picked first; debts are filled before new orders; goods shelved today are picked from tomorrow; carts and pallets fill by volume alone. These shape COUNTS or MISSED and are not in an experiment file. Unloading has no time, by decision.

**Where:** Inbound/trailer.py; receiving.py unload; shelves.py take; stock.py; Warehouse/placement/least_labour.py LOOK
