# The 18 assignment functions on one scale

For [Write the assignment functions as equations](../issues/24-write-the-assignment-functions-as-equations.md), 2026-12-23. Read from the code by three readers, each checked
by a second, then combined; no simulation. Checked again by hand: the pallet arithmetic in section 4 (one level up 8 s,
one bay along 1.3 s, the example 27 s) and the claim about grouping, which was wrong and is corrected in section 5.

Nothing was run or edited. Marks: **code** = read in the source, **derived** = hand arithmetic or reasoning, **assumed** = an input nobody has confirmed. `AF` = `Warehouse/placement/Assignment_Functions.py`.

## The main points

1. **No existing rule counts the putter's time.** None knows how many aisles a load opens, and none counts digging (code).
2. **The naive put is not the putter's cheapest choice in the store.** It fills a bay from floor to top before moving to the next (code: `naive.py`, `key=b.location`). A chosen bin there can save both workers time.
3. **In fulfillment, only two things matter: which aisle, and how many aisles** (derived).

## 1. All 18 rules against the common scale

Columns 3 to 6 are the picker's terms and the last two are the putter's. "Partly" means the term is present but mispriced. "Order only" means it decides who chooses first, not which bin.

| Rule | Goes for | Height and hands | Travel in aisle | Opening an aisle | Partners | Putter walking | Digging | Ignores that matters |
|---|---|---|---|---|---|---|---|---|
| `fifo` | A random free bin | no | no | no | no | no | no | Everything |
| `rank_random` | Random aisle, its nearest bin | order only | partly | no | order only | no | no | Aisles opened |
| `rank_popularity` | Aisle with the least demand, nearest bin | no | partly | backwards | no | no | no | Quiet aisles are the dear ones to open |
| `rank_labor` | Aisle with the least picking work | partly | partly | no | no | no | no | It balances finish time, not hours |
| `rank_cartlabor` | The same, avoiding aisles that overfill a picker's cart | partly | partly | no | no | no | no | As `rank_labor` |
| `rank_minlabor` | Least walk plus handling, near partners | partly | partly | by proxy | partly | no | no | Visits; 100 s per extra aisle |
| `rank_maxlabor` | The reverse of that (worst case) | reversed | reversed | reversed | reversed | no | no | Not a true worst case in fulfillment |
| `rank_sortmatch` | Most picking work gets the cheapest bin | yes, at an average trade-off | partly | no | no | no | no | Scatters over aisle fronts |
| `tmin` | Shortest walk and lift | order only | partly | no | order only | pallets partly | no | Height factor, visits |
| `tmax` | Longest walk and lift | order only | reversed | no | order only | no | no | Height factor, visits |
| `map` | A bin of the item's ideal grade | partly | partly | no | no | no | no | Which aisle, visits |
| `map_rank` | The same, never better than ideal | partly | partly | no | no | no | no | Seconds lost by refusing a good bin |
| `cluster_map` | Partners' aisle, then ideal grade | partly | partly | by proxy | yes, unpriced | no | no | Unrelated busy goods |
| `cluster_map_rank` | The same, with the cap | partly | partly | by proxy | yes, unpriced | no | no | The cap is not seen when choosing the aisle |
| `cmax` | Partners' aisle, nearest bin | no | partly | by proxy | yes, unpriced | no | no | Turns away from an aisle already holding the item |
| `cmin` | Aisle without partners, nearest bin | no | partly | backwards | reversed | no | no | Aisles opened |
| `comp` | Partners' aisle, nearest column | no | partly | by proxy | yes, unpriced | no | no | Height; the choice within a column is arbitrary |
| `expn` | Away from partners, farthest column | no | reversed | backwards | reversed | no | no | Height |

**Common faults**
- **Travel is charged as if every visit opened the aisle alone.** On a one-way aisle the distance along it is worth nothing to either worker (code: `put.py`, `pick.py`).
- **Lift is counted once.** A lone visit on a one-way aisle pays it twice.
- **No rule gives a stop order,** so the chosen bins must be sequenced before a cart can be priced.
- **Partner sums count an item in full in every aisle that holds it,** although a line usually draws from one.

## 2. Weights with no meaning in seconds

| Weight | Today | On the common scale (derived) |
|---|---|---|
| Item frequency `f` | A relative share | Lines a day: multiply by about 0.036 in fulfillment, 0.0049 in the store (assumes frequencies spread evenly from 0 to 1) |
| Partner reward in `rank_minlabor` | Fixed at 1.0 | Visits x aisle walk x the drop in the chance of opening the aisle alone. In the code's units, about 3.6 x f x units per line x that chance in fulfillment. It varies by item and aisle |
| Partner sum in `cmax`, `cmin`, `comp`, `expn` and both cluster rules | Beats any number of seconds | The same formula, compared in seconds |
| Pull toward partners' column | 1.0 x distance | Store: only the reach past the farthest other stop. Fulfillment: 0 |
| Partner term in serving order (`rank_random`, `tmin`, `tmax`, `comp`, `expn`, cluster rules) | 1.0 | No seconds value; it only sets who chooses first |
| Aisle totals in `rank_popularity`, `rank_labor`, `rank_cartlabor` | Added to or ranked above seconds | 0 for hours; they belong to finish time |
| Cart-swap term | 300 s or 240 s, mis-scaled against labour | Outside this scale: swaps follow volume, not the bin |
| Cap in `map_rank`, `cluster_map_rank` | An infinite price | The seconds a later item would lose |
| Gap from ideal grade in the map rules | Seconds per visit | Multiply by the pack's visits |

`rank_sortmatch` is the only item-aware rule already wholly in seconds.

## 3. Which rules become the same choice (derived; ties can differ)

**One pallet.** Serving order stops mattering.
- `tmin`, `rank_sortmatch` and partnerless `rank_minlabor` usually agree while a low bin is free. They part when height factors differ.
- `cmax` with no partner anywhere equals `tmin`. `cmin` equals it when the nearest bin's aisle holds no partner.
- `rank_cartlabor` equals `rank_labor` while every candidate aisle is under one cart.
- `cluster_map` with no partner equals `map`.

**One cart.**
- Each bin size is a separate decision, with at most about 14 packs to rank. Ranking therefore has little to work with.
- `tmin` and `rank_sortmatch` take the same bins when height factors match, and differ only in which pack gets which.
- `fifo` and `rank_random` open about the same number of aisles.

**One-way fulfillment aisle.** The height factor is always 1 and distance along the aisle is worth nothing.
- `tmin`, `rank_sortmatch` and partnerless `rank_minlabor` pick the same bins.
- `comp`, `cluster_map` and `cluster_map_rank` pick the same aisle when one clearly leads on partners. `cmax` joins them unless the item is already there.
- Within an aisle, all rules differ only by lift: under 3 s a visit.

## 4. Where each could beat the naive put (reasoning only)

**Pallets: likely, high confidence while low bins are free.**
- One 48-inch level up costs the putter 8 s; one bay along costs 1.3 s. So one level is worth six bays.
- Example: the naive put's next bin is on level 6, and a floor bin is free ten bays further on. The floor bin saves the putter about 27 s, and the picker at least 3 s a visit.
- **Could win:** `tmin`, `rank_sortmatch`, `rank_minlabor`; `map` for goods with a good ideal grade.
- **Probably not:** `fifo`, `tmax`, `rank_maxlabor`, `expn`. `comp` ignores height.
- **Caution:** low bins run out, so the lasting gain is smaller than the first-day gain.

**Store singletons: likely, medium-high confidence.**
- With an empty front, 14 packs along the floor cost the putter roughly 60 s less than filling bays to the top.
- The rules that could win are the same as for pallets, provided the packs stay in one aisle.
- Partners matter more here than in fulfillment, but a lone visit costs only the walk to the bin.

**Fulfillment packs: no existing rule is likely to win as written, medium confidence.**
- The naive cart opens 2.7 aisles in 359 s. A cart with all three sizes needs three, so there is little putter time to save.
- Rules that scatter a cart can open up to 14 aisles, about 1,400 s.
- The opening left is a *better* aisle, not fewer. Reaching a farther aisle costs nothing on this scale, so swapping one aisle for another is free to the putter.
- One recorded plan had 1,232 fulfillment aisles, or about 2.4 lines an aisle a day. A visit then opens its aisle alone about 9% of the time, worth about 9 s. In an aisle with one other line it is worth 37 s; with five, under 1 s.

## 5. Grouping items ordered together

- **By aisle:** `cmax`.
- **By aisle, then column or grade:** `comp`, `cluster_map`, `cluster_map_rank`.
- **Softly:** `rank_minlabor`, by aisle only in fulfillment.
- **Deliberately apart:** `cmin`, `expn`, `rank_maxlabor`.

All of them follow partners already on the shelf. None plans the cart together.

**Cost to the putter:** 100 s for each extra one-way aisle. At about 9 s saved a visit, an extra aisle needs about 11 visits to pay back. Digging is small: 32.5 s for a whole cart.

**Being busy may matter more than being partners.** Moving a pack from an aisle with 2.4 other lines a day to one with 4.8 saves about 8 s a visit. One typical partner (assumed: three times as likely to be ordered together, middling sales) saves about 0.3 s. Many or stronger partners would change this. **Corrected on review:** an earlier line here said ordering together changes fulfillment aisles by 0%. The repo's own measurement says otherwise: once most stock was placed by `rank_minlabor`, 17 to 20% fewer fulfillment aisles were opened than under `fifo`, 6 to 8% fewer aisle visits, and about 2% less picking time (`.scratch/aisle-churn/whiteboard/S07-location-value.md`). It also found that treating orders as independent gets the sign wrong, so partners must enter through the chance that an aisle is opened alone (`palm_open`), not through `alone_chance`.

## 6. Candidates to build first

| Candidate | What it takes | What it would teach | Risk | Suits |
|---|---|---|---|---|
| **A. Fewest total seconds:** putter + picker, naive put as fallback | Expected lines a day per aisle, visits per pack, a stop order. A pallet can check every free bin. A cart needs a search, with the whole trip compared to the naive one | Whether the trade-off pays at all, and for which goods | It takes good bins now without counting later need. It is judged on its own estimate of the chance of opening an aisle | All; simplest for pallets |
| **B. Easiest for the putter:** putter seconds only | A small part of A | How much of A's gain is only the naive put's climbing | May look good without testing the main question | Pallets, singletons |
| **C. A, saving good bins for busy goods** | A, plus a ranking of items by picking work across the catalogue, as `map_rank` and `rank_sortmatch` do in part | Whether A's gain lasts once low bins fill | The value of a saved bin is an estimate; goods may be sent high for nothing | Pallets, singletons |
| **D. Best aisles for the whole cart:** no more aisles than the naive put, chosen for busyness and partners | Lines per aisle, partner links, enough free bins of each size | Whether grouping pays, and whether partners add anything beyond busyness | Small gain if most aisles are already busy; crowding lengthens the busiest aisle and the finish time | Fulfillment |

A judges packs one at a time, so it can miss a group that pays only together. D covers that.

## 7. Contradictions settled by reading the code

- **Pull toward partners in `rank_minlabor`:** it compares one bin per height band. That is at most three in the store and one in fulfillment, where the pull does nothing.
- **`expn` ties:** a comment says they go to the back aisle; the code takes the nearest (`AF:1003-1013`). With no partners it gathers a cart rather than scattering it.
- **Serving order and digging:** serving order sets who *chooses* first. Digging depends on the order the stops are *worked*, which `cart_trip` receives separately.
- **Near bins on one-way aisles:** they save the putter nothing either, because the way out is charged.
- **`cmin`:** it is not close to the naive put for a cart; it hops between aisle fronts.
- **`rank_sortmatch`:** it overstates packs smaller than one average line, charging handling for more units than they hold.
- **`rank_labor`:** height never affects it in fulfillment.

## 8. The decision for you

**What should the first test answer?**

- **"Does weighing both workers' time pay at all?"** Build A, with B beside it to show how much is just easier putting.
- **"Does it still pay once the good bins fill up?"** Build A and C. More work, but closer to a lasting result.
- **"Does grouping pay for small goods?"** Build D. This tests your own expectation, but says nothing about pallets.

**Confirm one thing first, because it moves every result.** You agreed that a pallet goes to the "nearest, lowest free bin". The code reads that as nearest bay first, so it fills a bay to the top before taking the next one. Is that what your putters do, or would they take the next floor-level bin? If they take the floor bin, the naive put gets cheaper and much of the store gain above disappears.
