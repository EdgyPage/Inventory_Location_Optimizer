"""least_labour.py -- put a load where the putter's and the picker's seconds add up to the least.

`rank_minlabor` looks for the least PICKING work and never sees the putter.  This rule adds the
putter's trip, and is measured against the naive put it starts from:

    seconds of a plan  =  the trip that puts the whole load away  +  the picking each pack will cause

A PALLET is alone, so every free bin is tried and the choice is the least there is.

A CART is chosen as a whole, because packs in one aisle share the walk.  The naive plan is the
start; then the single best change is made, again and again, until none helps:

    a pack     to another bin, in an aisle already on the trip or one of its best few others
    two packs  exchange bins
    an aisle   everything going to one aisle sent to another instead

A change counts only when the whole plan, trip and picking, is recalculated and comes out lower.  So a
cart plan is never worse than the naive one on these estimates, but it is A RULE, NOT THE BEST
POSSIBLE: it looks only so far (`LOOK`), and misses a better plan that needs two changes at once.

A larger bin is used only by a pack that the naive put would also have had to give one, because every
smaller size ran out.

What it does not weigh: goods still to come that will want the same bin.
"""
from __future__ import annotations

from typing import Any, Callable, NamedTuple, Sequence

from Warehouse.placement.naive import Free, Put, Reach, naive_put

#: How far a change looks: the cheapest aisles for a pack (or for an aisle's worth of packs) beside
#: those already on the trip, and the bins tried for a pack in each.  Wider finds more and takes longer.
LOOK = 8
#: Seconds a change must save.  Below this two plans are equal and the earlier one stands.
WORTH = 1e-6


class Plan(NamedTuple):
    puts: list              # in the order they are made; units with nowhere to go last, with no bin
    seconds: float          # putter and picker, for the packs that found a bin; one that did not
                            # still lies on top of others, but its bulk is not in the digging
    naive_seconds: float    # the same for the naive put


def least_labour(load: Sequence, free: Free, hold: Callable[[Any, Any], None],
                 reach: Reach, picking: Callable[[Any, Any], float],
                 trip: Callable[[Sequence], float], *, one_way: bool = False,
                 look: int = LOOK) -> Plan:
    """The plan for one load, its bins held.

    `free`, `hold` and `reach` are the naive put's.  `picking(unit, bin)` is the picker's seconds a
    pack will cause from a bin until it is empty; `trip(puts)` the putter's seconds for a sequence.
    """
    if look < 1:
        raise ValueError(f'look must be at least 1, got {look!r}')
    load = list(load)
    if len({id(u) for u in load}) < len(load):
        raise ValueError('the same unit is in the load twice')
    sizes = {id(u): [list(bins) for bins in free(u)] for u in load}
    taken: set = set()
    naive = naive_put(load, lambda u: [[b for b in bins if b.location not in taken]
                                       for bins in sizes[id(u)]],
                      lambda _u, b: taken.add(b.location), reach, one_way=one_way)
    placed = [p for p in naive if p.bin is not None]
    homeless = [p for p in naive if p.bin is None]
    #: unit -> the bins it may have: its sizes up to the one the naive put needed.
    offered: dict = {}
    for p in placed:
        bins = offered[id(p.unit)] = []
        for size in sizes[id(p.unit)]:
            bins += size
            if any(b.location == p.bin.location for b in size):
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
        cost, _, bin_ = min(((total([Put(unit, b)]), b.location, b) for b in offered[id(unit)]),
                            key=lambda t: t[:2])
        if cost < start - WORTH:
            best = [Put(unit, bin_)]
        else:
            cost = start
    elif placed:
        best, cost = _improve(best, cost, load, offered, reach, pick, total, look)
    for p in best:
        hold(p.unit, p.bin)
    return Plan(best + homeless, cost, start)


def _sequence(where: dict, load: Sequence) -> list:
    """`{id(unit): bin}` as a trip: always on to the aisle of whatever is then on top of the cart,
    each aisle worked outwards and finished, noting which packs must be dug for."""
    left, puts = list(load), []         # a pack with no bin stays on the cart, on top of others
    while len(puts) < len(where):
        aisle = next(where[id(u)].location[0] for u in left if id(u) in where)
        for u in sorted((u for u in left if id(u) in where and where[id(u)].location[0] == aisle),
                        key=lambda u: where[id(u)].location):
            puts.append(Put(u, where[id(u)], needed=u is not left[0]))
            left = [v for v in left if v is not u]
    return puts


def _improve(best: list, cost: float, load: Sequence, offered: dict, reach: Reach, pick, total,
             look: int) -> tuple:
    where = {id(p.unit): p.bin for p in best}
    units = [u for u in load if id(u) in where]

    #: unit -> aisle -> its bins there, best first for this pack on its own.
    bins: dict = {}
    for u in units:
        by_aisle: dict = {}
        for b in offered[id(u)]:
            by_aisle.setdefault(b.location[0], []).append(
                (pick(u, b) + reach(u, b, 0.0, 0.0), b.location, b))
        for rows in by_aisle.values():
            rows.sort(key=lambda r: r[:2])
        bins[id(u)] = by_aisle

    def moves(u, aisle):
        """`where` with one pack moved to each of its best few open bins in `aisle`."""
        used = {b.location for v, b in where.items() if v != id(u)}
        open_ = [r[2] for r in bins[id(u)].get(aisle, ()) if r[1] not in used]
        return [{**where, id(u): b} for b in open_[:look]]

    def exchanges():
        suits = {id(u): {b.location for b in offered[id(u)]} for u in units}
        for i, u in enumerate(units):
            for v in units[i + 1:]:
                a, b = where[id(u)], where[id(v)]
                if b.location in suits[id(u)] and a.location in suits[id(v)]:
                    yield {**where, id(u): b, id(v): a}

    def move(group, aisle):
        """`where` with `group` moved to its best open bins in `aisle`, or None if they do not fit."""
        new = dict(where)
        for u in group:
            del new[id(u)]
        used = {b.location for b in new.values()}
        for u in group:
            b = next((r[2] for r in bins[id(u)].get(aisle, ()) if r[1] not in used), None)
            if b is None:
                return None
            new[id(u)] = b
            used.add(b.location)
        return new

    def targets(group, trip_aisles):
        """The best `look` aisles not yet on the trip that could hold the group, cheapest first by
        each pack's best bin there.  Nothing of this load is in them, so those bins are open."""
        shared = set.intersection(*(set(bins[id(u)]) for u in group)) - set(trip_aisles)
        return sorted(shared, key=lambda a: (sum(bins[id(u)][a][0][0] for u in group), a))[:look]

    while True:
        trip_aisles: dict = {}
        for u in units:
            trip_aisles.setdefault(where[id(u)].location[0], []).append(u)
        tries = [new for u in units for a in [*sorted(trip_aisles), *targets([u], trip_aisles)]
                 for new in moves(u, a)]
        tries += exchanges()
        tries += [move(g, a) for g in trip_aisles.values() if len(g) > 1
                  for a in [*sorted(trip_aisles), *targets(g, trip_aisles)]]
        found = None
        for new in tries:
            if new is None or new == where:
                continue
            puts = _sequence(new, load)
            t = total(puts)
            if t < cost - WORTH and (found is None or t < found[0] - WORTH):
                found = t, new, puts
        if found is None:
            return best, cost
        cost, where, best = found
