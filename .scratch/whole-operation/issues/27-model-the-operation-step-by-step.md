# Model the operation step by step, from one bin

Type: task
Status: claimed
Blocked by: 10

## Question

What equations give the hours and the misses of each day, built up from the smallest piece?

User, 2026-12-24: "Maybe we need a smaller problem space. See if you can model a bin's activity, then a warehouse shelf, then multipe shelves, then
model the non-instant puts, then the inbound." And: "The equation or whatever is ultimately composable based on other departments ... You coud
model the impact of picking every single bin as an expected value of labor costs". And: "We have a global clock time t that we can use to order effects".

The user had earlier floated one recursion for all of it, then: "I was spitballing", asking that the work not be tied to one kind of model. So each step stands by
itself, is checked against the simulator before the next is added, and says what it hands on.

## Rules

1. **Hours are one sum:** over tasks, expected times at day t x seconds each. Expected values add up whatever the pieces share.
2. **The clock links the steps.** What a step hands on at the end of day t is what the next starts from on day t + 1: goods put away today are picked from
   tomorrow, and a bin emptied today is free from tomorrow.
3. **Chances are handed on, not averages.** An average of 5 units left can be always 5, or 0 half the time and 10 the other half, and only the second misses orders.

## Steps

| step | what is new | what it hands on | status |
|---|---|---|---|
| 1. one bin | units sold by day t | chance it is empty, units left, chance it is visited | built |
| 2. one shelf | many items share a walk | stops, distance, lift, hours a day | built |
| 3. several shelves | an item's bins in several aisles; bought together | the same, for a channel | built |
| 4. inbound | what is bought, trailers, dock, packing, misses | the packs ready to be put away each day | built |
| 5. puts that take time | goods arrive on the shelf later, in new bins | the hours of every department, each day | built for the naive put |

## Steps 1 and 2

`Optimization/simconfig/models/shelf.py`. An item's bins are emptied one after another, so a bin with `a` units before it and P of its own is described wholly
by the units sold so far, C(t): it holds a + P - C(t) units, kept between 0 and P; it is free once C(t) reaches a + P; and it is visited on a day whose sales reach its
stretch. Orders come by chance, so the chances of C(t) are known for every day.

Against the simulator's own shelves, stock and pickers, 3,000 repeats of 60 days, all intervals of a case holding together at 95%:

- **One bin,** either channel: no error found in 63 checks (visits, days free, units left, distance, hours). A single bin is visited so seldom that hours are only
  known to about 10 to 25%.
- **One shelf, fulfillment** (50 bins): no error found in 76 checks; hours in days 6 to 15 within 0.4%.
- **One shelf, store** (36 bins): error only in how much the platform moves, about 5% and up to 13% late on, because columns are taken to be apart and an item can have bins in
  several. No error found in hours, within about 2%.

## Step 3

Expected values add up over aisles, so a channel is the sum of its shelves. On the 500-item site as the naive put first fills it, emptied 500 times over 10 days
with nothing put away, 95% intervals together:

| hours of picking | days 1 | days 2 to 4 | days 5 to 10 |
|---|---|---|---|
| fulfillment (2,898 bins), error between | -0.7% and +0.6% | -0.4% and +0.3% | -0.2% and +0.3% |
| store (2,321 bins), error between | -3.2% and +9.7% | -4.2% and +3.7% | -4.0% and +1.3% |

No error found in aisles opened, stops, units, distance walked or hours. The store's platform movement is about 4% too high.

**Items bought together made no difference that could be seen,** with orders as they are sold or with one line to an order. The whole day is one batch and the naive put
does not place linked items side by side; a rule that does, or smaller batches, would have to be checked again. One layout only.

**Speed:** 2 s for fulfillment and 10 s for the store, for 10 days. The store is slower because its items have more units.

## Step 4: inbound

`Optimization/operation/units.py` runs the site's own trailers, dock, packing and stock rules with the shelves replaced by a count for each item. It gives what is ordered, bought,
delivered, packed and missed, packing's hours, and what the next step needs: the packs of each day in the order they leave packing, and what each shelf is asked for.
It takes for granted that every pack is put away the day it is ready.

Against the full site, 500 items, 130 days, four seeds each:

| setting | runs the same on every day | units missed, without bins and in full |
|---|---|---|
| usual | 4 of 4 | 48 and 48 |
| dock load 0.95 | 3 of 4 | 68.25 and 69.25 |
| one putter in each channel | 3 of 4 | 48 and 48.25 |
| 5-hour day | 4 of 4 | 48.25 and 48.25 |
| `headroom` 1.0 (whole aisles still left 39% of the store's bins free) | 4 of 4 | 48 and 48 |
| units spread 3, busy days 0.3 | 2 of 4 | 277.75 and 277.75 |
| half the shelf space in fulfillment | 4 of 4 | 48.5 and 48.5 |

"The same" is every unit missed, picked, bought and given to a channel. A difference starts with a cart ready so late that it is put away the next day.

**Where it fails:** when putters cannot keep up, or bins of a kind run out. Two seeds each, one putter in each channel: a 2-hour day misses 50.5 without bins and 52 in full; 1.5 hours, 48 and 197; 1 hour, 53 and 11,561. One packer and a 1-hour
day, with putters enough: the same in both, since packing is inside it. So the next step must say when put-away falls behind.

**And when bins run out, which the usual building does at 2,000 items.** One seed, 130 days: 267 units missed without bins and 563 in full (554 with six putters in each channel, so
putters are not the cause). With twice the bins, 268 in both and the same on every day. What runs out is the store's singleton bins:

| store singleton bins, 2,000 items | day 0 | 20 | 40 | 80 | 130 | 200 |
|---|---|---|---|---|---|---|
| in use, with room for all (4,500 built) | 2,101 | 2,568 | 2,938 | 3,451 | 3,699 | 3,700 |
| in use, as usually built (3,000) | 2,103 | 2,559 | 2,922 | 2,934 | 2,935 | 2,932 |
| packs waiting for a bin, as usually built | 0 | 0 | 32 | 785 | 1,496 | 2,294 |

The building is sized on the opening stock, which comes as pallets where it can. What is bought later comes in small lots, and those take singleton bins: about 1.8 times as many once settled.
At 500 items whole aisles happen to leave 1,500 for the 940 needed. **Settled with the user, 2026-12-24 ("Yes, size for settled"):** the building is sized on what it settles to. The 400
earlier days that the usual rates are counted over are gone through without bins, following packs, from a full start (`units.bins_needed`); the building has 1.25 times the most of each kind that were
in use at once. It rests on inputs alone and is the same for every strategy. Only the store's singleton bins come out larger than the opening stock needs. Over 200 days at 2,000 items, three
seeds, no pack waited for a bin, and units missed were 361 without bins and 364 in full, 292 and 282, 306 and 309; what is left is loads ready late in the day. The 500-item site keeps the same number of
aisles as before.

**One item as chances:** `Optimization/simconfig/models/stock.py` gives what is bought, there for new orders and missed on each day for an item kept in one place, exactly and with no draws. Against 4 million
drawn histories in each of four cases, no number was further off than chance allows. It leaves out waiting for the dock, a packer or a full cart, and items two channels keep.

**The log of packs** (`run --packs`) follows each pack from its bin to its last pick, in a file beside the run.

## Step 5: puts that take time

**When goods reach the shelf** (`units.Limits`). Each channel has its putters and so many bins of each kind in each aisle. A pack takes the smallest kind that suits it with one free, or waits; a load waits for a
putter. Given the same time for every load, this is the full site's put-away exactly: every count on every day, with thousands of goods waiting. What it does not know is the exact time of a load, which it works out from
where goods lie. When putters nearly fall behind, a few per cent there decides whether they do.

**Where goods go** (`places.py`) is stated in one place for each rule. For the naive put it is the site's own rule: the lowest-numbered aisle with a free bin of the pack's kind, there the bin quickest from where the
putter stands, a cart worked aisle by aisle, and a bin offered again once emptied. One thing is taken otherwise: what is quickest is judged for a typical pack of the kind. On the test goods over 99% of packs have the same aisle and
the same number of picks as in the full site.

**The quick bins are already the busier ones.** In the store the quickest quarter of the bins gets 26 to 43% of the puts, and opening stock stays in the slow ones; in fulfillment the difference is small. A better rule is measured against
that, not against goods lying anywhere.

**The labour equation** (`labour.py`): times done x seconds, for every department and day, from the inputs alone. [Checked four times](../assets/check-labour.md): a statement of averages ("goods lie evenly over the bins in use") was refuted and gave way,
step by step, to the site's own rules. **What that means:** it gives the hours because it follows every pack by the same rules, not because the hours follow from a short formula. It shows which part of the site each hour comes from and what a
rule can change, and it is a little faster than the full site, not many times: most of the time goes into preparing the building, which both do.

**Any rule for bins can be priced** (`places.Asked`, 2026-12-24). The rule's own function is asked where each load goes, on shelves that hold what it was told, so a rule is written once. `least` and `share`, which weigh the
putter's seconds against the picking each pack will cause, were each checked against the full site under the same rule: every department's hours are the same but for rounding, cart changes apart, and units missed are the same,
also where goods wait for putters or bins. They have not been compared with the naive put; that is for the experiments. `least` looks through many plans for a cart, which takes 1 to 3 seconds a day at 500 items, so 40 runs of 360 days
are an hour or two for each rule.

**What a rule for bins changes:** the hours of picking and of put-away, digging, where a picker's cart is changed, and which of two equal packs is emptied first. When nothing waits for a putter or a bin it does not change
misses, purchases, packs, packing or the number of picks, since those rest only on the day goods reach the shelf.

**What a put has to earn itself back in.** Packs put away in days 1 to 150 and followed to day 700, 500 items, two seeds:

| | picks from a pack | packs with one pick | days it holds its bin |
|---|---|---|---|
| fulfillment | 1.3 | 72% | 8 |
| store, pallets | 1.5 | 56% | 148 or more |
| store, singletons | 1.4 | 78% | 53 |

So a slower put has one pick to earn it back for about seven packs in ten, and in the store that pick comes weeks or months later. A comparison of a few months charges the store's puts in full and sees part of
their return.

## How the steps are linked

From [How to model the operation: research and audit](../assets/how-to-model-the-operation.md): in layers (units, packs, places, hours, choice), each handing on counts and chances by day. Misses and
purchases hardly depend on which bin goods are in, so step 5 can be modelled before step 4 and hand it the packs of each day. 

**Agreed with the user, 2026-12-24:** inbound comes before puts; the units layer is worked out by running the site's own stock, dock and packing rules on units alone, with fixed random
orders and its own error range, and an exact recursion checks single items; a run can save a log that follows each pack from its bin to its last pick.

## Not covered yet

It is for standing stock: a new pack would change the order the bins are emptied in, which is step 5.
