"""load.py -- what the assignment functions need to price one load in seconds.

`Warehouse/placement` may not import the task times, so its rules take three functions, and `Prices`
is all three for one channel:

    reach     the putter's seconds from where they stand to one bin          (`tasks.PUT`, `PUT_PALLET`)
    trip      the putter's seconds for a whole load, digging and exits too   (`models.put.cart_trip`)
    picking   the picker's seconds a pack causes until its bin is empty      (`models.pick.pack_picking`)

THE CHANCE THAT AN AISLE IS ALREADY OPEN.  A pick pays for opening an aisle only when nothing else
opens it that day.  `AisleBook` holds what is on each aisle's shelves with each item's expected order
lines a day.  On a day item s is ordered, item i is ordered `lift(s, i)` times as often as usual, so
the other lines expected in the aisle are

    sum over the other items i there of  rate_i x lift(s, i)

and the aisle is empty of them with chance exp(-that).  This is where goods ordered together earn a
shared aisle: treating every line as independent (lift 1) gets the sign of that wrong
(`models.pick`, S07).  On a two-way aisle the same sum over the items beyond a point gives the extra
walk past the farthest other stop.

ASSUMED: an item has at most one order line a day, as the batch sampler draws them; lines are
otherwise independent; an item's lines count in every aisle that
holds it, though a line often draws from one, which makes aisles look busier than they are; packs
of the load being placed do not count for each other until they are in the book; and a visit pays the full height of its bin even when the picker is already up.
"""
from __future__ import annotations

from typing import Callable, Mapping, NamedTuple, Sequence

from Optimization.simconfig.models.pick import alone_chance, pack_picking
from Optimization.simconfig.models.put import cart_trip, stops_of
from Optimization.simconfig.tasks import PUT, PUT_PALLET, Values


class Demand(NamedTuple):
    lines: float            # order lines a day
    units: float            # units on one line


class AisleBook:
    """What is on each aisle's shelves: `{aisle: {(sku, x): packs}}`."""

    def __init__(self, demand: Mapping, lift: Callable[[object, object], float] | None = None):
        self.demand, self._lift = demand, lift or (lambda _s, _i: 1.0)
        self._held: dict = {}
        self._others: dict = {}         # (sku, aisle) -> `others`, until that aisle changes

    def _changed(self, aisle: int) -> dict:
        self._others = {k: v for k, v in self._others.items() if k[1] != aisle}
        return self._held.setdefault(aisle, {})

    def add(self, sku, aisle: int, x: float) -> None:
        shelf = self._changed(aisle)
        shelf[sku, x] = shelf.get((sku, x), 0) + 1

    def remove(self, sku, aisle: int, x: float) -> None:
        shelf = self._changed(aisle)
        shelf[sku, x] -= 1
        if not shelf[sku, x]:
            del shelf[sku, x]

    def others(self, sku, aisle: int) -> list:
        """`[(x, lines)]`, farthest first: the lines expected of each other item in the aisle on a
        day `sku` is ordered, at the farthest place it is kept."""
        if (sku, aisle) in self._others:
            return self._others[sku, aisle]
        far: dict = {}
        for (i, x) in self._held.get(aisle, ()):
            if i != sku:
                far[i] = max(x, far.get(i, x))
        rows = self._others[sku, aisle] = sorted(
            ((x, self.demand[i].lines * self._lift(sku, i)) for i, x in far.items()), reverse=True)
        return rows

    def visit(self, sku, aisle: int, x: float) -> tuple:
        """`(alone, reach)` for a visit to `x`: the chance nothing else opens the aisle, and
        otherwise the inches walked past the farthest other stop."""
        # The expected walk past the others is the integral over u in (0, x) of the chance that none
        # of them lies beyond u; `beyond` grows as u comes in past each item.
        walked, beyond, at = 0.0, 0.0, x
        for place, lines in self.others(sku, aisle):
            if place < at:
                walked += (at - place) * alone_chance(beyond)
                at = place
            beyond += lines
        alone = alone_chance(beyond)
        walked += at * alone
        return alone, (max(0.0, walked - alone * x) / (1.0 - alone) if alone < 1.0 else 0.0)


class Prices:
    """`reach`, `trip` and `picking` for one channel's loads."""

    def __init__(self, values: Values, book: AisleBook):
        self.values, self.book = values, book

    @staticmethod
    def _pallet(unit) -> bool:
        return unit.unit_category == 'pallet'

    def reach(self, unit, bin_, x: float, y: float) -> float:
        """From `(x, y)` in the bin's aisle, ready to do the next.  Nothing for digging or for the
        way out of a one-way aisle; `trip` has both."""
        walked, lifted = abs(bin_.x_phys - x), abs(bin_.y_phys - y)
        if self._pallet(unit):
            return self.values.seconds(PUT_PALLET, walked=walked, lifted=lifted, y=bin_.y_phys)
        o = unit.order
        return self.values.seconds(PUT, walked=walked, lifted=lifted, y=bin_.y_phys, w=o.weight,
                                   vol=o.volume(), q=unit.quantity, others=0.0, needed=0)

    def trip(self, puts: Sequence) -> float:
        if any(self._pallet(p.unit) for p in puts):
            if len(puts) != 1:
                raise ValueError('a pallet is a load by itself')
            if self.values.lane:
                raise ValueError('no pallet goes into a one-way aisle')
            return self.reach(puts[0].unit, puts[0].bin, 0.0, 0.0)
        return cart_trip(stops_of(puts), self.values).seconds

    def picking(self, unit, bin_) -> float:
        o, aisle = unit.order, bin_.location[0]
        alone, reach = self.book.visit(o.sku, aisle, bin_.x_phys)
        return pack_picking(self.values, x=bin_.x_phys, y=bin_.y_phys, units=unit.quantity,
                            line=self.book.demand[o.sku].units, weight=o.weight, volume=o.volume(), alone=alone,
                            reach=0.0 if self.values.lane else reach).seconds
