"""shelves.py -- one channel's bins: what is in them, and which are free.

A bin is FREE, HELD (chosen for a load still on its way) or FULL OF ONE ITEM.  Units in a bin can be
picked from the day after they are put there: `put_away` stores them, `open_day` makes them pickable.
A bin emptied by a pick can be chosen again from the next day.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from Optimization.simconfig.models.load import AisleBook
from Warehouse.inventory.inventory_common import binkey_of, tier_ranks_for
from Warehouse.picking.Workload_Builder import drain_sku


class Shelves:
    def __init__(self, aisles: Iterable, book: AisleBook):
        self.aisles = list(aisles)
        self.book = book
        self._free: dict = defaultdict(dict)        # bin key -> {aisle: {location: bin}}
        for a in self.aisles:
            for b in a.bins:
                self._add_free(b)
        self.n_bins = sum(len(a.bins) for a in self.aisles)
        self.held: dict = {}                        # location -> the unit on its way there
        self._stock: dict = defaultdict(dict)       # sku -> {location: bin}, pickable
        self._today: list = []                      # put away since the day opened
        self._emptied: list = []                    # bins emptied since the day opened

    def _add_free(self, b) -> None:
        self._free[binkey_of(b)].setdefault(b.location[0], {})[b.location] = b

    # ── free bins ────────────────────────────────────────────────────────────────────────────

    def free(self, unit) -> list:
        """The free bins that suit `unit` as `{aisle: bins}`, one a size, smallest size first."""
        return [{a: shelf.values() for a, shelf in self._free[key].items()} for key in self._suits(unit)]

    @staticmethod
    def _suits(unit) -> list:
        """The kinds of bin `unit` may have, smallest first."""
        handling, category, size, kind = binkey_of(unit)
        if kind == 'singleton':
            return [(handling, category, size, kind)]
        ranks, sizes = tier_ranks_for(kind)
        return [(handling, category, s, kind) for s in reversed(sizes) if ranks[s] >= ranks[size]]

    @property
    def n_free(self) -> int:
        """Bins with nothing in them or on its way, those emptied today included."""
        return len(self._emptied) + sum(len(shelf) for aisles in self._free.values() for shelf in aisles.values())

    def hold(self, unit, bin_) -> None:
        if binkey_of(bin_) not in self._suits(unit):
            raise ValueError(f'bin {bin_.location} does not suit item {unit.order.sku}')
        aisles = self._free[binkey_of(bin_)]
        del aisles[bin_.location[0]][bin_.location]
        if not aisles[bin_.location[0]]:
            del aisles[bin_.location[0]]
        self.held[bin_.location] = unit
        self.book.add(unit.order.sku, bin_.location[0], bin_.x_phys)

    # ── stock ────────────────────────────────────────────────────────────────────────────────

    def put_away(self, unit, bin_) -> None:
        if self.held.pop(bin_.location, None) is not unit:
            raise ValueError(f'bin {bin_.location} was not held for this unit')
        bin_.storage = unit
        self._today.append(bin_)

    def open_day(self) -> None:
        """What was put away yesterday can be picked, and what was emptied can be filled."""
        for b in self._emptied:
            self._add_free(b)
        self._emptied = []
        for b in self._today:
            self._stock[b.storage.order.sku][b.location] = b
        self._today = []

    def can_pick(self) -> int:
        """Units of every item that can be picked today."""
        return sum(map(self.pickable, self._stock))

    def pickable(self, sku) -> int:
        return sum(b.storage.quantity for b in self._stock.get(sku, {}).values())

    def take(self, sku, units: int) -> tuple:
        """`([(bin, units), ...], short)`: smallest quantity first, as the simulator drains."""
        out: dict = defaultdict(int)
        shelf = self._stock.get(sku, {})
        short = drain_sku((), shelf.values(), units, out)
        return list(out.items()), short

    def pick(self, bin_, units: int) -> None:
        unit = bin_.storage
        if units > unit.quantity:
            raise ValueError(f'bin {bin_.location} holds {unit.quantity}, asked for {units}')
        unit.quantity -= units
        if not unit.quantity:
            sku = unit.order.sku
            bin_.storage = None
            del self._stock[sku][bin_.location]
            self._emptied.append(bin_)
            self.book.remove(sku, bin_.location[0], bin_.x_phys)

    def units(self) -> dict:
        """`{sku: units}` stored or held, pickable or not."""
        out: dict = defaultdict(int)
        for shelf in self._stock.values():
            for b in shelf.values():
                out[b.storage.order.sku] += b.storage.quantity
        for b in self._today:
            out[b.storage.order.sku] += b.storage.quantity
        for u in self.held.values():
            out[u.order.sku] += u.quantity
        return out
