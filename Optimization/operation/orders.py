"""orders.py -- what customers order, day by day, in one channel.

A day is so many ORDER LINES, about `lines` of them, in orders of about `order_lines` each; the last order of the
day takes what is left, so where a day has few lines its orders are shorter than that.  The lines of one
order are different items.  The first is drawn by how often each item is ordered, and every next one the same
way but `lift` times as likely for each item of the order it is often bought with:

    chance of item i next  ~  frequency_i x product of lift(i, j) over the items j already in the order

AN ITEM CAN BE IN MANY ORDERS OF A DAY, so a fast one keeps its share of the lines however many there are.
The day's lines of one item are picked together, since the pick batch is the whole day; so what reaches the
warehouse is one number of units for each item.

Buying together happens within an order.  Over a whole day of many orders it shows much less, and
`Customers.day_lift` says how much: what a rule may count on when it asks which items are picked on the same day.
"""
from __future__ import annotations

import math
import random
from bisect import bisect_right
from collections import defaultdict
from itertools import accumulate
from typing import Callable, Mapping, NamedTuple, Sequence


class Day(NamedTuple):
    units: dict             # {sku: units}
    lines: dict             # {sku: order lines}


def _more(mean: float, rng: random.Random) -> int:
    """A Poisson draw."""
    if mean > 30.0:
        return max(0, round(rng.gauss(mean, math.sqrt(mean))))
    stop, k, p = math.exp(-mean), 0, rng.random()
    while p > stop:
        k += 1
        p *= rng.random()
    return k


class Customers:
    """One channel's: `orders` are the items it sells, `lift` is `{(sku, sku): times as likely}`."""

    def __init__(self, orders: Sequence, lift: Mapping | None = None):
        self.items = list(orders)
        self._freq = [o.demand.relative_frequency for o in self.items]
        self._upto = list(accumulate(self._freq))
        if not self.items or self._upto[-1] <= 0.0:
            raise ValueError('nothing here is ever ordered')
        at = {o.sku: i for i, o in enumerate(self.items)}
        pairs: dict = {}
        for (a, b), times in (lift or {}).items():
            if a in at and b in at:
                if times < 1.0:
                    raise ValueError(f'items {a} and {b}: a lift below 1 is not handled, got {times!r}')
                pairs[at[a], at[b]] = pairs[at[b], at[a]] = times
        self._with: dict = defaultdict(list)
        for (i, j), times in sorted(pairs.items()):
            self._with[i].append((j, times))

    def order(self, rng: random.Random, size: int) -> list:
        """The places in `items` of `size` different items ordered together."""
        got: list = []
        times: dict = {}                            # item -> its lift from what is already in the order
        taken = 0.0                                 # frequency already in it
        while len(got) < min(size, len(self.items)):
            # Either from the extra chance the order's own items give, or as if it were the first line, drawing
            # again if the item is already there.  Together that is exactly frequency x lift over the rest.
            extra = [(j, (t - 1.0) * self._freq[j]) for j, t in times.items() if j not in got]
            if 2.0 * taken > self._upto[-1]:        # too often already there: all that is left, by name
                extra = [(j, f * times.get(j, 1.0)) for j, f in enumerate(self._freq) if f and j not in got]
                if not extra:
                    break                           # nothing else is ever ordered
            more = sum(x for _j, x in extra)
            u = rng.random() * (more if 2.0 * taken > self._upto[-1] else self._upto[-1] + more)
            if u < more:
                for j, x in extra:
                    u -= x
                    if u < 0.0:
                        break
            else:
                j = min(bisect_right(self._upto, u - more), len(self.items) - 1)
                if j in got or not self._freq[j]:
                    continue
            got.append(j)
            taken += self._freq[j]
            for i, t in self._with.get(j, ()):
                times[i] = times.get(i, 1.0) * t
        return got

    def day(self, rng: random.Random, lines: float, cv: float, order_lines: float) -> Day:
        left = max(1, round(rng.gauss(lines, cv * lines)))
        units: dict = defaultdict(int)
        count: dict = defaultdict(int)
        while left:
            got = self.order(rng, min(left, 1 + _more(order_lines - 1.0, rng)))
            for i in got:
                o = self.items[i]
                count[o.sku] += 1
                units[o.sku] += o.demand.line.sample(rng)
            left -= len(got)
        return Day(dict(units), dict(count))

    def days(self, seed: str, days: int, lines: float, cv: float, order_lines: float) -> list:
        """Each day from its own stream, so a day is the same however many are drawn."""
        if order_lines < 1.0:
            raise ValueError(f'an order has at least one line, got {order_lines!r}')
        return [self.day(random.Random(f'{seed}/{d}'), lines, cv, order_lines) for d in range(days)]

    def day_lift(self, lines: float, order_lines: float) -> Callable:
        """`(sku, other) -> how many times its usual lines` `other` gets on a day `sku` is ordered.

        An order known to hold one item holds `(m^2 + 2m) / (1 + m)` other lines on average, with `m` the mean
        lines after its first, but no more than the day has.  Each is `other` with chance `frequency x lift`
        over the sum of that for every item.  The day's `lines` are a number, so the item's own line and those
        beside it leave fewer for the rest of the day, which does not know of it.  ASSUMED: neither is a large
        part of all lines, `sku` is ordered about once that day, and an order's later lines go by its first.
        That last errs low for linked items in long orders: by 5% where the small store's day is one order, by
        15% with links twice as strong."""
        m = order_lines - 1.0
        beside = min((m * m + 2.0 * m) / (1.0 + m), max(0.0, lines - 1.0)) / lines
        rest = max(0.0, 1.0 - 1.0 / lines - beside)
        lift = {(self.items[i].sku, self.items[j].sku): t for i, row in self._with.items() for j, t in row}
        total = {self.items[i].sku: 1.0 + sum((t - 1.0) * self._freq[j] for j, t in row) / self._upto[-1]
                 for i, row in self._with.items()}
        return lambda sku, other: rest + beside * lift.get((sku, other), 1.0) / total.get(sku, 1.0)
