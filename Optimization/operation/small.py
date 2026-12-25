"""small.py -- a small warehouse to run the whole operation on, built from a description's inputs
(`experiment`).  `python -m Optimization.operation` runs it.

Items of one store goods type, reached from one another by being often ordered together, are cut from a
generated catalogue; one type, so that carts fill as they do at full size.  Every item keeps its own size,
weight, and demand in each channel.  Lines a day are declared, for each item a channel sells.

THE STORE SELLS EVERY ITEM AND FULFILLMENT EVERY ONE THAT FITS ITS BINS, as the catalogue says
(`generate_inventory.sell_in_both_channels`).  `shared` 'none' is for comparison: the items that fit are then
sold by fulfillment alone, and the store sells the rest.

EACH RUN GETS THE SAME orders, lead times and opening stock packs, in the same order.  Only the
strategy differs.  THE BUILDING HAS THE BINS ITS STOCK SETTLES TO.  It opens with whole pallets and is then bought for in small lots, which take other
bins, and the most of each kind that are ever in use can come months later.  So the days before the run, those the usual rates are
counted over, are gone through without bins (`units.bins_needed`), and `headroom` is over the most of each kind they needed.

THE OPENING STOCK IS PLACED BY THE NAIVE PUT IN EVERY RUN, because
filling the building costs nothing here: a run that opened with its own layout would be paid for
work nobody did (`opening` 'own' does that, to see it).  A layout changes only as goods turn over, so
the report says how much was still picked from the opening stock.  The first days are left out.

What an assignment function knows of demand is each item's usual rate, counted over earlier days that
are not the ones it is run on, and which items are ordered together, on the scale of a day (`orders`).
"""
from __future__ import annotations

import dataclasses
import math
import os
import random
import time
from collections import Counter, defaultdict, deque
from functools import partial
from typing import Callable, Mapping, NamedTuple

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation.day import Channel, Site
from Optimization.operation.orders import Customers
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.operation.stock import PackLog
from Optimization.operation.stocking import Choice, Lot, Rack, choose
from Optimization.operation.strategy import BINS, PICKS, TRAILERS, Strategy
from Optimization.operation.units import bins_needed
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.coverage import line_floor, pipeline_qty, stock_levels
from Optimization.simconfig.models.load import AisleBook, Demand, Prices
from Optimization.simconfig.tasks import Input, channel_values
from Schema.profile_resolver import ProfileTree
from Warehouse.catalog.Affinity_Store import AffinityStore
from Warehouse.inventory.inventory_common import binkey_of
from Warehouse.layout.Aisle_Dimensions import (FF_TIER_HEIGHTS, FULFILLMENT_BIN_WIDTH, aisle_height_for,
                                               aisle_width_for)
from Warehouse.layout.Aisle_Storage import Aisle
from Warehouse.layout.Storage_Primitive import viable_storage_units
from Warehouse.picking.Pick import PickConfig

def _inputs(source: str, **rows) -> dict:
    return {name: Input(value, unit, source, note) for name, (value, unit, note) in rows.items()}


#: Every input of the building, its goods and its demand, apart from the task times and the random seed.
USUAL: dict = {
    **_inputs('declared',
              items=(500, 'items', 'all of one store goods type; those that fit a fulfillment bin are sold there too'),
              store_lines=(0.012, 'lines/item/day', 'for each item the store sells'),
              ful_lines=(0.7, 'lines/item/day', 'for each item fulfillment sells: many small lines, the units of before'),
              days=(40, 'days', 'days run'),
              warm=(10, 'days', 'first days left out of a summary; they do not change the run'),
              history_days=(400, 'days', 'earlier days the usual rates are counted over'),
              shared=('fits', '', "'fits': an item that fits a fulfillment bin is sold by both; 'none': by fulfillment alone"),
              opening=('naive', '', "who places the opening stock: 'naive', or the strategy's 'own' rule"),
              store_keeps=('level', '', "what a move leaves in the store: its 'level' or reorder 'point'"),
              stocks=('worth', '', "what fulfillment keeps of what both sell: 'worth', only what saves time there, or 'all'"),
              ful_space=(1.0, 'x', 'bins fulfillment may hold over what stocking all it sells would need'),
              coverage_days=(10.0, 'days', 'of usual demand an item is bought up to'),
              aisle_bays=(50, 'bays', 'length of every aisle, in pallet bays'),
              aisle_levels=(10, 'levels', 'height of a store aisle, in full-height pallets')),
    **_inputs('assumed',
              day_swing=(0.0, 'x', "spread of a day's average lines, for busy and quiet days; 0 is chance alone"),
              units_spread=(2.0, 'x', "variance of the units on a line over the catalogue's, before a line is made at least 1 unit; the average stays"),
              safety_days=(2.0, 'days', 'of usual demand held against a late trailer'),
              floor_lines=(2.0, 'lines', 'least an item is stocked for'),
              headroom=(1.25, 'x', 'bins built over the most of each kind in use at once in the earlier days, which begin full'),
              day_hours=(10.0, 'h', 'length of the working day'),
              packers=(2, 'workers', ''), putters=(2, 'workers', 'in each channel'),
              pickers=(3, 'workers', 'in each channel'),
              dock_load=(0.75, 'x', 'pallets arriving over what the dock can unload'),
              store_order_lines=(6.0, 'lines', 'in one store order, or what the day has left: 4.1 on average in a day of 6'),
              ful_order_lines=(2.0, 'lines', 'in one fulfillment order'),
              lead_days=((1, 1, 2), 'days', 'transit of a trailer, each equally likely'),
              shelf_days=(1.0, 'days', 'from landing to being pickable, as stock levels are planned'),
              unseen_orders=(0.5, 'orders', 'what an item never ordered in the earlier days counts as'),
              part_pallet=(0.5, 'pallets/day', "added to a day's goods when the dock is sized, for the last pallet"),
              ful_aisle_in=(72, 'in', 'height of a fulfillment aisle')),
}
#: `{input: (low, high)}` to try beside the usual value, as agreed with the user (`.scratch/whole-operation/issues/21-...`).  Assumed, all of them.
RANGES: dict = {
    'floor_lines': (1.5, 3.0),
    'units_spread': (1.0, 5.0),
    'lead_days': ((1,), (1, 2, 4)),
    'dock_load': (0.6, 0.95),
    'store_lines': (0.006, 0.024),
    'ful_lines': (0.35, 1.4),
    'coverage_days': (5.0, 20.0),
    'safety_days': (1.0, 4.0),
    'aisle_bays': (25, 75),
}


def _in_both(**times) -> dict:
    return {f'{channel}.{time}': value for channel in ('store', 'fulfillment') for time, value in times.items()}


#: `{what: (low, high)}` for the task times, agreed and assumed as `RANGES` is.  Each is a `change` that `experiment.describe` takes, made in
#: both channels at once.  A pace multiplies the time.  A cart has no high: it cannot be fuller than full.
TIME_RANGES: dict = {
    'walking': (_in_both(pace_walk=0.8), _in_both(pace_walk=1.3)),
    'stopping at a bin': (_in_both(pace_stop=0.8), _in_both(pace_stop=1.3)),
    'handling': (_in_both(pace_hands=0.8), _in_both(pace_hands=1.3)),
    'packing': (_in_both(pace_pack=0.8), _in_both(pace_pack=1.3)),
    'cart change': (_in_both(drop_s=10.0, collect_s=15.0), _in_both(drop_s=90.0, collect_s=120.0)),
    'aisles to a cart exchange point': (_in_both(swap_group=4.0), _in_both(swap_group=40.0)),
    'cart filled to 70%': ({'store.cart': 87_500.0, 'fulfillment.cart': 17_500.0},),
}
#: Off as a rule: the walk from one aisle to the next.  It comes on top of the stops, which hold some of it already, so hours with it on err
#: high.  To see whether charging it changes which rule wins.
WALK_BETWEEN_AISLES: dict = _in_both(between_aisles=1.0)
#: Every department a line of the summary can be about.
DEPARTMENTS = ('packing', 'put-away', 'picking', 'cart swaps', 'moves', 'handoffs')
#: The usual settings as plain values, with the seed every run also needs.
DEFAULTS = {**{name: i.value for name, i in USUAL.items()}, 'seed': 1}


def usual_values(s: dict = DEFAULTS) -> dict:
    """`{channel: Values}`, the task times as designed.  Every aisle is one-way."""
    cfg = PickConfig(**{k: v for k, v in store().items() if k != 'name'}, one_way=True)
    lane = float(aisle_width_for(s['aisle_bays']))
    return {'store': channel_values(cfg, 'store', lane=lane), 'fulfillment': channel_values(fulfillment_pick_config(), 'fulfillment', lane=lane)}


# ── the catalogue ────────────────────────────────────────────────────────────────────────────

def catalogue_files(profile: str) -> tuple:
    """`(items, links)`: the two databases of one generated profile, `<root>/<run>/<profile>`."""
    above, name = os.path.split(os.path.abspath(profile))
    root, run = os.path.split(above)
    tree = ProfileTree(root)
    return tuple(tree.path(what, run, profile=name) for what in ('inventory_db', 'affinity_db'))


def cut_catalogue(profile: str, items: int, shared: str = 'fits') -> dict:
    """`{'orders': {channel: [Order]}, 'lift': {channel: {(sku, sku): lift}}}`, plain and picklable."""
    from Warehouse.generation.generate_inventory import load_fulfillment_items, load_run_inventory
    path, links = catalogue_files(profile)
    inventory = load_run_inventory(path)
    there = load_fulfillment_items(path, inventory)
    if not there:
        raise ValueError(f'{profile}: this catalogue gives every item one channel; generate one that sells items in both')
    affinity = AffinityStore(links)
    types = defaultdict(dict)
    for o in inventory.orders:
        types[o.storage_handle_config][o.sku] = o
    goods = max(sorted(types), key=lambda k: len(types[k]))
    chosen = _linked(types[goods], affinity, items)
    if len(chosen) < items:
        raise ValueError(f'the catalogue has {len(chosen)} items of one goods type, not {items}')
    return sold(chosen, there, dict(affinity.load_for_skus({o.sku for o in chosen}, min_lift=1.0, max_lift=1e9)), shared)


def sold(items: list, there: dict, lift: dict, shared: str) -> dict:
    """The cut for `items` as the store sells them and `there`, `{sku: Order}`, as fulfillment does."""
    if shared not in ('fits', 'none'):
        raise ValueError(f'shared must be fits or none, got {shared!r}')
    orders = {'store': [o for o in items if shared == 'fits' or o.sku not in there],
              'fulfillment': [there[o.sku] for o in items if o.sku in there]}
    own = {name: {o.sku for o in os_} for name, os_ in orders.items()}
    return {'orders': orders, 'lift': {name: {(i, j): v for (i, j), v in lift.items() if i in skus and j in skus}
                                       for name, skus in own.items()}}


def _linked(items: dict, affinity, wanted: int) -> list:
    """`wanted` items reached from one another by their links, so a small cut keeps them."""
    at, links = affinity._sku_to_idx, affinity._matrix
    name = {i: sku for sku, i in at.items()}
    out: dict = {}
    for start in sorted(items):
        edge = deque([start])
        while edge and len(out) < wanted:
            sku = edge.popleft()
            if sku not in items or sku in out:
                continue
            out[sku] = items[sku]
            if sku in at:
                i = at[sku]
                edge.extend(sorted(name[int(j)] for j in links.indices[links.indptr[i]:links.indptr[i + 1]]))
        if len(out) >= wanted:
            break
    return [out[s] for s in sorted(out)]


# ── demand ───────────────────────────────────────────────────────────────────────────────────

def usual_rates(orders, history: list, unseen: float) -> dict:
    """What earlier days say of each item: its lines a day, the units on one, and how many days it is ordered."""
    lines, days = Counter(), Counter()
    for day in history:
        lines.update(day.lines)
        days.update(day.lines.keys())
    return {o.sku: Demand(max(lines[o.sku], unseen) / len(history), o.demand.line.mean(), max(days[o.sku], unseen) / len(history))
            for o in orders}


# ── the building ─────────────────────────────────────────────────────────────────────────────

def build_aisles(need: Mapping, headroom: float, bays: int, levels: int, ful_height: int) -> list:
    """Aisles for `need`, `{kind of bin: packs}`: a whole number for every kind, `headroom` times what they fill."""
    width, height = aisle_width_for(bays), aisle_height_for(levels)
    out = []
    for (handling, category, size, kind), n in sorted(need.items()):
        def aisle():
            if kind == 'fulfillment':
                return Aisle(size, handling, category, kind, width, ful_height,
                             FULFILLMENT_BIN_WIDTH, FF_TIER_HEIGHTS[size])
            return Aisle(size, handling, category, kind, width, height)
        first = aisle()
        out.append(first)
        out += [aisle() for _ in range(math.ceil(n * headroom / len(first.bins)) - 1)]
    return out


class _Plan:
    """How much of each item each channel keeps, given what fulfillment stocks."""

    def __init__(self, items: dict, known: dict, s: dict):
        self.items, self.known, self.s = items, known, s
        self.lead = s['shelf_days'] + sum(s['lead_days']) / len(s['lead_days'])
        self.building = s['headroom'], s['aisle_bays'], s['aisle_levels'], s['ful_aisle_in']
        self.shared = set(items['store']) & set(items['fulfillment'])
        self._racks: dict = {}

    def rate(self, name: str, sku) -> float:
        d = self.known[name][sku]
        return d.lines * d.units

    def level(self, name: str, sku, stocked) -> tuple:
        """`(reorder point, level)`.  Where fulfillment does not stock the item the store holds what the two
        would have held between them.  Planning for the two channels' orders as one would hold about a quarter
        less, and miss more."""
        s, rate = self.s, self.rate(name, sku)
        up_to, at = stock_levels(rate, self.lead, s['coverage_days'], s['safety_days'],
                                 line_floor(self.items[name][sku].demand.line, s['floor_lines']))
        up_to += pipeline_qty(rate, self.lead)
        if name == 'store' and sku in self.shared and sku not in stocked:
            more_at, more = self.level('fulfillment', sku, stocked)
            return at + more_at, up_to + more
        return at, up_to

    def lot(self, name: str, sku, stocked, orders_of: str | None = None) -> Lot:
        """What `name` keeps of an item, picked as the orders of `orders_of` (its own if left out) are.  It comes
        in lots of what is sold from its level down to its reorder point, and half a visit past it."""
        (at, up_to), o, by = self.level(name, sku, stocked), self.items[name][sku], orders_of or name
        visit = self.known[by][sku].visit
        packs = tuple(viable_storage_units(o, max(1, min(up_to, round(up_to - at + visit / 2)))))
        return Lot(o, packs, tuple(map(binkey_of, packs)), self.rate(by, sku), visit, len(self.stored(name, sku, stocked)))

    def stored(self, name: str, sku, stocked) -> list:
        """The packs of an item at its level."""
        return viable_storage_units(self.items[name][sku], self.level(name, sku, stocked)[1])

    def lots(self, name: str, stocked) -> dict:
        return {sku: self.lot(name, sku, stocked) for sku in self.items[name]
                if name == 'store' or sku in stocked or sku not in self.shared}

    def racks(self, lots) -> dict:
        """The aisles these lots would have, as many bins of each kind as their packs divide into."""
        need, out = defaultdict(float), {}
        for lot in lots:
            for kind in lot.kinds:
                need[kind] += lot.bins / len(lot.kinds)
        for kind, n in need.items():
            out[kind] = self.rack(kind, n)
        return out

    def aisle(self, kind: tuple) -> tuple:
        """The bins of one aisle of this kind, `((x, y), ...)`, bay by bay from the lowest up, and its length."""
        if kind not in self._racks:
            one = build_aisles({kind: 1}, 1.0, *self.building[1:])[0]
            self._racks[kind] = tuple(sorted((b.x_phys, b.y_phys) for b in one.bins)), float(one.aisle_width)
        return self._racks[kind]

    def rack(self, kind: tuple, need: float) -> Rack:
        """The aisles built for `need` packs of this kind at once: whole aisles, as `build_aisles` has them."""
        bins, length = self.aisle(kind)
        return Rack(math.ceil(need * self.s['headroom'] / len(bins)), length, tuple(sorted({y for _x, y in bins})))

    def stocking(self, times: dict) -> Choice:
        everything = frozenset(self.shared)
        if self.s['stocks'] not in ('worth', 'all'):
            raise ValueError(f"stocks must be worth or all, got {self.s['stocks']!r}")
        if self.s['stocks'] == 'all' or not everything:
            return Choice(everything, {})
        ful = {sku: self.lot('fulfillment', sku, everything) for sku in sorted(everything)}

        def store(stocked):
            """What it keeps, and fulfillment's orders for each item as they would be picked there."""
            return self.lots('store', stocked), {
                sku: self.lot('store', sku, stocked - {sku}, orders_of='fulfillment') for sku in sorted(everything)}
        return choose(ful, store, times, self.racks, self.s['ful_space'])


class Prepared(NamedTuple):
    """What is settled before there is a bin: `prepare`."""
    script: list            # `[{channel: orders.Day}]`, a day each
    before: list            # the same for the earlier days
    known: dict             # `{channel: {sku: Demand}}`, from the earlier days
    links: dict             # `{channel: day_lift}`
    items: dict             # `{channel: {sku: Order}}`
    times: dict             # `{channel: Values}`
    plan: _Plan
    choice: Choice
    levels: dict            # `{channel: {sku: (reorder point, level)}}`
    receiving: Callable         # () -> a dock and trailers as they are before the first day, new each time
    receiving_before: Callable  # the same for the earlier days


def prepare(cut: dict, s: dict, values: dict | None = None) -> Prepared:
    """The orders, what a rule knows of them, how much of what is kept where, and the dock and its trailers.  `s` holds
    every setting of `DEFAULTS`; `values` is `{channel: Values}`, the usual ones if left out.  A one-way channel's lane
    is the length of its aisles."""
    values = values or usual_values(s)
    if s['opening'] not in ('naive', 'own'):
        raise ValueError(f"opening must be naive or own, got {s['opening']!r}")
    #: What a pallet costs to pass on belongs to no channel, so both must say the same.
    for time_ in ('landed_s', 'landed_delay_s'):
        if len({v[time_] for v in values.values()}) > 1:
            raise ValueError(f'{time_} is for the whole site: give every channel the same')
    script, before = defaultdict(dict), defaultdict(dict)
    known, links = {}, {}
    for name, per_item, together in (('store', s['store_lines'], s['store_order_lines']),
                                     ('fulfillment', s['ful_lines'], s['ful_order_lines'])):
        orders = cut['orders'][name]
        lines = per_item * len(orders)
        customers, draw = Customers(orders, cut['lift'][name], s['units_spread']), dict(lines=lines, swing=s['day_swing'], order_lines=together)
        earlier = customers.days(f'{s["seed"]}/{name}/before', s['history_days'], **draw)
        known[name] = usual_rates(orders, earlier, s['unseen_orders'])
        for d, day in enumerate(earlier):
            before[d][name] = day
        links[name] = customers.day_lift(lines, together, s['day_swing'])
        for d, day in enumerate(customers.days(f'{s["seed"]}/{name}', s['days'], **draw)):
            script[d][name] = day
    times = {name: dataclasses.replace(v, lane=float(aisle_width_for(s['aisle_bays'])) if v.lane else 0.0)
             for name, v in values.items()}
    items = {name: {o.sku: o for o in orders} for name, orders in cut['orders'].items()}
    plan = _Plan(items, known, s)
    choice = plan.stocking(times)
    levels = {name: {sku: plan.level(name, sku, choice.stocked) for sku in plan.lots(name, choice.stocked)} for name in ('store', 'fulfillment')}
    volume = sum(d.lines * d.units * items[name][sku].volume() for name, rates in known.items() for sku, d in rates.items())
    from Inbound.trailer import POSITION_VOLUME
    pallets = volume / POSITION_VOLUME + s['part_pallet']

    def receiving(stream):
        leads, drawn = random.Random(f'{s["seed"]}/{stream}'), []

        def lead_days(n):
            while len(drawn) <= n:
                drawn.append(leads.choice(s['lead_days']))
            return drawn[n]
        return Receiving(dock_pallets=pallets / s['dock_load'], lead_days=lead_days)
    return Prepared([script[d] for d in range(s['days'])], [before[d] for d in range(s['history_days'])], known, links, items, times,
                    plan, choice, levels, partial(receiving, 'leads'), partial(receiving, 'leads/before'))


def channels_of(p: Prepared, need: Mapping, strategy: Strategy, s: dict) -> list:
    """Both channels with their aisles empty: bins for what is `need`ed at once, `{channel: {kind of bin: packs}}`."""
    Aisle.next_aisle_id = 1
    channels = []
    for name in ('store', 'fulfillment'):
        book = AisleBook(p.known[name], p.links[name])
        aisles = build_aisles(need[name], *p.plan.building)
        channels.append(Channel(name, p.items[name], p.levels[name], Shelves(aisles, book), Prices(p.times[name], book),
                                BINS[strategy.bins], s['putters'], s['pickers'], PICKS[strategy.picks]))
    return channels


def build(cut: dict, strategy: Strategy, s: dict, values: dict | None = None) -> tuple:
    """`(site, [{channel: orders.Day}])` for one strategy: what is `prepare`d, with aisles built for it."""
    p = prepare(cut, s, values)
    need = bins_needed(p, s)
    channels = channels_of(p, need, strategy, s)
    site = Site(channels, p.receiving(), packers=s['packers'], day_seconds=s['day_hours'] * 3600.0,
                next_trailer=TRAILERS[strategy.trailer], store_keeps=s['store_keeps'])
    #: What fulfillment sells and stocks, and for each shared item what a filled bin saves there, the bins it takes up
    #: and the bins filled a day.
    choice = p.choice
    site.stocking = {'rule': s['stocks'], 'sold': len(p.items['fulfillment']), 'stocked': len(channels[1].stock.levels),
                     'worth': [[sku, sku in choice.stocked, *choice.worth[sku]] for sku in sorted(choice.worth)]}
    site.bins_needed = {name: [[*kind, n] for kind, n in sorted(kinds.items())] for name, kinds in need.items()}
    return site, p.script


# ── running it ───────────────────────────────────────────────────────────────────────────────

def run(cut: dict, strategy: Strategy, s: dict, values: dict | None = None, packs: bool = False) -> dict:
    """One strategy through every day; plain numbers, one row a day.  With `packs`, also every pack from its bin to its last
    pick (`stock.PackLog`)."""
    t0 = time.perf_counter()
    site, script = build(cut, strategy, s, values)
    if packs:
        for c in site.channels:
            c.stock.log = PackLog()
    site.stock_up(random.Random(f'{s["seed"]}/stock'), BINS['naive'] if s['opening'] == 'naive' else None)
    filled = time.perf_counter() - t0
    rows, work = [], []
    for demand in script:
        d = site.run_day({c: day.units for c, day in demand.items()})
        work.append(d.hours.work())
        rows.append({'hours': [[*k, h] for k, h in sorted(d.hours.by('dept', 'channel', 'action').items())],
                     'lines': {c: sum(day.lines.values()) for c, day in demand.items()},
                     'items_ordered': {c: len(day.lines) for c, day in demand.items()},
                     'can_pick': d.can_pick, 'on_carts': d.on_carts, 'bought': d.bought, 'given': d.given,
                     'ordered': dict(d.ordered), 'missed': dict(d.missed), 'loads_put': dict(d.loads_put),
                     'picked': dict(d.picked), 'from_store': d.from_store, 'moved': d.moved,
                     'picked_from_opening': dict(d.picked_from_opening),
                     'loads_left': d.loads_left, 'aisles_picked': dict(d.aisles_picked),
                     'busiest_aisle_h': {k: v / 3600 for k, v in d.busiest_aisle_s.items()},
                     'free_share': d.free_share, 'no_bin': d.no_bin,
                     'finish_h': {k: v / 3600 for k, v in d.finish_s.items()},
                     'pallets_unpacked': d.pallets_unpacked, 'pallets_unloaded': d.pallets_unloaded,
                     'pallets_in_yard': d.pallets_in_yard})
    times = {v.name: v.plain() for v in (*(c.values for c in site.channels), site.values)}
    log = {'packs': {c.name: c.stock.log.rows for c in site.channels}} if packs else {}
    return {**log, 'strategy': dataclasses.asdict(strategy), 'settings': s, 'days': rows, 'work': work, 'times': times,
            'fill_seconds': filled,
            'levels': {c.name: [[sku, *c.stock.levels[sku]] for sku in sorted(c.stock.levels)] for c in site.channels},
            'aisles': {c.name: len(c.shelves.aisles) for c in site.channels},
            'bins': {c.name: c.shelves.n_bins for c in site.channels}, 'bins_needed': site.bins_needed,
            'items': {c.name: len(c.orders) for c in site.channels}, 'shared_items': len(site.stock.shared),
            'stocking': site.stocking,
            'run_seconds': time.perf_counter() - t0}


def _share(part: float, whole: float) -> float | None:
    """In per cent, or None where there is nothing to take a share of."""
    return 100.0 * part / whole if whole else None


def _cell(value: float | None) -> str:
    return f' {"-" if value is None else format(value, ".2f"):>9}'


def summary(result: dict) -> dict:
    """`{(channel, dept): hours a day}` after the warm days, with misses as a share of units.  A share of nothing
    is None."""
    rows = result['days'][result['settings']['warm']:]
    out: dict = defaultdict(float)
    for r in rows:
        for dept, channel, _action, h in r['hours']:
            out[channel, dept] += h / len(rows)
    for c in ('store', 'fulfillment'):
        out[c, 'missed %'] = _share(sum(r['missed'].get(c, 0) for r in rows), sum(r['ordered'].get(c, 0) for r in rows))
        out[c, '% from opening'] = _share(sum(r['picked_from_opening'].get(c, 0) for r in rows),
                                          sum(r['picked'].get(c, 0) for r in rows))
        out[c, 'aisles picked'] = sum(r['aisles_picked'].get(c, 0) for r in rows) / len(rows)
    from_store = sum(r['from_store'] for r in rows)         # of all units picked for fulfillment's orders
    out['fulfillment', '% from store'] = _share(
        from_store, from_store + sum(r['picked'].get('fulfillment', 0) for r in rows))
    if 'stocking' in result:                                # saved before 2026-12-24 without it
        out['fulfillment', 'items stocked'] = result['stocking']['stocked']
    return dict(out)


def table(results: list) -> str:
    """One column for each assignment function; the runs must differ in nothing else."""
    if len({(r['strategy']['trailer'], r['strategy']['picks']) for r in results}) > 1:
        raise ValueError('these runs differ in more than their bins')
    sums = {r['strategy']['bins']: summary(r) for r in results}
    rules = list(sums)
    lines = [f'{"":28}' + ''.join(f' {r:>9}' for r in rules)]
    for c in ('store', 'fulfillment'):
        for what in DEPARTMENTS:
            if what in ('moves', 'handoffs') and not any(sums[r].get((c, what)) for r in rules):
                continue
            lines.append(f'{c + " " + what + " h/day":28}' + ''.join(
                _cell(sums[r].get((c, what), 0.0)) for r in rules))
        for what in ('aisles picked', 'missed %', '% from opening'):
            lines.append(f'{c + " " + what:28}' + ''.join(_cell(sums[r][c, what]) for r in rules))
    lines.append(f'{"fulfillment % from store":28}' + ''.join(
        _cell(sums[r]['fulfillment', '% from store']) for r in rules))
    if any(('fulfillment', 'items stocked') in sums[r] for r in rules):
        lines.append(f'{"fulfillment items stocked":28}' + ''.join(
            f' {sums[r].get(("fulfillment", "items stocked"), "-"):>9}' for r in rules))
    if any(sums[r].get(('site', 'handoffs')) for r in rules):
        lines.append(f'{"site handoffs h/day":28}' + ''.join(
            _cell(sums[r].get(('site', 'handoffs'), 0.0)) for r in rules))
    lines.append(f'{"total h/day":28}' + ''.join(
        _cell(sum(h for (_c, d), h in sums[r].items() if d in DEPARTMENTS)) for r in rules))
    return '\n'.join(lines)
