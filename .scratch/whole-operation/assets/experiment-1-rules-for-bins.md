# Experiment 1: what choosing a bin is worth once put-away is paid for

For [Compare the rules for bins with the naive put](../issues/28-compare-rules-for-bins.md). **The plan was written on 2026-12-24 before any of these runs.**

## Plan

**Question:** how many hours do the two rules that weigh the putter's seconds against the picking a pack will cause save over the naive put, all departments counted, where do they come from, and does it cost missed units?

**Known already:** the rules for bins matter. Earlier experiments found it on picking time alone, against bins taken at random (first in, first out): about 1% of picking in the store, more in fulfillment once most stock was placed by the rule. They did not charge
the putter's extra time, and the naive put here is a better starting point than random bins. So those sizes do not carry over.

| rule | how it picks a bin |
|---|---|
| `naive` | nearest aisle, quickest free bin, the aisle finished before leaving it |
| `least` | the fewest seconds of putter and picker together; opening an aisle is charged to a pack that would be alone in it |
| `share` | the same, but opening an aisle is shared by every item picked there that day |

**Runs:** 40 sets of orders (seeds 2001 to 2040, not used before), 360 days each, all three rules on each: 120 runs. 500 items sold in both channels, every input at its usual value. The opening stock is placed by the naive put for
all three. Loads, packing and trailers follow the same rules in all.

**Read with** `python -m Optimization.operation compare`: units missed in each channel and in both, and hours of labour, a day, each rule less the naive put, for days 1 to 30, 31 to 195, 196 to 360 and all 360. All the intervals hold together at 95%.
The verdict is by the rules agreed in [Design how the formulas are confirmed](../issues/10-design-the-experiment.md), with one addition made before these runs: a line that is higher on average and cannot be told stops a win.

**The answer** is the verdict over all 360 days, with the last period for what it settles to. `least` and `share` are each compared with the naive put, not with each other.

**Expected:** more hours of put-away and fewer of picking for both, since that is what they weigh. Whether the total falls is not predicted. Units missed should hardly differ, as the crew holds nothing back at this size.

**Seen before:** a reviewer of the churn work ran `least` beside the naive put unasked, on a small site under older settings. It was set aside and nothing here was chosen from it.

**Not to be changed after seeing the runs:** the rules, the settings, the seeds, the number of runs, the periods, the way they are read.

**It does not say** what holds for other goods, sizes or settings, or for a real site: task times are designed, not measured.
