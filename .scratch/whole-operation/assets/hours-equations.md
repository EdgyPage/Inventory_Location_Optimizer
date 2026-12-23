# Hours for every department: equations and evidence

For [Derive the hours for every department](../issues/06-derive-the-predicted-effect.md). Derived 2026-12-23 in three
parts, each checked by a second reader; an independent small warehouse built from the rules alone; then combined.
Open [the calculator](hours-calculator.html); to repeat it, see [hours/](hours/README.md). Section 7 holds choices
that the ticket settles.

**Rechecked separately:** the text equations were evaluated again on the saved lists and gave the saved totals
exactly. The page's code, generated from the same text, agreed with them to 1 part in 10 million at 400 random
settings. Added there: fulfillment put-away walks 229 h a day at today's demand with each pack walked in alone, and
about 98 h if a cartful is taken down each aisle once a day.

## 0. What holds now: put-away by unsorted cart

> **Corrected 2026-12-23.** The starting point is a naive put, wherever is easiest, not random bins. Read the last row
> of the table as what scattered bins ADD to put-away, not as a saving. Digging through the cart is missing.

After the write-up below, the user set how goods are put away: a loaded cart, carrying fulfillment items and store
singletons only, "sorted by type ie furiture, electronics, etc, but no further". Sorting by aisle is ruled out
because it would mean "'knowing' what bins are free in certain aisles", and knowing that is what the project
wants to put a value on. Pallets still go one at a time. **Put-away hours and totals below this section are
superseded by these;** packing, picking and cart swaps are unchanged, and moves rise because their fulfillment
put-away rides the same carts.

| hours a day, topping off, 2.4x shelves | today | slow commercial | parts site |
|---|---|---|---|
| put-away, store / fulfillment | 51 / 502 | 207 / 1,635 | 420 / 3,530 |
| packing | 10 / 42 | 40 / 139 | 81 / 295 |
| picking | 137 / 171 | 524 / 334 | 1,028 / 602 |
| cart swaps | 13 / 98 | 51 / 325 | 102 / 691 |
| moves | 8 | 28 | 67 |
| **total** | **1,033** | **3,283** | **6,815** |
| total at 1x / 1.7x shelves | 1,082 / 1,020 | 3,513 / 3,307 | 7,289 / 6,907 |
| usual day-to-day swing | 150 | 405 | 809 |
| **saved if a cart's goods always had bins together** | **379** | **1,235** | **2,680** |

- **The last row is a ceiling, not a forecast:** each cart would need one aisle for each bin size it holds. It ignores
  whether enough free bins stand together. It is what a bin-choosing rule competes for, about 37% of all hours.
- **Why blind is so dear:** a fulfillment cart holds about 14 packs bound for about 14 different one-way aisles, and
  each aisle is walked to its end. 457 h of walking at today's demand, against 229 h when each pack was charged
  only to its bin.
- **Store items have types, fulfillment items have none in the catalogue,** so sorting by type helps only the store.
- One more unit ordered costs about 127 s of work in the store and 86 s in fulfillment at today's demand.
- **Checked trip by trip:** every cart and aisle drawn one by one gave the same walking hours within 1% in both
  channels and all three warehouses. The small independent warehouse below used the earlier rule and was not rerun.
- Walking back out of a store aisle is not charged; the user has it inside other times.

# The write-up before the cart rule

**Main result, hours a day at 2.4x fulfillment shelves:** 801 today, 2,528 slow commercial, 5,183 parts site. The model is within 0.2% of the explicit site's total, and within 0.1% at a second demand level it had not been set up on.

**The core equations**
```
put_h   = (n*ft/put_v + n*up/put_vy + pallets*(load + load_ft*up) + others*(m*r_stop*stop + m*units*r_label*label + m*hands)) / 3600
pack_h  = per_item * (packed_units + penalty * awkward_units) / 3600
opened  = sum(aisles * (1 - exp(-hit)) for aisles, hit in visits)
walk    = lane * opened / v  (one-way), else sum(aisles * (lane - lane*(1 - exp(-hit))/hit)) / v
lift_ft = opened * (1 + lower) * up + (n - opened) * gap_up
swaps   = max(0, loads / (1 - gap) - 1/2);  swap_h = swaps * swap_s / 3600
move_h  = a store picking tour of its own + a fulfillment put-away
```
(Shortened; the runnable form is in the files.)

**Corrected or new against the parts you gave me**
- **Aisles opened:** one order line visits several bins at once, so "visits / aisles" opened too many. It now uses `hit`, the lines a day that open one given aisle. At 400,000 items this hardly matters.
- **Lift inside an aisle** now has a formula. The parts listed this as missing.
- **Store put-away includes goods later moved to fulfillment.** They are put away twice. The earlier shelf-size comparison left this out.
- **Spread over both channels** now shares the trailers between them.

**Not closed form:** how many bins a line visits, split lots, moves and returns. These lists come from replaying each item (real packs, smallest bin first), not from the simulator.

## 2. Against the explicit warehouse
Same items, rates, stock and aisles. 32 seeds.

**One cause explained most of the first mismatch.** The explicit site, like the repo (`Warehouse/picking/Workload_Builder.py:637`), breaks ties between equally full bins by location. Low-numbered aisles then get used more, and it opened 6% (store) and 3.5% (fulfillment) fewer aisles than random use. That is a real effect of the tie rule, not an error on either side. The table uses random ties. With location ties the explicit total is 64.07.

| hours a day | equations | explicit ± standard error | gap |
|---|---|---|---|
| put-away store | 5.52 | 5.50 ± .02 | +0.2% |
| put-away fulfillment | 21.90 | 21.81 ± .04 | +0.4% |
| packing store / fulfillment | 1.04 / 3.48 | 1.04 / 3.48 | +0.4 / +0.2% |
| picking store | 13.92 | 13.89 ± .07 | +0.2% |
| picking fulfillment | 8.82 | 8.80 ± .01 | +0.2% |
| swaps store | 1.34 | 1.37 ± .01 | -2.0% |
| swaps fulfillment | 8.04 | 8.00 ± .01 | +0.4% |
| moves | 0.48 | 0.54 ± .01 | **-11%** |
| **total** | **64.54** | **64.43 ± .13** | **+0.2%** |

**Counts a day**

| | equations | explicit |
|---|---|---|
| bin visits, store | 213.3 | 211.2 ± .8 |
| bin visits, fulfillment | 1,454 | 1,450 ± 2 |
| aisles opened, store | 54.9 | 54.9 |
| aisles opened, fulfillment | 108.0 | 108.0 |
| cart swaps, store | 25.8 | 26.1 |
| cart swaps, fulfillment | 97.3 | 97.0 |
| packs: small / medium / large / extra large | 40.9 / 47.3 / 36.0 / 4.5 | 40.6 / 46.1 / 36.0 / 4.4 |
| singletons | 51.5 | 52.2 |
| fulfillment bins: small / medium / large | 112 / 720 / 501 | 112 / 717 / 499 |
| store missed units | 9.3 | 10.5 ± .3 |
| return-only bin visits, store | 3.4 | 3.7 ± .1 |
| moved units | 21.4 | 24.3 ± .5 |

**Action by action** (seconds a day, equations / explicit). This is an earlier pass with a shorter replay, so single rows carry about 1% more noise; its total was 64.70 h.

| action | store | fulfillment |
|---|---|---|
| put walk | 6,061 / 5,977 | 66,861 / 66,340 |
| put lift | 1,809 / 1,788 | 1,003 / 996 |
| pallet move | 7,784 / 7,610 | none |
| put stop | 488 / 493 | 6,686 / 6,638 |
| put label | 21 / 21 | 250 / 250 |
| put hands | 3,826 / 3,925 | 4,289 / 4,284 |
| packing | 3,759 / 3,739 | 12,521 / 12,510 |
| pick walk | 2,622 / 2,677 | 10,800 / 10,800 |
| pick lift | 1,603 / 1,565 | 811 / 801 |
| pick stop | 4,051 / 3,984 | 14,588 / 14,504 |
| pick label | 375 / 373 | 1,263 / 1,263 |
| pick hands | 41,521 / 41,408 | 4,329 / 4,325 |
| swaps | 4,819 / 4,918 | 28,931 / 28,806 |

**Differences beyond the noise**
- **Misses, returns and moves run about 10% low.** My replay has no waiting at the dock. Against the explicit case with no dock limit, misses (9.3 against 9.0 ± .5) and moved units (21.4 against 21.6 ± .7) agree. It is worth 0.06 h of 64.
- **Medium pallets +2.6%:** not explained; about 0.03 h.
- **Store swaps -2%:** cause not found.

**Second check at parts-site demand, 12 seeds:** total 130.58 against 130.55 ± .31. The largest gaps are store swaps (-2.4%) and moves (-3%).

## 3. Hours a day, three warehouses
Receiving tops off fulfillment first. Walks out of aisles are charged as the simulator does now (section 7). Unloading: **not modelled**.

| today | 1x | 1.7x | 2.4x |
|---|---|---|---|
| put-away store / fulfillment | 97 / 228 | 59 / 265 | 53 / 271 |
| packing store / fulfillment | 17 / 35 | 11 / 41 | 10 / 42 |
| picking store / fulfillment, no swaps | 138 / 112 | 138 / 142 | 137 / 171 |
| cart swaps store / fulfillment | 13 / 98 | 13 / 98 | 13 / 98 |
| same-day moves | 112 | 22 | 6 |
| **total** | **850** | **788** | **801** |

| slow commercial | 1x | 1.7x | 2.4x |
|---|---|---|---|
| put-away | 337 / 756 | 234 / 859 | 213 / 882 |
| packing | 61 / 119 | 44 / 135 | 40 / 139 |
| picking | 525 / 272 | 524 / 304 | 524 / 334 |
| cart swaps | 51 / 325 | 51 / 325 | 51 / 325 |
| moves | 314 | 77 | 21 |
| **total** | **2,759** | **2,553** | **2,528** |

| parts site | 1x | 1.7x | 2.4x |
|---|---|---|---|
| put-away | 664 / 1,652 | 482 / 1,847 | 432 / 1,903 |
| packing | 122 / 255 | 90 / 286 | 81 / 295 |
| picking | 1,029 / 538 | 1,029 / 572 | 1,028 / 602 |
| cart swaps | 102 / 691 | 102 / 691 | 102 / 691 |
| moves | 608 | 178 | 49 |
| **total** | **5,660** | **5,275** | **5,183** |

- **Returns are already inside picking.** Their extra cost at 2.4x is 0.2 / 1.0 / 1.9 h store and under 0.1 h fulfillment. At 1x it is 0.4 / 1.6 / 3.2 h in all.
- **Fulfillment put-away is the largest line,** about a third of all hours, and mostly walking.
- **Shelf size:** 1.7x is cheapest today by 13 h (1.6%), a thin margin. 2.4x is cheapest at the other two, by 1% to 2%. Today's size is the dearest at slow commercial and the parts site, and today too.

**Day-to-day spread** (one standard deviation, 2.4x)

| | today | slow | parts |
|---|---|---|---|
| picking with swaps, store / fulfillment | 49 / 44 | 186 / 140 | 368 / 298 |
| put-away with packing, store / fulfillment | 17 / 72 | 57 / 182 | 110 / 365 |
| **total** | **105 (13%)** | **307 (12%)** | **615 (12%)** |

Shelf size changes the total spread by under 2%. It is mostly the swing in order lines and trailers landing on different days. It assumes the two channels' daily swings are unrelated. Spread between tasks is only partly included, and is small beside these.

**Why these differ from the parts you supplied**
- **Store picking (150 h with swaps, against 151):** the match is a coincidence. I leave out the walk back (about 14 h) and the final lowering (3 h), and I keep popularity unrelated to weight. With light goods selling more, plus both walks, I get about 153 h.
- **Store put-away (53 against 52):** mine packs each reorder fresh (about +4 h), uses the store's own speeds (about -6 h) and includes moved goods.

## 4. Department table: seconds caused by ONE more unit ordered
2.4x shelves, today / slow / parts. Aisles and stock levels are held fixed.

| department | one more store unit | one more fulfillment unit |
|---|---|---|
| put-away, store | 32 / 32 / 32 | 0.3 / 0.3 / 0.3 |
| put-away, fulfillment | 0 | 32 / 32 / 32 |
| packing | 6 / 6 / 6 | 5 / 5 / 5 |
| picking, store | 82 / 79 / 77 | 0 |
| picking, fulfillment | 0 | 9 / 8 / 8 |
| cart swaps | 8 / 8 / 8 | 12 / 12 / 12 |
| moves | 0 | 0.7 / 0.7 / 0.8 |
| **total** | **128 / 125 / 123** | **58 / 58 / 58** |

At 1x shelves a fulfillment unit costs 70 / 68 / 67 s: moves add 10 to 12 s and store put-away 4.5 to 5.4 s.

## 5. What moves the total most (each input +10%, 2.4x)

| input | today | slow | parts |
|---|---|---|---|
| fulfillment demand | +6.2% | +6.4% | +6.7% |
| walking speed, everywhere | -5.0% | -4.4% | -4.3% |
| aisle length, with 10% fewer aisles | +4.1% | +4.2% | +4.4% |
| units per fulfillment bin (approximate) | -3.5% | -3.6% | -3.8% |
| store demand | +2.6% | +3.2% | +3.1% |
| item weight, through hand time only | +2.1% | +2.7% | +2.6% |
| store hand time | +1.5% | +1.9% | +1.9% |
| cart size | -1.3% | -1.4% | -1.5% |
| stop time | +1.1% | +1.1% | +1.2% |
| packing seconds an item | +0.7% | +0.7% | +0.7% |

- **Under 0.5% each:** drop and collect, height factor, lift speed, pallet start, pallet height, labels, swap spacing, awkward penalty.
- **Within noise (about 0.8%), run at slow commercial only:** skew (+10%), popularity correlation (-10%), share of shared items (-10%).
- **If light goods sell more often,** as the catalogue was generated: the total hardly moves (806 against 801 today; 2,531 against 2,528 slow). At slow commercial about 54 h leave store picking and swaps, and fulfillment gains about as much.

## 6. Do the channel split or the trailer order change hours?
**Channel split: a little, and it trades hours for misses** (2.4x).

| against topping off fulfillment | today | slow | parts |
|---|---|---|---|
| split in proportion | +3 h (0.4%) | +19 h (0.7%) | +48 h (0.9%) |
| even out the gaps | +2 h (0.2%) | +10 h (0.4%) | +24 h (0.5%) |
| store units missed: top-off / proportion / even | 1.16 / .96 / .98% | 1.53 / .92 / .99% | 1.72 / .73 / .84% |

Nearly all the extra is store put-away, because small lots lose their pallets. The explicit site agrees with matched orders: +0.39 ± .02 h (0.6%) and +0.22 ± .02 h (0.3%). Topping off is cheapest in hours but misses most in the store.

**Which trailer first: no measurable change in hours.** Tested on the small site only (12 matched seeds; 60 days with a 10-day half-capacity spell):
- Newest first or most-needed first against first come: at most ± 0.05 h of 64 (under 0.1%).
- It changes store misses: under top-off, 2.89% first come and 2.58% most-needed first.
- The spell added about 0.3 h a day (0.4%).

## 7. What contradicts a settled decision, and the choices left
**Contradictions**
1. **"A larger building costs no extra walking"** holds between aisles only. More one-way lanes get opened: +59 / +62 / +64 h of picking at 2.4x against 1x.
2. **Walks out of an aisle are uneven.** A fulfillment picker pays for the whole one-way lane; someone putting goods away pays only to the bin. Store pickers pay nothing to walk back.
3. **"Each channel uses its own times":** the code gives both channels one put-away walking crew (2 and 4 ft/s). I used each channel's own speeds.
4. **The agreed skew is not met at the parts site.** The cap of 0.9 lines an item a day leaves about 71.5% of fulfillment lines on the top 20%, not 75%.
5. **"The channel choice does most of the work"** holds for misses, not for hours.

**Choices for the user**
- **A. Does walking back out of an aisle count?**

| extra hours a day, 2.4x | today | slow | parts |
|---|---|---|---|
| leaving the one-way lane after a fulfillment put-away | +231 | +752 | +1,627 |
| store picker walks back | +14 | +29 | +39 |
| store put-away walks back | +16 | +64 | +130 |
| store picker lowers to the ground | +3 | +6 | +7 |

  The first adds about 30% to all hours. It is the largest open question here.
- **B. Whose speed is put-away in the store?** The store's own (used here), or the walking crew's: +6 / +23 / +46 h.
- **C. How is a reorder packed?** Fresh each time (used here), or following the shelf plan as the code does now: about 4 / 18 / 37 h less in the store. [From the checked put-away part, not rerun.]
- **D. Is a part-filled or one-item "pallet" still one pallet move?** Counted as yes. About 20% hold one item.

The receiving rule is a policy to compare, not a setting to choose here. Restocking is assumed to be checked every day; the code uses a reorder point.

## 8. What stays uncertain, and what a run must confirm
**Uncertain**
- Every task second is designed, so no run can confirm it.
- Popularity against weight, and the 0.7 correlation, are assumed.
- 1.182 million bins for "1x" is calculated, not counted.
- Goods are placed at random. No placement rule is credited, and items bought together are ignored.
- Fulfillment always finds a free bin. At 1x and 1.7x that is doubtful, so moves there are probably low.
- Moves are a separate tour before picking. Sharing the picker's tour gave similar hours in the earlier part.
- The model replays a sample of 16,000 items. A different set of random draws moved the total by up to 0.8%.
- The dock spell and trailer order were not run at 400,000 items.

**A run must confirm, in this order**
1. Packs made per lot, by type.
2. Bins visited per line: about 3.6 store, 6.1 fulfillment on the small site.
3. Aisles opened a day, including the effect of breaking ties by location.
4. Cart loads, then swaps.
5. Units moved and missed under each receiving rule, with the dock limit on.
6. That trailer order leaves hours unchanged.

**For the slider page:** slider_grid.json holds up to 8 bin-type rows for 9 cases with top-off, plus the two other splits (all three warehouses at 2.4x, and proportional for today at 1.7x). Every action time, speed, cart and walk-back switch can slide exactly, using equations.txt on those rows. Between demand levels, scale the rows; `hit` scales with them. Shelf size and receiving rule must stay as steps.
