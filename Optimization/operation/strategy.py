"""strategy.py -- the three choices a strategy makes, and every named way of making each.

    trailer   which trailer to empty next         TRAILERS   (yard, landed, site)  -> a trailer in the yard
    bins      which bin each pack of a load gets  BINS       (packs, channel)      -> `Put`s, bins held
    picks     how the day's picks are worked      PICKS      (takes, values)       -> [[Take, ...], ...]

A CHOICE IS A PLAIN FUNCTION, and the department that calls it knows nothing else about it.  It may
look at whatever it is given: the `site` or `channel` as it stands at that moment, or for picks only
the day's `Take`s and the task times, since the site by then holds the day's later put-aways.  Orders
still to come are in none of these.  It must leave all of it as it found it, except that a bin choice
holds the bins it gives.  The departments check what comes back (`receiving`, `putaway`, `picking`), so
a choice can be poor but it cannot lose goods, unload what is not there, send two pickers down one
aisle, or say how long its own work takes.

A BIN CHOICE THAT LOOKS ONLY AT the free bins, the book of what is in each aisle, the prices and the task times can also be priced without the
full site (`labour`); one that looks at more is refused there.

TO ADD ONE, write the function and name it in its table.  `Strategy` holds names and not functions, so
it can be printed, saved with a result, and sent to another process.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import partial
from typing import Sequence

from Warehouse.picking.Workload_Builder import _plan_aisle_path
from Warehouse.placement.least_labour import least_labour
from Warehouse.placement.naive import naive_put


# ── which trailer ────────────────────────────────────────────────────────────────────────────

def first_to_arrive(yard: Sequence, landed: Sequence, site):
    return yard[0]


# ── which bins ───────────────────────────────────────────────────────────────────────────────

def naive(packs: list, channel) -> list:
    """Nearest aisle, the quickest free bin there, each aisle finished before leaving it."""
    shelves = channel.shelves
    return naive_put(packs, shelves.free, shelves.hold, channel.prices.reach,
                     one_way=bool(channel.values.lane))


def lowest_total(packs: list, channel, opening: str = 'alone') -> list:
    """The lowest putter plus picker seconds.  `opening` says who pays for opening an aisle
    (`models.load.Prices`): the pack that would be alone in it, or every line in it evenly."""
    shelves, p = channel.shelves, channel.prices
    return least_labour(packs, shelves.free, shelves.hold, p.reach,
                        partial(p.picking, opening=opening), p.trip, p.digging, one_way=bool(channel.values.lane)).puts


def lowest_total_shared(packs: list, channel) -> list:
    return lowest_total(packs, channel, opening='share')


# ── how picks are worked ─────────────────────────────────────────────────────────────────────

def aisle_by_aisle(takes: Sequence, values) -> list:
    """Aisles in number order, each in the simulator's own order of bins."""
    by_aisle: dict = defaultdict(dict)
    for t in takes:
        by_aisle[t.bin.location[0]][t.bin.location] = t
    return [[by_aisle[a][b.location] for b in _plan_aisle_path([t.bin for t in by_aisle[a].values()])]
            for a in sorted(by_aisle)]


# ── the names ────────────────────────────────────────────────────────────────────────────────

TRAILERS = {'first to arrive': first_to_arrive}
BINS = {'naive': naive, 'least': lowest_total, 'share': lowest_total_shared}
PICKS = {'aisle by aisle': aisle_by_aisle}


@dataclass(frozen=True)
class Strategy:
    """One name from each table.  The defaults are the naive operation everything is compared with."""
    trailer: str = 'first to arrive'
    bins: str = 'naive'
    picks: str = 'aisle by aisle'

    def __post_init__(self):
        for what, table in (('trailer', TRAILERS), ('bins', BINS), ('picks', PICKS)):
            if getattr(self, what) not in table:
                raise ValueError(f'{what} must be one of {sorted(table)}, got {getattr(self, what)!r}')
