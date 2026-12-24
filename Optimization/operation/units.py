"""units.py -- the site without bins: what is ordered, bought, delivered, packed and missed, day by day.

THE SITE'S OWN RULES on units alone.  Trailers, the dock, packing, who gets what, whose shelf fills an order and when to
buy are `receiving`, `packing` and `stock`, unchanged; only the shelves are replaced, by the packs of each item with no
place.  So it is a calculation and not a second set of rules.  Its days take about a tenth of the full site's; what is prepared
before the first is the same for both.

WHAT IT TAKES FOR GRANTED: every pack is put away the day it is ready, in a bin of its own, and so is picked from tomorrow.  That is the
one way bins and putters reach back to stock, and it fails when putters cannot keep up or bins run out.  Goods moved from
the store's shelves to fulfillment's are not covered, as the store's pickers must be done first: `store_keeps`
'point' is refused, and at 'level' nothing moves.

WHAT IT HANDS ON: `ready`, the packs of each day in the order they leave packing, on their pallet or cart; what each
channel's shelves are asked for (`asked`); how many bins of each kind the day needs (`bins`); and packing's hours, which are
complete.  A bin is needed from the day its pack is ready, and until the day after it is emptied.  ASSUMED: of an item's packs of one size
the older is emptied first, where the site goes by place; it matters only when they are of different kinds.

ORDERS ARE DRAWN, always the same for one seed: the orders, trailers and lots are those of the full site (`small.run`).
`several` runs many seeds, and chance is told from the spread between them.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Sequence

from Optimization.operation.handoffs import hand_over
from Optimization.operation.packing import Goods, Packing, packs_of
from Optimization.operation.stock import SiteStock, Stock
from Optimization.operation.strategy import TRAILERS, Strategy
from Optimization.simconfig.tasks import Hours
from Warehouse.inventory.inventory_common import binkey_of


class Packs:
    """A channel's shelves as each item's packs, for `stock.Stock`.  The smallest is emptied first."""

    def __init__(self):
        self.here: dict = defaultdict(int)              # units of each item
        self.asked: dict = defaultdict(int)             # units picked since the day opened
        self.kinds: Counter = Counter()                 # bins in use, by kind
        self._packs: dict = defaultdict(list)           # sku -> [[units, kind of bin], ...]

    def add(self, unit) -> None:
        kind, sku = binkey_of(unit), unit.order.sku
        self._packs[sku].append([unit.quantity, kind])
        self.here[sku] += unit.quantity
        self.kinds[kind] += 1

    def pickable(self, sku) -> int:
        return self.here.get(sku, 0)

    def take(self, sku, units: int) -> tuple:
        """Nothing to say of places; `(no picks, short)`."""
        got = left = min(units, self.pickable(sku))
        if got:
            self.here[sku] -= got
            self.asked[sku] += got
            packs = sorted(self._packs[sku], key=lambda p: p[0])            # equal ones stay in the order they came
            while left:
                n = min(left, packs[0][0])
                packs[0][0] -= n
                left -= n
                if not packs[0][0]:
                    self.kinds[packs.pop(0)[1]] -= 1
            self._packs[sku] = packs
        return [], units - got


class Units:
    """The site's day, department by department, as `day.Site` has it."""

    def __init__(self, prepared, strategy: Strategy, s: dict):
        if s['store_keeps'] != 'level':
            raise ValueError("goods moved between channels are not covered: store_keeps must be 'level'")
        p = prepared
        self.receiving, self.day_seconds, self.next_trailer = p.receiving, s['day_hours'] * 3600.0, TRAILERS[strategy.trailer]
        self.values = {**p.times, 'site': replace(p.times['store'], name='site')}
        self.shelves = {name: Packs() for name in p.levels}
        self.stock = SiteStock({name: Stock(p.items[name], p.levels[name], self.shelves[name]) for name in p.levels}, s['store_keeps'])
        goods: dict = defaultdict(dict)
        for name, orders in p.items.items():
            for sku, o in orders.items():
                goods[sku][name] = Goods(o, p.times[name])
        self.packing = Packing(goods, s['packers'], self.stock.share)
        for name, levels in p.levels.items():
            for sku, (_at, up_to) in levels.items():
                self.stock.open_with(name, sku, up_to)
                for u in packs_of(p.items[name][sku], up_to):
                    self.shelves[name].add(u)
        self.waiting: list = []                         # loads for tomorrow's shelves: put away today, or ready too late
        self.late: list = []
        self.day = 0

    def run_day(self, demand: dict) -> dict:
        self.day += 1
        hours, until, names = Hours(), self.day_seconds, list(self.shelves)
        self.packing.open_day()
        for load in self.waiting:
            for u in load.units:
                self.shelves[load.channel].add(u)
        self.waiting, self.late = self.late, []
        for shelf in self.shelves.values():
            shelf.asked.clear()
        landed = self.receiving.unload(self.day, until, lambda yard, off: self.next_trailer(yard, off, self))
        landed = hand_over('landed', landed, self.values['site'], hours)
        loads, _done = self.packing.work(landed, until, hours)
        ready = [x for name in names for x in hand_over('ready', [x for x in loads if x.channel == name], self.values[name], hours)]
        for load in ready:                              # no putter begins a load after the day's end
            (self.waiting if load.at < until else self.late).append(load)
        bins = {name: Counter({k: n for k, n in shelf.kinds.items() if n}) for name, shelf in self.shelves.items()}
        for load in (*self.waiting, *self.late):
            bins[load.channel].update(map(binkey_of, load.units))
        can_pick = {name: sum(shelf.here.values()) for name, shelf in self.shelves.items()}
        serving, from_store = self.stock.serve({name: day.units for name, day in demand.items()})
        bought = self.stock.reorder()
        self.receiving.send(bought, self.day)
        self._check()
        return {'hours': [[*k, h] for k, h in sorted(hours.by('dept', 'channel', 'action').items())],
                'lines': {c: sum(d.lines.values()) for c, d in demand.items()}, 'items_ordered': {c: len(d.lines) for c, d in demand.items()},
                'ordered': {c: serving[c].ordered for c in names}, 'missed': {c: serving[c].missed for c in names},
                'picked': {c: sum(self.shelves[c].asked.values()) for c in names}, 'from_store': from_store,
                'can_pick': can_pick, 'on_carts': {c: sum(self.packing.on_carts(c).values()) for c in names},
                'bought': [[r.sku, r.units] for r in bought], 'given': self.packing.given,
                'pallets_unloaded': len(landed), 'pallets_in_yard': self.receiving.pallets_in_yard, 'pallets_unpacked': len(self.packing.waiting),
                'bins': {c: [[*k, n] for k, n in sorted(bins[c].items())] for c in names},
                'asked': {c: sorted([sku, n] for sku, n in self.shelves[c].asked.items()) for c in names},
                'ready': [[x.channel, x.units[0].unit_category == 'pallet', x.at, [[u.order.sku, u.quantity] for u in x.units]] for x in ready]}

    def _check(self) -> None:
        """Every unit ever bought is on a trailer, unpacked, on a cart, on its way to a shelf, on one, or sold."""
        unpacked, landed, coming = self.receiving.units(), self.packing.unpacked(), defaultdict(int)
        for load in (*self.waiting, *self.late):
            for u in load.units:
                coming[load.channel, u.order.sku] += u.quantity
        for name, stock in self.stock.stocks.items():
            carts = self.packing.on_carts(name)
            for sku in stock.orders:
                held = carts.get(sku, 0) + coming.get((name, sku), 0) + self.shelves[name].pickable(sku) + stock.sold[sku]
                if held != stock.given[sku]:
                    raise AssertionError(f'day {self.day}, {name} item {sku}: given {stock.given[sku]} units, {held} accounted for')
        for sku in self.stock.sellers:
            if unpacked.get(sku, 0) + landed.get(sku, 0) != self.stock.coming(sku):
                raise AssertionError(f'day {self.day}, item {sku}: bought and not packed do not match')


def bins_needed(prepared, s: dict) -> dict:
    """`{channel: {kind of bin: the most needed on any of the earlier days}}`, begun with every item at its level.  The usual choice of
    trailer and no moves, whatever the run has: every strategy gets the same building."""
    site = Units(prepared._replace(receiving=prepared.receiving_before), Strategy(), {**s, 'store_keeps': 'level'})
    most = {name: Counter(shelf.kinds) for name, shelf in site.shelves.items()}
    for demand in prepared.before:
        for name, rows in site.run_day(demand)['bins'].items():
            for *kind, n in rows:
                most[name][tuple(kind)] = max(most[name][tuple(kind)], n)
    return most


def run(cut: dict, strategy: Strategy, s: dict, values: dict | None = None) -> dict:
    """Every day of the site `small.run` would run, without its bins: the same names for the same counts."""
    from Optimization.operation.small import prepare                    # which asks this module how many bins to build
    p = prepare(cut, s, values)
    site = Units(p, strategy, s)
    return {'settings': s, 'days': [site.run_day(demand) for demand in p.script],
            'levels': {name: [[sku, *rows[sku]] for sku in sorted(rows)] for name, rows in p.levels.items()}}


def _one(job: tuple) -> dict:
    cut, strategy, s, values = job
    return run(cut, strategy, s, values)


def several(cut: dict, strategy: Strategy, s: dict, seeds: Sequence[int], values: dict | None = None, workers: int = 4) -> list:
    """`run` for each of `seeds`, in their order."""
    with ProcessPoolExecutor(min(workers, len(seeds))) as pool:
        return list(pool.map(_one, [(cut, strategy, {**s, 'seed': seed}, values) for seed in seeds]))
