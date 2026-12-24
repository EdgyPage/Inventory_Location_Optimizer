# Generate items sold in both channels

Type: task
Status: resolved

## Question

Change how items are generated so that an item small enough for a fulfillment bin can be both a store and a fulfillment item.

User, 2026-12-23: "Add to the tickets or design plan to change how items are gneerated to force some items in to being a store and
ff item if the size makes sense".

**Why.** The generator gives every item one channel and one demand. The small warehouse adds the second channel afterwards
(`small.share_items` in `Optimization/operation/small.py`): the item's rank in the other channel is drawn at random to go with its own
(0.7), and it takes the order rate of the item with that rank there. So the demand of every shared item in its second
channel is assumed outside the catalogue, and the catalogue does not say which items are shared.

**What changes**

- **Channel from size.** The store takes every item. EVERY item of which a single unit fits a fulfillment bin (16 x 16 in, 18 in
  high, turned any way) is in both. User: "make it every eligible item ie one single sku can fit in to a bin". Weight is not a
  limit, and there is no share to set. As in [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md).
- **A demand in each channel,** written in the catalogue, with how alike an item ranks in both as a declared input. Size and
  weight stay the item's own.
- **Units on an order line in each channel.** Fulfillment's are smaller, about 1 to 2 against the store's 10 (assumed, accepted by the
  user in [Choose which items fulfillment stocks](26-choose-which-items-fulfillment-stocks.md)). Today both are the item's own. **Fulfillment keeps the
  units it sells a day** (user, 2026-12-23: "go with option b"), so it has about seven times as many order lines, and each channel
  still keeps its present total of units. This replaces the wish for lower demand in fulfillment. Lines a day and units on a line are both inputs.
- **A store goods type for every item.** Today a fulfillment item has none, so the small warehouse lends it the store type it was cut
  for.
- **Links between items** ordered together, in each channel. Today links are drawn inside one storage area, so none joins a store
  item to a fulfillment item.
- **`small.share_items` goes,** with its settings `shared_popularity` and `shared_draw`. The fingerprint of the goods must then cover both demands.

**Where:** `Warehouse/generation/generate_inventory.py` (the families, whose `handling_override` fixes the channel now, and the
`cartons` table) and `Warehouse/generation/generate_affinity.py`. A new column goes through the schema steps in `CLAUDE.md`: sync, edit,
accept, and an answer for files made before it. The older simulator reads one channel for each item and must still open a new catalogue.

- **More than one order line an item a day.** The order sampler (`v3`) draws each item at most once a day. At seven times the lines that
  flattens demand: on the small site (131 lines a day, 267 items) the top fifth of items should get 38% of the lines and got 20%, no
  more than any other fifth. At 400,000 items the average is about 0.1, 0.3 and 0.6 lines an item a day in the three
  warehouses, so the best sellers hit the limit there too. Recommended, not yet put to a decision: draw every order line on its own,
  so a fast item can have several, and pick a day's lines of one item in one visit, since the batch is the whole day.

So a store-only item is always one too big for a fulfillment bin, and there is no fulfillment-only item. The test is the one
`small.share_items` makes today: the packing code can put one unit in a fulfillment bin.

**Which of these items fulfillment keeps on its shelves is a separate choice:**
settled in [Choose which items fulfillment stocks](26-choose-which-items-fulfillment-stocks.md). An item can be sold in both and stocked only in the store.

Done when: in a generated catalogue every item that fits has a demand in both channels and no other item does; sizes and rank
agreement come out as declared; the small warehouse runs from it without adding anything; and a catalogue made before still opens.

**When:** before the experiments that rest on shared items. It changes the goods, so a description written before it keeps its old
catalogue.

## Answer

Built 2026-12-23. The older simulator is dead code and needs no compatibility (user); it is kept as it was by the git tag
`pre-refactor-simulator`.

- **The catalogue:** `cartons` holds every item as the store sells it, with a store goods type and store demand. A new table,
  `fulfillment_items`, holds the demand there of every item of which one unit fits a fulfillment bin, and no other
  (`generate_inventory.sell_in_both_channels`). In a 40,000-item catalogue that is 56.9% of items.
- **Units on a fulfillment line** are max(1, Poisson(1)), 1.37 on average (`--ff-line-spec`). Ranks agree at 0.7 (`--popularity`, assumed).
- **Links** are now drawn among all items of one store goods type, so a small item can be linked to a large one.
- **Orders** (`Optimization/operation/orders.py`): a day is so many order lines, in orders of up to about 6 lines in the store and of 2 in fulfillment
  (both ASSUMED by Claude, not yet put to the user). Links act within an order. An item can be in many orders a day, and its lines are picked in one
  visit. The top fifth of items now gets 29.9% of lines where 30.0% was asked, at 293 lines a day.
- **The small warehouse** cuts 500 items of one goods type, 418 of them sold in both, and adds nothing to the catalogue. At 0.7
  lines an item a day fulfillment sells about 400 units a day, as before.
- **Pricing** (`simconfig/models/load.py`): a day's lines of an item are one visit. A rule that shares the cost of opening an aisle
  now shares it among the items picked, not the lines, or a fast item would count several times and pay once.

**What this shows for grouping:** the pick batch is the whole day, and with about 290 lines a day in orders of 2, items bought together are
only about 1% more likely than usual to be picked on the same day. Keeping them together in an aisle can hardly pay in fulfillment unless
batches are smaller. In the store, whose day is about one order, it is three times.
