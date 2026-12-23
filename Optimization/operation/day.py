"""day.py -- the order of a day, and nothing else.

`Site` carries each department's list to the next, always in this order:

    1  yesterday's put-aways become pickable; goods still without a bin are tried again
    2  receiving   trailers due today arrive; pallets are unloaded up to the dock's limit
    3  packing     each pallet's goods packed; pallets and full carts become loads
    4  put-away    each load's bins chosen and held, then loads put away until the day ends
    5  stock       the day's orders and debts met from what was on the shelf when the day began
    6  picking     what stock gave them, aisle by aisle
    7  stock       what to buy; receiving sends it

A department sees only what it is handed.  Every second goes to one `tasks.Hours` when the work is
done, and nothing here is a cost: the number of putters says only what gets done today.  The day ends
by counting every item's units across the departments against what was ever bought.

NOT HERE YET: items both channels sell (each item belongs to one channel), so no channel choice at
packing and no moves between channels.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Sequence

from Optimization.operation.handoffs import Shelved, hand_over
from Optimization.operation.packing import Packing, packs_of
from Optimization.operation.picking import Picking
from Optimization.operation.putaway import PutAway
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.operation.stock import Stock
from Optimization.simconfig.models.load import Prices
from Optimization.simconfig.tasks import Hours


class Channel:
    """One channel's departments.  `choose(units, channel)` is its assignment function."""

    def __init__(self, name: str, orders: dict, levels: dict, shelves: Shelves, prices: Prices,
                 choose: Callable, putters: int):
        self.name, self.orders, self.shelves, self.prices = name, orders, shelves, prices
        self.values = prices.values
        self.packing = Packing(orders, self.values)
        self.put_away = PutAway(lambda units: choose(units, self), self.values, putters)
        self.stock = Stock(orders, levels, shelves)
        self.picking = Picking(self.values, float(shelves.aisles[0].aisle_width))

    def units(self) -> dict:
        """`{sku: units}` in this channel's hands, on a shelf or not."""
        out: dict = defaultdict(int)
        for part in (self.packing.units(), self.put_away.units(), self.shelves.units()):
            for sku, n in part.items():
                out[sku] += n
        return out


@dataclass
class Day:
    """What one day came to.  Counts are units unless they say otherwise."""
    ordered: dict = field(default_factory=dict)
    missed: dict = field(default_factory=dict)              # short on the day first ordered
    picked: dict = field(default_factory=dict)
    picked_from_opening: dict = field(default_factory=dict)
    loads_put: dict = field(default_factory=dict)
    loads_left: dict = field(default_factory=dict)
    aisles_picked: dict = field(default_factory=dict)
    busiest_aisle_s: dict = field(default_factory=dict)
    free_share: dict = field(default_factory=dict)
    no_bin: dict = field(default_factory=dict)              # packs
    pallets_unloaded: int = 0
    pallets_in_yard: int = 0
    hours: Hours = field(default_factory=Hours)


class Site:
    def __init__(self, channels: Sequence[Channel], receiving: Receiving, *, day_seconds: float):
        self.channels, self.receiving, self.day_seconds = list(channels), receiving, day_seconds
        self.by_sku = {sku: c for c in self.channels for sku in c.orders}
        if len(self.by_sku) < sum(len(c.orders) for c in self.channels):
            raise ValueError('an item belongs to one channel')
        #: What a pallet costs to pass on belongs to no channel.
        self.values = replace(self.channels[0].values, name='site')
        self.day = 0

    def stock_up(self, rng, choose: Callable | None = None) -> None:
        """Fill the shelves to every item's level, in a random order and at no charge, through
        `choose` (by default each channel's own assignment function)."""
        for c in self.channels:
            daily = c.put_away.choose
            if choose is not None:
                c.put_away.choose = lambda units, c=c: choose(units, c)
            packs = [u for sku, (_at, up_to) in sorted(c.stock.levels.items())
                     for u in packs_of(c.orders[sku], up_to)]
            rng.shuffle(packs)
            for u in packs:
                c.stock.bought[u.order.sku] += u.quantity
                c.put_away.assign(c.packing.stage([u]))
            c.put_away.assign(c.packing.send_part_carts())
            if c.put_away.no_bin:
                raise ValueError(f'{c.name}: the warehouse cannot hold its own opening stock')
            c.stock.receive([Shelved(p.unit, p.bin) for puts in c.put_away.queue for p in puts],
                            opening=True)
            c.put_away.queue, c.put_away.choose = [], daily

    def run_day(self, demand: dict) -> Day:
        """`demand[channel name] = {sku: units}`, the day's order lines."""
        self.day += 1
        out = Day()
        hours = out.hours
        for c in self.channels:
            c.stock.open_day()
            c.put_away.retry()

        landed = hand_over('landed', self.receiving.unload(self.day), self.values, hours)
        out.pallets_unloaded, out.pallets_in_yard = len(landed), self.receiving.pallets_in_yard

        for pallet in landed:
            for sku, units in pallet.lots:
                c = self.by_sku[sku]
                c.put_away.assign(hand_over('ready', c.packing.pack([(sku, units)], hours), c.values, hours))

        for c in self.channels:
            shelved, out.loads_put[c.name] = c.put_away.work(self.day_seconds, hours)
            c.stock.receive(hand_over('shelved', shelved, c.values, hours))
            out.loads_left[c.name] = len(c.put_away.queue)

        for c in self.channels:
            served = c.stock.serve(demand.get(c.name, {}))
            picked = c.picking.work(hand_over('picked', served.takes, c.values, hours), hours)
            out.ordered[c.name], out.missed[c.name] = served.ordered, served.missed
            out.picked[c.name] = sum(t.units for t in served.takes)
            out.picked_from_opening[c.name] = served.from_opening
            out.aisles_picked[c.name], out.busiest_aisle_s[c.name] = picked
            out.free_share[c.name] = c.shelves.n_free / c.shelves.n_bins
            out.no_bin[c.name] = sum(len(load.units) for load in c.put_away.no_bin)

        self.receiving.send([row for c in self.channels for row in c.stock.reorder()], self.day)
        self._check_balance()
        return out

    def _check_balance(self) -> None:
        """Every unit ever bought is on a trailer, in a department's hands, or sold."""
        coming = self.receiving.units()
        for c in self.channels:
            here = c.units()
            for sku in c.orders:
                held = coming.get(sku, 0) + here.get(sku, 0) + c.stock.sold[sku]
                if held != c.stock.bought[sku]:
                    raise AssertionError(f'day {self.day}, item {sku}: {c.stock.bought[sku]} units '
                                         f'bought, {held} accounted for')
