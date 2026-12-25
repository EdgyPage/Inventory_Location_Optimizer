# Choose the ratios that define a warehouse

Type: grilling
Status: resolved
Blocked by: 01

## Question

HITL. Which few ratios define a warehouse here, what range does each take, and which quantities are
derived from them?

**Candidates, starting from what the measured laws depend on** (map Notes; revised 2026-12-22):

- demand per SKU, today the multiple k of the reference;
- lead time and run length, both counted in order lines per SKU, which set the share of picks an
  inbound decision can reach;
- dock load: arrivals over what the doors can pass in a day, where 1 is the gate. It was measured with
  a crew and door teams, so it needs restating for a dock limit without a crew;
- days of stock, or how far above the one-line floor stock sits, which decides whether bins free up;
- demand skew as the sampler delivers it, which differs from the declared one by up to about 2.7 times;
- busiest-aisle load, which must stay under the one-picker ceiling.

The set must let demand scale with warehouse size, stock held and variety without a hand-tuned number.
It must also explain why the gate sits at k = 2.31 for 400,000 SKUs and 29.6 for 40,000: a ratio that
defines a warehouse should put both at the same value.

**The choice to make:** the known demand levels where decisions matter are several times the reference.
Is a warehouse with one line per store SKU every ~408 days still the one to study, or does the
reference itself move?

From [State the local-versus-global hypothesis](04-state-the-hypothesis.md): demand per SKU is the ratio the first half of the claim is swept over, so its realistic range
decides whether the claim can fail. Also set here: ordinary dock load, and the depth, length and
recovery time of the dock spell. Public sources give no typical size for a spell, so say how it is
chosen. Settle what the daily dock limit counts (seconds, packs or trailers), since receiving's best
rule depends on it.

## Answer

Resolved 2026-12-23 with the user. Evidence: [Facts behind the ratios](../assets/ratio-facts.md). Values
marked * are starting points that [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md) confirms or corrects.

**Six ratios define a warehouse.** Item count only sets its size; stock, bins, trailers and the dock limit
follow.

| ratio | value |
|---|---|
| order lines per item per day, per channel | swept: the three warehouses below |
| demand skew, per channel | about 75% of lines on the top 20% of items, at every demand level* |
| planned availability | 99% of units filled first time |
| ordinary dock load: unloading work arriving over what the dock can pass | 0.75* |
| channel mix: share of items both channels can sell, and how demand divides | 57% by size; each channel keeps its present total |
| order-to-shelf delay | today's, 1.77 days planned (**retired 2026-12-24:** 2.33, transit of 1, 1 or 2 days and one to the shelf) |

**Three warehouses**, as multiples of each channel's present total demand: today's (1x fulfillment, 1x
store), slow commercial (3.3x, 4x), parts site (7x, 8x). The store stays slower than real sites because one
picker per aisle limits it to about 10x; the write-up says so. **Size:** 400,000 items for final results,
100,000 for development.

**The gate explained:** k = 2.31 and 29.6 are both dock load of about 1. Compute it from arrivals at that
demand, not from k times today's load.

**Availability.** The user wants 100%. Demand is random, so no finite stock guarantees that. It is stated in
two parts: the AIM is as few expected missed units as possible, judged before hours; the PLANNED LEVEL is
stock such that at most 10 of every 1,000 units demanded are expected to be missing. 97.5% (the link to past
runs) and 99.9% are comparisons, and the level is an ablation candidate (user). It also asks whether stock or
better decisions is the cheaper way towards 100%.

**The dock.** The daily limit counts seconds of unloading work. The spell is half capacity for 10 days*; the
half is our choice, since no source gives a figure. A shared item takes one unload time whichever channel
gets it, and any extra packing is charged separately.

**Trailers and shared items**

- Restocks are ordered with no channel split, so trailers are mixed: "there is no channel split at the
  trailer level when the restocks are ordered. Pallets are unloaded to demand of the channels." (user)
- Size decides which items are shared: "Items should be able to go to either channel if they are small enough
  to fit in both. Store effectively has less size restraints. Store shelves can be used for excess freight."
  (user) Weight is not a limit.
- Receiving's own rule: "fullfillment shelves are a premium and store shelves double as storage. top off
  fulfillment to expected volume and the rest goes to store." (user) Expected volume means the fulfillment
  stock that meets the planned level, not a number of days of sales.
- "Emptier shelf" is a second, tougher department rule. The cross-department policy must beat both.
- Overflow on store shelves may move to fulfillment later, and the move is charged as labour.
- A pallet may be split between channels, by pack. A crew may take the needed pallets and leave the rest,
  but the trailer keeps its door until it is empty.

**What this changes in the build:** the generator (a sales rate per channel, channel from size, declared
skew), restock ordering and goods in transit counted for the site, packing after the channel is chosen, and
mixed loading. It breaks the present rule that an item, order and bin belong to exactly one channel; the
spec must say so. Today's skew and today's store-first loading are comparisons.

## Amended 2026-12-23

By [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md): fulfillment shelf space is a seventh ratio; skew carries a second number (top 1% of items, about 21%
of lines); stock gives every item the same number of orders; "emptier shelf" is two rules. The starred
values stand.

**Amended again 2026-12-23** by [Compose costs from actions](23-compose-costs-from-actions.md): the dock limit counts pallets, not seconds; unloading takes no modelled time, so
the rule about one unload time falls away; and a crew cannot take needed pallets first. The ordinary load of 0.75
is a ratio and stands. Door counts given in seconds do not.
