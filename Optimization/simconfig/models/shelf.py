"""shelf.py -- a bin, and then a shelf of bins, day by day from what is sold: no draws and no run.

ONE BIN.  An item's bins are emptied one after another, so each holds a stretch of the item's units: the bin with
`ahead` units before it and `units` of its own holds the stretch from `ahead` to `ahead + units`.  Everything it does
follows from the units sold so far, C(t):

    left on day t      =  ahead + units - C(t), kept between 0 and units
    free               when C(t) >= ahead + units
    visited on day t   when what is sold that day reaches into its stretch

Lines come by chance (Poisson, `lines` a day on average) and each takes units by the item's own law, so the chances of
every C(t) are known: the day before's, with one more day added.  That is exact.

SEVERAL SHELVES: expected days add up over aisles, `opened` then being how many are.  An item's bins may lie in several.
What does not add up is when the last picker is done.

ONE SHELF is an aisle with bins of many items.  Items are ordered apart, so the chance that a day needs nothing from
some set of bins is the product over the items of the chance each needs nothing there.  From that come the days the
aisle is opened, how far in the picker walks and how much the platform moves:

    farthest stop   =  sum over stretches of the aisle of  length x (1 - chance nothing beyond is needed)
    lift            =  column by column: from where the platform stands to the nearer of the column's lowest and
                       highest stop, then to the other, where it stands next

STANDING STOCK ONLY: nothing is put away while it empties.  A new pack would change the order the bins are emptied in, since the
smallest is taken first.  ASSUMED: items are ordered apart, and a day's lines are pure chance; and, for the lift alone, what is
needed in one column says nothing of the next.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Callable, NamedTuple, Sequence

import numpy as np

from Optimization.simconfig.tasks import PICK, WAY_OUT, Values


class Place(NamedTuple):
    """A bin with a pack in it."""
    sku: object
    ahead: int              # units of the item in bins emptied before it
    units: int
    x: float                # inches
    y: float


class Item(NamedTuple):
    lines: float            # order lines a day
    at_most: Callable       # units -> the chance that a line takes no more
    weight: float
    volume: float


def a_day(item: Item, top: int) -> np.ndarray:
    """The chance that 0, 1, .. `top` units are sold in a day (Panjer's recursion)."""
    line = np.diff([item.at_most(k) for k in range(top + 1)], prepend=0.0)
    if line[0] > 0.0:
        raise ValueError('a line takes at least one unit')
    out = np.zeros(top + 1)
    out[0] = math.exp(-item.lines)
    for k in range(1, top + 1):
        j = np.arange(1, k + 1)
        out[k] = item.lines / k * float(np.sum(j * line[1:k + 1] * out[k - 1::-1][:k]))
    return out


class Selling:
    """What is sold of one item: `sold[t][k]` is the chance that exactly k units are by the end of day t.  Beyond `top`,
    all the units there are, nothing more needs to be known."""

    def __init__(self, item: Item, top: int, days: int):
        self.day, self.top, self.days = a_day(item, top), top, days
        self.up_to = np.cumsum(self.day)
        rows = [np.eye(1, top + 1)[0]]
        for _ in range(days):
            rows.append(np.convolve(rows[-1], self.day)[:top + 1])
        self.sold = np.array(rows)
        self.at_most = np.cumsum(self.sold, axis=1)         # [t][k]: no more than k by the end of day t

    def free(self, ahead: int, units: int) -> np.ndarray:
        """The chance that the bin is empty at the end of day 0, 1, .. `days`."""
        return 1.0 - self.at_most[:, ahead + units - 1]

    def left(self, ahead: int, units: int) -> np.ndarray:
        """Units expected in it at the end of each day."""
        return self.at_most[:, ahead:ahead + units].sum(axis=1)

    def untouched(self, stretches: Sequence[tuple]) -> np.ndarray:
        """The chance that day 1, 2, .. needs nothing from any of these `(ahead, units)`."""
        # From c units sold, a day may sell so many and touch none: up to where the next stretch begins.
        room = np.full(self.top + 1, self.top + 1)
        for ahead, units in sorted(stretches, reverse=True):
            room[:ahead + units] = np.where(np.arange(ahead + units) >= ahead, 0, ahead - np.arange(ahead + units))
        none = np.where(room > self.top, 1.0, self.up_to[np.minimum(room, self.top)])
        beyond = 1.0 - self.at_most[:-1, -1]                # all sold: there is nothing left to touch
        return self.sold[:-1] @ none + beyond

    def visited(self, ahead: int, units: int) -> np.ndarray:
        return 1.0 - self.untouched([(ahead, units)])


class Days(NamedTuple):
    """Expected on each day 1, 2, ..."""
    opened: np.ndarray      # the chance the aisle is opened
    stops: np.ndarray
    units: np.ndarray
    walked: np.ndarray      # inches
    lifted: np.ndarray
    seconds: np.ndarray


def shelf_days(places: Sequence[Place], items: dict, values: Values, days: int, selling: dict | None = None) -> Days:
    """Picking from one aisle.  `places` in the order its stops are made, nearest first; every bin of an item that is
    emptied before one of these counts in its `ahead`, wherever it is.  `selling`: `{sku: Selling}`, if known already."""
    if any(b.x < a.x for a, b in zip(places, places[1:])):
        raise ValueError('places must be in the order they are picked, nearest first')
    selling = selling or {sku: Selling(items[sku], max(p.ahead + p.units for p in places if p.sku == sku), days) for sku in {p.sku for p in places}}

    def none(some: Sequence[Place]) -> np.ndarray:
        out = np.ones(days)
        for sku in {p.sku for p in some}:
            out = out * selling[sku].untouched([(p.ahead, p.units) for p in some if p.sku == sku])
        return out
    lane, n = values.lane, len(places)
    opened, stops, units, handled = 1.0 - none(places), np.zeros(days), np.zeros(days), np.zeros(days)
    for p in places:
        o, s = items[p.sku], selling[p.sku]
        visits, taken = s.visited(p.ahead, p.units), -np.diff(s.left(p.ahead, p.units))
        at = lambda q: values.seconds(PICK, walked=0.0, lifted=0.0, y=p.y, q=q, w=o.weight, vol=o.volume)
        stops, units = stops + visits, units + taken
        handled = handled + visits * at(0) + taken * (at(1) - at(0))
    # From the far end: the chance nothing from here on is needed, item by item as each gains a bin.
    walked, beyond, stretches = np.zeros(days), {}, defaultdict(list)
    for i in range(n - 1, -1, -1):
        p = places[i]
        stretches[p.sku].append((p.ahead, p.units))
        beyond[p.sku] = selling[p.sku].untouched(stretches[p.sku])
        near = places[i - 1].x if i else 0.0
        if p.x > near:
            walked = walked + (p.x - near) * (1.0 - np.prod(list(beyond.values()), axis=0))
    lifted, down = _lift(places, none, days)
    if lane:                                                # down again on the way out
        lifted = lifted + down
    if lane:
        walked = lane * opened
    pace = lambda **event: values.seconds(WAY_OUT, **event)
    return Days(opened, stops, units, walked, lifted,
                handled + walked * pace(walked=1.0, lifted=0.0) + lifted * pace(walked=0.0, lifted=1.0))


def shelves_days(places: dict, items: dict, values: Values, days: int) -> Days:
    """Picking from every aisle, `{aisle: [Place]}`: what is expected of each adds up, whatever they share."""
    top = defaultdict(int)
    for row in places.values():
        for p in row:
            top[p.sku] = max(top[p.sku], p.ahead + p.units)
    selling = {sku: Selling(items[sku], n, days) for sku, n in top.items()}
    parts = [shelf_days(row, items, values, days, selling) for row in places.values() if row]
    return Days(*(sum(x) for x in zip(*parts)))


def _lift(places: Sequence[Place], none: Callable, days: int) -> tuple:
    """`(inches the platform moves, its height at the last stop)`, expected on each day."""
    heights = [0.0] + sorted({p.y for p in places} - {0.0})
    at = {y: k for k, y in enumerate(heights)}
    stands = np.zeros((days, len(heights)))                 # the chance it is at each height
    stands[:, 0] = 1.0
    high, moved = np.array(heights), np.zeros(days)
    for x in sorted({p.x for p in places}):
        column = sorted((p for p in places if p.x == x), key=lambda p: p.y)
        after = stands * none(column)[:, None]
        clear = {(a, b): none(column[:a] + column[b:]) for a in range(len(column) + 1) for b in range(a, len(column) + 1)}
        for a, low in enumerate(column):
            for b in range(a, len(column)):
                # Both are stops, with none below the one or above the other.
                chance = clear[a, b + 1] - clear[a + 1, b + 1] - (clear[a, b] - clear[a + 1, b] if b > a else 0.0)
                top = column[b]
                up = np.abs(high - low.y) <= np.abs(high - top.y)
                first, last = np.where(up, low.y, top.y), np.where(up, at[top.y], at[low.y])
                here = stands * chance[:, None]
                moved = moved + here @ (np.abs(high - first) + top.y - low.y)
                np.add.at(after.T, last, here.T)
        stands = after
    return moved, stands @ high
