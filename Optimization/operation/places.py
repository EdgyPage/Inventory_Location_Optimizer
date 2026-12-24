"""places.py -- which bin a rule gives a pack, for the labour equation.

`units` follows every pack and `labour` prices a day.  Between them stands a rule for bins, a class with two answers:

    place       a bin for every pack of a load, and the order they are put away in
    load        the seconds that takes a putter

THE NAIVE PUT, `Naive`, is `Warehouse.placement.naive`: into the lowest-numbered aisle with a free bin of the pack's kind, there to the bin that
is quickest to put into from where the putter stands, and everything on the cart for that aisle before leaving it.  The one thing taken
otherwise is WHAT IS QUICKEST: it is the same for every pack of a kind, that of a typical one, so that a bin need not be weighed for each pack.
Nothing here is learnt from a run.

ANOTHER RULE FOR BINS is another class like this.  With it change the hours of picking and of put-away; which of two equal packs is
emptied first, since that goes by place; digging; and where a picker's cart is changed.  Misses, packs, packing and the number of
picks change only if goods then wait for a putter or a bin.
"""
from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np

from Optimization.operation.shelves import Shelves
from Optimization.simconfig.models.put import Stop, cart_trip
from Optimization.simconfig.tasks import PUT, PUT_PALLET, WAY_OUT
from Warehouse.inventory.inventory_common import binkey_of
from Warehouse.placement.naive import dug

#: Packs a typical one is taken over.
_TYPICAL = 60


class Naive:
    def __init__(self, prepared):
        self.plan, self.times = prepared.plan, prepared.times
        self._packs: dict = {}                          # (channel, kind) -> the packs kept in it
        for channel, levels in prepared.levels.items():
            for sku in levels:
                for u in self.plan.stored(channel, sku, prepared.choice.stocked):
                    self._packs.setdefault((channel, binkey_of(u)), []).append(u)
        self._spots: dict = {}

    def spots(self, channel: str, kind: tuple) -> tuple:
        """`(x, y, seconds there)` of an aisle's bins, bay by bay: the time at the bin is a typical pack's."""
        if (channel, kind) not in self._spots:
            values, (bins, _length) = self.times[channel], self.plan.aisle(kind)
            packs = self._packs.get((channel, kind), [])
            packs = packs[::max(1, len(packs) // _TYPICAL)]
            at = {}
            for y in {y for _x, y in bins}:
                if packs and packs[0].unit_category != 'pallet':
                    at[y] = sum(values.seconds(PUT, walked=0.0, lifted=0.0, y=y, q=u.quantity, w=u.order.weight, vol=u.order.volume(),
                                               others=0.0, needed=0) for u in packs) / len(packs)
                else:
                    at[y] = values.seconds(PUT_PALLET, walked=0.0, lifted=0.0, y=y)
            x, y = np.array(bins, dtype=float).T
            self._spots[channel, kind] = x, y, np.array([at[b[1]] for b in bins])
        return self._spots[channel, kind]

    def _quickest(self, channel: str, kind: tuple, free: np.ndarray, x: float, y: float, ahead: bool) -> int | None:
        """The free bin quickest to put into from `(x, y)`; with `ahead`, of those not behind."""
        xs, ys, there = self.spots(channel, kind)
        inch, up = (self.times[channel].seconds(WAY_OUT, walked=w, lifted=1.0 - w) for w in (1.0, 0.0))
        takes = np.where(free & (xs >= x) if ahead else free, abs(xs - x) * inch + abs(ys - y) * up + there, np.inf)
        best = int(takes.argmin())                      # of equal ones the nearest bay, then the lowest
        return best if takes[best] < np.inf else None

    def place(self, channel: str, units: Sequence, free: Mapping) -> tuple:
        """`([(kind, aisle, bin) or None, ...], [index, ...])`: a bin for every pack, and the packs that have one in the order they are put
        away.  `free` is `{kind: [an aisle's free bins, a mask], ...}`; the bins given are taken."""
        bins, trip, cart, one_way = [None] * len(units), [], list(range(len(units))), bool(self.times[channel].lane)
        here, x, y = None, 0.0, 0.0
        kind_of = lambda u: next((k for k in Shelves._suits(u) if any(a.any() for a in free.get(k, ()))), None)
        while cart:
            i = n = None
            if here is not None:                        # what fits in this aisle, from here on
                kinds: dict = {}
                for i in cart:
                    own = binkey_of(units[i])
                    if own not in kinds:
                        kinds[own] = kind_of(units[i])
                    if kinds[own] == here[0]:
                        n = self._quickest(channel, here[0], free[here[0]][here[1]], x, y, one_way)
                        break
            if n is None:                               # nothing more to do here: another aisle for the top of the cart
                i, kind = cart[0], kind_of(units[cart[0]])
                if kind is None:
                    cart.remove(i)
                    continue
                here = kind, next(a for a, bins_ in enumerate(free[kind]) if bins_.any())
                n = self._quickest(channel, kind, free[kind][here[1]], 0.0, 0.0, False)
            free[here[0]][here[1]][n] = False
            bins[i] = *here, n
            x, y = (float(v[n]) for v in self.spots(channel, here[0])[:2])
            trip.append(i)
            cart.remove(i)
        return bins, trip

    def load(self, channel: str, units: Sequence, bins: Sequence, trip: Sequence[int]) -> float:
        """A putter's seconds for a load put away as `place` said."""
        values = self.times[channel]
        at = [tuple(float(v[n]) for v in self.spots(channel, kind)[:2]) for kind, _aisle, n in bins]
        if units[0].unit_category == 'pallet':
            (x, y), = at
            return values.seconds(PUT_PALLET, walked=x, lifted=y, y=y)
        puts = dug(units, ((units[i], i) for i in trip))
        return cart_trip([Stop(aisle=bins[p.bin][:2], x=at[p.bin][0], y=at[p.bin][1], weight=p.unit.order.weight, volume=p.unit.order.volume(),
                               units=p.unit.quantity, needed=p.needed) for p in puts], values).seconds
