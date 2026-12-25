# The labour cost of a bin, across departments that work at once

For [Model the expected labour cost of a bin](../issues/29-model-the-labour-cost-of-a-bin.md). First draft, 2026-12-24, not agreed. **Section 3 is wrong as written, and every number is from before the packing was mended:** see [the handoff](../HANDOFF.md). Every aisle is one-way. Times are designed, not measured.

## 1. One pack in one bin

Pack of `q` units of item `i`, in a bin of aisle `a` at height `y`. The cost of the choice is the putter now and the pickers until it is empty:

    C(i, a, y)  =  put(i, a, y)  +  visits x pick(i, a, y)

    visits      =  1 + (q - 1) / u                                u: units of the item taken in a day it is ordered
    pick        =  share_a x (L / v + 2 y / w)  +  (1 - share_a) x y / w  +  M(y) x (stop + units x (label + hands_i))
    put, pallet =  L / v + 2 y / w  +  load + load_ft x y
    put, cart   =  its part of L / v for each aisle the cart enters  +  lift  +  M(y) x (put stop + digging + units x (put label + hands_i))

`L` length of an aisle, `v` walking and `w` lifting speed, `M` the factor for height. `share_a` is the part of opening the aisle that this visit pays, split evenly with whatever else is picked there that day:

    share_a  =  average of 1 / (1 + others there that day)  =  integral from 0 to 1 of  product over the other items j in the aisle of (1 - p_j t)  dt

with `p_j` the chance that item `j` is ordered on a day.

**What that says about bin locations.** A one-way aisle is walked whole, so *how far along the aisle a bin lies costs nothing*, to the putter or the picker. Two things about a bin matter: **how high** it is, and **what else is picked in its aisle**.

## 2. The whole warehouse

A day's expected hours, for shelves holding given goods:

    picking   =  sum over aisles of  [1 - product over its items of (1 - p_j)] x L / v   +   sum over visits of lift and handling
    put-away  =  sum over the packs arriving that day of  put(i, a, y)
    carts     =  volume picked / (cart - empty space on it)  x  seconds a change
    packing   =  units bought x seconds an item
    W         =  packing + put-away + picking + carts

The shares of section 1 add up to the aisles really opened, so adding `C` over the packs put away in a settled warehouse gives its put-away and picking. Bins change put-away and picking; they hardly change packing or carts.

## 3. Departments that work at once

`c_d` workers in department `d`, `H` hours in a day, busy share `r_d = W_d / (c_d H)`.

- **Working side by side costs nothing by itself.** `W` is a sum of task times and holds no `c_d`, for as long as every department finishes. Workers set when the work is done.
- **A department that is nearly full holds up the next.** Its work left over follows `left(t+1) = max(0, left(t) + W_d(t) - c_d H)`. Goods not put away cannot be picked, so the wait adds to the time from order to shelf and units are missed once stock no longer covers it.
- **So an hour is not worth the same everywhere.** Choosing bins for the fewest hours, with no department over the share `r` it can be kept to, is

      minimise  sum over d of  m_d x W_d(bins)        m_d = 1 + the price of an hour in d, and that price is 0 unless d is full

  A putter's hour weighs more than a picker's when the putters are the ones who are full, and the best bins move with it.
- **The split of staff.** If workers can move between departments, one price holds for all, every `m_d` is the same, and it comes apart in two steps: choose bins for the fewest hours in all, then share the workers by work, `c_d = C x W_d / W`.

## What is checked

| part | against | result |
|---|---|---|
| cost of picking a pack, said when it is put away | what each pack then caused, naive put, 6 runs, 304,000 packs | fulfillment 2% high; store 12% high, most of it in high bins. Packs said to be dear were dear: 39 s for the cheapest tenth and 289 s for the dearest in the store |
| hours of the whole warehouse, given the orders | full site, same rule, 3 runs | within 0.2% |
| crew size costs nothing until a department is nearly full | full site, putters 56%, 74% and 95% busy (store two-way then) | +0.1%, +0.2% and +1.2% hours; units missed 0.19% to 0.24% at 95% |
| hours expected from the shelves alone (section 2, first line) | | not checked |
| work left over, the price of an hour, the split of staff | | not checked |

The store is too high because a visit is charged the climb from the floor even when the picker is already up.

## What the 500-item site is like

Seconds for each unit under the naive put, cart changes and packing apart:

| | units in a pack | visits to it | put | pick |
|---|---|---|---|---|
| store pallet | 4.8 | 1.5 | 28.7 | 42.7 |
| store single bin | 2.1 | 1.3 | 30.3 | 39.5 |
| fulfillment bin | 1.6 | 1.3 | 16.4 | 12.2 |

A pallet here holds about 5 units and has room for about 70, because a store item sells about once in 83 days and is stocked for two orders. In a warehouse of fuller pallets putting away nearly vanishes from the cost of a unit, by the equations of
section 1 for the same goods and heights:

| units on a pallet | put, s a unit | pick, s a unit | picking's part |
|---|---|---|---|
| 5 | 28.5 | 47.2 | 62% |
| 10 | 13.7 | 40.3 | 75% |
| 20 | 6.8 | 37.0 | 84% |
| 40 | 3.4 | 35.4 | 91% |
