"""picking.py -- one channel's pickers.

Takes `Take`s and works them aisle by aisle, one picker to an aisle, each aisle once a day.  IN WHAT
ORDER, of aisles and of picks within one, is the strategy's to say.  The picker free soonest takes the
next aisle, and all the day's picks are done however late that is.  An aisle is begun when all its picks
are there.  One cart runs on from aisle to aisle and from day to day, whoever picks, and is changed at
the first pick that does not fit: so the number of pickers moves no hours of picking.  Where the walk between aisles is charged
(`models.put.between_events`) it is from each aisle to the next in the order given, as if one picker did them all.

A picker can also `load` a cart with goods bound for the other channel, once the day's orders are done.
"""
from __future__ import annotations

from typing import Callable, NamedTuple, Sequence

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Take
from Optimization.simconfig.models.pick import swap_inches
from Optimization.simconfig.models.put import between_events
from Optimization.simconfig.tasks import PICK, SWAP, WAY_OUT, Hours, Values
from Warehouse.kernel.cost_model import cart_step


class Picked(NamedTuple):
    aisles: int
    busiest_aisle_s: float
    finish_s: float             # when the last aisle is done


class Picking:
    """`plan(takes, values)` returns the same `Take`s as one list for each aisle, both in the order
    worked."""

    def __init__(self, plan: Callable, values: Values, aisle_length: float, pickers: int):
        if pickers < 1:
            raise ValueError(f'{values.name}: needs at least one picker')
        self.plan, self.values, self.pickers = plan, values, pickers
        self.swap_inches = swap_inches(values, aisle_length)
        self._cart_left = values['cart']

    def work(self, takes: Sequence[Take], hours: Hours) -> Picked:
        aisles = [list(picks) for picks in self.plan(list(takes), self.values)]
        self._check(aisles, takes)
        crew, busiest = Crew(self.pickers), 0.0
        for picks, walk in zip(aisles, self._between(aisles, hours, 'picking')):
            seconds = walk + self._aisle(picks, hours)
            crew.book(crew.start(max(t.at for t in picks)), seconds)
            busiest = max(busiest, seconds)
        return Picked(len(aisles), busiest, crew.finish)

    def load(self, takes: Sequence[Take], start: float, hours: Hours) -> float:
        """One picker takes these off the shelves onto an empty cart, on the strategy's round, and leaves it
        for an empty one: a cart swap where they stop.  All on the line `moves`.  Returns when it is done."""
        aisles, y = [list(picks) for picks in self.plan(list(takes), self.values)], 0.0
        self._check(aisles, takes)
        for picks, walk in zip(aisles, self._between(aisles, hours, 'moves')):
            seconds, y = self._walk(picks, hours, 'moves')
            start += walk + seconds
        return start + hours.charge('moves', self.values, SWAP, walked=self.swap_inches, lifted=2.0 * y)

    def _check(self, aisles: list, takes: Sequence) -> None:
        """Every pick once, every aisle once, and nobody turning back in a one-way aisle."""
        name = self.values.name
        if sorted(id(t) for picks in aisles for t in picks) != sorted(map(id, takes)):
            raise ValueError(f'{name}: the pick plan must hold every pick of the day exactly once')
        seen = [{t.bin.location[0] for t in picks} for picks in aisles]
        if any(len(s) != 1 for s in seen) or len(set().union(*seen)) != len(seen):
            raise ValueError(f'{name}: the pick plan must have one list for each aisle')
        if self.values.lane and any(b.bin.x_phys < a.bin.x_phys for picks in aisles
                                    for a, b in zip(picks, picks[1:])):
            raise ValueError(f'{name}: the pick plan turns back in a one-way aisle')

    def _between(self, aisles: list, hours: Hours, dept: str) -> list:
        """The seconds of walking to each aisle from the one before it."""
        numbers = [picks[0].bin.location[0] for picks in aisles]
        return [0.0] * bool(aisles) + [sum(hours.charge(dept, self.values, task, **event) for task, event in between_events(pair, self.values))
                                       for pair in zip(numbers, numbers[1:])]

    def _aisle(self, picks: list, hours: Hours) -> float:
        return self._walk(picks, hours, 'picking', self._swap)[0]

    def _swap(self, volume: float, y: float, hours: Hours) -> float:
        """Put `volume` on the running cart, at `y`; the seconds of changing it first, if it does not fit."""
        swapped, self._cart_left = cart_step(volume, self._cart_left, self.values['cart'])
        return hours.charge('cart swaps', self.values, SWAP, walked=self.swap_inches, lifted=2.0 * y) if swapped else 0.0

    def _walk(self, picks: list, hours: Hours, dept: str, swap: Callable | None = None) -> tuple:
        """`(seconds, height of the last pick)` for one aisle."""
        x, y, spent, values, lane = 0.0, 0.0, 0.0, self.values, self.values.lane
        for o, b, n, _at in picks:
            spent += hours.charge(dept, values, PICK, walked=abs(b.x_phys - x),
                                  lifted=abs(b.y_phys - y), y=b.y_phys, q=n, w=o.weight, vol=o.volume())
            x, y = b.x_phys, b.y_phys
            if swap:
                spent += swap(o.volume() * n, y, hours)
        if lane:
            spent += hours.charge(dept, values, WAY_OUT, walked=lane - x, lifted=y)
        return spent, y
