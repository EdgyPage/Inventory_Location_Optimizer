"""least_labour.py -- put a load where the putter's and the picker's seconds add up to the least.

`rank_minlabor` looks for the least PICKING work and never sees the putter.  This rule adds the
putter's trip, and is measured against the naive put it starts from:

    seconds of a plan  =  the trip that puts the whole load away  +  the picking each pack will cause

A PALLET is alone, so every free bin is tried and the choice is the least there is.

A CART is chosen as a whole, because packs in one aisle share the walk.  The naive plan is the
start; then changes are tried, the most helpful first, over and over until none helps:

    a pack     to another bin, in an aisle already on the trip or one of its best few others
    two packs  exchange bins
    an aisle   everything going to one aisle sent to another instead

A change is kept only when the whole plan, trip and picking, is recalculated and comes out lower.  So a
cart plan is never worse than the naive one on these estimates, but it is A RULE, NOT THE BEST
POSSIBLE: it looks only so far (`LOOK`), and misses a better plan that needs two changes at once.

A larger bin is used only by a pack that the naive put would also have had to give one, because every
smaller size ran out.

What it does not weigh: goods still to come that will want the same bin.
"""
from __future__ import annotations

import heapq
from itertools import islice
from typing import Any, Callable, NamedTuple, Sequence

from Warehouse.placement.naive import Free, Put, Reach, naive_put, nearest_by_level

#: How far a change looks: the cheapest aisles for a pack (or for an aisle's worth of packs) beside
#: those already on the trip, and the bins tried for a pack in each.  Wider finds more and takes longer.
LOOK = 8
#: Seconds a change must save.  Below this two plans are equal and the earlier one stands.
WORTH = 1e-6


class _Ranked:
    """One pack's bins in one aisle, cheapest first, priced only as far as they are asked for.

    On one level a farther bin never costs less, so each level is a sorted list already and the next
    cheapest bin is the front of one of them."""

    def __init__(self, bins, price: Callable[[Any], float]):
        levels: dict = {}
        for b in bins:
            levels.setdefault(b.location[2], []).append(b)
        self._price, self._out, self._front = price, [], []
        for level in levels.values():
            level.sort(key=lambda b: b.location, reverse=True)
            self._push(level)
        heapq.heapify(self._front)

    def _push(self, level: list) -> None:
        b = level.pop()
        heapq.heappush(self._front, (self._price(b), b.location, b, level))

    def __iter__(self):
        """`(seconds, location, bin)`, cheapest first."""
        i = 0
        while i < len(self._out) or self._front:
            if i == len(self._out):
                seconds, location, b, level = heapq.heappop(self._front)
                self._out.append((seconds, location, b))
                if level:
                    self._push(level)
            yield self._out[i]
            i += 1

    @property
    def least(self) -> float:
        return next(iter(self))[0]


class Plan(NamedTuple):
    puts: list              # in the order they are made; units with nowhere to go last, with no bin
    seconds: float          # putter and picker, for the packs that found a bin; one that did not
                            # still lies on top of others, but its bulk is not in the digging
    naive_seconds: float    # the same for the naive put


def least_labour(load: Sequence, free: Free, hold: Callable[[Any, Any], None],
                 reach: Reach, picking: Callable[[Any, Any], float],
                 trip: Callable[[Sequence], float], digging: Callable[[Any, Any], float], *, one_way: bool = False,
                 look: int = LOOK) -> Plan:
    """The plan for one load, its bins held.

    `free`, `hold` and `reach` are the naive put's.  `picking(unit, bin)` is the picker's seconds a
    pack will cause from a bin until it is empty; on one level it may only grow with the distance; `trip(puts)` the putter's seconds for a sequence, which
    must be `reach` from stop to stop and a way out of each aisle, plus, for the packs marked
    `needed`, `digging(unit, bin)` seconds for each cubic inch of other goods then on the cart.
    """
    if look < 1:
        raise ValueError(f'look must be at least 1, got {look!r}')
    load = list(load)
    if len({id(u) for u in load}) < len(load):
        raise ValueError('the same unit is in the load twice')
    sizes = {id(u): [{a: list(bins) for a, bins in aisles.items()} for aisles in free(u)] for u in load}
    left = {id(aisles): {a: {b.location: b for b in bins} for a, bins in aisles.items()}
            for s in sizes.values() for aisles in s}

    def take(_unit, bin_) -> None:
        for aisles in left.values():
            shelf = aisles.get(bin_.location[0])
            if shelf and shelf.pop(bin_.location, None) and not shelf:
                del aisles[bin_.location[0]]

    naive = naive_put(load, lambda u: [{a: shelf.values() for a, shelf in left[id(aisles)].items()}
                                       for aisles in sizes[id(u)]], take, reach, one_way=one_way)
    placed = [p for p in naive if p.bin is not None]
    homeless = [p for p in naive if p.bin is None]
    #: unit -> aisle -> the bins it may have: its sizes up to the one the naive put needed.
    offered: dict = {}
    for p in placed:
        aisles = offered[id(p.unit)] = {}
        for size in sizes[id(p.unit)]:
            for a, bins in size.items():
                aisles[a] = aisles.get(a, []) + bins
            if any(b.location == p.bin.location for b in size.get(p.bin.location[0], ())):
                break

    memo: dict = {}

    def pick(unit, bin_) -> float:
        key = id(unit), bin_.location
        if key not in memo:
            memo[key] = picking(unit, bin_)
        return memo[key]

    def total(puts) -> float:
        return trip(puts) + sum(pick(p.unit, p.bin) for p in puts)

    best, start = placed, total(placed) if placed else 0.0
    cost = start
    if len(load) == 1 and placed:
        unit = load[0]
        cost, _, bin_ = min(((total([Put(unit, b)]), b.location, b)
                             for bins in offered[id(unit)].values() for b in nearest_by_level(bins, 0.0)),
                            key=lambda t: t[:2])
        if cost < start - WORTH:
            best = [Put(unit, bin_)]
        else:
            cost = start
    elif placed:
        where = {id(p.unit): p.bin for p in placed}
        better = _improve(where, load, offered, lambda u, b: pick(u, b) + reach(u, b, 0.0, 0.0),
                          _Cost(load, reach, pick, trip, digging), look)
        if better != where:
            puts = _sequence(better, load)
            seconds = total(puts)
            if seconds < start - WORTH:
                best, cost = puts, seconds
    for p in best:
        hold(p.unit, p.bin)
    return Plan(best + homeless, cost, start)


def _sequence(where: dict, load: Sequence) -> list:
    """`{id(unit): bin}` as a trip: always on to the aisle of whatever is then on top of the cart,
    each aisle worked outwards and finished, noting which packs must be dug for."""
    aisles: dict = {}                       # in the order their first pack lies on the cart
    for u in load:
        if id(u) in where:
            aisles.setdefault(where[id(u)].location[0], []).append(u)
    puts, gone, top = [], set(), 0          # a pack with no bin stays on the cart, on top of others
    for group in aisles.values():
        for u in sorted(group, key=lambda u: where[id(u)].location):
            while top < len(load) and id(load[top]) in gone:
                top += 1
            puts.append(Put(u, where[id(u)], needed=u is not load[top]))
            gone.add(id(u))
    return puts


class _Cost:
    """What a whole plan costs, stop by stop, each step priced once and remembered."""

    def __init__(self, load, reach: Reach, pick, trip, digging):
        self.load, self.reach, self.pick, self.trip, self.digging = load, reach, pick, trip, digging
        self.volume = {id(u): u.order.volume() * u.quantity for u in load}
        self._legs: dict = {}
        self._ends: dict = {}

    def _leg(self, u, b, before) -> tuple:
        """`(seconds from the stop before to this one and its picking, digging per cubic inch)`;
        `before` None is the aisle mouth."""
        key = id(u), b.location, before and before.location
        if key not in self._legs:
            x, y = (before.x_phys, before.y_phys) if before else (0.0, 0.0)
            self._legs[key] = self.reach(u, b, x, y) + self.pick(u, b), self.digging(u, b)
        return self._legs[key]

    def _end(self, u, b) -> float:
        """Leaving the aisle after this stop: all of a one-stop trip that `reach` does not see."""
        key = id(u), b.location
        if key not in self._ends:
            self._ends[key] = self.trip([Put(u, b)]) - self.reach(u, b, 0.0, 0.0)
        return self._ends[key]

    def __call__(self, where: dict) -> float:
        puts = _sequence(where, self.load)
        left = sum(self.volume[id(p.unit)] for p in puts)
        seconds, last = 0.0, None
        for p in puts:
            if last is not None and last.bin.location[0] != p.bin.location[0]:
                seconds += self._end(last.unit, last.bin)
                last = None
            left -= self.volume[id(p.unit)]
            once, dig = self._leg(p.unit, p.bin, last and last.bin)
            seconds += once + (dig * left if p.needed else 0.0)
            last = p
        return seconds + (self._end(last.unit, last.bin) if last else 0.0)


def _improve(where: dict, load: Sequence, offered: dict, price: Callable[[Any, Any], float],
             cost_of: _Cost, look: int) -> dict:
    units = [u for u in load if id(u) in where]
    bins = {id(u): {a: _Ranked(there, lambda b, u=u: price(u, b))
                    for a, there in offered[id(u)].items()} for u in units}
    suits = {id(u): {b.location for there in offered[id(u)].values() for b in there} for u in units}

    def move(u, bin_):
        def change(now):
            if any(b.location == bin_.location for b in now.values()):
                return None
            return {**now, id(u): bin_}
        return change

    def exchange(u, v):
        def change(now):
            a, b = now[id(u)], now[id(v)]
            if b.location not in suits[id(u)] or a.location not in suits[id(v)]:
                return None
            return {**now, id(u): b, id(v): a}
        return change

    def send(group, aisle):
        """Everything in `group` to its best open bins in `aisle`, if they fit."""
        def change(now):
            new = {k: b for k, b in now.items() if k not in {id(u) for u in group}}
            used = {b.location for b in new.values()}
            for u in group:
                b = next((r[2] for r in bins[id(u)].get(aisle, ()) if r[1] not in used), None)
                if b is None:
                    return None
                new[id(u)] = b
                used.add(b.location)
            return new
        return change

    def targets(group, trip_aisles):
        """The best `look` aisles not yet on the trip that could hold the group, cheapest first by
        each pack's best bin there.  Nothing of this load is in them, so those bins are open."""
        shared = set.intersection(*(set(bins[id(u)]) for u in group)) - set(trip_aisles)
        return sorted(shared, key=lambda a: (sum(bins[id(u)][a].least for u in group), a))[:look]

    cost = cost_of(where)
    while True:
        trip_aisles: dict = {}
        for u in units:
            trip_aisles.setdefault(where[id(u)].location[0], []).append(u)
        used = {b.location for b in where.values()}
        changes = [move(u, b) for u in units for a in [*sorted(trip_aisles), *targets([u], trip_aisles)]
                   for b in islice((r[2] for r in bins[id(u)].get(a, ()) if r[1] not in used), look)]
        changes += [exchange(u, v) for i, u in enumerate(units) for v in units[i + 1:]]
        changes += [send(g, a) for g in trip_aisles.values() if len(g) > 1
                    for a in [*sorted(trip_aisles), *targets(g, trip_aisles)]]

        def tried(change):
            new = change(where)
            return (cost, where) if new is None else (cost_of(new), new)

        helps = [(c, n) for n, c in enumerate(tried(change)[0] for change in changes) if c < cost - WORTH]
        if not helps:
            return where
        # Best first, each priced again on the plan as it then is.
        for _c, n in sorted(helps):
            c, new = tried(changes[n])
            if c < cost - WORTH:
                cost, where = c, new
