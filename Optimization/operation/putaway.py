"""putaway.py -- one channel's loads given bins, then carried to them.

Takes `Load`s and returns what was `Shelved`.  A load has its bins chosen and held the moment it is
ready, by the channel's assignment function, and is put away in that order.  WHAT MUST BE DUG FOR is
worked out here from the order of the cart and of the trip, whatever the function says.  Goods with no free bin
wait and are tried again before anything newer.  The putter free soonest takes the next load as soon
as it is ready; none is started after the day's end, and what is not started waits for tomorrow.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, Mapping, NamedTuple, Sequence

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Load, Shelved
from Optimization.simconfig.models.put import between_events, pallet_events, stops_of, trip_events
from Optimization.simconfig.tasks import Hours, Values
from Warehouse.placement.naive import dug


class Queued(NamedTuple):
    """A load whose bins are held, waiting for a putter."""
    at: float
    puts: list
    dept: str = 'put-away'      # the line its hours go to


def check_choice(channel: str, units: Sequence, puts: list, held: Mapping, before: int) -> None:
    """Of what a rule for bins answered: every unit once, and just the bins it was given held for it, where `before` were."""
    if sorted(id(p.unit) for p in puts) != sorted(map(id, units)):
        raise ValueError(f'{channel}: the bin choice must answer for every unit of the load exactly once')
    placed = [p for p in puts if p.bin is not None]
    if len(held) != before + len(placed) or any(held.get(p.bin.location) is not p.unit for p in placed):
        raise ValueError(f'{channel}: the bin choice must hold just the bins it gives')


class PutAway:
    """`choose(units)` returns a `Put` for every unit, in the order they are made, and holds their bins;
    `held` is the channel's `{location: unit}`."""

    def __init__(self, choose: Callable, held: Mapping, values: Values, putters: int):
        if putters < 1:
            raise ValueError(f'{values.name}: needs at least one putter')
        self.choose, self.held, self.values, self.putters = choose, held, values, putters
        self.queue: list = []               # of `Queued`
        self.no_bin: list = []              # `Load`s, or what is left of one

    def assign(self, loads: Sequence[Load]) -> None:
        for load in loads:
            placed, left = self.place(load)
            if placed:
                self.queue.append(Queued(load.at, placed))
            if left:
                self.no_bin.append(load._replace(units=left))

    def place(self, load: Load) -> tuple:
        """`(Puts with their bins held, units there is no bin for)`, and nothing queued yet."""
        before = len(self.held)
        puts = list(self.choose(list(load.units)))
        check_choice(self.values.name, load.units, puts, self.held, before)
        return (dug(load.units, ((p.unit, p.bin) for p in puts if p.bin is not None)),
                tuple(p.unit for p in puts if p.bin is None))

    def open_day(self) -> None:
        """What yesterday left is ready at once, and goods with no bin are tried again."""
        self.queue = [q._replace(at=0.0) for q in self.queue]
        waiting, self.no_bin = self.no_bin, []
        self.assign([load._replace(at=0.0) for load in waiting])

    def work(self, day_seconds: float, hours: Hours) -> tuple:
        """One day's putting, the loads in the order they are ready: `([Shelved, ...], loads put away, when
        the last was)`."""
        self.queue.sort(key=lambda q: q.at)             # equal times keep the order they were queued in
        crew, shelved, loads = Crew(self.putters, day_seconds), [], 0
        while self.queue:
            ready, puts, dept = self.queue[0]
            start = crew.start(ready)
            if start is None:
                break
            self.queue.pop(0)
            seconds = 0.0
            for task, event in self._events(puts):
                seconds += hours.charge(dept, self.values, task, **event)
            end = crew.book(start, seconds)
            shelved += [Shelved(p.unit, p.bin, end) for p in puts]
            loads += 1
        return shelved, loads, crew.finish

    def _events(self, puts: list) -> list:
        if puts[0].unit.unit_category == 'pallet':
            b = puts[0].bin
            return pallet_events(b.x_phys, b.y_phys, self.values)
        return trip_events(stops_of(puts), self.values) + between_events((p.bin.location[0] for p in puts), self.values)

    def units(self) -> dict:
        """`{sku: units}` with no bin held.  Goods with one are counted by the shelves."""
        out: dict = defaultdict(int)
        for load in self.no_bin:
            for u in load.units:
                out[u.order.sku] += u.quantity
        return out
