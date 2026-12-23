# Integrated labour models: what the literature offers

Research for [Survey models of integrated warehouse labour](../issues/01-survey-integrated-labour-models.md).
Searched 2026-12-22.

**Read marks.** **[F]** = I had the full text and read the relevant sections (no source was read cover
to cover). **[A]** = abstract or landing page only. **[S]** = search snippet only; check before
quoting. **[calc]** = my arithmetic or inference, not a published figure.

## The answer

**No source I found models the claim itself.** I found no paper that picks which trailer or goods to
unload in order to cut total receiving + put-away + picking hours. The pieces exist separately. That
makes the question open, and it means there is no published effect size to aim at.

**Borrow these**

1. Unit-load travel: cost = sum of (distance x visits per location), where visits per location =
   units shipped / maximum units stored. Off steady state, rank *pallets by soonest departure*, not
   SKUs by turnover [1]. This is the closest thing to an objective for choosing what to unload.
2. Exact expected route length for any storage assignment under four routing rules [2].
3. The forward-pick model, which already puts two departments in one objective: pick cost plus
   restock cost [1].
4. Base-stock fill rate and expected backorders [3], and Little's law for turnover and crew load [1].
5. "Mostly dedicated staff plus a few who can do two jobs" as the shared-crew benchmark [4].

**State the warehouse in these ratios:** turns (or days of stock), days between lines per SKU, share
of SKUs with no line in the window, demand skew (share of lines on the top 20% of SKUs), lines per
tour, space fill, crew utilisation, and **share of lines served from stock the policy placed**.

**Strongest evidence for the claim.** In a 13-month study on real pallet data, adding greedy
relocation moves to good put-away took the picking saving from 21% to 36%, but the storage saving fell
from 18% to 8%. Total saving moved only from 19.7% to 20.1% [5]. In a second case, slotting purely by pick
frequency cut picker distance to 11.6 km (random: 16.6 to 18.8 km) but gave the *longest* makespan of
its group, through aisle blocking [5].

**Strongest evidence against.**

- In the same study, simply sending incoming goods to good locations cut **both** picking (-21%) and
  storage (-18%), with no trade-off at all [5]. A good local rule got nearly all of the gain.
- The offset above is partly an accounting artefact. The author says picking is under-counted by more
  than half. Doubling picking turns the 0.4-point gain into roughly 5.6 points [calc].
- Integrated-versus-sequential gaps can be small: 0.997 against 0.989 on a normalised score in an
  e-grocery case [6].

**Consequence for the design.** Published gains come from places where departments compete for one
scarce thing: near locations, aisle access, dock time, or crew hours. If no such resource binds, the
local optimum is probably close to the global one [calc]. The experiment needs a binding shared
resource, and should report what happens when it does not bind.

## 1. Closed forms and bounds

### Travel

| Result | Statement | Source |
|---|---|---|
| Unit-load labour | Annual labour is proportional to sum(d_i n_i); d_i = receiving to location to shipping, n_i = visits | [1] F |
| Visits per location | Units shipped / maximum units in storage | [1] F |
| Route length, return routing | Distance in aisle *i* = 2 P_i w_c + 2 sum_j (j - 1/2) f p_ij prod_{h>j}(1 - p_ih). p_ij = chance the item at location j is on the order; P_i = chance the aisle is visited; w_c = cross-aisle to aisle head; f = location length | [2] F |
| Cross-aisle part | 2 w_a (i - 1) x P(aisle i is the last one visited), summed over aisles, then divided by P(order not empty) | [2] F |
| Other routing | S-shape, largest-gap and midpoint also have exact forms | [2] F |
| Whole distribution of pick time | Exact transform for return routing with Poisson order size, one or two blocks, random or class-based storage | [7] F |

The return-routing form assumes items appear on an order independently. It takes any assignment, so
a before/after pair of placements can be priced without a run.

**Dual command (put away one load, fetch another on the way back).** Pairing stows with retrievals is
an assignment problem. It saves nothing if receiving and shipping do not overlap in time, and may save nothing if
their docks are on opposite sides [1, F]. This is a real cross-department term: unload *timing*
creates or destroys the pairing.

### Slotting

- **COI** (cube-per-order index: space needed per pick; lowest goes nearest). It minimises travel for
  single-command picking. For multi-stop picking it can be arbitrarily bad: for any integer p there is
  a case where it costs p times the optimum [8, A]. So COI is a benchmark, not a bound, for tours.
- **Random against class-based against full turnover.** In a unit-load model that counts space, class-based generally
  beats full turnover, because full turnover needs nearly 50% more space than random. No more than
  5 classes is best [9, F]. A separate study also finds few classes best and travel flat around the
  optimum [10, A].
- **Skew.** With random storage, travel is about 38% lower at 20%/90% skew than at 20%/20%, only
  because the warehouse shrinks [9, F]. Skew therefore changes the baseline as well as the gain.
- **Two or three classes capture most of the gain:** about 71% and 86% of the full-velocity benefit in
  a robotic fulfilment model, near the 70% and 85% it reports for the 1976 AS/RS paper [11, F].
- **Duration of stay.** Teaching notes report simulated travel savings over dedicated storage of
  20-30% for adaptive duration-of-stay and 15% for two classes; dedicated full-turnover was worst
  [12, F]. The underlying paper derives an optimal policy for balanced input and output [13, A]. It
  needs a departure estimate per load.

### Forward pick and restock: two departments, one formula [1, F]

- Restocks per year = flow / volume held (f_i / v_i).
- Minimise sum over SKUs of (c1 p_i + c_r f_i / v_i) if held forward, or c2 p_i if not.
- Optimal space goes with the square root of flow. Equal-time allocation caused 1.45 times the optimal
  restocks for 6,000 drugstore SKUs and 2.44 times for 4,000 telecoms SKUs.
- The waste is bounded by a skew ratio: at most 1 + CV^2, where CV is the coefficient of variation of
  flow across SKUs. (The inequality sign was lost in my text extraction; I re-derived its direction.)

Locally sensible rules can therefore cost real labour. This is proven for *restock* labour given a
fixed forward area, not for unloading.

### Availability

- Base stock, continuous review, fixed lead time, backorders: fill rate = P(lead-time demand <= base
  stock) for continuous demand; for whole units read it as strictly below base stock [calc]. On-hand = base stock - mean lead-time demand + expected backorders [3, A; encyclopaedia page citing
  Hopp & Spearman and Zipkin]. I could not open a primary text, so check it before building on it.
- What unload order changes is the effective lead time, dock wait included. Availability moves only
  for SKUs whose lead-time demand is close to their stock level [calc].

### Dock doors and trailer order

- Doors behave as a queue, so waiting rises sharply as arrivals near capacity [1, F].
- Academic truck scheduling is mostly about cross-docks, with tardiness, makespan or travel as the
  objective [S, search results only].
- Practice: a Walmart application scores trailers on must-arrive-by date, yard time, outbound need and
  similar factors [14, F, first part]. A Target patent ranks high-priority categories, then inventory-readiness date,
  then store need [15, F, first part]. In the parts I read, neither uses put-away or picking labour, and neither reports
  measured benefits.
- A closed form for trailer order that includes downstream labour: **not found**. An obvious candidate
  is to rank by (labour and shortage cost avoided) / (unload hours). That is my suggestion, not a
  sourced result.

### Crew sizing

- For many parallel queues with random demand, the cheapest mix is mostly specialised staff plus a
  lower-order amount of two-skill staff. When extra flexibility is free, the two-skill mix is at most
  20% worse, on the model's fluctuation-scale cost [4, F]. The model is symmetric and high-volume; a warehouse is neither for certain.
- A simulation on real warehouse data moved workers between inbound and outbound at a constant
  headcount. Under 10% less inbound service bought over 30% more outbound service [16, F]. This is a
  service result, **not** a saving in hours.
- A closed form for one crew shared by receiving, put-away and picking: **not found**.

## 2. Ratios, and how the reference warehouse compares

**The reference is slow, and the store section is an outlier.**

| Site | SKUs | Volume | Mean days between lines, per SKU |
|---|---|---|---|
| Reference, store | 239,938 | 588.7 lines/day | 408 |
| Reference, fulfillment | 160,062 | 2,903.2 lines/day | 55 |
| Parts Town parts DC [17, A] | 165,000 | about 22,000 items/day | at least 7.5 [calc; lines cannot exceed items] |
| Medium-parts zone, production logistics centre [5, F] | 1,700 | 4,107 lines in 3 months | about 38 [calc] |
| Spare-parts importer [18, S] | about 20,000 | 75% of SKUs under one line per 3 months | over 90 for that 75% |
| US military service-parts DC [1, F] | hundreds of thousands | tens of thousands shipped only one or two last year | roughly 180 to 365+ for those |

- **Fulfillment (55 days) is plausible** for a slow parts operation: it sits near the 1,700-SKU zone.
- **Store (408 days) is not a plausible average.** It matches the slowest *tail* of a service-parts DC,
  not the mean of one. I found no published site whose average SKU is that slow.
- **Total lines are ordinary; the SKU count is what is large.** The textbook puts a moderately active site at 2,000 to 8,000
  lines a day and a very active one at 10,000 to 40,000 [1, F]. The two sections together ship about
  3,492 [calc]; the store section alone is well below the range.
- **Turnover.** Taking the map's figures at face value, 8% in 40 days is about 0.7 turns a year (500
  days of stock), and 42% is about 3.8 turns (95 days) [calc]. US merchant wholesalers held 1.21 months
  of sales in October 2026, and retailers 1.36 [19, F]: roughly 36 and 41 days [calc]. Census ratios are in
  dollars and cover whole firms, so this is an order-of-magnitude check only.

**An equal rate per SKU is the assumption to drop first.** In the 1,700-SKU zone, only 45% of products
were picked at all, although the average was 2.4 lines each [5, F]. Equal Poisson rates would have
touched about 91% [calc]. Published skew, as share of volume or picks on top SKUs:

- top 10% of SKUs = 68.7% of picks in one 5,000-SKU data set [20, S];
- top 10-15% = about 80% of volume in another [21, S];
- the busiest 5,000 SKUs = over 75% of picks in a textbook example [1, F];
- office products are only mildly skewed, fashion extremely so [1, S].

**Two warehouses in one.** The textbook describes a small popular set that holds the labour and a long
tail that holds the space [1, F]. That is a fair reading of these two sections.

## 3. Does local optimisation miss the global optimum?

Cost shares set the ceiling. The textbook gives receiving about 10%, put-away 15% and picking 55% of
operating cost, with travel 55% of picking time [1, F]. Picking travel is therefore about 30% of the
total [calc]. These are generic, old figures.

### For

| Evidence | Size | Caveat |
|---|---|---|
| Greedy relocation on top of good put-away [5, F] | Picking saving 21% to 36%; storage saving 18% to 8%; total 19.7% to 20.1% | One site, cost in aisle changes, picking under-counted |
| Dense "optimal" slotting, then random put-away [5, F] | First-period storage effort 24,766 against 18,716 aisle changes, +32% [calc] | Same data |
| Slotting by pick frequency alone [5, F] | Distance 11.6 km against 16.6-18.8; makespan 708 min against 386-534 | One day, 89 orders; makespan, not hours |
| Pick schedule grouped by destination [5, F] | Helps in-house transport, worsens picking congestion and staging space | Same case |
| Stow decision gates the storage decision [11, F] | Best storage policy saves 8.6% travel with random stowing, 43.3% with velocity-based stowing | Illustrative model, robot travel |
| Equal-time forward stocking [1, F] | 1.45 to 2.44 times the optimal restocks | Within one department pair |
| Review of combined order-picking decisions [22, A] | Solving one problem at a time may be suboptimal; reports large gains from combining | Picking decisions only |
| Framework review of warehouse design [23, F] | Research is mostly on isolated subproblems; calls for integrated models | A call for work, not evidence of size |
| Joint storage and routing [24, F] | 27% to 62% shorter routes than common policies | Orders known in advance; picking only; ignores rearranging cost |

The stowing result is the best analogue for the claim: an *inbound* choice decided how much the
*outbound* policy was worth.

### Against

- **One rule can serve both departments.** Good put-away of incoming goods cut picking and storage
  together [5, F]. When both trips start at the same dock, near is near for both [calc].
- **Good local rules are often near-optimal.** The best of four common storage rules was within 1.82%
  of optimal for return routing, but up to 8.4% off for largest-gap and midpoint [2, F]. The *wrong* rule is
  expensive: 334 against 190 in one setting.
- **Optima are flat.** Travel barely changes around the best number of classes [10, A].
- **Sequential can be nearly as good.** 0.989 against 0.997 [6, F], although the sequential version
  first had to drop SKUs to become feasible.
- **Clever is not much better than simple.** Affinity slotting beat COI by only 3-4% where affinity
  was weak [5, F].
- **Integration may only move service around.** The crew reallocation study improved outbound at
  inbound's expense, with no hours saved [16, F].

**Reading.** The literature supports "local optimisation *can* be globally worse". It does not support
"usually is", and gives no size for receiving + put-away + picking together.

## 4. How long a new put-away policy takes to show

**No study I found sets out to measure this.** The best evidence is one table in [5, F]. The policy for *incoming*
goods switches from random to COI and nothing is relocated:

| Snapshot after switch | Picking effort, random | Picking effort, COI | Change [calc] |
|---|---|---|---|
| 0 months | 9,878 | 9,878 | 0% |
| 3 months | 17,868 | 13,642 | -24% |
| 6 months | 13,408 | 10,308 | -23% |
| 8 months | 14,868 | 10,654 | -28% |
| 12 months | 15,370 | 11,826 | -23% |

- The effect was fully present by the first snapshot. That is fast because the stock turned over fast:
  almost 12,000 products passed through about 5,000 pallet positions in 13 months, one pallet each.
- Picking has no gain at time zero, but storage effort falls at once. **Put-away shows first, picking
  later**, so a short run is biased towards whichever department moves first [calc].
- It fades the same way. After a perfect re-slotting, a year of random put-away left picking only
  about 11% better than never re-slotting (13,648 against 15,370) [calc]; the author calls the effect
  almost evaporated.
- A full re-slotting took about five months to pay back. Swapping 40 of 1,700 products (20 moves)
  cut travel 15-18% over the observation window.

**A rule for this project [calc].** At equal rates, the share of SKUs with at least one line in *t*
days is 1 - exp(-t / gap):

| Days | Store (408) | Fulfillment (55) |
|---|---|---|
| 40 | 9% | 52% |
| 90 | 20% | 81% |
| 365 | 59% | 100% |

One line is not one restock, so the policy-placed share is lower; the map's estimate is about 7% and
41% of lines on day 20-39. Time to effect scales with **days of stock**, not with calendar days, so
the run length should be stated in turns.

**Rough ceiling [calc].** Saving = picking-travel share (30%) x travel saving (23%, from [5]) x share
of lines on policy-placed stock:

- store: 0.30 x 0.23 x 0.07 = **about 0.5%** of total cost;
- fulfillment: 0.30 x 0.23 x 0.41 = **about 3%**.

This covers placement only. It leaves out avoided shortages and dock congestion, and it mixes one
site's saving with generic cost shares. It does suggest a 40-day store run could not show the effect.
Skewed rates would raise both figures, because fast SKUs restock first.

## Published ranges for the ratios

| Ratio | Published values | Reference | Source |
|---|---|---|---|
| Lines per day, site | 2,000-8,000 moderate; 10,000-40,000 very active; over 80,000 top | 589 store; 2,903 fulfillment | [1] F |
| Days between lines per SKU | About 38 (parts zone); at least 7.5 (parts DC); over 90 for 75% of SKUs (importer) | 408; 55 | [5] F, [17] A, [18] S; partly calc |
| SKUs with no pick in the window | About 55% over 3 months | Not stated | [5] F |
| Demand skew | Top 10% = 69% of picks; top 10-15% = 80% of volume | Not stated | [20] S, [21] S |
| Stock / monthly sales | 1.21 wholesale; 1.36 retail; 0.82 food stores; 2.56 building materials | About 16 and 3 months [calc] | [19] F |
| Turns per year | 4 in a worked example, not a benchmark | About 0.7; 3.8 [calc] | [1] F |
| Cost shares | Receiving 10%, put-away 15%, picking 55% | Not stated | [1] F |
| Travel share of picking time | 55% | Not stated | [1] F |
| Storage fill | 80% to 100% swing over 13 months in one site | Not stated | [5] F, read off a chart |
| Peak capacity used | Median 95% | Not stated | [25] S |
| Lines per labour hour | Median 35; best in class 92.8 or more (2018 report) | Not stated | [25] S |
| Best number of storage classes | 5 or fewer | Not stated | [9] F, [10] A |
| Crew utilisation | **Not found** | | |
| Doors per unit of flow | **Not found** | | |

## Not found

- Any model or trial of unload order judged on total labour hours.
- A closed form for a crew shared across receiving, put-away and picking.
- A measured transient after a put-away policy change, beyond the one table above.
- Published ranges for crew utilisation, door load, or a free benchmark for warehouse turns. The
  standard industry report is paid.
- Any real site averaging one line per SKU every 400 days.
- Full text of the main interaction study (storage, batching, zoning, routing) [26]; its server was
  down. It is the most useful source still to read.

## Sources

| # | Source | Read |
|---|---|---|
| 1 | Bartholdi & Hackman, *Warehouse & Distribution Science* 0.98. <https://www2.isye.gatech.edu/~jjb/wh/book/editions/wh-sci-0.98.pdf> (office/fashion skew comes from a snippet of the older edition: <https://www2.isye.gatech.edu/~spyros/courses/IE6202/Fall-2002/Bartholdi-Hackman.pdf>) | F; older edition S |
| 2 | Dijkstra & Roodbergen 2017, exact route-length formulas. <https://cedric.cnam.fr/~bentzc/INITREC/Files/FM6.pdf> | F |
| 3 | Base stock model. <https://en.wikipedia.org/wiki/Base_stock_model> | Page read; secondary source |
| 4 | Bassamboo, Randhawa & Van Mieghem 2012. <https://www.kellogg.northwestern.edu/faculty/vanmieghem/htm/pubs/2012_Bassamboo_Randhawa_JVM_ALittleFlexIsAllYouNeedinQueuing.pdf> | F (abstract, introduction, conclusion) |
| 5 | Kofler, storage location assignment under dynamic conditions (thesis). <https://epub.jku.at/download/pdf/483120?name=Optimising+the+storage+location+assignment+problem+under+dynamic+conditions> | F (case studies 2, 3, 5; conclusions) |
| 6 | Winkelmann et al. 2023, e-grocery storage assignment. <https://arxiv.org/pdf/2209.03998> | F |
| 7 | Engels et al. 2022, order picking time distribution. <https://arxiv.org/pdf/2207.12695v1> | F |
| 8 | Schuur 2015, worst case of COI. <https://ideas.repec.org/a/eee/proeco/v170y2015ipcp801-804.html> | A |
| 9 | Guo, Yu & de Koster 2016, storage space and storage policy. <https://repub.eur.nl/pub/86663/REPUB_86663.pdf> | F |
| 10 | Yu, de Koster & Guo 2015, finite number of items. <https://repub.eur.nl/pub/85279> | A |
| 11 | Yuan, Cezik & Graves 2018, velocity-based storage. <https://cdn.amazon.science/d9/2c/9a434b16416684fbbd3446aa1bc1/velocity-based-storage-assignment-in-semi-automated-storage-systems.pdf> | F |
| 12 | Goetschalckx, *Logistics Systems Design*, storage systems chapter. <https://www2.isye.gatech.edu/~mgoetsch/cali/Logistics%20Systems%20Design/Full%20Text%20PDF/Storage%20Systems.pdf> | F |
| 13 | Goetschalckx & Ratliff 1990, duration of stay. <https://ideas.repec.org/a/inm/ormnsc/v36y1990i9p1120-1132.html> | A |
| 14 | Trailer unload prioritization, US20250013981A1. <https://patents.google.com/patent/US20250013981A1/en> | About first two thirds |
| 15 | Inventory ready date trailer prioritization, US11640580B2. <https://patents.google.com/patent/US11640580B2/en> | About first third |
| 16 | Ganbold et al. 2020, warehouse worker assignment. <https://pdfs.semanticscholar.org/e03b/67c2eece7c3e68c800f5f22b2cfd34a0e27d.pdf> | F |
| 17 | Parts Town system report. <https://www.mmh.com/article/going_to_town_with_fulfillment_at_parts_town/Storage> | Page read through a summariser |
| 18 | Spare parts inventories, ASCM. <https://www.ascm.org/ascm-insights/saving-time-and-effort-with-spare-parts-inventories/> | S (page came back empty) |
| 19 | US Census, Manufacturing and Trade Inventories and Sales, 16 December 2026. <https://www.census.gov/mtis/www/data/pdf/mtis_current.pdf> | F |
| 20 | Forward area sizing patent. <https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10956858> | S |
| 21 | University of Porto thesis on multi-SKU demand. <https://repositorio-aberto.up.pt/bitstream/10216/168779/2/735399.pdf> | S |
| 22 | van Gils et al. 2018, review of combined planning problems. <https://ideas.repec.org/a/eee/ejores/v267y2018i1p1-15.html> | A |
| 23 | Rouwenhorst et al., warehouse design and control (working paper). <https://ris.utwente.nl/ws/files/5153892/beta%20wp44.pdf> | F (searched for the relevant passages) |
| 24 | Silva et al. 2019, storage location and order picking. <https://www.cirrelt.ca/DocumentsTravail/CIRRELT-2019-50.pdf> | F |
| 25 | WERC figures as reported by Honeywell. <https://www.honeywell.com/us/en/news/featured-stories/2020/02/which-metrics-matter-most-to-dc-operations> | S (page opened without the figures) |
| 26 | van Gils et al. 2018, interactions tested by ANOVA. <https://ideas.repec.org/a/eee/proeco/v197y2018icp243-261.html> | A |

**Cautions on source 5.** It carries much of sections 3 and 4, so its limits matter. It is one site;
effort is counted in aisle changes, not hours; and each pick snapshot is a one-month forecast. Its
text swaps the totals of two scenarios relative to its own table; I used the table.
