# Check: how often a picker's cart is changed

For [Design how the formulas are confirmed](../issues/10-design-the-experiment.md). **The plan was written on 2026-12-24 before any of these runs.**

## Plan

**Formula** (`CART_CHANGES` in `Optimization/simconfig/models/pick.py`), with v the volume of one pick and y its height:

    empty space on a cart when it is changed  =  sum of v^2 / (2 x sum of v)
    changes                                   =  sum of v / (cart - empty space)
    height a cart is changed at               =  sum of v y / sum of v

**Taken from each run:** the volume and height of its picks. So this tests the rule for changes, not whether the picks can be foreseen. The times of a
change are inputs, shared by both sides, and are not tested.

**Checked:** changes a day, and hours of changes a day, in each channel. 12 errors, with intervals that all hold together at 95%.

**Runs:** the naive put, 500 items, seeds 1001 to 1040, 130 days with the first 30 left out, under three settings:

1. usual
2. carts 0.7 of the usual size in both channels (store 87,500 cu in, fulfillment 17,500): picks are larger beside the cart
3. `units_spread` 3: picks differ more in size

**Expected:** no error found in any of the 12.
**Not to be changed after seeing the runs:** the formula, the settings, the seeds, the number of runs, the first days left out.

## Result, 2026-12-24

**No error found in any of the 12, as expected.** 120 runs; the plan and the formula were the same files, byte for byte, before and after them. Error is run less
formula, as part of what the runs came to.

| | runs | formula | error | between |
|---|---|---|---|---|
| **usual:** store, changes a day | 0.921 | 0.921 | +0.01% | -0.23% and +0.24% |
| store, hours a day | 0.0466 | 0.0466 | +0.06% | -0.27% and +0.40% |
| fulfillment, changes a day | 18.86 | 18.86 | 0.00% | -0.03% and +0.04% |
| fulfillment, hours a day | 1.557 | 1.557 | 0.00% | -0.03% and +0.04% |
| **carts of 0.7:** store, changes a day | 2.014 | 2.014 | +0.02% | -0.12% and +0.16% |
| store, hours a day | 0.102 | 0.102 | 0.00% | -0.18% and +0.17% |
| fulfillment, changes a day | 23.85 | 23.84 | +0.02% | -0.02% and +0.07% |
| fulfillment, hours a day | 1.969 | 1.969 | +0.02% | -0.02% and +0.07% |
| **units spread 3:** store, changes a day | 1.011 | 1.010 | +0.06% | -0.17% and +0.30% |
| store, hours a day | 0.0511 | 0.0511 | +0.03% | -0.29% and +0.36% |
| fulfillment, changes a day | 18.44 | 18.44 | +0.01% | -0.02% and +0.04% |
| fulfillment, hours a day | 1.523 | 1.523 | +0.01% | -0.02% and +0.04% |

**What it does not show:** that the picks themselves can be foreseen from the inputs, that a change takes the seconds it is given, or anything about other settings,
goods or strategies.
