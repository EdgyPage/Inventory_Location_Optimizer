"""units.py -- the site without bins: what is ordered, bought, delivered, packed and missed, day by day.

THE SITE'S OWN RULES on units alone.  Trailers, the dock, packing, who gets what, whose shelf fills an order and when to
buy are `receiving`, `packing` and `stock`, unchanged; only the shelves are replaced, by the packs of each item with no
place.  So it is a calculation and not a second set of rules.  Without limits its days take about a tenth of the full site's; what is
prepared before the first is the same for both, and a rule for bins that is asked takes as long as it does there.

PUTTERS AND BINS reach back to stock in one way: goods put away later are picked later.  Left alone, every pack is put away the day
it is ready, in a bin of its own, and is picked from tomorrow.  Given `Limits`, a pack takes the smallest kind of bin that suits it and has
one free, or waits for one, and a load waits for a putter, by the rules of `putaway`.  Which bin it goes to and how long a load takes
are a rule's to say (`places`).  Goods moved from the store's shelves to fulfillment's are not covered, as the store's pickers must be done first: `store_keeps`
'point' is refused, and at 'level' nothing moves.

WHAT IT HANDS ON: `ready`, the packs of each day in the order they leave packing, on their pallet or cart; what each
channel's shelves are asked for (`asked`); how many bins of each kind the day needs (`bins`); and packing's hours, which are
complete.  A bin is needed from the day its pack is ready, and until the day after it is emptied.

OF AN ITEM'S PACKS WITH AS MANY UNITS the site empties the one in the lowest place first, and within limits so does this.  Without them no
place is known but the kind of bin, by which aisles are numbered.  ASSUMED then: the newer is lower; `newer=False` is the other way, and
the two show how much it matters.

ORDERS ARE DRAWN, always the same for one seed: the orders, trailers and lots are those of the full site (`small.run`).
`several` runs many seeds, and chance is told from the spread between them.
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import partial
from typing import Callable, NamedTuple, Sequence

import numpy as np

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import hand_over
from Optimization.operation.packing import Goods, Packing, packs_of
from Optimization.operation.places import Asked, Naive
from Optimization.operation.stock import SiteStock, Stock
from Optimization.operation.strategy import TRAILERS, Strategy
from Optimization.simconfig.tasks import Hours
from Warehouse.inventory.inventory_common import binkey_of


class Pack:
    """In a bin; without `Limits` only its kind is known, and the rest is 0."""
    __slots__ = ('sku', 'units', 'left', 'bin', 'day', 'picks')

    def __init__(self, sku, units: int, bin_: tuple, day: int):
        self.sku, self.units, self.left, self.day = sku, units, units, day              # the day it was put away
        self.bin = bin_                                 # (kind, aisle, which of its bins, bay by bay): the lower, the nearer
        self.picks: list = []                           # [[day, units], ...]


class Packs:
    """A channel's shelves as each item's packs, for `stock.Stock`.  The smallest is emptied first."""

    def __init__(self, newer: bool = True):
        self.newer = newer                              # of equal packs in one kind of bin, the newer is emptied first
        self.here: dict = defaultdict(int)              # units of each item
        self.asked: dict = defaultdict(int)             # units picked since the day opened
        self.kinds: Counter = Counter()                 # bins in use, by kind
        self.emptied: list = []                         # bins, since the day opened
        self.stops: list = []                           # `(bin, item, units)` of every pick since then
        self.every: list = []                           # each `Pack` there ever was, in the order they came
        self.day = 0
        self._packs: dict = defaultdict(list)           # sku -> its `Pack`s that hold something

    def add(self, unit, bin_: tuple, day: int) -> None:
        pack = Pack(unit.order.sku, unit.quantity, bin_, day)
        self._packs[pack.sku].append(pack)
        self.every.append(pack)
        self.here[pack.sku] += pack.units
        self.kinds[bin_[0]] += 1

    def pickable(self, sku) -> int:
        return self.here.get(sku, 0)

    def take(self, sku, units: int) -> tuple:
        """Nothing to say of places; `(no picks, short)`."""
        got = left = min(units, self.pickable(sku))
        if got:
            self.here[sku] -= got
            self.asked[sku] += got
            packs = sorted(self._packs[sku], key=lambda p: (p.left, *p.bin, -p.day if self.newer else p.day))
            while left:
                n = min(left, packs[0].left)
                self.stops.append((packs[0].bin, sku, n))
                packs[0].left -= n
                packs[0].picks.append([self.day, n])
                left -= n
                if not packs[0].left:
                    self.emptied.append(packs.pop(0).bin)
                    self.kinds[self.emptied[-1][0]] -= 1
            self._packs[sku] = packs
        return [], units - got


class Limits(NamedTuple):
    """What holds put-away back."""
    bins: dict              # {channel: {kind of bin: [how many each aisle has]}}
    putters: int            # in each channel
    places: Callable        # () -> which bin a pack goes to and how long a load takes (`places.Places`), new for each run


class Waiting(NamedTuple):
    """A load whose packs have a bin each, on its way."""
    at: float
    channel: str
    units: tuple
    bins: tuple
    trip: tuple             # which of them, in the order they are put away


class Units:
    """The site's day, department by department, as `day.Site` has it."""

    def __init__(self, prepared, strategy: Strategy, s: dict, limits: Limits | None = None, newer: bool = True):
        if s['store_keeps'] != 'level':
            raise ValueError("goods moved between channels are not covered: store_keeps must be 'level'")
        p = prepared
        self.receiving, self.day_seconds, self.next_trailer = p.receiving(), s['day_hours'] * 3600.0, TRAILERS[strategy.trailer]
        self.values = {**p.times, 'site': replace(p.times['store'], name='site')}
        self.shelves = {name: Packs(newer) for name in p.levels}
        self.stock = SiteStock({name: Stock(p.items[name], p.levels[name], self.shelves[name]) for name in p.levels}, s['store_keeps'])
        goods: dict = defaultdict(dict)
        for name, orders in p.items.items():
            for sku, o in orders.items():
                goods[sku][name] = Goods(o, p.times[name])
        self.packing = Packing(goods, s['packers'], self.stock.share)
        for name, levels in p.levels.items():
            for sku, (_at, up_to) in levels.items():
                self.stock.open_with(name, sku, up_to)
        self.limits, self.day, self.places = limits, 0, limits.places() if limits else None
        self.queue: list = []                           # `Waiting`, not put away
        self.put: list = []                             # `Waiting`, put away today
        self.no_bin: list = []                          # `Load`s, or what is left of one
        #: Free to be chosen, `{channel: {kind: [each aisle's bins, a mask]}}`; without limits there are always more.
        self.free = {name: {k: [np.ones(n, dtype=bool) for n in aisles] for k, aisles in kinds.items()} for name, kinds in limits.bins.items()} if limits else None
        self._open(p, s)

    def _open(self, p, s: dict) -> None:
        """Every item at its level, its packs in the order `day.Site.stock_up` puts them away."""
        rng = random.Random(f'{s["seed"]}/stock')
        for name, levels in p.levels.items():
            packs = [u for sku in sorted(levels) for u in packs_of(p.items[name][sku], levels[sku][1])]
            rng.shuffle(packs)
            loads = [x for u in packs for x in self.packing.stage([u], p.times[name])] + self.packing.send_part_carts()
            self._assign(loads, opening=True)
            if self.no_bin:
                raise ValueError(f'{name}: the warehouse cannot hold its own opening stock')
            for w in self.queue:
                for u, bin_ in zip(w.units, w.bins):
                    self.shelves[name].add(u, bin_, 0)
            self.queue = []

    def _assign(self, loads: Sequence, opening: bool = False) -> None:
        """A bin for every pack, of the smallest kind that suits it with one free, in the aisle and the order the rule says; taken at once."""
        for load in loads:
            bins, trip, left = (self.places.place(load.channel, load.units, self.free[load.channel], opening) if self.places else
                                ([(binkey_of(u), 0, 0) for u in load.units], range(len(load.units)), []))
            held = [i for i, b in enumerate(bins) if b is not None]
            if held:
                at = {i: n for n, i in enumerate(held)}
                self.queue.append(Waiting(load.at, load.channel, tuple(load.units[i] for i in held), tuple(bins[i] for i in held),
                                          tuple(at[i] for i in trip)))
            if left:
                self.no_bin.append(load._replace(units=tuple(load.units[i] for i in left)))

    def _put_away(self) -> dict:
        """The loads in the order they are ready, until the day ends; `{channel: loads left}`."""
        self.queue.sort(key=lambda w: w.at)             # equal times keep the order they were queued in
        crews = {name: Crew(self.limits.putters if self.limits else max(1, len(self.queue)), self.day_seconds) for name in self.shelves}
        left: list = []
        stuck = set()
        for w in self.queue:
            start = None if w.channel in stuck else crews[w.channel].start(w.at)
            if start is None:
                stuck.add(w.channel)
                left.append(w)
                continue
            crews[w.channel].book(start, self.seconds(w))
            self.put.append(w)
        self.queue = left
        return {name: sum(w.channel == name for w in left) for name in self.shelves}

    def seconds(self, w: Waiting) -> float:
        """A putter's, for a load; none without limits."""
        return self.places.load(w.channel, w.units, w.bins, w.trip) if self.places else 0.0

    def _shelve(self, day: int) -> None:
        for w in self.put:
            for u, bin_ in zip(w.units, w.bins):
                self.shelves[w.channel].add(u, bin_, day)
        self.put = []

    def run_day(self, demand: dict) -> dict:
        self.day += 1
        hours, until, names = Hours(), self.day_seconds, list(self.shelves)
        self.packing.open_day()
        self._shelve(self.day - 1)
        self.queue = [w._replace(at=0.0) for w in self.queue]
        for name, shelf in self.shelves.items():
            if self.free:
                for kind, aisle, n in shelf.emptied:
                    self.free[name][kind][aisle][n] = True
                self.places.release(name, shelf.emptied)
            shelf.asked.clear(), shelf.emptied.clear(), shelf.stops.clear()
            shelf.day = self.day
        again, self.no_bin = [x._replace(at=0.0) for x in self.no_bin], []
        self._assign(again)
        landed = self.receiving.unload(self.day, until, lambda yard, off: self.next_trailer(yard, off, self))
        landed = hand_over('landed', landed, self.values['site'], hours)
        loads, _done = self.packing.work(landed, until, hours)
        ready = [x for name in names for x in hand_over('ready', [x for x in loads if x.channel == name], self.values[name], hours)]
        self._assign(ready)
        bins = {name: Counter({k: n for k, n in shelf.kinds.items() if n}) for name, shelf in self.shelves.items()}
        for w in self.queue:
            bins[w.channel].update(b[0] for b in w.bins)
        can_pick = {name: sum(shelf.here.values()) for name, shelf in self.shelves.items()}
        serving, from_store = self.stock.serve({name: day.units for name, day in demand.items()})
        bought = self.stock.reorder()
        self.receiving.send(bought, self.day)
        loads_left = self._put_away()
        self._check()
        return {'hours': [[*k, h] for k, h in sorted(hours.by('dept', 'channel', 'action').items())],
                'lines': {c: sum(d.lines.values()) for c, d in demand.items()}, 'items_ordered': {c: len(d.lines) for c, d in demand.items()},
                'ordered': {c: serving[c].ordered for c in names}, 'missed': {c: serving[c].missed for c in names},
                'picked': {c: sum(self.shelves[c].asked.values()) for c in names}, 'from_store': from_store,
                'can_pick': can_pick, 'on_carts': {c: sum(self.packing.on_carts(c).values()) for c in names},
                'bought': [[r.sku, r.units] for r in bought], 'given': self.packing.given,
                'pallets_unloaded': len(landed), 'pallets_in_yard': self.receiving.pallets_in_yard, 'pallets_unpacked': len(self.packing.waiting),
                'loads_left': loads_left, 'no_bin': {c: sum(len(x.units) for x in self.no_bin if x.channel == c) for c in names},
                'bins': {c: [[*k, n] for k, n in sorted(bins[c].items())] for c in names},
                'asked': {c: sorted([sku, n] for sku, n in self.shelves[c].asked.items()) for c in names},
                'ready': [[x.channel, x.units[0].unit_category == 'pallet', x.at, [[u.order.sku, u.quantity] for u in x.units]] for x in ready]}

    def end(self) -> None:
        """What was put away on the last day is on the shelves, for whoever counts them."""
        self._shelve(self.day)

    def _check(self) -> None:
        """Every unit ever bought is on a trailer, unpacked, on a cart, on its way to a shelf, on one, or sold."""
        unpacked, landed, coming = self.receiving.units(), self.packing.unpacked(), defaultdict(int)
        for w in (*self.put, *self.queue, *self.no_bin):
            for u in w.units:
                coming[w.channel, u.order.sku] += u.quantity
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


def limits(prepared, strategy: Strategy, s: dict, need: dict | None = None) -> Limits:
    """The bins of the building `small.build` would build, its putters, and the strategy's rule for bins."""
    plan, need = prepared.plan, need or bins_needed(prepared, s)
    return Limits({name: {k: [len(plan.aisle(k)[0])] * plan.rack(k, n).aisles for k, n in kinds.items()} for name, kinds in need.items()},
                  s['putters'], partial(Naive, prepared, need) if strategy.bins == 'naive' else partial(Asked, prepared, need, strategy, s))


def run(cut: dict, strategy: Strategy, s: dict, values: dict | None = None, limited: bool = False, packs: bool = False) -> dict:
    """Every day of the site `small.run` would run, without its bins: the same names for the same counts.  `limited`: its putters and the
    number of its bins hold it back (`Limits`).  `packs`: also every pack, `[item, units, kind of bin, day put away, [[day, units picked]]]`."""
    from Optimization.operation.small import prepare                    # which asks this module how many bins to build
    p = prepare(cut, s, values)
    site = Units(p, strategy, s, limits(p, strategy, s) if limited else None)
    days = [site.run_day(demand) for demand in p.script]
    site.end()
    log = {'packs': {c: [[x.sku, x.units, list(x.bin[0]), x.day, x.picks] for x in shelf.every] for c, shelf in site.shelves.items()}} if packs else {}
    return {**log, 'settings': s, 'days': days,
            'levels': {name: [[sku, *rows[sku]] for sku in sorted(rows)] for name, rows in p.levels.items()}}


def _one(job: tuple) -> dict:
    return run(*job)


def several(cut: dict, strategy: Strategy, s: dict, seeds: Sequence[int], values: dict | None = None, workers: int = 4,
            limited: bool = False) -> list:
    """`run` for each of `seeds`, in their order."""
    with ProcessPoolExecutor(min(workers, len(seeds))) as pool:
        return list(pool.map(_one, [(cut, strategy, {**s, 'seed': seed}, values, limited) for seed in seeds]))
