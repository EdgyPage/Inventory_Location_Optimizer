"""receiving.py -- trailers on the road, in the yard, and emptied at the dock.

Takes `Restock`s and returns `Landed` pallets.  Goods are loaded in the order they are bought, and a
trailer is emptied last in, first out: the crew cannot choose what comes off, only which trailer.
Today that is the first to arrive.  Unloading is not modelled and has no hours; the dock's pallets a
day is its only limit.  ASSUMED: they come off at that rate, evenly from the start of the day, for as
long as the yard has any.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, Sequence

from Inbound.trailer import Trailer, Trailer53
from Optimization.operation.handoffs import Landed, Restock


#: Pallets a day are added up in floats; a pallet this close to done is done.
_ROUNDING = 1e-9


class Receiving:
    """`lead_days(n)` is the transit of the n-th trailer sent, at least one day."""

    def __init__(self, *, dock_pallets: float, lead_days: Callable[[int], int]):
        self.dock_pallets, self.lead_days = dock_pallets, lead_days
        self.road: list = []            # (day due, number, trailer)
        self.yard: list = []            # trailers, first to arrive first
        self._sent = 0
        self._begun = 0.0               # how much of the next pallet is already off

    def send(self, bought: Sequence[Restock], day: int) -> None:
        """Load today's purchases onto as many trailers as they need."""
        trailer = None
        for row in bought:
            left = row.units
            while left:
                if trailer is None:
                    trailer = self._new_trailer(day)
                left -= trailer.load(row.sku, left, row.volume)
                if left:
                    trailer = None

    def _new_trailer(self, day: int) -> Trailer:
        trailer, lead = Trailer(Trailer53, self._sent), self.lead_days(self._sent)
        if lead < 1:
            raise ValueError(f'a trailer needs at least a day, got {lead!r}')
        self.road.append((day + lead, self._sent, trailer))
        self._sent += 1
        return trailer

    def unload(self, day: int, day_seconds: float) -> list:
        """The pallets landed today, each with the time it came off."""
        due = sorted((t for t in self.road if t[0] <= day), key=lambda t: t[:2])
        self.road = [t for t in self.road if t[0] > day]
        self.yard += [t[2] for t in due]
        begun, landed = self._begun, []
        while self.yard and len(landed) + 1 <= begun + self.dock_pallets + _ROUNDING:
            trailer = self.yard[0]
            pallet = trailer.pallets.pop()                          # last in, first out
            if not trailer.pallets:
                self.yard.pop(0)
            landed.append(Landed(tuple((sku, units) for sku, units, _volume in pallet.lots),
                                 at=day_seconds * min(1.0, (len(landed) + 1 - begun) / self.dock_pallets)))
        # A pallet part unloaded at the day's end is finished tomorrow.  An empty yard saves nothing up.
        self._begun = max(0.0, begun + self.dock_pallets - len(landed)) if self.yard else 0.0
        return landed

    @property
    def pallets_in_yard(self) -> int:
        return sum(len(t.pallets) for t in self.yard)

    def units(self) -> dict:
        """`{sku: units}` bought and not yet landed."""
        out: dict = defaultdict(int)
        for trailer in (*(t[2] for t in self.road), *self.yard):
            for sku, units, _volume in trailer.lots():
                out[sku] += units
        return out
