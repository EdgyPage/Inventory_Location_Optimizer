"""put.py -- what one cart of small goods costs to put away, stop by stop.

The starting point every chosen location is measured against is the NAIVE PUT: goods go wherever is
easiest, off the top of the cart, so nothing has to be searched for.  A chosen location can make the
putter DIG for a particular item and walk further, and has to earn that back in picking.  This module
prices either; which bin a load gets is an assignment function's decision and not made here.

The seconds are `tasks.PUT` and `tasks.WAY_OUT`.  What this adds is the TRIP: how far each stop is
from the one before, and how much is still on the cart.  Travel restarts at the mouth of every
aisle; the walk to and between aisles is inside the stop time.  A one-way aisle is walked to its far
end and the platform lowered; a two-way one charges nothing for walking back out.  Cart swaps are
priced apart (`tasks.SWAP`), and a pallet is one `tasks.PUT_PALLET`.
"""
from __future__ import annotations

from typing import Iterable, NamedTuple

from Optimization.simconfig.tasks import PUT, WAY_OUT, Values


class Stop(NamedTuple):
    """One pack off the cart and the bin it goes to.  `x`, `y` in inches from the aisle mouth."""
    aisle: int
    x: float
    y: float
    weight: float           # one item
    volume: float           # one item, cu in
    units: int = 1
    needed: bool = False    # True = this item had to be found; False = whatever was on top


class Trip(NamedTuple):
    seconds: float
    travel: float           # walking and lifting, with the way out of one-way aisles
    digging: float          # included in `seconds`; 0 for a naive put
    aisles: int             # aisle entries: coming back to an aisle counts again


def cart_trip(stops: Iterable[Stop], values: Values) -> Trip:
    """What one cart costs, its stops worked in the order given.

    Refused: a load larger than the cart, a stop past the end of a one-way aisle, and turning back
    in one.
    """
    stops, lane = list(stops), values.lane
    left = sum(s.volume * s.units for s in stops)
    if left > values['cart'] * (1 + 1e-9):
        raise ValueError(f'{left:g} cu in does not fit a cart of {values["cart"]:g}')
    seconds = travel = digging = 0.0
    aisles, here, x, y = 0, None, 0.0, 0.0

    def way_out() -> float:
        return values.seconds(WAY_OUT, walked=lane - x, lifted=y) if lane and aisles else 0.0

    for s in stops:
        if s.aisle != here:
            out = way_out()
            seconds, travel = seconds + out, travel + out
            aisles, here, x, y = aisles + 1, s.aisle, 0.0, 0.0
        if lane and not x <= s.x <= lane:
            raise ValueError(f'one-way aisle {s.aisle} of {lane:g} in: cannot go from {x:g} to {s.x:g}')
        left = max(0.0, left - s.volume * s.units)
        r = values.result(PUT, walked=abs(s.x - x), lifted=abs(s.y - y), y=s.y, w=s.weight,
                          vol=s.volume, q=s.units, others=left, needed=int(s.needed))
        seconds, travel = seconds + r['seconds'], travel + r['walk'] + r['lift']
        digging += r['stop'] * r['dug'] / (1 + r['dug'])
        x, y = s.x, s.y
    out = way_out()
    return Trip(seconds + out, travel + out, digging, aisles)
