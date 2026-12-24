# Generate items sold in both channels

Type: task
Status: open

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
  user in [Choose which items fulfillment stocks](26-choose-which-items-fulfillment-stocks.md)). Today both are the item's own. Settle here whether fulfillment
  keeps its order lines or its units a day; it cannot keep both.
- **A store goods type for every item.** Today a fulfillment item has none, so the small warehouse lends it the store type it was cut
  for.
- **Links between items** ordered together, in each channel. Today links are drawn inside one storage area, so none joins a store
  item to a fulfillment item.
- **`small.share_items` goes,** with its settings `shared_popularity` and `shared_draw`. The fingerprint of the goods must then cover both demands.

**Where:** `Warehouse/generation/generate_inventory.py` (the families, whose `handling_override` fixes the channel now, and the
`cartons` table) and `Warehouse/generation/generate_affinity.py`. A new column goes through the schema steps in `CLAUDE.md`: sync, edit,
accept, and an answer for files made before it. The older simulator reads one channel for each item and must still open a new catalogue.

So a store-only item is always one too big for a fulfillment bin, and there is no fulfillment-only item. The test is the one
`small.share_items` makes today: the packing code can put one unit in a fulfillment bin.

**Which of these items fulfillment keeps on its shelves is a separate choice:**
settled in [Choose which items fulfillment stocks](26-choose-which-items-fulfillment-stocks.md). An item can be sold in both and stocked only in the store.

Done when: in a generated catalogue every item that fits has a demand in both channels and no other item does; sizes and rank
agreement come out as declared; the small warehouse runs from it without adding anything; and a catalogue made before still opens.

**When:** before the experiments that rest on shared items. It changes the goods, so a description written before it keeps its old
catalogue.
