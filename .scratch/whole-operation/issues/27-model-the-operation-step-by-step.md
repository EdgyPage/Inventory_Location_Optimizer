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
| 4. inbound | what is bought, trailers, dock, packing, misses | the packs ready to be put away each day | next |
| 5. puts that take time | goods arrive on the shelf later, in new bins | which bins are filled when, put-away hours | |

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

## How the steps are linked

From [How to model the operation: research and audit](../assets/how-to-model-the-operation.md): in layers (units, packs, places, hours, choice), each handing on counts and chances by day. Misses and
purchases hardly depend on which bin goods are in, so step 5 can be modelled before step 4 and hand it the packs of each day. 

**Agreed with the user, 2026-12-24:** inbound comes before puts; the units layer is worked out by running the site's own stock, dock and packing rules on units alone, with fixed random
orders and its own error range, and an exact recursion checks single items; a run can save a log that follows each pack from its bin to its last pick.

## Not covered yet

It is for standing stock: a new pack would change the order the bins are emptied in, which is step 5.
