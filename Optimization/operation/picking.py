"""picking.py -- one channel's pickers.

Takes `Take`s and works them aisle by aisle, one picker to an aisle, each aisle once a day in the
simulator's own order of bins.  The picker free soonest takes the next aisle, and all the day's picks
are done however late that is.  An aisle is begun when all its picks are there.  One cart runs on from aisle to aisle and from day to day, whoever
picks, and is changed at the first pick that does not fit: so the number of pickers moves no hours.
"""
from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple, Sequence

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Take
from Optimization.simconfig.tasks import PICK, SWAP, WAY_OUT, Hours, Values
from Warehouse.kernel.cost_model import cart_step
from Warehouse.picking.Workload_Builder import _plan_aisle_path

#: Aisles that share one cart exchange point, and the feet between neighbouring aisles.  Assumed, as
#: settled in the cart-swap ticket.
SWAP_GROUP = 10
AISLE_SPACING_FT = {'store': 15.0, 'fulfillment': 8.0}


class Picked(NamedTuple):
    aisles: int
    busiest_aisle_s: float
    finish_s: float             # when the last aisle is done


class Picking:
    def __init__(self, values: Values, aisle_length: float, pickers: int):
        if pickers < 1:
            raise ValueError(f'{values.name}: needs at least one picker')
        self.values, self.pickers = values, pickers
        spacing, lane = AISLE_SPACING_FT[values.name], values.lane / 12.0
        point = SWAP_GROUP * spacing / 2.0
        #: Inches walked to change a cart: nobody turns back in a one-way aisle.
        self.swap_inches = 12.0 * (2 * lane + point + spacing ** 2 / point if lane
                                   else aisle_length / 12.0 + point)
        self._cart_left = values['cart']

    def work(self, takes: Sequence[Take], hours: Hours) -> Picked:
        by_aisle: dict = defaultdict(dict)
        for t in takes:
            by_aisle[t.bin.location[0]][t.bin.location] = t
        crew, busiest = Crew(self.pickers), 0.0
        for a in sorted(by_aisle):
            seconds = self._aisle(by_aisle[a], hours)
            crew.book(crew.start(max(t.at for t in by_aisle[a].values())), seconds)
            busiest = max(busiest, seconds)
        return Picked(len(by_aisle), busiest, crew.finish)

    def _aisle(self, rows: dict, hours: Hours) -> float:
        x, y, spent, values, lane = 0.0, 0.0, 0.0, self.values, self.values.lane
        for b in _plan_aisle_path([t.bin for t in rows.values()]):
            o, _bin, n, _at = rows[b.location]
            spent += hours.charge('picking', values, PICK, walked=abs(b.x_phys - x),
                                  lifted=abs(b.y_phys - y), y=b.y_phys, q=n, w=o.weight, vol=o.volume())
            x, y = b.x_phys, b.y_phys
            swapped, self._cart_left = cart_step(o.volume() * n, self._cart_left, values['cart'])
            if swapped:
                spent += hours.charge('cart swaps', values, SWAP, walked=self.swap_inches, lifted=2.0 * y)
        if lane:
            spent += hours.charge('picking', values, WAY_OUT, walked=lane - x, lifted=y)
        return spent
