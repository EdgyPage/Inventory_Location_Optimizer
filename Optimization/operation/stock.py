"""stock.py -- goods on the shelves, what is owed, what to buy, and who gets what both channels sell.

`Stock` is one channel's: it takes `Shelved` packs and a day's order lines and returns the `Take`s for
its pickers.  DEBTS ARE FILLED BEFORE NEW ORDERS, and a unit is missed once, on the day it is first
ordered.  It has no labour of its own.

`SiteStock` sees every channel's, and settles four things for an item that both sell.

    who gets it    `top_off`: fulfillment is filled to its level first and the store takes the rest, even
                   past its own level, since its shelves double as storage.  Settled when a packer begins
                   the pallet.
    whose shelf    WHAT FULFILLMENT'S SHELF CANNOT FILL, THE STORE'S DOES, THE SAME DAY, orders and debts
                   alike.  The store's own orders and debts come first.  The store's pickers do it, at
                   the store's times, in the same visit as the store's own pick.
    when to buy    GOODS ARE BOUGHT FOR THE SITE when the store falls to its reorder point, or both
                   together to the sum of theirs.  So fulfillment running low buys nothing while the
                   store has enough above its own point to cover it.  What is bought fills the store to
                   its level, and fulfillment to its own less what the store has to spare.  It does not
                   work the other way: the store cannot sell from fulfillment's shelves, so what
                   fulfillment has above its level (a debt its new goods were for, and the store's
                   shelf paid first) is not counted for the store.  Goods coming count as they would be
                   shared out tonight.

    what moves     When fulfillment falls to its reorder point, counting what is coming to it, goods go from
                   the store's shelves to fulfillment's, up to fulfillment's level.  A UNIT IS ALWAYS IN
                   ONE PLACE: only what is left once the day's orders have their goods can move, and what
                   moves is fulfillment's from the moment it leaves the store's shelf.  `store_keeps` is
                   what stays on the store's shelf at least, ready to pick: its `level` or its reorder
                   `point`.  AT `point` A MOVE DOWN TO IT MAKES THE SITE BUY THAT NIGHT, since that is when
                   the store is restocked; with few units between point and level nearly every move does.
                   AT `level` NOTHING IS EVER SPARE in the ordinary run of things: a lot fills
                   fulfillment first, so the store never stands above its level.

FULFILLMENT NEED NOT STOCK WHAT IT SELLS (`stocking`).  A shared item with no level there is never given to it and
never moved to it; the store's shelves fill all of its orders, and what fulfillment owes counts as wanted from
the store when it is time to buy.

An item only one channel sells is bought at that channel's own reorder point.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Mapping, NamedTuple, Sequence

from Optimization.operation.handoffs import Restock, Shelved, Take
from Optimization.operation.shelves import Shelves

#: The channel whose shelves are filled first, and whose orders another's shelves can fill.
FIRST = 'fulfillment'


class Served(NamedTuple):
    takes: list             # of `Take`, all from this channel's shelves
    ordered: int            # units newly ordered from this channel
    missed: int             # units of those not filled today
    from_opening: int       # units taken from what the building opened with


class PackLog:
    """Every pack put in one channel's bins, followed to its last unit.  A row is `[item, units, aisle, x, y, day put away
    (0 if the building opened with it), [[day, units picked], ...], [[day, units moved to the other channel], ...]]`."""

    def __init__(self):
        self.rows: list = []
        self._in: dict = {}                             # location -> the row of the pack in it

    def put(self, unit, b, day: int) -> None:
        row = [unit.order.sku, unit.quantity, b.location[0], b.x_phys, b.y_phys, day, [], []]
        self.rows.append(row)
        self._in[b.location] = row

    def take(self, b, units: int, day: int, moved: bool) -> None:
        self._in[b.location][7 if moved else 6].append([day, units])


class Stock:
    def __init__(self, orders: Mapping, levels: Mapping, shelves: Shelves):
        self.orders, self.levels, self.shelves = orders, levels, shelves
        self.owed: dict = defaultdict(int)
        #: Every unit it was given to sell, the opening stock included.  One the store picks for
        #: fulfillment's order passes from the store's count to fulfillment's as it is picked.
        self.given: dict = defaultdict(int)
        self.sold: dict = defaultdict(int)
        self.opening: set = set()                   # bins still holding what the building opened with
        self.day = 0
        self.log: PackLog | None = None             # given one, it follows every pack

    def open_day(self) -> None:
        self.day += 1
        self.shelves.open_day()

    def stands_at(self, sku) -> int:
        """Units given to it and not sold, on a cart, on their way to a bin or in one, less what it owes."""
        return self.given[sku] - self.sold[sku] - self.owed[sku]

    def receive(self, rows: Sequence[Shelved], *, opening: bool = False) -> None:
        for row in rows:
            self.shelves.put_away(row.unit, row.bin)
            if self.log is not None:
                self.log.put(row.unit, row.bin, 0 if opening else self.day)
            if opening:
                self.opening.add(row.bin.location)

    def serve(self, lines: Mapping, *, elsewhere: Mapping | None = None, others: Mapping | None = None) -> Served:
        """The day's order lines `{sku: units}` and every debt, met from what can be picked.
        `elsewhere`: units of them another channel's shelves fill.  `others`: units picked here for
        another channel's orders, on top of its own."""
        elsewhere, others = elsewhere or {}, others or {}
        takes, ordered, missed, from_opening = [], 0, 0, 0
        for sku in sorted({*lines, *others, *(s for s, n in self.owed.items() if n)}):
            new, away, extra = lines.get(sku, 0), elsewhere.get(sku, 0), others.get(sku, 0)
            asked = new + self.owed[sku]
            taken, short = self.shelves.take(sku, asked - away + extra)
            if extra and short:
                raise ValueError(f'item {sku}: {extra} units promised to another channel are not there')
            ordered += new
            missed += min(new, short)                               # debts are filled first
            self.owed[sku] = short
            self.sold[sku] += asked - short
            self.given[sku] += away - extra                         # it changes hands as it is picked
            for b, n in taken:
                takes.append(Take(self.orders[sku], b, n))
                from_opening += n * self._pick(b, n)
        return Served(takes, ordered, missed, from_opening)

    def _pick(self, b, units: int, moved: bool = False) -> bool:
        """Take `units` out of bin `b`; whether it held opening stock."""
        if self.log is not None:
            self.log.take(b, units, self.day, moved)
        self.shelves.pick(b, units)
        opened = b.location in self.opening
        if opened and b.storage is None:
            self.opening.discard(b.location)
        return opened

    def take_out(self, sku, units: int) -> list:
        """`Take`s of goods leaving for another channel's shelves."""
        taken, short = self.shelves.take(sku, units)
        if short:
            raise ValueError(f'item {sku}: {units} units to move, and {short} of them are not there')
        for b, n in taken:
            self._pick(b, n, moved=True)
        self.given[sku] -= units
        return [Take(self.orders[sku], b, n) for b, n in taken]


def top_off(units: int, gaps: Sequence[int]) -> list:
    """`units` over channels in order: each up to its gap, and the last takes the rest."""
    out = []
    for gap in gaps[:-1]:
        out.append(min(units, max(0, gap)))
        units -= out[-1]
    return out + [units]


class SiteStock:
    """`stocks` is `{channel: Stock}`; an item is sold by every channel that has an order for it."""

    def __init__(self, stocks: Mapping[str, Stock], store_keeps: str = 'level'):
        if store_keeps not in ('level', 'point'):
            raise ValueError(f'the store keeps its level or its point, got {store_keeps!r}')
        self.stocks, self.store_keeps = dict(stocks), store_keeps
        self.bought: dict = defaultdict(int)        # every unit ever, the opening stock included
        self.sellers: dict = defaultdict(list)      # sku -> its channels, the one filled first in front
        for name in sorted(self.stocks, key=lambda n: n != FIRST):
            for sku in self.stocks[name].orders:
                self.sellers[sku].append(name)
        self.shared = sorted(sku for sku, names in self.sellers.items() if len(names) > 1)
        for sku in self.shared:
            names = self.sellers[sku]
            if names[0] != FIRST or len(names) != 2:
                raise ValueError(f'item {sku}: only {FIRST} and one other channel can share an item')
            if sku not in self.stocks[names[1]].levels:
                raise ValueError(f'item {sku}: a shared item needs a level in {names[1]}, whether or not {FIRST} stocks it')
            a, b = (self.stocks[n].orders[sku] for n in names)
            if (sorted((a.length, a.width, a.height)), a.weight) != (sorted((b.length, b.width, b.height)), b.weight):
                raise ValueError(f'item {sku}: one item has one size and weight, whoever sells it')

    # ── who gets it ──────────────────────────────────────────────────────────────────────────

    def _keepers(self, sku) -> list:
        """Its sellers that stock it, the one filled first in front."""
        names = self.sellers[sku]
        return names if len(names) == 1 or sku in self.stocks[names[0]].levels else names[1:]

    def _split(self, sku, units: int) -> dict:
        names = self._keepers(sku)
        if len(names) == 1:
            return {names[0]: units}
        gaps = [self.stocks[n].levels[sku][1] - self.stocks[n].stands_at(sku) for n in names]
        return dict(zip(names, top_off(units, gaps)))

    def share(self, sku, units: int) -> dict:
        """`{channel: units}` for a lot on a pallet now begun.  Those units are the channel's from here on."""
        out = self._split(sku, units)
        for name, n in out.items():
            self.stocks[name].given[sku] += n
        return out

    def open_with(self, name: str, sku, units: int) -> None:
        self.bought[sku] += units
        self.stocks[name].given[sku] += units

    # ── whose shelf ──────────────────────────────────────────────────────────────────────────

    def _from_store(self, demand: Mapping) -> dict:
        """`{sku: units}` of fulfillment's orders and debts that the store's shelves fill today."""
        out = {}
        for sku in self.shared:
            ours, theirs = (self.stocks[n] for n in self.sellers[sku])
            new, own = (demand.get(n, {}).get(sku, 0) for n in self.sellers[sku])
            wanted = ours.owed[sku] + new - ours.shelves.pickable(sku)
            if wanted > 0:
                spare = theirs.shelves.pickable(sku) - theirs.owed[sku] - own
                if spare > 0:
                    out[sku] = min(wanted, spare)
        return out

    def serve(self, demand: Mapping) -> tuple:
        """`({channel: Served}, units of fulfillment's orders picked in the store)` for one day's
        `demand[channel] = {sku: units}`."""
        moved = self._from_store(demand)
        out = {}
        for name, stock in self.stocks.items():
            part = {'elsewhere' if name == FIRST else 'others':
                    {sku: n for sku, n in moved.items() if name in self.sellers[sku]}}
            out[name] = stock.serve(demand.get(name, {}), **part)
        return out, sum(moved.values())

    # ── what moves ───────────────────────────────────────────────────────────────────────────

    def to_move(self) -> list:
        """`[(sku, units)]` wanted on fulfillment's shelves and spare on the store's, the emptiest first."""
        out = []
        for sku in self.shared:
            ours, theirs = (self.stocks[n] for n in self.sellers[sku])
            if sku not in ours.levels:
                continue
            point, level = ours.levels[sku]
            has = ours.stands_at(sku) + self._split(sku, self.coming(sku))[FIRST]
            if has <= point:
                keep = theirs.levels[sku][1 if self.store_keeps == 'level' else 0]
                units = min(level - has, theirs.shelves.pickable(sku) - theirs.owed[sku] - keep)
                if units > 0:
                    out.append((has / level, sku, units))
        return [(sku, units) for _full, sku, units in sorted(out)]

    def move(self, units: Mapping) -> list:
        """Take `{sku: units}` off the store's shelves for fulfillment, whose they are from now on."""
        takes = []
        for sku, n in units.items():
            ours, theirs = (self.stocks[name] for name in self.sellers[sku])
            takes += theirs.take_out(sku, n)
            ours.given[sku] += n
        return takes

    # ── when to buy ──────────────────────────────────────────────────────────────────────────

    def coming(self, sku) -> int:
        """Bought and in no channel's hands: on a trailer, or landed and not packed."""
        return self.bought[sku] - sum(self.stocks[n].given[sku] for n in self.sellers[sku])

    def reorder(self) -> list:
        """What to buy tonight."""
        out, seen = [], set()
        for stock in self.stocks.values():
            for sku in sorted(set(stock.levels) - seen):
                seen.add(sku)
                names = self._keepers(sku)
                coming = self._split(sku, self.coming(sku))
                at = [self.stocks[n].stands_at(sku) + coming[n] for n in names]
                at[-1] -= sum(self.stocks[n].owed[sku] for n in self.sellers[sku] if n not in names)
                points, levels = zip(*(self.stocks[n].levels[sku] for n in names))
                # The last is the store for a shared item, and the only channel otherwise.
                if at[-1] <= points[-1] or sum(at) <= sum(points):
                    spare = max(0, at[-1] - levels[-1])
                    units = max(0, levels[-1] - at[-1]) + sum(
                        max(0, up_to - has - spare) for up_to, has in zip(levels[:-1], at[:-1]))
                    if units:
                        self.bought[sku] += units
                        out.append(Restock(sku, units, stock.orders[sku].volume()))
        return out
