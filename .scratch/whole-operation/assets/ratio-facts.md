# Facts behind the ratios that define a warehouse

For [Choose the ratios that define a warehouse](../issues/05-choose-the-scaling-ratios.md). Gathered
2026-12-22 at `b93a6516` by four readers, each checked by a second that tried to refute it, then
cross-checked. **[R]** recorded result, **[C]** read in code, **[D]** order script drawn with the repo's
sampler, no warehouse simulated, **[M]** rough throwaway availability model, not the simulator,
**[S]** public source, **[A]** arithmetic. k is demand as a multiple of today's.

## Why the dock gate sat at k = 2.31 and 29.6

**[R][A]** Both are the same ratio at about 1: unloading work arriving per day over what the dock can pass.
Both sizes have the same four doors, so the 40,000-SKU dock is about ten times less loaded; the rest is
channel mix and two slightly different measures. With no crew, today's 400,000-SKU dock load is about
0.50 of the doors. The recorded 0.85 is a crew figure. Load must be computed from arrivals at that demand,
not from k times today's: 2.2 times the demand brought 2.0 times the load.

## Today's warehouse against real ones

| order lines per SKU per working day | value | |
|---|---|---|
| store today | 0.0025 (one per 408 days) | about 8 times slower than the slowest site found |
| fulfillment today | 0.018 (one per 55 days) | matches one very large defence depot, about 0.02 |
| slowest commercial sites **[S]** | about 0.06 | 3.3 times fulfillment today, 24 times the store |
| large parts and industrial sites **[S]** | 0.13 to 0.3 | 7 times fulfillment and up |
| store ceiling, one picker per aisle **[R]** | about 0.025 to 0.03 | k about 10 to 13, one reading at each size |

A handful of sites, biased towards busy ones. Rates are my division of published counts.

## Demand skew is not fixed today

**[D]** Items bought together boost each other, and the boosts compound on busier days. Redrawn with
separate seeds on a rebuilt 40,000-SKU catalogue:

| share of lines on the top 20% of SKUs | k = 1 | k = 4 | links off, k = 1 |
|---|---|---|---|
| store | 48% | 61% | 40% |
| fulfillment | 26% | 22% | 38% |

Published: 72% (web) and 80% (catalogue) at one retailer; half of volume on the top 7% at one parts site
**[S]**. 20% would mean no skew. Not measured at 400,000 SKUs for k above 1.

## The dock limit's unit

**[C]** The code counts seconds. **[M]** Only a limit in seconds avoided serious harm to the store. In packs,
need-first won in total by making the store 0.2 to 1.2 points worse. In trailers, the order of goods inside
one stops mattering if each trailer is finished.

## Dock load and spell

**[A]** 10 days at half capacity, random daily load, whole trailers ignored:

| ordinary load | days to recover, mean / 90th percentile | clears within 30 days |
|---|---|---|
| 0.50 (today) | about 1 | almost no backlog forms |
| 0.70 | 8 / 12 | 100% |
| 0.75 | 11 / 17 | 100% |
| 0.80 | 16 / 26 | 97% |
| 0.85 | 26 / 41 | 71% |

**[S]** Three whole-site disruptions lasted 1 to 3 weeks. Nothing found gives the share of dock capacity lost.

## What could make the first half of the claim hold [M]

- At today's demand, need-first against the best department rule: store +0.02 points, fulfillment 0.00.
- Spell depth and length widen the lead over first come first served. They did not reliably create a lead
  over the best department rule.
- The clearest fulfillment win, +0.37 points with a spread of 0.07, needed three things together: 0.06
  lines per SKU, 75% to 80% of lines on the top fifth, and evenly mixed trailers. The store gained +0.10
  with a spread of 0.20.
- **[C]** Trailers load the store's reorders first, then fulfillment's, so about one a day is mixed. That
  way fulfillment always ties.
- A rule seeing three days of real orders gains 0.3 to 0.6 points on the store, so a better rule may exist.
- A simple rule, usual daily sales aboard per dock second, takes about half or more of need-first's gain.

## Size and noise

- Below about 100,000 SKUs the store is distorted: at 40,000, 37 of 60 product classes sit at their
  one-aisle minimum **[A]**.
- Trailers a day at k = 1: about 2 at 40,000 SKUs, 4 to 5 at 100,000, 17 at 400,000.
- Policies must see the same demand; otherwise about 5 to 40 times more repeats are needed **[M]**.
- At a fixed planned availability, stock in lines rises with demand and days of stock fall (504 to 134 on
  the store, 85 to 28 in fulfillment, from k = 1 to 4) **[D]**.

## Which items could serve either channel

**[A]** On the rebuilt 40,000-item mixed catalogue, using the fulfillment bin's own limits (16 x 16 inches,
18 high) from `Warehouse/layout/Storage_Primitive.py`:

| items | share |
|---|---|
| today's fulfillment items that fit (40% of the catalogue) | 100% |
| today's store items that fit by size | 28%, carrying 43% of the store's declared sales frequency |
| whole catalogue able to serve either channel, by size alone | 57% |
| the same if items over 10 units of weight are also excluded | 48% |

Weight 10 is the ceiling the generator draws fulfillment items under, not a limit of the bin. Every item
is generated for one channel today, with one demand rate; a shared item needs a rate in each.

## What sharing items changes

**[M]** 400,000 items, 57% shared, slow-commercial demand, 10 days at half dock capacity, unlimited shelf
space, one unload time per shared item. Points of missed units removed, store / fulfillment, over 5 seeds
and repeated with 8 others. Misses are about 3% to 4% before. Hours were not computed.

| cross-department policy | if receiving follows the channel that caused the order | if receiving itself fills the bigger shelf gap |
|---|---|---|
| need-first pallets, goods split as ordered | about +0.03 / +0.03 | worse on the store |
| need-first pallets, fill the bigger shelf gap | +0.27 to +0.42 / +0.05 | +0.02 to +0.06 / +0.03 |
| need-first pallets, fewest expected misses | +0.17 to +0.36 / +0.35 to +0.43 | -0.07 to 0.00 / +0.32 to +0.41 |

- **Choosing the channel does nearly all the work.** Choosing pallets by need adds little by itself.
- Most of the fulfillment gain also appears if the same rule is applied when ordering, so an equally good
  order-time split is needed as a control before crediting the unloading decision.
- The expected-misses rule can rob the store, more so at today's demand (-0.14 to -0.19). A rule with a
  floor protecting the store has not been tried.
- A fixed split by usual sales misses 2 to 3 points more on the store. Beating it proves nothing.
- Not dividing a pallet removed the store's gain at 25% shared.
- How far the same items are popular in both channels matters: from unrelated to identical, the gain rises
  from about 0.1 to 0.3 or 0.4 points. No real figure was found.
- **[C]** Unloading is priced by channel and packing today, so the same goods can take 1 to 3.3 times as
  long for fulfillment. Without one time per shared item, a policy could create dock capacity on paper.
- **[C]** Single-channel identity sits in the site receiving layer: the table of which channel owns an
  item, packing on arrival, and goods in transit counted per channel. Each channel's own stock, bins and
  picking would accept a shared item. Removing the checks alone makes the store under-order with no error.
- **[S]** Real sites use both shared and separate channel stock. In one published model (stores against an
  online warehouse) separate stocks that can back each other up beat full pooling in 595 of 600 cases.
  Nothing found describes unloading as the only and final point of choice.

## The top-off rule against the emptier-shelf rule

**[M]** Same rough model, 6 new seeds, user's rule of 2026-12-23: fill fulfillment first, the rest to the
store. Units missed first time, store / fulfillment. Goods are never moved between channels afterwards.

| rule for a shared item | today's | slow commercial |
|---|---|---|
| send to the bigger shelf gap | 2.8% / 2.9% | 3.3% / 3.0% |
| top off fulfillment to its full shelf target, rest to the store | 3.2% / 2.8% | 4.7% / 2.9% |
| top off fulfillment to 10 days of average sales | 2.2% / 17.6% | 2.7% / 14.5% |
| top off fulfillment to 30 days of average sales | 6.2% / 7.1% | 15.2% / 4.7% |

- Topping off to the shelf target helps fulfillment slightly and hurts the store clearly, because an order
  only covers both shortfalls and leaves little for the store while the dock is behind.
- "Expected volume" cannot mean a number of days of average sales: most items sell less than one order
  line in that time, so the shelf cannot fill a single order.
- **Not modelled:** scarce fulfillment shelves and moving store stock to fulfillment later. Both are what
  the rule is for, so this table is not a verdict on it.

## What each planned level costs

**[M]** Slow commercial, 57% shared, 4 seeds. Misses during the spell and recovery, store / fulfillment.

| planned level | stock | top-off rule | emptier shelf | best cross-department rule |
|---|---|---|---|---|
| 97.5% | baseline | 5.1% / 3.0% | 3.6% / 3.1% | 3.6% / 2.7% |
| 99% | +29% | 2.2% / 0.9% | 1.3% / 1.0% | 1.3% / 0.8% |
| 99.9% | +134% | 0.34% / 0.02% | 0.12% / 0.02% | 0.05% / 0.01% |

At 99% the lead over the emptier-shelf rule is about 0.06 points on the store and 0.15 in fulfillment, so
detecting it needs many paired repeats. At 99.9% there is almost nothing left to win. No scarce shelves and
no later moves in this model.
