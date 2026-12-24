# Check: the hours of every department, from the inputs alone

Four checks. The first is of a statement since replaced, "goods are spread evenly over the bins ever in use"; the second and third are of parts of the naive put's rules, and the fourth, of all of them, is what stands now.

For [Model the operation step by step, from one bin](../issues/27-model-the-operation-step-by-step.md). **The plan was written on 2026-12-24 before any of these runs.**

## Plan

**Formula:** `Optimization/operation/labour.py`: the site's own rules on units (`units.py`) say what is packed, put away and picked each day; goods are taken to be spread evenly over the
bins ever in use at once, which fill the aisles one after another; hours are times done x seconds. Nothing comes from a run. Orders, trailers and lots are those of
the run it is compared with, so chance in demand is not an error.

**Known beforehand:** it was looked at on seeds 1 to 4, 500 and 2,000 items, while it was written. The total was 2 to 3% high at 500 items, where the store's aisles are half empty, and within 1% at 2,000.
Two statements were changed for reasons seen there: goods stay spread over every bin they ever used, and putters walk only as far as goods reach.

**Checked,** run less formula, for days 1 to 10, 11 to 30 and 31 to 130: total hours; and for days 31 to 130 the hours of put-away, picking and cart changes in each channel, and units missed in each channel. All intervals
of a setting hold together at 95%.

**Runs:** the naive put, 130 days.

1. 500 items, usual, seeds 2001 to 2040
2. 500 items, carts of 0.7, `units_spread` 3, seeds 2001 to 2040
3. 2,000 items, usual, seeds 2001 to 2012

**Expected:** errors will be measured, since where goods lie is only roughly right: totals within 3% at 500 items and 1.5% at 2,000; fulfillment closer than the store; misses the same in most runs.
**Not to be changed after seeing the runs:** the formula, settings, seeds, days.

## Result, 2026-12-24

As expected in kind: small errors, nearly all measured, and the store worse than fulfillment. The plan, formula and units layer were the same files, byte for byte, before and after. Error is run less formula, as part of
the run; minus means the formula says too much.

| error between | 500 items, 40 runs | 500, small carts and wide units, 40 | 2,000 items, 12 runs |
|---|---|---|---|
| total hours, days 1 to 10 | -2.8% and -1.8% | -3.2% and -2.8% | -1.0% and -0.5% |
| days 11 to 30 | -2.5% and -1.6% | -2.8% and -2.6% | 0.0% and +0.2%, none found |
| days 31 to 130 | -1.7% and -1.4% | -2.2% and -2.1% | -0.1% and +0.1%, none found |
| store put-away | -12.3% and -10.2% | -11.9% and -11.2% | -1.9% and -1.1% |
| store picking | -7.1% and -5.8% | -6.4% and -6.0% | -1.4% and -1.0% |
| fulfillment put-away | +1.0% and +1.4% | +0.6% and +0.8% | +2.2% and +2.4% |
| fulfillment picking | -0.8% and 0.0%, none found | -0.3% | -1.7% and -1.3% |
| fulfillment cart changes | none found (0.15%) | none found (0.05%) | none found (0.04%) |

- **Units missed** were the same in all 80 runs at 500 items and in 10 (store) and 11 (fulfillment) of 12 at 2,000. Packing is the same by construction.
- **The total at 2,000 items is helped by errors that cancel:** fulfillment's put-away is too low by 2.3% and the store's hours and fulfillment's picking are too high.
- **The store's error is where goods lie:** at 500 items its aisles are half empty and the naive put stays near the front of them. It shrinks as aisles fill.

**What it does not show:** other rules for bins, which would need their own statement of where goods lie; anything where putters nearly fall behind, where the estimate of a load's time matters most; that the task times are
those of a real site.

**Corrected in review:** the store's error was not that goods stay near the front. The naive put fills the low levels first and so runs farther along an aisle; most of the error was height, through
the height factor. That led to the second statement.

# Second check: the naive put's own rules

**The plan was written on 2026-12-24 before any of these runs.**

## Plan

**Formula:** `Optimization/operation/labour.py` with `places.Naive`: a pack goes to the lowest-numbered aisle with a free bin of its kind; of an aisle the bins quickest for the putter are in use, as many as were ever
in use there at once; a cart is worked aisle by aisle. The rest is as before, and nothing comes from a run.

**Known beforehand:** written after the first check and its review, and looked at on seeds 1 to 4: totals 0.5 to 0.8% high at 500 items and 0.1 to 0.5% at 2,000.

**Checked and runs:** as in the first check, on seeds 4001 to 4040 (500 items, usual), 4001 to 4040 (500, small carts and wide units) and 4001 to 4012 (2,000). **And one it has never seen:** nothing stocked in fulfillment (`ful_space` 0), where all work is
in the store and the first statement was 12% off: 500 items, seeds 4001 to 4012.

**Expected:** small errors, most of them measured: totals within 1%, and each department within 3%, in the three settings; within 3% in the fourth.
**Not to be changed after seeing the runs:** the formula, settings, seeds, days.

## Result of the second check, 2026-12-24

104 runs; plan and formula unchanged before and after. **As expected in the three settings, and refuted in the fourth.** Run less formula, minus meaning the formula says too much:

| error between | 500 items, 40 runs | 500, small carts and wide units, 40 | 2,000 items, 12 | nothing stocked in fulfillment, 12 |
|---|---|---|---|---|
| total hours, days 1 to 10 | -0.9% and -0.7% | -1.2% and -1.0% | -0.5% and -0.1% | **-8.6% and -7.6%** |
| days 11 to 30 | -0.8% and -0.7% | -1.0% and -0.8% | none found (0.2%) | **-8.2% and -7.0%** |
| days 31 to 130 | -0.6% and -0.5% | -0.7% and -0.6% | -0.2% and -0.1% | **-7.3% and -6.7%** |
| store put-away | -1.6% and -1.1% | -2.8% and -2.3% | +1.0% and +1.5% | **-13.5% and -12.6%** |
| store picking | -1.9% and -1.6% | -1.8% and -1.5% | -0.8% and -0.5% | **-5.7% and -5.0%** |
| fulfillment put-away | -0.7% and -0.6% | -0.6% and -0.5% | -0.5% and -0.4% | |
| fulfillment picking | -0.3% | -0.3% | -0.3% | |

Units missed were the same in every run in the store and in 103 of 104 in fulfillment.

**Why it was refuted.** Goods lie where the formula says, but puts and picks are not evenly among them. A put takes the quickest bin that is free, and the newest pack is emptied first, so the quick bins turn over again and again while
the opening stock stays in the others. Pallets are put about 500 inches in, where the formula said 1,100. With all the work in the store it shows; in the other settings it was hidden.

# Third check: each pack takes the quickest free bin

**The plan was written on 2026-12-24 before any of these runs.**

## Plan

**Formula:** as before, with `places.Naive` giving each pack the first free of its aisle's bins in the order of quickness from the mouth, and the bin offered again once emptied. No averages over an aisle are left. What is still
assumed: what is quickest is the same for every pack of a kind, and a putter with a cart judges it from the mouth and not from the last stop.

**Known beforehand:** looked at on seeds 1, 2, 6001, 6002 (500 items) and 3 (2,000): totals 0.2 to 0.8% high, 3.5% low in days 1 to 10 with nothing stocked in fulfillment, and the store's put-away 4 to 5% high.

**Runs:** the naive put, 130 days. (1) 500 items, usual, seeds 7001 to 7030; (2) 500 items, nothing stocked in fulfillment, 7001 to 7030; (3) 2,000 items, usual, 7001 to 7010; (4) **never looked at:** the slow commercial
warehouse, `store_lines` 0.048 and `ful_lines` 2.31, 500 items, 7001 to 7012.

**Checked:** as before. **Expected:** totals within 1% in days 31 to 130 and within 4% in days 1 to 10; each department within 7%, in all four.
**Not to be changed after seeing the runs:** the formula, settings, seeds, days.

## Result of the third check, 2026-12-24

82 runs; plan and formula unchanged before and after. **As expected in all four settings, the slow commercial warehouse included.** Run less formula, minus meaning the formula says too much:

| error between | 500 items, 30 runs | nothing stocked in fulfillment, 30 | slow commercial, 12 | 2,000 items, 10 |
|---|---|---|---|---|
| total hours, days 1 to 10 | -0.4% and -0.2% | +3.2% and +3.6% | -0.4% and -0.1% | -0.9% and -0.5% |
| days 11 to 30 | -1.0% and -0.7% | +1.2% and +1.5% | -1.0% and -0.7% | -0.9% and -0.6% |
| days 31 to 130 | -0.7% and -0.6% | none found (0.2%) | -0.8% and -0.7% | -0.7% and -0.6% |
| store put-away | -5.6% and -5.1% | -3.4% and -3.0% | -4.4% and -3.8% | -4.4% and -3.9% |
| store picking | +1.0% and +1.5% | +1.2% and +1.5% | +1.1% and +1.6% | +0.2% and +0.5% |
| fulfillment put-away | -1.3% and -1.2% | | -2.2% and -2.0% | -1.1% and -0.9% |
| fulfillment picking | -0.5% | | -0.8% | -0.6% and -0.5% |

Units missed were the same in all 72 runs at 500 items, and in 8 (store) and 10 (fulfillment) of 10 at 2,000.

The store's cart changes were too low in all four, by 0.6 to 2.1%. In the usual settings the store's put-away came out worse than in the second check; the gain was where nothing is stocked in fulfillment.

**Corrected in review: the totals were helped by errors that cancel.** Taken apart, the store's carts were 10 to 12.5% too high and its pallets 3 to 6.5% too low. Three things were not as the site does them: which of two equal packs is
emptied first (the lowest place, not the newer), the order of picks within a bay (from the end nearer to the platform, not from the lowest), and where a putter with a cart judges what is quickest (from where they stand, not from the mouth).
Nor is it so that the newest pack is emptied first: the smallest is, and of equal ones that in the lowest place. The quick bins are refilled 1.0 to 1.7 times as often as an even share, and what stays in the others is opening stock,
not goods that sell slowly.

**What it does not show:** any other rule for bins; sites where putters nearly fall behind; that the task times are those of a real site.

# Fourth check: the site's own rules throughout

**The plan was written on 2026-12-24 before any of these runs.**

## Plan

**Formula:** the three things above done as the site does them. One thing is still taken otherwise: what is quickest is the same for every pack of a kind, that of a typical one. And cart changes come from `CART_CHANGES`.

**Known beforehand:** looked at on the seeds of the third check's preparation: totals within 0.1% but for 0.8% in days 1 to 10 with nothing stocked in fulfillment; fulfillment's put-away and picking exact; the store's within 1% from day 11.

**Runs:** the four settings of the third check, on seeds 8001 to 8015 (500 items, each of three settings) and 8001 to 8006 (2,000). The store's put-away is also reported apart for pallets and carts, so that nothing can cancel unseen.

**Expected:** totals within 0.3% in days 31 to 130 and within 1.5% before; fulfillment's put-away and picking the same to 0.05%; the store's put-away, pallets and carts apart, and its picking within 1.5%.
**Not to be changed after seeing the runs:** the formula, settings, seeds, days.

## Result of the fourth check, 2026-12-24

51 runs; plan and formula unchanged before and after. **As expected in all four settings.** Run less formula, 95% intervals together in each setting of 15 runs. The plan had only 6 runs at 2,000 items, too few to tell chance from (10 are needed), so
those are given as the lowest and highest of the six; no runs were added.

| error between | 500 items | nothing stocked in fulfillment | slow commercial | 2,000 items, the six runs |
|---|---|---|---|---|
| total hours, days 1 to 10 | -0.42% and -0.04% | -1.13% and -0.44% | none found (0.20%) | -0.18% and -0.01% |
| days 11 to 30 | -0.22% and -0.04% | none found (0.24%) | none found (0.07%) | -0.10% and +0.04% |
| days 31 to 130 | none found (0.04%) | none found (0.17%) | -0.05% and 0.00% | -0.06% and 0.00% |
| store put-away, pallets | none found (0.61%) | none found (0.28%) | none found (0.36%) | -0.23% and +0.32% |
| store put-away, carts | +0.18% and +0.70% | +0.10% and +0.39% | none found (0.28%) | -0.57% and -0.27% |
| store picking | none found (0.37%) | none found (0.15%) | -0.24% and -0.04% | -0.25% and +0.01% |
| fulfillment put-away and picking | the same but for rounding | | the same but for rounding | the same |
| cart changes, both channels | none found (0.63%) | none found (0.27%) | none found (0.35%) | -0.51% and +0.58% |

Units missed were the same in all 51 runs. In brackets: the most an error not found could be. Pallets and carts apart are both close, so the store's put-away no longer rests on errors that cancel.

**What it means.** The formula follows each pack by the site's own rules, so it agrees with the site because it does the same, not because the hours follow from a few averages; the averages tried in the first two checks were not good enough. What it
adds is where every hour comes from, and one place (`places.py`) that a rule for bins changes.

**What it does not show:** any other rule for bins; sites where putters nearly fall behind; that the task times are those of a real site.
