"""picking.py -- one channel's pickers.

Takes `Take`s and works them aisle by aisle, one picker to an aisle, each aisle once a day.  IN WHAT
ORDER, of aisles and of picks within one, is the strategy's to say.  The picker free soonest takes the
next aisle, and all the day's picks are done however late that is.  An aisle is begun when all its picks
are there.  One cart runs on from aisle to aisle and from day to day, whoever picks, and is changed at
the first pick that does not fit: so the number of pickers moves no hours.
"""
from __future__ import annotations

from typing import Callable, NamedTuple, Sequence

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Take
from Optimization.simconfig.tasks import PICK, SWAP, WAY_OUT, Hours, Values
from Warehouse.kernel.cost_model import cart_step

#: Aisles that share one cart exchange point, and the feet between neighbouring aisles.  Assumed, as
#: settled in the cart-swap ticket.
SWAP_GROUP = 10
AISLE_SPACING_FT = {'store': 15.0, 'fulfillment': 8.0}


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
        spacing, lane = AISLE_SPACING_FT[values.name], values.lane / 12.0
        point = SWAP_GROUP * spacing / 2.0
        #: Inches walked to change a cart: nobody turns back in a one-way aisle.
        self.swap_inches = 12.0 * (2 * lane + point + spacing ** 2 / point if lane
                                   else aisle_length / 12.0 + point)
        self._cart_left = values['cart']

    def work(self, takes: Sequence[Take], hours: Hours) -> Picked:
        aisles = [list(picks) for picks in self.plan(list(takes), self.values)]
        self._check(aisles, takes)
        crew, busiest = Crew(self.pickers), 0.0
        for picks in aisles:
            seconds = self._aisle(picks, hours)
            crew.book(crew.start(max(t.at for t in picks)), seconds)
            busiest = max(busiest, seconds)
        return Picked(len(aisles), busiest, crew.finish)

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

    def _aisle(self, picks: list, hours: Hours) -> float:
        x, y, spent, values, lane = 0.0, 0.0, 0.0, self.values, self.values.lane
        for o, b, n, _at in picks:
            spent += hours.charge('picking', values, PICK, walked=abs(b.x_phys - x),
                                  lifted=abs(b.y_phys - y), y=b.y_phys, q=n, w=o.weight, vol=o.volume())
            x, y = b.x_phys, b.y_phys
            swapped, self._cart_left = cart_step(o.volume() * n, self._cart_left, values['cart'])
            if swapped:
                spent += hours.charge('cart swaps', values, SWAP, walked=self.swap_inches, lifted=2.0 * y)
        if lane:
            spent += hours.charge('picking', values, WAY_OUT, walked=lane - x, lifted=y)
        return spent
