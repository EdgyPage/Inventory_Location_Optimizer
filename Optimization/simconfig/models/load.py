"""load.py -- what the assignment functions need to price one load in seconds.

`Warehouse/placement` may not import the task times, so its rules take four functions, and `Prices`
is all four for one channel:

    reach     the putter's seconds from where they stand to one bin          (`tasks.PUT`, `PUT_PALLET`)
    trip      the putter's seconds for a whole load, digging and exits too   (`models.put.cart_trip`, `pallet_events`); not the walk
              between aisles, so a rule chooses the same bins whether that is charged or not
    digging   the putter's seconds to find a pack, for each cubic inch of other goods on the cart
    picking   the picker's seconds a pack causes until its bin is empty      (`models.pick.pack_picking`)

THE CHANCE THAT AN AISLE IS ALREADY OPEN.  A pick pays for opening an aisle only when nothing else
opens it that day.  `AisleBook` holds what is on each aisle's shelves with each item's expected order
lines a day.  On a day item s is ordered, item i gets `lift(s, i)` times its usual lines, so
the other lines expected in the aisle are

    sum over the other items i there of  rate_i x lift(s, i)

and the aisle is empty of them with chance exp(-that).  WHO PAYS for opening an aisle is a choice:

    'alone'   the pack that nothing else would have opened it for: what this one pack adds today.  In
              a busy aisle that is nobody, so a rule sees no reason to keep goods together.
    'share'   every item picked in it that day, evenly (`models.pick.FairShare`), which adds up to the
              aisles really opened.  A day's lines of one item are one visit and pay one share, so it is
              the other ITEMS that are counted here, and the other lines only for 'alone'.

Goods ordered together earn a shared aisle
through the same sum: treating every line as independent (lift 1) gets the sign of that wrong
(`models.pick`, S07).  On a two-way aisle the same sum over the items beyond a point gives the extra
walk past the farthest other stop.

ASSUMED: lines are otherwise independent (where whole days are busy or quiet they are not, and the shares then add
up to less than the aisles opened); an item's lines count in every aisle that
holds it, though a line often draws from one, which makes aisles look busier than they are; packs
of the load being placed do not count for each other until they are in the book; and a visit pays the full height of its bin even when the picker is already up.
"""
from __future__ import annotations

from typing import Callable, Mapping, NamedTuple, Sequence

from Optimization.simconfig.models.pick import FairShare, alone_chance, fair_share, pack_picking
from Optimization.simconfig.models.put import cart_trip, pallet_events, stops_of
from Optimization.simconfig.tasks import PUT, PUT_PALLET, Values


class Demand(NamedTuple):
    lines: float            # order lines a day
    units: float            # units on one line
    days: float | None = None       # part of the days it is ordered at all; its lines, if left out

    def ordered(self, times: float = 1.0) -> float:
        """The chance of an order that day, at `times` its usual lines."""
        part = min(1.0, self.lines if self.days is None else self.days)
        return part if times == 1.0 else 1.0 - (1.0 - part) ** times

    @property
    def visit(self) -> float:
        """Units taken in a day's visit: all of the day's lines are picked together."""
        return self.units * (1.0 if self.days is None else self.lines / self.days)


class AisleBook:
    """What is on each aisle's shelves: `{aisle: {(sku, x): packs}}`."""

    def __init__(self, demand: Mapping, lift: Callable[[object, object], float] | None = None):
        self.demand, self._lift = demand, lift or (lambda _s, _i: 1.0)
        self._held: dict = {}
        self._others: dict = {}         # (sku, aisle, items or lines) -> `others`, until that aisle changes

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

    def others(self, sku, aisle: int, items: bool = False) -> list:
        """`[(x, lines)]`, farthest first: the lines expected of each other item in the aisle on a
        day `sku` is ordered, at the farthest place it is kept.  With `items`, the chance of any."""
        if (sku, aisle, items) in self._others:
            return self._others[sku, aisle, items]
        far: dict = {}
        for (i, x) in self._held.get(aisle, ()):
            if i != sku:
                far[i] = max(x, far.get(i, x))
        rows = self._others[sku, aisle, items] = sorted(
            ((x, self.demand[i].ordered(self._lift(sku, i)) if items else self.demand[i].lines * self._lift(sku, i))
             for i, x in far.items()), reverse=True)
        return rows

    def visit(self, sku, aisle: int, x: float, pays: Callable[[float], float] = alone_chance) -> tuple:
        """`(alone, reach)` for a visit to `x`: the chance nothing else opens the aisle, and
        otherwise the inches walked past the farthest other stop.  With `pays=fair_share`, the part
        of the aisle, and of each stretch of a two-way one, that the visit pays for, split evenly among the
        items picked there (`FairShare`)."""
        # The expected walk past the others is the integral over u in (0, x) of the chance that none
        # of them lies beyond u; `beyond` grows as u comes in past each item.
        walked, beyond, at = 0.0, 0.0, x
        split = FairShare() if pays is fair_share else None
        for place, n in self.others(sku, aisle, items=split is not None):
            if place < at:
                walked += (at - place) * (split.share if split else pays(beyond))
                at = place
            if split:
                split.add(n)
            else:
                beyond += n
        alone = min(1.0, split.share) if split else pays(beyond)
        walked += at * alone
        return alone, (max(0.0, walked - alone * x) / (1.0 - alone) if alone < 1.0 else 0.0)


class Prices:
    """`reach`, `trip` and `picking` for one channel's loads."""

    PAYS = {'alone': alone_chance, 'share': fair_share}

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

    def digging(self, unit, bin_) -> float:
        """Seconds to find `unit` for each cubic inch of other goods on the cart with it."""
        o = unit.order
        return self.values.result(PUT, walked=0.0, lifted=0.0, y=bin_.y_phys, w=o.weight, vol=o.volume(),
                                  q=unit.quantity, others=1.0, needed=1)['digging']

    def trip(self, puts: Sequence) -> float:
        if any(self._pallet(p.unit) for p in puts):
            if len(puts) != 1:
                raise ValueError('a pallet is a load by itself')
            b = puts[0].bin
            return sum(self.values.seconds(task, **event) for task, event in pallet_events(b.x_phys, b.y_phys, self.values))
        return cart_trip(stops_of(puts), self.values).seconds

    def picking(self, unit, bin_, opening: str = 'alone') -> float:
        """The picker's seconds `unit` will cause from this bin until it is empty.  `opening` says who
        pays for opening the aisle, one of `PAYS`."""
        o, aisle = unit.order, bin_.location[0]
        alone, reach = self.book.visit(o.sku, aisle, bin_.x_phys, self.PAYS[opening])
        return pack_picking(self.values, x=bin_.x_phys, y=bin_.y_phys, units=unit.quantity,
                            line=self.book.demand[o.sku].visit, weight=o.weight, volume=o.volume(), alone=alone,
                            reach=0.0 if self.values.lane else reach).seconds
