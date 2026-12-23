"""put.py -- what one cart of small goods costs to put away, stop by stop.

The starting point every chosen location is measured against is the NAIVE PUT
(`Warehouse/placement/naive.py`): goods go wherever is easiest, and the putter DIGS only for what
fits the aisle at hand.  A chosen location can mean more digging and more walking, and has to earn
that back in picking.  This module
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
    digging: float          # included in `seconds`
    aisles: int             # aisle entries: coming back to an aisle counts again


def stops_of(puts: Iterable) -> list:
    """The `Stop`s of a load's chosen bins (`Warehouse.placement.naive.Put`, or anything with its
    fields).  Refused if a unit has no bin: it is still on the cart, so the trip is not over."""
    out = []
    for p in puts:
        if p.bin is None:
            raise ValueError(f'item {p.unit.order.sku} has no bin, so this load cannot be priced')
        o = p.unit.order
        out.append(Stop(p.bin.location[0], p.bin.x_phys, p.bin.y_phys, o.weight, o.volume(),
                        p.unit.quantity, p.needed))
    return out


def trip_events(stops: Iterable[Stop], values: Values) -> list:
    """One cart as `(task, event)` pairs, its stops worked in the order given: what
    `tasks.Hours.charge` takes.

    A stop behind the putter in a one-way aisle means coming round: the aisle is walked out and
    entered again.  Refused: a load larger than the cart, and a stop past the end of the aisle.
    """
    stops, lane = list(stops), values.lane
    left = sum(s.volume * s.units for s in stops)
    if left > values['cart'] * (1 + 1e-9):
        raise ValueError(f'{left:g} cu in does not fit a cart of {values["cart"]:g}')
    events: list = []
    here, x, y = None, 0.0, 0.0

    def way_out() -> None:
        if lane and here is not None:
            events.append((WAY_OUT, dict(walked=lane - x, lifted=y)))

    for s in stops:
        if s.aisle != here or (lane and s.x < x):       # a new aisle, or round again in this one
            way_out()
            here, x, y = s.aisle, 0.0, 0.0
        if lane and s.x > lane:
            raise ValueError(f'aisle {s.aisle} is {lane:g} in long; there is no bin at {s.x:g}')
        left = max(0.0, left - s.volume * s.units)
        events.append((PUT, dict(walked=abs(s.x - x), lifted=abs(s.y - y), y=s.y, w=s.weight,
                                 vol=s.volume, q=s.units, others=left, needed=int(s.needed))))
        x, y = s.x, s.y
    way_out()
    return events


def cart_trip(stops: Iterable[Stop], values: Values) -> Trip:
    """What one cart costs (`trip_events`, added up)."""
    stops = list(stops)
    seconds = travel = digging = 0.0
    for task, event in trip_events(stops, values):
        r = values.result(task, **event)
        seconds, travel = seconds + r['seconds'], travel + r['walk'] + r['lift']
        if task is PUT:
            digging += r['digging']
    aisles = sum(1 for a, b in zip([None, *stops], stops)
                 if a is None or a.aisle != b.aisle or (values.lane and b.x < a.x))
    return Trip(seconds, travel, digging, aisles)
