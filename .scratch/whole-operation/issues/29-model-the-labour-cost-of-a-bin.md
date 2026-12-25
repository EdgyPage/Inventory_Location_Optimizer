# Model the expected labour cost of a bin, across departments that work at once

Type: grilling
Status: claimed
Blocked by: 23, 24, 27

## Question

User, 2026-12-24: "I know the placement rules matter. The puts rule will matter too because the majority of the cost per item is the pick cost in an environment of many palletized skus. Three Inbound will also matter for stock
availability and the difference in packing times is a localized difference, at best. The issue is mathematically modeling a warehouse labor hour performance between parallel, concurrent workers in different departments against the
bin location differences given the expected value of the labor cost of placement."

So, as equations that can be read on one page and checked against the full site:

1. What is the expected labour cost of putting this pack in that bin: the putter now, and the pickers until it is empty?
2. How do those costs add up to the hours of the whole warehouse?
3. What changes when the departments work at once: when does one department's work hold up another's, and what is an hour worth in the department that is full? That is where the split of staff comes from.

**Taken as known, not to be tested again:** the rules for bins matter; inbound matters through what is in stock; packing differs little and locally.

**Done when** the three are written down, each is marked as checked or not, and the user agrees it is the model to work with.

## The site it is worked out on, 2026-12-24

**Agreed:** a site with fuller pallets becomes the main case and today's stays as the slow one ("Yes").

**Found while looking for it: more demand does not fill pallets.** At 1 to 80 times the store's demand a pallet holds about 5 units, 7% of its room. `Warehouse/layout/Storage_Primitive.py` lays the units of a pack in ONE ROW, along one side or upwards
(`_tiered_fit_dims`, `_singleton_fit_dims`; `_max_qty_fits` stops at 16). So a pallet of 4 x 4 x 4 in items holds 12, where 1,728 fit. It is so for pallets, single bins and fulfillment bins, and in every simulation this repo has run. Whether it was meant is
not written anywhere that was found.

**Tried in scratch only,** rows and layers on the whole floor of the pallet or bin (naive put, units only, 500 items):

| site, store / fulfillment demand | stacking | bought for | units on a pallet | units of the store on pallets | units in a fulfillment bin |
|---|---|---|---|---|---|
| today | one row | 10 days | 5 | 53% | 1.6 |
| 8x / 7x | one row | 10 days | 6 | 71% | 1.7 |
| today | layers | 10 days | 11 | 5% | 1.9 |
| 8x / 7x | layers | 10 days | 30 | 27% | 2.6 |
| 8x / 7x | layers | 30 days | 45 | 50% | 3.2 |
| 8x / 7x | layers | 60 days | 48 | 58% | 3.5 |

With layers the middle item has room for 72 on a pallet, and most purchases are too small to fill one: what is over goes to single bins. So it takes both, layers and larger purchases. Not tried: a limit on the weight of a pallet; these came to 150 to 400.

**For the user:** whether goods are to be stacked in layers, and whether the store buys by the pallet.
