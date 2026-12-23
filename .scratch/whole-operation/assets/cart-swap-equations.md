# Cart swap: formulas, inputs and evidence

For [Model the cart swap](../issues/18-model-the-cart-swap.md). Derived 2026-12-23 in three parts, each checked by a
second reader, then combined. To try it, open [the calculator](cart-swap-calculator.html), a second
implementation that matches every test value in section 1. A separate replay of the cart rule with other
random picks gave 170.0 store and 878.0 fulfillment swaps, as the formula does. In section 3 "person walks
back at 3.9 ft/s" reads +1.1%; the calculator gives +1.2%.

**Main result.** The lane rule decides most of it. With today's one-way fulfillment lanes, a picker who must follow the direction needs about 297 s per swap, against 240 s charged now. That adds about 14 h a day, or 8% of pick hours. If carts may go against the flow, the change is a saving of 11 to 23 h. The store is less sensitive: 153 to 187 s against 300 s today, saving 5 to 7 h, or 3 to 4%.

Letting only the *person* walk back does not halve the time, as the stocktake says. It saves almost nothing unless they walk faster without the cart.

**Labels:** [code] read in the repo. [recorded] from a past run. [calc] calculated here. [sourced] published. [assumed] no source. No simulator run was made, so the checks below test arithmetic, not a real warehouse.

---

## 1. The formula set

### Count: one continuous cart, starting each day empty
```
r = m(1 + c²)/2           swap at the first pick that does not fit (today's rule)
r = ru                    fill the cart first, splitting a pick between carts
K = max(0, A/(f - r) - 1/2)
```
- **Use it only for smooth pick sizes with r of about 0.10 or less.** Outside that, replay the cart rule. A seeded 200,000-pick replay in JavaScript takes about 20 ms [calc].
- **Where the simple form fails [calc]:** +20% when every pick is a third of a cart, +29% at average 40% with spread 1, and +33% at average 25% with spread 1.5.
- **Pick larger than a cart:** charge `ceil(v/C)` swaps, where v is the pick's volume and C the cart's. Today's code charges one [code: `Warehouse/kernel/cost_model.py:278-290`]. It cannot happen at today's sizes, but a smaller-cart slider could trigger it.

### Time for one swap
```
T = W + X + 2y/vy + drop + collect + split
```
| Lane rule | Lane walk W, mean | Variance of W |
|---|---|---|
| Two-way, points at the mouth | L/v | L²/(3v²) |
| Points at both ends, carts may go either way | L/(2v) | L²/(12v²) |
| One-way, follow the direction | 2L/v | 0 |
| One-way, person walks back, carts may not | L/v + L/vf | 0 |
| One-way, only the empty cart comes back | L/v | L²/(3v²) |

- **Walk to the swap point:** D = G·p/2 and X = D/v, with variance D²/(3v²). For "follow the direction", X = (D + p²/D)/v.
- **Climb variance:** (2·sy/vy)².
- **Uneven swap positions:** replace the lane averages with a weighted sum over the 50 bays.
- **Split:** pick intercept × height factor × share of swaps that split a pick. It is zero under today's rule.
- **Runner brings the cart:**
  - Picker time = (drop + collect)/2 + 2y/vy.
  - Runner time = L/v + D/v + drop + collect.
  - Both are labour. The runner's walk between jobs is not included.

### A day
```
Mean hours             H = K·T/3600
Spread, lines fixed    sqrt(K·s² + φ·K·T²)/3600
Spread, normal days    sqrt(K·s² + (φ·K + (cv·K)²)·T²)/3600
```
Input uncertainty is a separate band. Draw every input's true average from its range, recalculate H, and show the middle 90%.

### Symbols
| Symbol | Meaning | Unit | Store | Fulfillment |
|---|---|---|---|---|
| A | cart loads picked per day (volume / cart volume) | loads | 153.8 | 848.4 |
| f | usable share of the cart | - | 1.00 | 1.00 |
| m, c | average pick as a share of the cart; its sd / mean | - | 0.110, 0.88 | 0.054, 0.52 |
| ru | average gap too small for one more unit | share | 0.0544 | 0.0199 |
| L | lane length | ft | 200 | 200 |
| v, vf, vy | speed with cart, without cart, lift | ft/s | 3, 3, 2 | 2, 2, 4 |
| y, sy | swap height, mean and sd | ft | 20, 11.5 | 3, 1.7 |
| G, p | aisles per swap point; lane spacing | -, ft | 10, 15 | 10, 8 |
| s | sd of one swap (root of the summed variances, including 30 s for drop + collect) | s | output | output |
| φ | count variance / count, lines fixed | - | 1.2 | 0.30 |
| cv | day-to-day swing in order lines | - | 1/3 | 1/4 |

A is set so K equals ten times the recorded 17.0 and 87.8 swaps a day. It is an input taken from a run, not a fitted constant. The report should calculate it from orders instead.

### Test values
Drop 30 s, collect 45 s.

| Channel and way | K | T (s) | sd (s) | Hours | Spread, lines fixed | Spread, normal days |
|---|---|---|---|---|---|---|
| Store, two-way, mouth | 170.0 | 186.7 | 52.2 | 8.81 | 0.76 | 3.0 |
| Store, both ends | 170.0 | 153.3 | 40.1 | 7.24 | 0.63 | 2.5 |
| Store, two-way, fill first (split 9 s) | 162.2 | 195.7 | 52.2 | 8.82 | 0.78 | 3.0 |
| Fulfillment, points at mouth, carts either way | 878.0 | 196.5 | 66.1 | 47.92 | 1.04 | 12.0 |
| Fulfillment, both ends | 878.0 | 146.5 | 43.2 | 35.73 | 0.75 | 9.0 |
| Fulfillment, follow direction | 878.0 | 297.3 | 32.2 | 72.51 | 1.37 | 18.2 |
| Fulfillment, only the empty cart comes back | 878.0 | 196.5 | 66.1 | 47.92 | 1.04 | 12.0 |
| Fulfillment, follow, fill first (split 4 s) | 865.1 | 301.3 | 32.2 | 72.40 | 1.37 | 18.2 |

**Independent check [calc].** I replayed whole days (600 store and 150 fulfillment days per case) from a freshly generated catalogue, with real bay positions.

| | Replay | Formula |
|---|---|---|
| Store swaps, lines fixed | 245.2, sd 17.9 | 244.7, sd 17.6 |
| Fulfillment swaps, lines fixed | 862.9, sd 16.1 | 862.1, sd 15.8 |
| Store swaps, lines varying | 241.2, sd 81.5 | 244.7, sd 83.6 |
| Fulfillment swaps, lines varying | 843.1, sd 223.3 | 862.1, sd 216.2 |

The varying-lines gaps are within sampling noise. 

---

## 2. Inputs

The ranges are for the **true average**. Swap-to-swap variation is a separate column.

| Input | Low | Likely | High | Natural variation | Source |
|---|---|---|---|---|---|
| Drop full cart, s | 10 | 30 | 90 | sd 30 for drop + collect | assumed; no published time found |
| Collect empty cart, s | 15 | 45 | 120 | included above | assumed; same |
| Speed with cart, ft/s: fulfillment | 2 | 2 | 3.9 | not modelled | likely = repo setting; high is an uncited vendor figure |
| Speed with cart, ft/s: store | 2 | 3 | 3.9 | not modelled | same |
| Speed without cart, ft/s | 3 | 3.9 | 4.9 | not modelled | assumed. A 2.4 million-pick study implies about 4.8 [sourced: Batt and Gallino]. Tables use the cart speed unless stated |
| Lift speed, ft/s | - | 2 store / 4 fulfillment | - | through height | repo setting |
| Lane length, ft | - | 200 | - | none | repo setting, `Optimization/config/settings.py:89` |
| Aisles per swap point | 4 | 10 | 40 | even spread over aisles | assumed |
| Lane spacing, ft | - | 15 store / 8 fulfillment | - | - | assumed; repo has no floor plan |
| Usable share of cart | 0.70 | 0.85 | 1.00 | - | assumed. Repo uses 1.00, and so do the tables |
| Pick size m, c | - | see section 1 | - | c is the variation | generated catalogue, not the reference one |
| Swing in order lines | - | 1/3 store, 1/4 fulfillment | - | this is the variation | repo setting |
| φ | - | 1.2 store, 0.30 fulfillment | - | this is the variation | calculated; other samples gave about 1.16 to 1.26 and 0.24 to 0.32 |

- **Published cross-check:** order-picking papers assume 180 s of set-up per *tour*, including paperwork. It is an assumption repeated between papers. Do not add it on top of drop + collect.
- **The ranges are lopsided.** The middle of the drop + collect range is 103 s, not 75 s. That alone adds 6.9 h in fulfillment and 1.3 h in the store.

**Middle 90% of daily swap hours from input uncertainty [calc]**

This varies drop, collect, cart speed and point spacing.

| | Cart 100% usable | Usable share also uncertain | Today's charge |
|---|---|---|---|
| Fulfillment, follow direction | 54 to 88 h | 62 to 108 h | 58.5 h |
| Store, two-way, mouth | 8.5 to 14.4 h | 9.9 to 18.0 h | 14.2 h |

So the *direction* of the change is not yet certain for either channel.

---

## 3. Effect of each choice on pick hours

**Basis:** recorded 40,000-item figures × 10. Pick hours are 163.9 h store and 168.6 h fulfillment. The fulfillment figure includes about 5.7 h of exit walk that the recorded total leaves out (my estimate). Rows change swap hours only, not normal aisle walking.

| Choice | Fulfillment, change from 58.5 h | Store, change from 14.2 h |
|---|---|---|
| Two-way, points at the mouth | -10.6 h, -6.3% | **-5.4 h, -3.3%** (today's layout) |
| Points at both ends, carts either way | -22.8 h, -13.5% | -6.9 h, -4.2% |
| One-way, follow the direction | **+14.0 h, +8.3%** (today's layout) | -2.2 h, -1.3%, plus a new exit walk on every aisle visit |
| One-way, person walks back, same speed | +13.8 h, +8.2% | n/a |
| One-way, person walks back at 3.9 ft/s | +1.9 h, +1.1% | n/a |
| One-way, only the empty cart comes back | -10.6 h, -6.3% | n/a |
| Runner brings the cart, total labour | -1.5 h, -0.9% (picker 9.5 + runner 47.6) | -3.6 h, -2.2% (picker 2.7 + runner 7.9) |

**Added on top, from today's layout (follow for fulfillment, mouth for the store)**

| Change | Fulfillment | Store |
|---|---|---|
| Fill the cart first | -0.1 h | 0.0 h |
| Cart 85% usable | +13.3 h, +7.9% | +1.8 h, +1.1% |
| Cart 70% usable | +32.7 h, +19.4% | +4.4 h, +2.7% |
| Drop 90 s instead of 30 | +14.6 h | +2.8 h |
| Collect 120 s instead of 45 | +18.3 h | +3.5 h |
| Swap point every 40 aisles instead of 10 | +14.5 h | +3.5 h |
| Speed 3 ft/s in fulfillment | -18.0 h | - |
| Crossing halfway along the aisle (L = 100 ft) | -24.4 h | -1.6 h |

The usable-share rows compare with a full cart. Today's fixed charge would also rise with more swaps.

---

## 4. Contradictions I settled

1. **"Walk back without a cart" is 2 lane lengths, not half of one.** The full cart must leave at the exit and the empty one must enter at the entrance. The stocktake's 149 s row needs carts exempt from the direction too.
2. **The 8% undercount belongs to the store, not fulfillment.** A fulfillment bin holds at most 18% of its cart [code], and picks average about 5%. The present formula is about 9% low for the store and 1.5% low for fulfillment.
3. **What the corrected count explains.**
   - Store: 15.1 swaps becomes about 17.1 after matching units, against 17.0 recorded. This is encouraging, but part may be luck, because several free starting carts lower the recorded count.
   - Fulfillment: 75.1 becomes about 77, against 87.8. **About 12% is still unexplained.**
4. **Store swaps: 170 or 245 a day?** Both sums are right. 170 is the recorded count × 10; 245 comes from a generated catalogue with bulkier goods per unit. I used 170 so that swaps and pick hours come from the same window. At 245 the store saving would be about 7.7 h.
5. **Daily spread with lines fixed was understated.** The time answer treated each bin visit as independent. One order line causes several visits, so the figures are 0.8 h store and 1.4 h fulfillment, not 0.3 and 0.9 h.
6. **Fill first or swap first barely matters to hours.** It saves about 5% of store swaps, but the second handling of split picks cancels it.
7. **Percentages for fulfillment were slightly high.** The recorded total omits the one-way exit walk [code: `.scratch/aisle-churn/assets/s06_terms.py`].
8. **The runner's saving was overstated.** The picker still climbs down and back up.
9. **No double charge if the new time replaces the fixed one.** The pick intercept does not include the swap [code].
10. **Leaving the empty cart at the exit and carrying goods to it is left out.** With roughly 10 bins per lane visit [calc], separate carrying trips cost more than two lane lengths.

---

## 5. Choices for the user

**A. In a one-way fulfillment lane, what may go against the flow?** This has the largest effect.
- Nothing: +14 h a day.
- The person, but not a cart: +14 h at cart speed, +2 h at a brisk walk.
- The person with an *empty* cart: -11 h.
- Any cart: -11 h with points at one end, -23 h with points at both ends.

**B. Where are the swap points, and who fetches the cart?**
- One end or both ends of the aisles. For the store, both ends save a further 1.6 h.
- How many aisles share a point: 10 is assumed; 40 adds 14.5 h in fulfillment.
- The picker fetches it, or a runner does. A runner frees the picker, but the hours mostly move to the runner.

**C. How full is a "full" cart?**
- 100% by volume, as the simulator assumes.
- 85%: about 18 to 20% more swaps.
- 70%: about 45 to 50% more swaps.

**D. Should put-away carts be charged for reloading at the dock?**
- No, as today: the charge is 0 s, and the default setup has no put-away cart at all [code].
- Yes: about 885 fulfillment reloads a day [calc], so each 60 s adds about 15 *put-away* hours. The store's share is unknown. Each put already pays for walking from the aisle mouth to the bin, so charge only the dock trip and the cart change. Pallets on a forklift have no cart swap.

**Small effect; any answer is safe for hours**
- Fill first or swap first: about 0.1 h or less.
- Charging the last cart's drop each evening: one extra drop per channel.
- Whether a put-away cart starts each day empty, as the picking cart does: about half a reload per stream. The code treats the two differently today.

Already settled and kept: waiting for a cart affects finish time only.

---

## 6. Still unknown, and what the thin slice must confirm

**Unknown**
- Real drop and collect times. A short stopwatch study would replace the weakest inputs.
- Real walking speeds. Fulfillment walkers are set slower than store pickers, with no reason found.
- Floor layout: swap points, lane spacing and any mid-aisle crossing.
- Where 240 s and 300 s came from.
- The 12% gap in fulfillment swaps.
- Pick sizes in the reference catalogue. The data drive was not available.

**The thin slice should confirm, in this order**
1. **Pick volumes:** log each visit's volume and feed the run's own values into the formula.
2. **Swap count:** one continuous cart in fixed aisle order. It must not change with the number of pickers. Fixed order groups similar bins, and in tests with a few very large picks, order moved the count by more than 10%.
3. **Where swaps happen:** bay, height and aisle, for each placement rule. If swaps cluster near the mouth, two-way and both-ends times change, while follow-direction does not. This could affect which policy wins.
4. **Seconds per swap,** then total hours, then daily spread.
5. **The tenfold scaling** from 40,000 to 400,000 items.

**When building it**
- Give picking its own count function. `expected_swaps` also counts trailer pallets [code: `Optimization/simconfig/models/inbound.py`], and changing it in place would move those numbers. Pallets need their own formula: the sum over lots of units / whole units per pallet.
- The flat charge is also used in both pick loops, picker balancing, the cart-aware placement score, `Optimization/metrics/Workload.py` and the staffing formula. All must change together.
