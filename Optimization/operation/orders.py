"""orders.py -- what customers order, day by day, in one channel.

A day is so many ORDER LINES, `lines` of them on average, in orders of about `order_lines` each; the last order of
the day takes what is left, so where a day has few lines its orders are shorter than that.  HOW MANY IS CHANCE: a
Poisson draw, which can be none.  `swing` adds busy and quiet days beyond that: the day's average is itself drawn,
with that spread over its mean.  The lines of one
order are different items.  The first is drawn by how often each item is ordered, and every next one the same
way but `lift` times as likely for each item of the order it is often bought with:

    chance of item i next  ~  frequency_i x product of lift(i, j) over the items j already in the order

AN ITEM CAN BE IN MANY ORDERS OF A DAY, so a fast one keeps its share of the lines however many there are.
The day's lines of one item are picked together, since the pick batch is the whole day; so what reaches the
warehouse is one number of units for each item.

THE UNITS ON A LINE are the catalogue's law, a Poisson draw and at least 1.  `spread` widens it without moving its
average: the draw's variance, before it is made at least 1, is that many times its mean, 1 being the catalogue's own.
Units have a stream of their own, so they never change which items are ordered.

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


#: A swing below this is none.
_NO_SWING = 1e-3


def _wider(average: float, spread: float) -> float:
    """The mean of a draw whose variance is `spread` times its mean, so that the larger of it and 1 has
    `average`."""
    def got(mean):
        return mean + spread ** (-mean / (spread - 1.0))        # a draw of none counts as 1
    low, high = 0.0, average
    for _ in range(100):
        mid = (low + high) / 2.0
        low, high = (mid, high) if got(mid) < average else (low, mid)
    return high


class Customers:
    """One channel's: `orders` are the items it sells, `lift` is `{(sku, sku): times as likely}`, `spread` how
    much wider the units on a line vary than the catalogue says."""

    def __init__(self, orders: Sequence, lift: Mapping | None = None, spread: float = 1.0):
        if spread < 1.0:
            raise ValueError(f'units on a line cannot vary less than the catalogue says, got {spread!r}')
        self.items, self.spread = list(orders), spread
        self._mean = [_wider(o.demand.line.mean(), spread) for o in self.items] if spread > 1.0 else []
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

    def _units(self, i: int, rng: random.Random) -> int:
        """On one line of item `i`."""
        if self.spread == 1.0:
            return self.items[i].demand.line.sample(rng)
        wide = self.spread - 1.0
        return max(1, _more(rng.gammavariate(self._mean[i] / wide, wide), rng))

    def day(self, rng: random.Random, lines: float, swing: float, order_lines: float, amounts: random.Random) -> Day:
        """`amounts` is the stream the units on each line are drawn from."""
        left = _more(lines * rng.gammavariate(swing ** -2.0, swing ** 2.0) if swing >= _NO_SWING else lines, rng)
        units: dict = defaultdict(int)
        count: dict = defaultdict(int)
        while left:
            got = self.order(rng, min(left, 1 + _more(order_lines - 1.0, rng)))
            for i in got:
                o = self.items[i]
                count[o.sku] += 1
                units[o.sku] += self._units(i, amounts)
            left -= len(got)
        return Day(dict(units), dict(count))

    def days(self, seed: str, days: int, lines: float, swing: float, order_lines: float) -> list:
        """Each day from its own stream, so a day is the same however many are drawn."""
        if order_lines < 1.0:
            raise ValueError(f'an order has at least one line, got {order_lines!r}')
        if not 0.0 <= swing <= 100.0:
            raise ValueError(f'the swing of days must be 0 to 100, got {swing!r}')
        return [self.day(random.Random(f'{seed}/{d}'), lines, swing, order_lines, random.Random(f'{seed}/{d}/units'))
                for d in range(days)]

    def day_lift(self, lines: float, order_lines: float, swing: float = 0.0) -> Callable:
        """`(sku, other) -> how many times its usual lines` `other` gets on a day `sku` is ordered.

        What is usual already counts what `other` sells because its partners do.  Split it by whether the order holds
        `sku`: `r x beside` lines a day are in such orders, with r the usual lines of `sku` and `beside` the lines of
        `other` in the order of one of them, and the rest are in orders without it.  On a day `sku` is ordered it is in
        `a` orders, and since a day is so many lines and not so many orders, those leave fewer lines to the others.

            a      =  r / (chance that it is ordered)
            busy   =  E[g (1 - exp(-r g))] / E[1 - exp(-r g)]      over the day's level g, of mean 1 and spread `swing`
            rest   =  busy x (lines - r)  -  a x (all lines beside)             in orders without it, that day
            lift   =  (a x beside  +  rest x part) / usual,        part = (usual - r x beside) / (the sum of that over all others)

        `busy` is above 1 because a busy day is likelier to be such a day.  `_parts` says which lines are beside, and two
        items share as many orders whichever is asked about, so the lower of the two answers is used.  ASSUMED: the item
        was its order's first line, and links between two items neither of which is linked to it are left out.  Against
        counted days, linked items came within 1% in orders of two and up to 9% low in orders of six."""
        if swing < _NO_SWING:
            swing = 0.0
        more, total, f = _beside(lines, order_lines - 1.0, swing), self._upto[-1], self._freq
        # The same by orders and not by lines: a line is likelier to be in a long order.
        upto = [1.0, *more, 0.0]
        by_size = [(upto[k] - upto[k + 1]) / (k + 1) for k in range(len(more) + 1)]
        orders = sum(by_size)
        longer = [sum(by_size[k:]) / orders for k in range(1, len(by_size))]
        orders *= lines                                                 # a day

        def beside(i, chances):
            """`({linked item: lines}, lines of any other for each of its frequency)` in an order begun with item `i`."""
            parts = self._parts(i, len(chances))
            near = {j: sum(c * p[j] for c, p in zip(chances, parts)) for j in (parts[0] if parts else ())}
            others = total - f[i] - sum(f[j] for j in near)
            return near, (sum(chances) - sum(near.values())) / others if parts and others > 1e-12 * total else 0.0

        # An item's usual lines: begun with it, brought by what it is linked to, and brought by all the rest.
        usual, spread = [x / total for x in f], 0.0
        for i, x in enumerate(f):
            if x:
                near, each = beside(i, longer)
                spread += x / total * each
                usual[i] -= x / total * each * x                        # not by itself
                for j, n in near.items():
                    usual[j] += x / total * (n - each * f[j])
        usual = [orders * (u + spread * x) for u, x in zip(usual, f)]
        at, rows, seen = {o.sku: i for i, o in enumerate(self.items)}, {}, {}

        def around(i):
            if i not in seen:
                seen[i] = beside(i, more)
            return seen[i]

        def shared(i, j):
            """The lines of `j` beside one of `i`."""
            near, each = around(i)
            if j not in near:
                return each * f[j]
            return min(near[j], usual[j] * around(j)[0].get(i, 0.0) / usual[i])

        def row(i):
            r = usual[i]
            if not f[i]:
                return 0.0, 1.0                                         # never ordered: nothing to say
            if swing:
                k = swing ** -2.0
                none, less = -k * math.log1p(r / k), -(k + 1.0) * math.log1p(r / k)
                ordered, busy = -math.expm1(none), math.expm1(less) / math.expm1(none)
            else:
                ordered, busy = -math.expm1(-r), 1.0
            near, each = around(i)
            a, all_beside = r / ordered, sum(more) if near or each else 0.0
            without = lines - r * (1.0 + all_beside)
            rest = max(0.0, busy * (lines - r) - a * all_beside) / without if without > 1e-9 * lines else 0.0
            return a - r * rest, rest

        def lift(sku, other):
            i, j = at[sku], at[other]
            if i not in rows:
                rows[i] = row(i)
            extra, rest = rows[i]
            return rest + extra * shared(i, j) / usual[j] if f[i] and f[j] else rest
        return lift

    def _parts(self, i: int, lines: int) -> list:
        """For each of the next `lines` lines of an order begun with item `i`, `{j: the chance it is j}` for the items
        linked to `i`.  The first two are worked out, the second over every linked first; after that each change
        is taken as half the one before."""
        f, total = self._freq, self._upto[-1]
        near = {j: x for j, x in self._with.get(i, ()) if f[j]}
        every = total - f[i] + sum(f[j] * (x - 1.0) for j, x in near.items())
        if not lines or every <= 1e-12 * total:
            return []
        first = {j: f[j] * x / every for j, x in near.items()}
        unlinked = max(0.0, 1.0 - sum(first.values()))
        second = {j: unlinked * p for j, p in first.items()}
        for b, chance in first.items():
            links = dict(self._with[b])
            left = {j: f[j] * x * links.get(j, 1.0) for j, x in near.items() if j != b}
            whole = (total - f[i] - f[b] + sum(w - f[j] for j, w in left.items())
                     + sum(f[j] * (x - 1.0) for j, x in links.items() if j != i and j not in near))
            if whole > 1e-12 * total:
                for j, w in left.items():
                    second[j] += chance * w / whole
        out = [first, second]
        while len(out) < lines:
            out.append({j: max(0.0, p + (p - out[-2][j]) / 2.0) for j, p in out[-1].items()})
        return out[:lines]


def _beside(lines: float, m: float, swing: float) -> list:
    """`[chance that an order line has at least k others in its order]`, k from 1: orders of 1 + Poisson(m)
    lines, the day's last cut to what is left, over days of `lines` lines on average."""
    top = 2 + int(m + 10.0 * math.sqrt(m) + 10.0) if m else 1
    size = [0.0] + [math.exp(-m + k * math.log(m) - math.lgamma(k + 1)) if m else 1.0 for k in range(top)]
    if lines > 2000.0:                                      # one cut order among very many
        return [sum(s * p for s, p in enumerate(size) if s > k) / (1.0 + m) for k in range(1, top)]
    spread = math.sqrt(lines + (swing * lines) ** 2)
    n = min(6000, int(lines + 12.0 * spread + 20.0))
    if swing:
        r = swing ** -2.0
        day = [math.exp(math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1) + r * math.log(r / (r + lines))
                        + k * math.log(lines / (r + lines))) for k in range(n + 1)]
    else:
        day = [math.exp(-lines + k * math.log(lines) - math.lgamma(k + 1)) for k in range(n + 1)]
    longer = list(accumulate(reversed(size)))[::-1] + [0.0] * (n + 2)       # longer[s]: an order of s lines or more is wanted
    # How many orders of each size a day of n lines has: `whole[x]` is how many begin with x lines left, for a day of x more.
    begin = [0.0] * (n + 1)                                 # begin[x]: the chance that some order begins after x lines
    begin[0] = 1.0
    for x in range(1, n + 1):
        begin[x] = sum(begin[x - s] * size[s] for s in range(1, min(x, top) + 1))
    more_days = list(accumulate(reversed(day)))[::-1] + [0.0]                # more_days[x]: a day of x lines or more
    held = [0.0] * (min(n, top) + 1)                        # held[s]: orders of s lines a day
    for s in range(1, len(held)):
        held[s] = sum(begin[x] * (size[s] * more_days[x + s] + longer[s + 1] * day[x + s]) for x in range(n + 1 - s))
    every = sum(s * h for s, h in enumerate(held))
    return [sum(s * h for s, h in enumerate(held) if s > k) / every for k in range(1, len(held) - 1)]
