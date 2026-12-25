"""stocking.py -- which of the items both channels sell fulfillment keeps on its shelves.

SOLD IN BOTH IS NOT STOCKED IN BOTH.  An item fulfillment does not stock has its fulfillment orders picked from
the store's shelves, which then hold as much as the two would have between them: leaving an item to the store
must not cost availability.

THE RULE.  An item belongs in fulfillment where one filled bin saves more picking than it costs to fill:

    saved by a filled bin  =  units in it x (seconds to pick one in the store - in fulfillment)
                              - (seconds to fill the bin - to put the same units away in the store)

A pick has its walk, its part of opening the aisle, and its part of changing carts; a put its part of the cart's
trip; and either the handoffs that are priced.  Where fulfillment may hold fewer bins than all of these need (`space`), they go to the items that save
the most for each bin a day.

IT FEEDS ON ITSELF.  Every item that leaves makes the walks in fulfillment dearer for the rest and those in the
store cheaper.  So it starts with every item, drops the worse half of those that do not pay, and works it out
again until all that are left do.  What was dropped does not come back.

THE TIMES ARE ESTIMATED BEFOREHAND, from the task equations and the building, never from a run.  ASSUMED: goods
lie evenly along the aisles and up the shelves; picks fall on aisles at random; goods come in lots of what was
sold between two purchases; a cart holds goods of every bin size as they come, and nothing is dug for; a
fulfillment order picked in the store is a visit of its own.
Checked against runs of the small site with every aisle one-way (500 items, 60 days, 3 seeds, 2026-12-24), not fitted to them.  In
fulfillment, hours of picking with cart changes came 5 to 8% high and of putting 4 to 11% high.  In the store, where it picks little,
both came 22 to 29% low, mostly because it also picks what runs out in fulfillment; where it picks for both, 4 to 9% high.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, Mapping, NamedTuple, Sequence

from Optimization.simconfig.models.pick import fair_share, swap_inches
from Optimization.simconfig.models.put import pallet_events
from Optimization.simconfig.tasks import PICK, PUT, SWAP, WAY_OUT, Values


class Lot(NamedTuple):
    """What an item keeps in one channel, and how it is taken from there."""
    order: object
    packs: tuple            # units of storage a lot of it comes in
    kinds: tuple            # the kind of bin of each
    rate: float             # units a day
    visit: float            # units a picker takes at a time
    bins: int               # that it takes up at its level


class Rack(NamedTuple):
    """The aisles of one kind of bin."""
    aisles: int
    length: float           # inches
    heights: tuple          # of its bins, inches


class Choice(NamedTuple):
    stocked: frozenset
    #: {sku: (seconds a filled bin saves, bins it takes up, bins filled a day)} when it was last worked out: in
    #: the round an item was dropped, or the last one.
    worth: dict


def _mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs)


class Shelf:
    """The seconds a unit costs through one channel's shelves, for the lots kept there."""

    def __init__(self, values: Values, lots: Sequence[Lot], racks: Mapping):
        self.values, self.racks = values, racks
        self._stops: dict = defaultdict(float)      # kind -> bins picked from in a day, for each aisle
        volume = 0.0
        small: dict = defaultdict(float)            # kind -> packs put away from carts in a day
        for lot in lots:
            units = sum(p.quantity for p in lot.packs)
            for kind, n in self._stops_of(lot).items():
                self._stops[kind] += n
            for pack, kind in zip(lot.packs, lot.kinds):
                if pack.unit_category != 'pallet':
                    small[kind] += lot.rate / units
                    volume += lot.rate / units * pack.quantity * lot.order.volume()
        n = sum(small.values())
        self._on_cart = max(1.0, values['cart'] * n / volume) if volume else 1.0       # packs
        #: How many of a cart's packs go to the aisle of a kind of bin, when any do.
        self._together = {k: _together(self._on_cart, x / n) for k, x in small.items()}
        self._each = {h: values[f'{h}_s'] * values['pace_handoff'] for h in ('picked', 'shelved', 'ready')}

    @staticmethod
    def _visits(units: float, line: float) -> float:
        return 1.0 + (units - 1.0) / line           # as `models.pick.pack_picking`

    def _stops_of(self, lot: Lot) -> dict:
        """`{kind: a day's stops in each aisle}` that `lot` is picked with."""
        out: dict = defaultdict(float)
        units = sum(p.quantity for p in lot.packs)
        for pack, kind in zip(lot.packs, lot.kinds):
            out[kind] += lot.rate / units * self._visits(pack.quantity, lot.visit) / self.racks[kind].aisles
        return out

    def pick(self, lot: Lot, besides: bool = False) -> float:
        """Seconds to pick one unit of `lot`.  `besides`: it is not one of the lots here yet, and shares the
        aisles with them and with its own other picks."""
        v, o, total = self.values, lot.order, 0.0
        own = self._stops_of(lot) if besides else {}
        for pack, kind in zip(lot.packs, lot.kinds):
            rack = self.racks[kind]
            visits, stops = self._visits(pack.quantity, lot.visit), self._stops.get(kind, 0.0) + own.get(kind, 0.0)
            opens = fair_share(stops)
            # One way, the whole aisle, split among its stops; two ways, to the farthest of them.
            walked = opens * rack.length if v.lane else _farthest(stops) * rack.length
            gap = _gap(rack.heights)
            total += visits * _mean(v.seconds(
                PICK, walked=walked, lifted=opens * y * (2 if v.lane else 1) + (1 - opens) * gap, y=y,
                q=pack.quantity / visits, w=o.weight, vol=o.volume()) for y in rack.heights) + visits * self._each['picked']
        units = sum(p.quantity for p in lot.packs)
        high = _mean(_mean(self.racks[k].heights) for k in lot.kinds)
        swap = v.seconds(SWAP, walked=swap_inches(v, self.racks[lot.kinds[0]].length), lifted=2.0 * high)
        return total / units + swap * o.volume() / v['cart']

    def put(self, lot: Lot) -> float:
        """Seconds to put one unit of `lot` away."""
        v, o, total = self.values, lot.order, 0.0
        for pack, kind in zip(lot.packs, lot.kinds):
            rack = self.racks[kind]
            total += self._each['shelved'] + self._each['ready'] / (1.0 if pack.unit_category == 'pallet' else self._on_cart)
            if pack.unit_category == 'pallet':
                total += _mean(sum(v.seconds(task, **event) for task, event in pallet_events(rack.length / 2.0, y, v)) for y in rack.heights)
                continue
            stops = self._together.get(kind, 1.0)
            walked = rack.length / (stops + 1.0)
            total += _mean(v.seconds(PUT, walked=walked, lifted=_gap(rack.heights), y=y, w=o.weight, vol=o.volume(),
                                     q=pack.quantity, others=0.0, needed=0) for y in rack.heights)
            if v.lane:
                total += v.seconds(WAY_OUT, walked=rack.length / (stops + 1.0), lifted=_mean(rack.heights)) / stops
        return total / sum(p.quantity for p in lot.packs)


def _together(packs: float, part: float) -> float:
    """Of `packs` on a cart, each for one aisle with chance `part`: how many are, on carts where any is."""
    return max(1.0, packs * part / (1.0 - (1.0 - part) ** packs)) if part < 1.0 else packs


def _gap(heights: Sequence[float]) -> float:
    """Between two bins taken at random."""
    return _mean(abs(a - b) for a in heights for b in heights)


def _farthest(stops: float) -> float:
    """The walk to the farthest of so many stops on average, at random places, as a part of the aisle for each."""
    if stops < 1e-6:
        return 0.5
    return (1.0 - fair_share(stops)) / stops


def choose(ful: Mapping[object, Lot], store: Callable, values: Mapping[str, Values], racks: Callable,
           space: float = 1.0) -> Choice:
    """The items of `ful`, `{sku: Lot}` in fulfillment, that it stocks.

    `store(stocked)` is `({sku: Lot} the store keeps, {sku: Lot} of fulfillment's orders if picked there)` when
    fulfillment stocks just those; `racks(lots)` is the building for lots; `space` is how many of the bins that
    stocking everything would need fulfillment may have."""
    if not 0.0 <= space:
        raise ValueError(f'space must be 0 or more, got {space!r}')
    stocked, room = frozenset(ful), space * sum(lot.bins for lot in ful.values())
    worth: dict = {}
    while stocked:
        kept, orders = store(stocked)
        # Its aisles are for what it keeps; a kind of bin none of that needs has one, for an order that would.
        there = Shelf(values['store'], [*kept.values(), *(orders[s] for s in sorted(set(ful) - stocked))],
                      {**{k: r._replace(aisles=1) for k, r in racks(orders.values()).items()}, **racks(kept.values())})
        here = Shelf(values['fulfillment'], [ful[s] for s in sorted(stocked)], racks(ful[s] for s in sorted(stocked)))
        for sku in sorted(stocked):
            lot, away = ful[sku], orders[sku]
            saved = there.pick(away, besides=True) + there.put(away) - here.pick(lot) - here.put(lot)
            a_bin = sum(p.quantity for p in lot.packs) / len(lot.packs)
            worth[sku] = saved * a_bin, lot.bins, lot.rate / a_bin
        lose = sorted((s for s in stocked if worth[s][0] <= 0.0), key=lambda s: (worth[s][0], s))
        left = set(stocked) - set(lose[:(len(lose) + 1) // 2])
        if not lose:
            # All of them pay.  Too many for the shelves: the most seconds saved for each bin a day stay.
            a_day = {s: worth[s][0] * worth[s][2] / worth[s][1] for s in left}
            used, left = 0, set()
            for s in sorted(a_day, key=lambda s: (-a_day[s], s)):
                if used + ful[s].bins <= room * (1 + 1e-9):
                    used += ful[s].bins
                    left.add(s)
        if len(left) == len(stocked):
            break
        stocked = frozenset(left)
    return Choice(stocked, worth)
