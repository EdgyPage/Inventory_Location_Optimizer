"""places.py -- which bin a rule gives a pack, for the labour equation.

`units` follows every pack and `labour` prices a day.  Between them stands a rule for bins, a class (`Places`) that says

    place       a bin for every pack of a load, and the order they are put away in
    release     that some bins are empty again

and `load`, the seconds a load takes a putter, is the same for all.

ANY RULE, `Asked`: the rule's own function (`strategy.BINS`) chooses, on shelves of its own.  So a rule is written once, and what is priced is what
it does.  IT MAY LOOK AT the free bins, the book of what is in each aisle, the prices, the task times and the channel's items.  What can be picked and what
is on its way are not kept here, and a rule that asks for them is refused.

THE NAIVE PUT, `Naive`, is stated on its own because it is asked most.  It is `Warehouse.placement.naive`: into the lowest-numbered aisle with a free bin of the pack's kind, there to the bin that
is quickest to put into from where the putter stands, and everything on the cart for that aisle before leaving it.  The one thing taken
otherwise is WHAT IS QUICKEST: it is the same for every pack of a kind, that of a typical one, so that a bin need not be weighed for each pack.
Nothing here is learnt from a run.

WITH THE RULE change the hours of picking and of put-away; which of two equal packs is
emptied first, since that goes by place; digging; and where a picker's cart is changed.  Misses, packs, packing and the number of
picks change only if goods then wait for a putter or a bin.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Mapping, Sequence

import numpy as np

from Optimization.operation.putaway import check_choice
from Optimization.operation.shelves import Shelves
from Optimization.simconfig.models.put import Stop, between_events, cart_trip, pallet_events
from Optimization.simconfig.tasks import PUT, PUT_PALLET, WAY_OUT
from Warehouse.inventory.inventory_common import binkey_of
from Warehouse.placement.naive import dug

#: Packs a typical one is taken over.
_TYPICAL = 60


class Places:
    """What does not depend on the rule."""

    def __init__(self, prepared, need: Mapping):
        self.plan, self.times = prepared.plan, prepared.times
        self._first: dict = {}                          # (channel, kind) -> the number of its first aisle, as `small.build_aisles` lays them
        for channel, kinds in need.items():
            at = 0
            for kind in sorted(kinds):
                self._first[channel, kind] = at
                at += self.plan.rack(kind, kinds[kind]).aisles

    def place(self, channel: str, units: Sequence, free: Mapping, opening: bool = False) -> tuple:
        """`([(kind, aisle, bin) or None, ...], [index, ...], [index, ...])`: a bin for every pack, the packs that have one in the order they are put
        away, and those that have none in the order they are to be tried again.  `free` is `{kind: [an aisle's free bins, a mask], ...}`; the bins given are taken.  `opening`: the building is being filled."""
        raise NotImplementedError

    def release(self, channel: str, bins: Sequence) -> None:
        """These can be chosen again; `free` says so already."""

    def number(self, channel: str, kind: tuple, aisle: int) -> int:
        """Where an aisle stands in its channel's row of them."""
        return self._first[channel, kind] + aisle

    def load(self, channel: str, units: Sequence, bins: Sequence, trip: Sequence[int]) -> float:
        """A putter's seconds for a load put away as `place` said."""
        values = self.times[channel]
        at = [self.plan.aisle(kind)[0][n] for kind, _aisle, n in bins]
        if units[0].unit_category == 'pallet':
            (x, y), = at
            return sum(values.seconds(task, **event) for task, event in pallet_events(x, y, values))
        puts = dug(units, ((units[i], i) for i in trip))
        walks = between_events((self.number(channel, *bins[i][:2]) for i in trip), values)
        return sum(values.seconds(task, **event) for task, event in walks) + cart_trip([Stop(aisle=bins[p.bin][:2], x=at[p.bin][0], y=at[p.bin][1], weight=p.unit.order.weight, volume=p.unit.order.volume(),
                               units=p.unit.quantity, needed=p.needed) for p in puts], values).seconds


class Naive(Places):
    def __init__(self, prepared, need: Mapping):
        super().__init__(prepared, need)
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

    def place(self, channel: str, units: Sequence, free: Mapping, opening: bool = False) -> tuple:
        bins, trip, left, cart, one_way = [None] * len(units), [], [], list(range(len(units))), bool(self.times[channel].lane)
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
                    left.append(i)
                    continue
                here = kind, next(a for a, bins_ in enumerate(free[kind]) if bins_.any())
                n = self._quickest(channel, kind, free[kind][here[1]], 0.0, 0.0, False)
            free[here[0]][here[1]][n] = False
            bins[i] = *here, n
            x, y = (float(v[n]) for v in self.spots(channel, here[0])[:2])
            trip.append(i)
            cart.remove(i)
        return bins, trip, left


class _Seen:
    """What a rule may see of the shelves."""

    def __init__(self, shelves):
        self.free, self.hold, self.book, self.aisles, self.n_bins = shelves.free, shelves.hold, shelves.book, shelves.aisles, shelves.n_bins

    def __getattr__(self, name: str):
        raise NotImplementedError(f'a rule for bins that looks at `shelves.{name}` cannot be priced without the full site: it is not kept here')


class Asked(Places):
    """The rule `strategy.bins` names, asked for every load, on shelves of its own."""

    def __init__(self, prepared, need: Mapping, strategy, s: Mapping):
        from Optimization.operation.small import channels_of            # which builds with `units`, and that with this
        from Optimization.operation.strategy import BINS
        super().__init__(prepared, need)
        self.channels = {c.name: c for c in channels_of(prepared, need, strategy, s)}
        self._seen = {name: SimpleNamespace(name=name, orders=c.orders, values=c.values, prices=c.prices, shelves=_Seen(c.shelves))
                      for name, c in self.channels.items()}
        self._choose, self._open = BINS[strategy.bins], BINS[strategy.bins if s['opening'] == 'own' else 'naive']
        self._name: dict = {}                           # (channel, location) -> (kind, aisle, bin)
        self._bin: dict = {}                            # and back, to the bin itself
        self._item: dict = {}                           # (channel, its name) -> the item in it or on its way there
        for name, c in self.channels.items():
            seen: dict = {}
            for a in c.shelves.aisles:
                kind = binkey_of(a.bins[0])
                aisle = seen[kind] = seen.get(kind, -1) + 1
                for n, b in enumerate(sorted(a.bins, key=lambda b: (b.x_phys, b.y_phys))):
                    self._name[name, b.location], self._bin[name, (kind, aisle, n)] = (kind, aisle, n), b

    def place(self, channel: str, units: Sequence, free: Mapping, opening: bool = False) -> tuple:
        held, at = self.channels[channel].shelves.held, {id(u): i for i, u in enumerate(units)}
        puts = list((self._open if opening else self._choose)(list(units), self._seen[channel]))
        check_choice(channel, units, puts, held, 0)
        held.clear()                                    # no longer free, which is all the rule can see
        bins, trip, left = [None] * len(units), [], []
        for put in puts:
            i = at[id(put.unit)]
            if put.bin is None:
                left.append(i)
                continue
            name = self._name[channel, put.bin.location]
            free[name[0]][name[1]][name[2]] = False
            bins[i], self._item[channel, name] = name, put.unit.order.sku
            trip.append(i)
        return bins, trip, left

    def release(self, channel: str, bins: Sequence) -> None:
        shelves = self.channels[channel].shelves
        for name in bins:
            b = self._bin[channel, name]
            shelves.book.remove(self._item.pop((channel, name)), b.location[0], b.x_phys)
            shelves._add_free(b)
