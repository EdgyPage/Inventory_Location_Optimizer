"""stock.py -- one channel's goods on the shelves, what is owed, and what to buy.

Takes `Shelved` packs and a day's order lines; returns the `Take`s for the pickers and the
`Restock`s to buy.  It has no labour of its own.

DEBTS ARE FILLED BEFORE NEW ORDERS, and a unit is missed once, on the day it is first ordered.  An
item is bought back up to its level when what it has or has coming, less what it owes, falls to its
reorder point.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Mapping, NamedTuple, Sequence

from Optimization.operation.handoffs import Restock, Shelved, Take
from Optimization.operation.shelves import Shelves


class Served(NamedTuple):
    takes: list             # of `Take`
    ordered: int            # units newly ordered
    missed: int             # units of those that were not there
    from_opening: int       # units taken from what the building opened with


class Stock:
    def __init__(self, orders: Mapping, levels: Mapping, shelves: Shelves):
        self.orders, self.levels, self.shelves = orders, levels, shelves
        self.owed: dict = defaultdict(int)
        self.bought: dict = defaultdict(int)        # every unit ever, the opening stock included
        self.sold: dict = defaultdict(int)
        self.opening: set = set()                   # bins still holding what the building opened with

    def open_day(self) -> None:
        self.shelves.open_day()

    def receive(self, rows: Sequence[Shelved], *, opening: bool = False) -> None:
        for row in rows:
            self.shelves.put_away(row.unit, row.bin)
            if opening:
                self.opening.add(row.bin.location)

    def serve(self, lines: Mapping) -> Served:
        """The day's order lines `{sku: units}` and every debt, met from what can be picked."""
        takes, ordered, missed, from_opening = [], 0, 0, 0
        for sku in sorted({*lines, *(s for s, n in self.owed.items() if n)}):
            new = lines.get(sku, 0)
            asked = new + self.owed[sku]
            taken, short = self.shelves.take(sku, asked)
            ordered += new
            missed += min(new, short)                               # debts are filled first
            self.owed[sku] = short
            self.sold[sku] += asked - short
            for b, n in taken:
                takes.append(Take(self.orders[sku], b, n))
                self.shelves.pick(b, n)
                if b.location in self.opening:
                    from_opening += n
                    if b.storage is None:
                        self.opening.discard(b.location)
        return Served(takes, ordered, missed, from_opening)

    def reorder(self) -> list:
        """What to buy tonight."""
        out = []
        for sku, (at, up_to) in sorted(self.levels.items()):
            position = self.bought[sku] - self.sold[sku] - self.owed[sku]
            if position <= at:
                self.bought[sku] += up_to - position
                out.append(Restock(sku, up_to - position, self.orders[sku].volume()))
        return out
