# Give every input a value, a spread and a certainty

Type: grilling
Status: resolved
Blocked by: 03, 23

## Question

HITL. For each input: its usual value, how much it naturally varies, how sure we are of it, and where that
comes from?

Settled: natural variation and uncertainty are carried and shown separately; values start from today's settings
and are marked "assumed" until measured. From [the stocktake](../assets/formula-inventory.md):

- No formula carries uncertainty today, and few carry the natural variation of times.
- **Units per line is the largest omission.** The formulas assume a narrow spread. A wider one with the same
  average raised a planned 1% of misses to between 2.5% and 4.8%.
- Speeds are entered as seconds per foot: a 20% spread in speed adds about 4% to average time.
- Dock load is very curved: 0.04 of doubt turns a 10-day recovery into 7 to 15 days.
- Some constants came from runs and must be derived or declared: 8% pack loss, 0.45 spread of door time, the
  1.02 load ratio.
- No source yet: demand skew, how far items are popular in both channels, how often a dock spell happens, put
  speeds, cart swap parts.

Output: one table of inputs, ready for sliders. Any real timings the user has go in here.

From [Model the cart swap](18-model-the-cart-swap.md): drop 30 s (10 to 90), collect 45 s (15 to 120), aisles per swap point 10 (4 to 40), all assumed. The user
accepts assumed distributions as long as every number can be traced to its source; see [Design the core modelling module](22-design-the-core-modelling-module.md).

From [Compose costs from actions](23-compose-costs-from-actions.md): values, spreads and certainty belong to actions, so this waits for the list of them.

From [Compose costs from actions](23-compose-costs-from-actions.md): present task times are "designed" by the user, a source of its own beside assumed and measured. New
starting numbers to review: pallet move 30 s + 1.5 s per ft; packing 5 s an item, doubled when awkward; the limits
24 in, 3 times and 50.

## First group: what moves missed units

Measured 2026-12-24 with `units.py` (no bins, putters or strategies compared), 500 items, days 31 to 130, 12 seeds each, one input changed at a time. Plus or minus is a 95% range for each line by itself. Stock levels are planned for the average
transit time, and the building and dock follow the plan; the spread of units on a line is not planned for.

| setting | store missed | fulfillment missed | all missed | stock held |
|---|---|---|---|---|
| **usual** | 0.39% ± 0.09 | 0.03% | 0.08% ± 0.01 | 1.00 |
| least stock 1 line | 9.93% ± 0.35 | 0.24% | 1.54% ± 0.06 | 0.67 |
| 1.5 lines | 1.84% ± 0.29 | 0.07% | 0.31% ± 0.04 | 0.83 |
| 3 lines | 0.02% | 0.00% | 0.00% | 1.33 |
| 4 lines | 0.01% | 0.00% | 0.00% | 1.66 |
| units on a line vary 1.5 times as much | 0.65% ± 0.16 | 0.06% | 0.14% ± 0.03 | 1.00 |
| 2 times | 0.90% ± 0.17 | 0.08% | 0.19% ± 0.03 | 1.00 |
| 3 times | 2.06% ± 0.48 | 0.20% | 0.45% ± 0.07 | 1.00 |
| 5 times | 4.64% ± 0.61 | 0.46% | 1.03% ± 0.12 | 1.00 |
| transit always 1 day | 0.28% ± 0.10 | 0.02% | 0.06% ± 0.02 | 0.99 |
| 1, 2 or 4 days | 0.64% ± 0.14 | 0.10% | 0.17% ± 0.03 | 1.03 |
| 2, 3 or 6 days | 0.92% ± 0.15 | 0.15% | 0.25% ± 0.04 | 1.07 |
| dock load 0.6 | 0.34% ± 0.10 | 0.03% | 0.07% ± 0.01 | 1.00 |
| 0.85 | 0.41% ± 0.09 | 0.04% | 0.09% ± 0.02 | 1.00 |
| 0.95 | 0.45% ± 0.09 | 0.06% | 0.11% ± 0.02 | 1.00 |

So least stock and the spread of units on a line matter most, then transit, then the dock.

**Agreed with the user, 2026-12-24 ("All as you said").** All assumed; no real figures were given. They are in `small.USUAL` and `small.RANGES`.

| input | low | usual | high |
|---|---|---|---|
| least stock, order lines | 1.5 (1 for the lower-availability ablation) | 2 | 3 |
| spread of units on a line, as variance over chance | 1 | **2, was 1** | 5 |
| transit, days, each equally likely | 1 | 1, 1, 2 | 1, 2, 4 |
| dock load | 0.6 | 0.75 | 0.95 |

The order-to-shelf delay is 2.33 days; the 1.77 of an earlier ticket is retired. **To know:** with 2 lines held about 99.9% of units were filled at the old spread, above the 99% first planned for. Results quoted before today used a spread of 1.

## Second group: demand and stock

Measured 2026-12-24 with `labour.py`, naive put only, 500 items, days 31 to 130, 8 seeds each, one input changed at a time from the usual values agreed above. Changes are against the usual run with the same seed, plus or minus a 95% range for
each line by itself. Usual: 6.71 hours a day, 0.193% of units missed. The plan (stock, building, dock) follows each setting, except that swings from day to day are not planned for.

| setting | hours | units missed, points | stock held |
|---|---|---|---|
| store_lines 0.006 | -8.2% ± 0.5 | -0.070 ± 0.043 | 1.00 |
| store_lines 0.024 | +17.1% ± 0.8 | +0.243 ± 0.090 | 1.01 |
| ful_lines 0.35 | -38.3% ± 0.3 | +0.141 ± 0.050 | 0.85 |
| ful_lines 1.4 | +71.2% ± 0.4 | -0.078 ± 0.017 | 1.31 |
| day_swing 0.15 | +0.3% ± 1.2 | +0.039 ± 0.068 | 1.00 |
| day_swing 0.3 | +1.0% ± 1.9 | +0.043 ± 0.054 | 1.00 |
| store_order_lines 3 | +0.3% ± 0.3 | +0.013 ± 0.062 | 1.00 |
| store_order_lines 12 | 0.0% ± 0.5 | -0.010 ± 0.034 | 1.00 |
| ful_order_lines 1.2 | 0.0% ± 0.5 | +0.017 ± 0.021 | 1.00 |
| ful_order_lines 4 | 0.0% ± 0.4 | +0.025 ± 0.039 | 1.00 |
| coverage_days 5 | +5.6% ± 0.5 | +0.101 ± 0.017 | 0.88 |
| coverage_days 20 | -3.4% ± 0.4 | -0.030 ± 0.017 | 1.25 |
| safety_days 1 | +0.9% ± 0.3 | +0.036 ± 0.016 | 1.00 |
| safety_days 4 | -0.8% ± 0.2 | -0.023 ± 0.008 | 1.00 |

**Agreed with the user, 2026-12-24.** All assumed.

| input | low | usual | high |
|---|---|---|---|
| store lines, for each item each day | 0.006 | 0.012 | 0.024 |
| fulfillment lines, for each item each day | 0.35 | 0.7 | 1.4 |
| days of demand bought at a time | 5 | 10 | 20 |
| safety days | 1 | 2 | 4 |

Left at their usual values: lines in an order (no change could be told from chance) and swings from day to day (pure chance, decided in ticket 10).

## Third group: task times and carts

Measured 2026-12-24 as the second group was (naive put, 500 items, days 31 to 130, 8 seeds, same seed against same seed), each change made in both channels. Usual: 6.71 hours a day. A pace multiplies the time, so 1.3 is 30% slower.

| setting | hours |
|---|---|
| walking pace 0.8 / 1.3 | -7.7% ± 0.1 / +11.8% ± 0.2 |
| stop pace 0.8 / 1.3 | -4.2% ± 0.1 / +6.2% ± 0.1 |
| handling pace (weight and volume) 0.8 / 1.3 | -3.7% ± 0.3 / +5.9% ± 0.2 |
| packing pace 0.8 / 1.3 | -1.9% / +2.9% |
| lifting pace 0.8 / 1.3 | -0.5% ± 0.1 / +0.6% ± 0.1 |
| setting and raising a pallet 0.8 / 1.3 | -0.4% / +0.5% |
| cart change, drop and collect: 10 and 15 s / 90 and 120 s (usual 30 and 45) | -4.0% / +10.3% ± 0.2 |
| aisles that share a cart exchange point: 4 / 40 (usual 10) | -0.9% / +4.9% ± 0.1 |
| cart 0.7 of its usual size | +13.7% ± 0.2 |

**Checked by two others.** On 4 seeds and 5 settings (cart size, both exchange distances, the slow cart change, slow walking) the full site gives the same change in hours to within 0.1 point. The two share the orders, stock levels and task times, so
that does not check those. **No effect on missed units is shown**, with 17 settings tried; the one that looked clear went away on 12 new seeds.

**These times also choose what fulfillment stocks**, by the stocking rule, so the hours hold both the time itself and that choice: slow walking takes the items stocked there from 409 to 385 of 418, the small cart to 383. With the stocked items held
as they were, on 4 seeds, the small cart costs 15.2% and not 13.8%, slow walking 11.2% and not 11.8%. The cart size is one number for picking and put-away, and it also sets how long digging takes.

**Agreed with the user, 2026-12-24.** All assumed; the designed times stay the usual ones. In `small.TIME_RANGES`, one changed at a time, in both channels.

| input | low | usual | high |
|---|---|---|---|
| pace of walking, stopping, handling and packing, each by itself | 0.8 | 1 | 1.3 |
| cart change, drop and collect together | 25 s | 75 s | 210 s |
| aisles that share a cart exchange point | 4 | 10 | 40 |
| how full a cart gets | 70% | 100% | none |

Left at their usual values: lifting, and setting and raising a pallet. Look at them again with rules that choose bins by those times. What fulfillment stocks still follows the times, and the report shows that apart from the time itself.

## Fourth group: the building and the crew

Measured 2026-12-24 as the third group was. Usual: 6.71 hours a day, 0.193% of units missed. The building is sized to the stock each time, in whole aisles.

| setting | hours | units missed, points |
|---|---|---|
| aisles of 25 / 75 bays (usual 50) | -15.5% ± 0.2 / +14.4% ± 0.2 | none shown |
| store aisles 5 levels high (usual 10) | -1.1% ± 0.3 | none shown: +0.016 on 8 seeds, +0.004 ± 0.007 on 12 new ones |
| fulfillment aisles 96 in high (usual 72) | -0.1% ± 0.1 | none shown |
| spare bins 1.05 / 1.6 (usual 1.25) | 0 / -0.1% ± 0.1 | none shown |
| 1 worker for each job, 7.5-hour day | 0.0% ± 0.1 | none shown |
| 1 putter in each channel, 3-hour day: 56% busy in fulfillment | +0.1% ± 0.1 | none shown |
| 2.25-hour day: 74% | +0.2% ± 0.1 | none shown |
| 1.75-hour day: 95% | +1.2% ± 0.3 | +0.042 ± 0.025, and +0.041 ± 0.024 on 12 new seeds |

Checked by another on 4 seeds and 5 settings (both aisle lengths, 5 levels, the two shortest days): the full site gives the same change in hours to within 0.003 hours a day.

- **Aisle length is a walking cost.** Fulfillment aisles are one-way, so every entry walks the whole aisle, and a cart change there walks two. Holding the stocked items as they were changes the effect little. It is about the same at 2,000 items.
- **Walking from one aisle to the next is not charged** (`models/put.py` counts it inside the stop time), so more and shorter aisles look better than they are: very roughly 0.27 of the 1.03 hours saved at 25 bays, by hand and not by a run.
- **The number of pickers can change nothing** while goods are not moved between channels, and the number of packers almost never does.

**Agreed with the user, 2026-12-24.** User: "Q1: store aisle should also be one way. Q3: the dynamic assignment of all the staffing splits is what will be calculated when we can create a formula. All else as you said."

- **Every aisle is one-way, the store's too.** A pallet put away walks its whole aisle, as a cart does.
- **Aisle length:** 25 / **50** / 75 bays. In `small.RANGES`.
- **Heights and spare bins** stay at their usual values. Look at the heights again with rules that choose bins by them.
- **The crew is not an input to vary.** How staff are split between departments, moving as the work does, is to be worked out by a formula from the work. Until then today's crew stands in, which holds nothing back at this site, and the
  test with putters 95% busy is dropped.
- **The walk between aisles** stays inside the stop time. It can be charged apart (`between_aisles`, `small.WALK_BETWEEN_AISLES`), from one aisle's number to the next. The rules for bins are not told of it, so the same moves are priced. To be tried
  in the experiments, to see whether it changes which rule wins. It is charged on top of the stop, which is not made shorter, so hours with it on err high. Not counted: walking along an aisle to reach the right end of the next.

**What one-way store aisles change**, naive put, 500 items, days 31 to 130, 8 seeds against the same seeds:

| setting | hours a day | against usual |
|---|---|---|
| **usual, all aisles one-way** | 6.92 | |
| store two-way, as before | 6.71 | -2.9% ± 0.2 |
| walk between aisles charged | 7.01 | +1.3% ± 0.0 |
| 25 bays | 5.80 | -16.2% ± 0.2 |
| 75 bays | 8.08 | +16.8% ± 0.2 |
| 25 bays, walk charged | 5.96 | -14.9% against the usual length with the walk charged |
| 75 bays, walk charged | 8.13 | +16.1% against the same |

No change in units missed is shown. The labour equation and the full site, on 3 seeds with and without the walk, agree to within 0.22% on total hours and exactly on units missed; the store's own parts to within 1.2%. **The tables of the four groups
above were measured with two-way store aisles** and were not run again; the ranges do not rest on their exact values.

## Resolution

The inputs that matter have a usual value, a low and a high, in `small.RANGES` and `small.TIME_RANGES`, every one of them assumed. The rest keep their usual values. Chance (which items are ordered, how many, and when trailers come) is drawn in every
run and reported as an interval; how sure we are of an input is shown apart, by its low and high, one input at a time.
