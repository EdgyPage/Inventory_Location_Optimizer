# Choose which items fulfillment stocks

Type: grilling
Status: resolved

## Question

HITL. Every item that fits is sold in both channels. Which of them are worth a place on fulfillment's shelves, and which should have
their fulfillment orders picked from the store?

User, 2026-12-23: "in general, I want items that are put in fulfillment to have lower demand rates to justify their placment costs",
then: "There needs to be some balance in stocking fulfillment items with lower churn items or higher density items to justify the
longer pick times (with travel) and longer put times per item. Not sure how to flesh that out."

## Where it stands today

Two saved runs of a small site, 20 days, naive put, the last 15 days counted. A look for the design, not a finding.

- A full fulfillment bin holds 1 to 3 units, and an order line asks for about 10. So for 250 of 267 shared items a full bin holds less
  than one order line: every order empties several bins and each must be filled again.
- Fulfillment: a pick visit takes 1.8 units in about 20 s, a put 1.9 units in about 24 s. Putting costs as much as picking.
- The store's visits are longer, but its items are heavier too, so the two cannot be compared for one item yet.

## The frame

**Order lines served by one filled bin = units a bin holds / units on an order line.** Low churn and high density both raise it. How fast
an item sells does not: a fast item is picked and refilled more often in the same proportion.

    seconds saved by one filled bin  =  lines it serves x (store pick - fulfillment pick)  -  (fulfillment put - store put)
    worth of a bin a day             =  seconds saved by one filled bin x fillings a day / bins the item holds

The first says whether an item belongs in fulfillment at all. The second ranks those that do when shelves are short, and there a
faster item does come first. Travel is in every pick and put.

## The questions

1. Is an item stocked in fulfillment only when a filled bin saves time, with the rest of its orders picked from the store?
2. When shelves are short, are items ranked by time saved for each bin a day?
3. Are fulfillment's order lines smaller than the store's? Today they are the same item's own, about 10 units.

## Answer

Settled with the user, 2026-12-23: "Agree with all three".

1. **Sold in both, stocked where it pays.** Every eligible item is sold in both channels. Fulfillment stocks it only if one filled bin saves
   more picking time than the extra time to fill it, travel counted in both. Fulfillment orders for the rest are picked from the store.
2. **Short shelves go to the items that save the most time for each bin a day.** This favours faster sellers, and the user knows it does.
3. **Fulfillment order lines are smaller than the store's,** about 1 to 2 units instead of 10. ASSUMED by Claude and accepted; the user may
   give a better number. Fulfillment keeps the units it sells and so gets about seven times as many order lines (user, "go with option b").

**To build:** units on an order line for each channel, in [Generate items sold in both channels](25-generate-items-sold-in-both-channels.md); then a stocking
rule that gives each shared item a fulfillment level or none. An item with none has all its fulfillment orders picked from the store,
is never topped off, and does not count as fulfillment falling short. Both times come from the task equations, with
travel estimated beforehand and not read from a run. Missed units still come first: check that leaving an item to the store does not cause more.

## Built 2026-12-23

`Optimization/operation/stocking.py`, used by `small.build`; settings `stocks` ('worth' or 'all') and `ful_space`.

- **Cart changes count** as part of picking. They take longer than the picking itself in fulfillment, so a rule without them would lean
  towards it.
- **The store holds the stock of both** for an item fulfillment does not stock: its level and reorder point are the sum of the two. Planning
  for both channels' orders as one held about a quarter less, and missed two to four times as many units; found in review. A debt of
  fulfillment's counts when the site decides whether to buy.
- **It is worked out again until all that are left pay,** since every item that leaves makes the walks dearer for the rest and the store's
  cheaper. The worse half of those that do not pay leave each time, and do not come back.
- **The times are estimated beforehand,** never from a run. Checked against three runs, not fitted: fulfillment's picking with cart
  changes 4 to 7% high and its putting 3 to 10% high; the store's 8 to 20% low where it picks little and 3 to 16% high where it
  picks much. Items near the line can go either way.
- **On the small site** about 410 of 418 items are worth stocking at 1 to 2 units a line, and about 250 with half the shelf space.
- **Units missed do not rise.** Over three runs of 50 counted days: 70 of 70,669 with everything stocked, 51 with half the space, 41 with
  nothing stocked. Fulfillment's own misses do rise where trailers take 2 to 6 days (33, 48 and 54 in one run), while the total stays
  level (74, 66, 72), because the store's own orders come first.
