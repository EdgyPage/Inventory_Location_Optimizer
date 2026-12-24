"""small.py -- a small warehouse to run the whole operation on, built from a description's inputs
(`experiment`).  `python -m Optimization.operation` runs it.

One goods type of the store (so carts fill, as they do at full size) and a set of fulfillment items
that are often ordered together are cut from a generated catalogue.  Every item keeps its own size,
weight and line quantity.  Lines a day are declared, for each of a channel's own items.

SIZE DECIDES WHAT BOTH CHANNELS SELL: every item that fits a fulfillment bin (`shared` 'none' for no such
items).  The catalogue gives an item one channel and one demand, so its demand in the other is ASSUMED:
a rank there drawn to go with its own rank as closely as `shared_popularity` says, and how often the
other channel's own item of that rank is ordered.  Units on a line stay the item's own.  Each channel keeps
its lines a day, now spread over more items.
Items often ordered together in one channel are taken to be so in the other.

EACH RUN GETS THE SAME orders, lead times and opening stock packs, in the same order.  Only the
strategy differs.  THE OPENING STOCK IS PLACED BY THE NAIVE PUT IN EVERY RUN, because
filling the building costs nothing here: a run that opened with its own layout would be paid for
work nobody did (`opening` 'own' does that, to see it).  A layout changes only as goods turn over, so
the report says how much was still picked from the opening stock.  The first days are left out.

What an assignment function knows of demand is each item's usual rate, counted over earlier days that
are not the ones it is run on, and which items are ordered together.
"""
from __future__ import annotations

import dataclasses
import math
import os
import random
import time
from collections import Counter, defaultdict, deque
from statistics import NormalDist

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation.day import Channel, Site
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.operation.strategy import BINS, PICKS, TRAILERS, Strategy
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.coverage import line_floor, pipeline_qty, stock_levels
from Optimization.simconfig.models.load import AisleBook, Demand, Prices
from Optimization.simconfig.tasks import Input, channel_values
from Warehouse.catalog.Affinity_Store import AffinityStore
from Warehouse.catalog.Inventory_Builder import Inventory
from Warehouse.catalog.Order import Order
from Warehouse.inventory.inventory_common import binkey_of
from Warehouse.kernel.regime import FULFILLMENT, regime_of
from Warehouse.layout.Aisle_Dimensions import (FF_TIER_HEIGHTS, FULFILLMENT_BIN_WIDTH, aisle_height_for,
                                               aisle_width_for)
from Warehouse.layout.Aisle_Storage import Aisle
from Warehouse.layout.Storage_Primitive import viable_storage_units
from Warehouse.picking.Pick import PickConfig
from Warehouse.picking.Workload_Builder import Batch, BatchConfig

def _inputs(source: str, **rows) -> dict:
    return {name: Input(value, unit, source, note) for name, (value, unit, note) in rows.items()}


#: Every input of the building, its goods and its demand, apart from the task times and the random seed.
USUAL: dict = {
    **_inputs('declared',
              store_items=(300, 'items', "the store's own, all of one goods type"),
              ful_items=(300, 'items', "fulfillment's own, linked by being ordered together"),
              store_lines=(0.02, 'lines/item/day', "for each of the store's own items"),
              ful_lines=(0.126, 'lines/item/day', "for each of fulfillment's own items"),
              days=(40, 'days', 'days run'),
              warm=(10, 'days', 'first days left out of a summary; they do not change the run'),
              history_days=(400, 'days', 'earlier days the usual rates are counted over'),
              shared=('fits', '', "'fits': an item that fits a fulfillment bin is sold by both; 'none'"),
              opening=('naive', '', "who places the opening stock: 'naive', or the strategy's 'own' rule"),
              store_keeps=('level', '', "what a move leaves in the store: its 'level' or reorder 'point'"),
              coverage_days=(10.0, 'days', 'of usual demand an item is bought up to'),
              aisle_bays=(50, 'bays', 'length of every aisle, in pallet bays'),
              aisle_levels=(10, 'levels', 'height of a store aisle, in full-height pallets')),
    **_inputs('assumed',
              lines_cv=(0.1, 'x', "spread of a day's lines about their mean"),
              safety_days=(2.0, 'days', 'of usual demand held against a late trailer'),
              floor_lines=(2.0, 'lines', 'least an item is stocked for'),
              headroom=(1.25, 'x', 'bins built over bins the opening stock fills'),
              day_hours=(10.0, 'h', 'length of the working day'),
              packers=(2, 'workers', ''), putters=(2, 'workers', 'in each channel'),
              pickers=(3, 'workers', 'in each channel'),
              dock_load=(0.75, 'x', 'pallets arriving over what the dock can unload'),
              shared_popularity=(0.7, 'x', 'how closely an item ranks alike in both channels, 0 to 1'),
              shared_draw=(1, '', "which random draw gives shared items their demand in the other channel; the "
                                  "seeds do not change it"),
              lead_days=((1, 1, 2), 'days', 'transit of a trailer, each equally likely'),
              shelf_days=(1.0, 'days', 'from landing to being pickable, as stock levels are planned'),
              unseen_orders=(0.5, 'orders', 'what an item never ordered in the earlier days counts as'),
              part_pallet=(0.5, 'pallets/day', "added to a day's goods when the dock is sized, for the last pallet"),
              ful_aisle_in=(72, 'in', 'height of a fulfillment aisle')),
}
#: The usual settings as plain values, with the seed every run also needs.
DEFAULTS = {**{name: i.value for name, i in USUAL.items()}, 'seed': 1}


def usual_values(s: dict = DEFAULTS) -> dict:
    """`{channel: Values}`, the task times as designed."""
    cfg = PickConfig(**{k: v for k, v in store().items() if k != 'name'})
    return {'store': channel_values(cfg, 'store'),
            'fulfillment': channel_values(fulfillment_pick_config(), 'fulfillment',
                                          lane=float(aisle_width_for(s['aisle_bays'])))}


# ── the catalogue ────────────────────────────────────────────────────────────────────────────

def cut_catalogue(profile: str, store_items: int, ful_items: int) -> dict:
    """`{'orders': {channel: [Order]}, 'lift': {channel: {(sku, sku): lift}}}`, plain and picklable."""
    from Warehouse.generation.generate_inventory import load_run_inventory
    orders = load_run_inventory(os.path.join(profile, 'inventory', 'inventory.db')).orders
    affinity = AffinityStore(os.path.join(profile, 'affinity', 'affinity.db'))
    ful = {o.sku: o for o in orders if regime_of(o) == FULFILLMENT}
    types = defaultdict(list)
    for o in orders:
        if o.sku not in ful:
            types[o.storage_handle_config.handling, o.storage_handle_config.category].append(o)
    goods = max(sorted(types), key=lambda k: len(types[k]))
    chosen = {'store': types[goods][:store_items], 'fulfillment': _linked(ful, affinity, ful_items)}
    for name, wanted in (('store', store_items), ('fulfillment', ful_items)):
        if len(chosen[name]) < wanted:
            raise ValueError(f'the catalogue has {len(chosen[name])} {name} items of one kind, not {wanted}')
    return {'orders': chosen,
            'lift': {n: dict(affinity.load_for_skus({o.sku for o in os_}, min_lift=1.0, max_lift=1e9))
                     for n, os_ in chosen.items()}}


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


def share_items(cut: dict, how: str, popularity: float, draw: int = 1) -> dict:
    """`cut` with every item that fits both channels sold by both; the same for every run of a cut."""
    if how not in ('fits', 'none') or not 0.0 <= popularity <= 1.0:
        raise ValueError(f'shared must be fits or none, and its popularity 0 to 1, got {how!r}, {popularity!r}')
    if how == 'none':
        return cut
    own, normal, rng = cut['orders'], NormalDist(), random.Random(f'shared items/{draw}')
    store_type = own['store'][0].storage_handle_config
    orders = {}
    for name, other, kind in (('store', 'fulfillment', store_type), ('fulfillment', 'store', (FULFILLMENT,) * 2)):
        there = sorted(o.demand.relative_frequency for o in own[name])
        theirs = sorted(own[other], key=lambda o: (o.demand.relative_frequency, o.sku))
        new = []
        for rank, o in enumerate(theirs):
            z = popularity * normal.inv_cdf((rank + 0.5) / len(theirs)) + math.sqrt(1 - popularity ** 2) * rng.gauss(0, 1)
            twin = Order.build(o.sku, *kind, o.length, o.width, o.height, o.weight,
                               there[min(len(there) - 1, int(normal.cdf(z) * len(there)))],
                               o.demand.quantity_rate, line=o.demand.line)
            if viable_storage_units(twin, 1):
                new.append(twin)
        orders[name] = own[name] + sorted(new, key=lambda o: o.sku)
    lift = {**cut['lift']['store'], **cut['lift']['fulfillment']}
    sold = {name: {o.sku for o in os_} for name, os_ in orders.items()}
    return {'orders': orders, 'lift': {name: {(i, j): v for (i, j), v in lift.items() if i in skus and j in skus}
                                       for name, skus in sold.items()}}


# ── demand ───────────────────────────────────────────────────────────────────────────────────

def order_days(orders, lift, lines: float, cv: float, seed: int, days: int) -> list:
    """`[{sku: units}]`, drawn by the simulator's own sampler, each day from its own stream."""
    n = len(orders)
    cfg = BatchConfig(inventory_size=n, mean_fraction=lines / n, std_fraction=cv * lines / n, sampler='v3')
    stock = Inventory(orders)
    return [Batch(cfg, stock, affinity=lift or None, rng=random.Random(f'{seed}/{d}')).items
            for d in range(days)]


def usual_rates(orders, history: list, unseen: float) -> dict:
    seen = Counter(s for day in history for s in day)
    return {o.sku: Demand(max(seen[o.sku], unseen) / len(history), o.demand.line.mean()) for o in orders}


# ── the building ─────────────────────────────────────────────────────────────────────────────

def build_aisles(packs: list, headroom: float, bays: int, levels: int, ful_height: int) -> list:
    """Aisles for these packs, a whole number for every bin size, `headroom` times what they fill."""
    need = Counter(binkey_of(u) for u in packs)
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


def build(cut: dict, strategy: Strategy, s: dict, values: dict | None = None) -> tuple:
    """`(site, [demand of each day])` for one strategy.  `s` holds every setting of `DEFAULTS`; `values` is
    `{channel: Values}`, the usual ones if left out.  A one-way channel's lane is the length of its aisles."""
    Aisle.next_aisle_id = 1
    values = values or usual_values(s)
    channels, script, volume = [], defaultdict(dict), 0.0
    own = {name: len(orders) for name, orders in cut['orders'].items()}
    cut = share_items(cut, s['shared'], s['shared_popularity'], s['shared_draw'])
    lead = s['shelf_days'] + sum(s['lead_days']) / len(s['lead_days'])
    for name, per_item in (('store', s['store_lines']), ('fulfillment', s['ful_lines'])):
        orders, lift = cut['orders'][name], cut['lift'][name]
        lines = per_item * own[name]
        draw = dict(orders=orders, lift=lift, lines=lines, cv=s['lines_cv'])
        demand = usual_rates(orders, order_days(**draw, seed=f'{s["seed"]}/{name}/before', days=s['history_days']),
                             s['unseen_orders'])
        for d, day in enumerate(order_days(**draw, seed=f'{s["seed"]}/{name}', days=s['days'])):
            script[d][name] = day
        levels = {}
        for o in orders:
            rate = demand[o.sku].lines * demand[o.sku].units
            up_to, at = stock_levels(rate, lead, s['coverage_days'], s['safety_days'],
                                     line_floor(o.demand.line, s['floor_lines']))
            levels[o.sku] = at, up_to + pipeline_qty(rate, lead)
            volume += rate * o.volume()
        aisles = build_aisles([u for o in orders for u in viable_storage_units(o, levels[o.sku][1])],
                              s['headroom'], s['aisle_bays'], s['aisle_levels'], s['ful_aisle_in'])
        times = dataclasses.replace(values[name], lane=float(aisles[0].aisle_width) if values[name].lane else 0.0)
        both = {**lift, **{(j, i): v for (i, j), v in lift.items()}}
        book = AisleBook(demand, lambda a, b, both=both: both.get((a, b), 1.0))
        channels.append(Channel(name, {o.sku: o for o in orders}, levels, Shelves(aisles, book),
                                Prices(times, book), BINS[strategy.bins], s['putters'], s['pickers'],
                                PICKS[strategy.picks]))
    leads = random.Random(f'{s["seed"]}/leads')
    drawn: list = []

    def lead_days(n):
        while len(drawn) <= n:
            drawn.append(leads.choice(s['lead_days']))
        return drawn[n]
    from Inbound.trailer import POSITION_VOLUME
    pallets = volume / POSITION_VOLUME + s['part_pallet']
    site = Site(channels, Receiving(dock_pallets=pallets / s['dock_load'], lead_days=lead_days),
                packers=s['packers'], day_seconds=s['day_hours'] * 3600.0,
                next_trailer=TRAILERS[strategy.trailer], store_keeps=s['store_keeps'])
    return site, [script[d] for d in range(s['days'])]


# ── running it ───────────────────────────────────────────────────────────────────────────────

def run(cut: dict, strategy: Strategy, s: dict, values: dict | None = None) -> dict:
    """One strategy through every day; plain numbers, one row a day."""
    t0 = time.perf_counter()
    site, script = build(cut, strategy, s, values)
    if s['opening'] not in ('naive', 'own'):
        raise ValueError(f"opening must be naive or own, got {s['opening']!r}")
    site.stock_up(random.Random(f'{s["seed"]}/stock'), BINS['naive'] if s['opening'] == 'naive' else None)
    filled = time.perf_counter() - t0
    rows, work = [], []
    for demand in script:
        d = site.run_day(demand)
        work.append(d.hours.work())
        rows.append({'hours': [[*k, h] for k, h in sorted(d.hours.by('dept', 'channel', 'action').items())],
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
    return {'strategy': dataclasses.asdict(strategy), 'settings': s, 'days': rows, 'work': work, 'times': times,
            'fill_seconds': filled,
            'aisles': {c.name: len(c.shelves.aisles) for c in site.channels},
            'bins': {c.name: c.shelves.n_bins for c in site.channels},
            'items': {c.name: len(c.orders) for c in site.channels}, 'shared_items': len(site.stock.shared),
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
    return dict(out)


def table(results: list) -> str:
    """One column for each assignment function; the runs must differ in nothing else."""
    if len({(r['strategy']['trailer'], r['strategy']['picks']) for r in results}) > 1:
        raise ValueError('these runs differ in more than their bins')
    sums = {r['strategy']['bins']: summary(r) for r in results}
    rules = list(sums)
    lines = [f'{"":28}' + ''.join(f' {r:>9}' for r in rules)]
    for c in ('store', 'fulfillment'):
        for what in ('packing', 'put-away', 'picking', 'cart swaps', 'moves', 'handoffs'):
            if what in ('moves', 'handoffs') and not any(sums[r].get((c, what)) for r in rules):
                continue
            lines.append(f'{c + " " + what + " h/day":28}' + ''.join(
                _cell(sums[r].get((c, what), 0.0)) for r in rules))
        for what in ('aisles picked', 'missed %', '% from opening'):
            lines.append(f'{c + " " + what:28}' + ''.join(_cell(sums[r][c, what]) for r in rules))
    lines.append(f'{"fulfillment % from store":28}' + ''.join(
        _cell(sums[r]['fulfillment', '% from store']) for r in rules))
    if any(sums[r].get(('site', 'handoffs')) for r in rules):
        lines.append(f'{"site handoffs h/day":28}' + ''.join(
            _cell(sums[r].get(('site', 'handoffs'), 0.0)) for r in rules))
    lines.append(f'{"total h/day":28}' + ''.join(
        _cell(sum(h for (_c, d), h in sums[r].items() if d != 'aisles picked' and '%' not in d)) for r in rules))
    return '\n'.join(lines)
