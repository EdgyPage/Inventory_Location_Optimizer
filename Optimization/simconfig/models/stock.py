"""stock.py -- one item's stock day by day, as chances: what is bought, what is there for new orders, what is missed.

For an item kept in one place, bought up to its level S on any night it stands at its reorder point s or below, with nothing
lost: what is not there is owed, and filled first.  Two numbers carry everything.

    position   after the night of day t, all that is on the shelf or coming, less what is owed:
               P(t) = P(t-1) - D(t)   while that is above s, and S otherwise;  P(0) = S
    net stock  what can be picked as day d begins, less what is owed.  Goods bought the night of day t with k days on the road
               are put away on day t + k and picked from the next.  So if the last purchase that can have come was on time,
               net(d) = P(d - 1 - k) - what was sold since.  With two transit times a day apart, the longer one means
               the purchase of the night before is the last that has.

    missed(d)  = E[D] - E[min(D, net(d))],  counting only a net stock above none
    bought(t)  = E[P(t)] - E[P(t-1)] + E[D]

D is a day's units (`shelf.a_day`).  Exact, for days apart from one another: no draws and no run.  NOT IN IT: waiting for the dock, a
packer, a full cart or a putter, and an item two channels keep.  `operation.units` has those, with drawn orders; where nothing waits
the two agree.
"""
from __future__ import annotations

from typing import NamedTuple, Sequence

import numpy as np

from Optimization.simconfig.models.shelf import Item, a_day


class StockDays(NamedTuple):
    """Expected on each day 1, 2, ..."""
    missed: np.ndarray      # units, on the day they are ordered
    bought: np.ndarray      # units, that night
    clear: np.ndarray       # units that can be picked as the day begins, less those already owed: there for new orders
    position: np.ndarray    # `[t][units]`: the chance of each position after the night of day t, from 0


def stock_days(item: Item, mean_line: float, point: int, level: int, lead_days: Sequence[int], days: int) -> StockDays:
    """`lead_days` are equally likely, whole, at least 1 and at most a day apart, so that no trailer passes another."""
    first, last = min(lead_days), max(lead_days)
    if first < 1 or last > first + 1:
        raise ValueError(f'transit must be whole days, at least 1 and no more than a day apart, got {list(lead_days)}')
    if not 0 <= point <= level or level < 1:
        raise ValueError(f'the reorder point must be from 0 to the level, got {point} and {level}')
    point = min(point, level - 1)                           # at its level there is nothing to buy
    day, mean = a_day(item, level), item.lines * mean_line
    position = np.zeros((days + 1, level + 1))
    position[0, level] = 1.0
    for t in range(1, days + 1):
        before = position[t - 1]
        for y in range(point + 1, level + 1):
            position[t, y] = before[y:] @ day[:level + 1 - y]
        position[t, level] += 1.0 - position[t].sum()
    # least[v]: units sold of a day's, if v are there.
    sells = np.concatenate([[0.0], np.cumsum(1.0 - np.cumsum(day))[:level]])
    sold = [np.eye(1, level + 1)[0]]                        # in 0, 1, .. days
    for _ in range(last + 1):
        sold.append(np.convolve(sold[-1], day)[:level + 1])
    net = np.zeros((days, level + 1))
    for k in (first, last):
        part = 1.0 if first == last else sum(n == k for n in lead_days) / len(lead_days)
        for d in range(1, days + 1):
            since = min(d - 1, k)                           # before that night, only the opening stock
            was = position[d - 1 - since]
            net[d - 1] += part * np.array([was[v:] @ sold[since][:level + 1 - v] for v in range(level + 1)])
        if first == last:
            break
    units = np.arange(level + 1)
    stands = position @ units
    return StockDays(mean - net @ sells, stands[1:] - stands[:-1] + mean, net @ units, position)
