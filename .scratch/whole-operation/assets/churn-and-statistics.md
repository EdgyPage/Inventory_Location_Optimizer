# Churn as a calculation, and confirming with statistics

2026-12-24, for [Design how the formulas are confirmed](../issues/10-design-the-experiment.md). Checked by two independent agents, who corrected the first
draft in several places. Naive put only, one 500-item catalogue. User: "use confidence intervals and stats to measure chance without hard
coding percent difference rules", and on the opening stock: "this is the problem we're trying to fix with better modeling. How do we
set what the churn rate is mathematically?"

## 1. Churn

**Turnover:** how often the stock is sold in a year, against the planned level.

    turns a year = 365 x (units sold to its own orders + units picked for the other channel) a day / units held at the planned level

Where the least stock rules (82% of store items), units cancel for the item's own orders: `365 x order lines a day / floor_lines`. Today that
is 2.1 to 2.3 turns in the store. With fulfillment's shortages, which the store also fills, a run gave 2.9. The shortage part does not shrink when the
store's own lines do, so setting turns by lines alone fails most where turns are low (0.6 against 1.1 at a quarter of the demand). Fulfillment turns
about 30 times against its planned level and 53 against what is really on the shelf, which averages about half the level. The store's
average is close to its level.

**Reach:** the part of the units picked that come from goods put away since the start. Only those can gain from choosing bins.

- **The bin with the fewest units is emptied first, whatever its age.** Often that is a new lot, and the opening stock behind it is a reserve. Not always:
  about 22% of the opening units picked in the store were taken while new units of the item stood there. Equal bins go by location.
- **The first formula** treated new goods as always first and left out shortages. It fitted the first runs well (62 against 61% in days 30 to 60) only because
  those two errors nearly cancel. Elsewhere it was up to 15 points out. It stays as an explanation, not as the prediction.
- **An item-by-item calculation replaces it:** each item alone, with its real bin sizes, the emptying rule, the buying and sharing rules, and lead
  plus dock wait. Inputs only, nothing from a run, no aisles, carts or workers. It draws random orders for each item. A range was
  written down for four new settings before running them: 28 of 36 averages fell inside it, the rest within 1.7 points. Still to do: settle ties by
  location, and check it for fulfillment.

| in runs, store | days until half the units picked are new goods |
|---|---|
| today | 54 to 60 |
| least stock doubled | 65 to 74 |
| four times the order lines | 21 to 23 |

**What this means for comparing strategies**

    worth on day t  =  saving per new unit x new units picked that day  -  extra putting time per pack x packs put away that day

- **The cost comes first.** In days 30 to 60 the store puts away about 91 units a day and picks 38 new ones; in days 130 to 360, 88 and 77. A short run
  charges nearly all the cost of better bins against part of the gain.
- **The saving per unit cannot be assumed constant.** The opening stock took the near bins, so the naive put's walk to new goods starts at 1,275 in and
  falls to 925 in by days 250 to 360. It has to be measured by period.

## 2. Confirming with statistics, no fixed percentages

**A formula.** One run is one observation. Report the average error, run minus prediction, with its interval.

- Interval includes zero: "no error found; if there is one, it is between a and b". Otherwise: "error measured, between a and b". Never "correct".
- Intervals for all formulas are made together (a bootstrap of the largest t over whole runs), so that they all hold at 95%. Holm does not do that for intervals:
  with 20 formulas that all had errors, at least one interval was wrong 27% of the time.
- Hours can use a t interval. Missed units are rare, so theirs come from resampling whole runs, with the number of runs that had a miss.
- **An interval belongs to the setting it was tested at.** Error changes with the setting. For an untested one, use the spread of error between
  tested settings, stay inside their range, and give a setting that a decision rests on its own runs.
- A what-if answer combines input doubt and formula error by drawing both, not by adding their ranges. Day-to-day variation is added only for a question about one
  period. The parts are shown.

**A strategy.** All strategies meet the same 40 sets of orders. The list is fixed beforehand, and one set of intervals covers every strategy, channel
and outcome together. The first draft's rule, without that, gave a false winner 24 to 32% of the time among five strategies equal to the naive put.

40 runs see hours finely and misses coarsely: roughly 0.2 to 0.6% of hours, 9 to 29% of the store's few missed units (80% chance of finding it, one comparison).
Print this beside every result.

**Fixed beforehand:** 95%, 40 runs, days run and left out, the strategies, formulas and settings, and no added runs to reach a result. It all holds for
this catalogue; to say more, repeat over catalogues.
