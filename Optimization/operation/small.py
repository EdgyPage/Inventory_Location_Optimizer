"""small.py -- a small warehouse to run the whole operation on, and the comparison it is for.

    python -m Optimization.operation.small --profile <folder with inventory/ and affinity/>

One goods type of the store (so carts fill, as they do at full size) and a set of fulfillment items
that are often ordered together are cut from a generated catalogue.  Every item keeps its own size,
weight, line quantity and share of demand; lines a day an item are declared.

EACH RUN GETS THE SAME orders, trailers, lead times and opening stock packs, in the same order.  Only
the assignment function differs.  THE OPENING STOCK IS PLACED BY THE NAIVE PUT IN EVERY RUN, because
filling the building costs nothing here: a run that opened with its own layout would be paid for
work nobody did (`--opening own` does that, to see it).  A layout changes only as goods turn over, so
the report says how much was still picked from the opening stock.  The first days are left out.

What an assignment function knows of demand is each item's usual rate, counted over earlier days that
are not the ones it is run on, and which items are ordered together.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor

if __package__ in (None, ''):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation.day import Channel, Site
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.coverage import line_floor, pipeline_qty, stock_levels
from Optimization.simconfig.models.load import AisleBook, Demand, Prices
from Optimization.simconfig.tasks import channel_values
from Warehouse.catalog.Affinity_Store import AffinityStore
from Warehouse.catalog.Inventory_Builder import Inventory
from Warehouse.inventory.inventory_common import binkey_of
from Warehouse.kernel.regime import FULFILLMENT, regime_of
from Warehouse.layout.Aisle_Dimensions import (FF_TIER_HEIGHTS, FULFILLMENT_AISLE_HEIGHT,
                                               FULFILLMENT_BIN_WIDTH, aisle_height_for,
                                               aisle_width_for)
from Warehouse.layout.Aisle_Storage import Aisle
from Warehouse.layout.Storage_Primitive import viable_storage_units
from Warehouse.picking.Pick import PickConfig
from Warehouse.picking.Workload_Builder import Batch, BatchConfig
from Warehouse.placement.least_labour import least_labour
from Warehouse.placement.naive import naive_put

RULES = ('naive', 'least', 'share')
"""`least` and `share` both take the lowest putter plus picker seconds.  They differ in who pays for
opening an aisle: the pack that would be alone in it, or every line in it evenly (`models.load`)."""
#: Every number here is assumed or settled in `.scratch/whole-operation`, and can be set by a flag.
DEFAULTS = dict(store_items=300, ful_items=300, store_lines=0.02, ful_lines=0.126, days=40,
                warm=10, seed=1, lines_cv=0.1, coverage_days=10.0, safety_days=2.0, floor_lines=2.0,
                headroom=1.25, day_hours=10.0, packers=2, putters=2, pickers=3,
                dock_load=0.75, opening='naive')
#: Transit of a trailer in whole days; its mean, with the day to reach the shelf, is near today's 1.77.
LEAD_DAYS = (1, 1, 2)
HISTORY_DAYS = 400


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


# ── demand ───────────────────────────────────────────────────────────────────────────────────

def order_days(orders, lift, lines: float, cv: float, seed: int, days: int) -> list:
    """`[{sku: units}]`, drawn by the simulator's own sampler, each day from its own stream."""
    n = len(orders)
    cfg = BatchConfig(inventory_size=n, mean_fraction=lines / n, std_fraction=cv * lines / n, sampler='v3')
    stock = Inventory(orders)
    return [Batch(cfg, stock, affinity=lift or None, rng=random.Random(f'{seed}/{d}')).items
            for d in range(days)]


def usual_rates(orders, history: list) -> dict:
    seen = Counter(s for day in history for s in day)
    return {o.sku: Demand(max(seen[o.sku], 0.5) / len(history), o.demand.line.mean()) for o in orders}


# ── the building ─────────────────────────────────────────────────────────────────────────────

def build_aisles(packs: list, headroom: float) -> list:
    """Aisles for these packs, a whole number for every bin size, `headroom` times what they fill."""
    need = Counter(binkey_of(u) for u in packs)
    width, height = aisle_width_for(50), aisle_height_for(10)
    out = []
    for (handling, category, size, kind), n in sorted(need.items()):
        def aisle():
            if kind == 'fulfillment':
                return Aisle(size, handling, category, kind, width, FULFILLMENT_AISLE_HEIGHT,
                             FULFILLMENT_BIN_WIDTH, FF_TIER_HEIGHTS[size])
            return Aisle(size, handling, category, kind, width, height)
        first = aisle()
        out.append(first)
        out += [aisle() for _ in range(math.ceil(n * headroom / len(first.bins)) - 1)]
    return out


def chooser(rule: str):
    """`choose(load, channel)` for `Channel`."""
    if rule not in RULES:
        raise ValueError(f'rule must be one of {RULES}, got {rule!r}')

    def choose(load, c):
        shelves, p, one_way = c.shelves, c.prices, bool(c.values.lane)
        if rule == 'naive':
            return naive_put(load, shelves.free, shelves.hold, p.reach, one_way=one_way)
        return least_labour(load, shelves.free, shelves.hold, p.reach, p.picking, p.trip, p.digging,
                            one_way=one_way).puts
    return choose


def build(cut: dict, rule: str, s: dict) -> tuple:
    """`(site, [demand of each day])` for one assignment function."""
    Aisle.next_aisle_id = 1
    channels, script, volume = [], defaultdict(dict), 0.0
    lead = 1.0 + sum(LEAD_DAYS) / len(LEAD_DAYS)                # and the day it is put away
    for name, per_item in (('store', s['store_lines']), ('fulfillment', s['ful_lines'])):
        orders, lift = cut['orders'][name], cut['lift'][name]
        lines = per_item * len(orders)
        draw = dict(orders=orders, lift=lift, lines=lines, cv=s['lines_cv'])
        demand = usual_rates(orders, order_days(**draw, seed=f'{s["seed"]}/{name}/before', days=HISTORY_DAYS))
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
                              s['headroom'])
        if name == 'store':
            cfg = PickConfig(**{k: v for k, v in store().items() if k != 'name'})
            values = channel_values(cfg, name)
        else:
            values = channel_values(fulfillment_pick_config(), name, lane=float(aisles[0].aisle_width))
        both = {**lift, **{(j, i): v for (i, j), v in lift.items()}}
        book = AisleBook(demand, lambda a, b, both=both: both.get((a, b), 1.0))
        channels.append(Channel(name, {o.sku: o for o in orders}, levels, Shelves(aisles, book),
                                Prices(values, book, 'share' if rule == 'share' else 'alone'),
                                chooser(rule), s['putters'], s['pickers']))
    leads = random.Random(f'{s["seed"]}/leads')
    drawn: list = []

    def lead_days(n):
        while len(drawn) <= n:
            drawn.append(leads.choice(LEAD_DAYS))
        return drawn[n]
    from Inbound.trailer import POSITION_VOLUME
    pallets = volume / POSITION_VOLUME + 0.5            # a day's goods, and the last pallet part full
    site = Site(channels, Receiving(dock_pallets=pallets / s['dock_load'], lead_days=lead_days),
                packers=s['packers'], day_seconds=s['day_hours'] * 3600.0)
    return site, [script[d] for d in range(s['days'])]


# ── running it ───────────────────────────────────────────────────────────────────────────────

def run(cut: dict, rule: str, s: dict) -> dict:
    """One assignment function through every day; plain numbers, one row a day."""
    t0 = time.perf_counter()
    site, script = build(cut, rule, s)
    if s['opening'] not in ('naive', 'own'):
        raise ValueError(f"opening must be naive or own, got {s['opening']!r}")
    site.stock_up(random.Random(f'{s["seed"]}/stock'), chooser('naive') if s['opening'] == 'naive' else None)
    filled = time.perf_counter() - t0
    rows = []
    for demand in script:
        d = site.run_day(demand)
        rows.append({'hours': [[*k, h] for k, h in sorted(d.hours.by('dept', 'channel', 'action').items())],
                     'ordered': dict(d.ordered), 'missed': dict(d.missed), 'loads_put': dict(d.loads_put),
                     'picked': dict(d.picked), 'picked_from_opening': dict(d.picked_from_opening),
                     'loads_left': d.loads_left, 'aisles_picked': dict(d.aisles_picked),
                     'busiest_aisle_h': {k: v / 3600 for k, v in d.busiest_aisle_s.items()},
                     'free_share': d.free_share, 'no_bin': d.no_bin,
                     'finish_h': {k: v / 3600 for k, v in d.finish_s.items()},
                     'pallets_unpacked': d.pallets_unpacked, 'pallets_unloaded': d.pallets_unloaded,
                     'pallets_in_yard': d.pallets_in_yard})
    return {'rule': rule, 'settings': s, 'days': rows, 'fill_seconds': filled,
            'aisles': {c.name: len(c.shelves.aisles) for c in site.channels},
            'bins': {c.name: c.shelves.n_bins for c in site.channels},
            'run_seconds': time.perf_counter() - t0}


def summary(result: dict) -> dict:
    """`{(channel, dept): hours a day}` after the warm days, with misses as a share of units."""
    rows = result['days'][result['settings']['warm']:]
    out: dict = defaultdict(float)
    for r in rows:
        for dept, channel, _action, h in r['hours']:
            out[channel, dept] += h / len(rows)
    for c in ('store', 'fulfillment'):
        out[c, 'missed %'] = 100.0 * sum(r['missed'].get(c, 0) for r in rows) / max(
            1, sum(r['ordered'].get(c, 0) for r in rows))
        out[c, '% from opening'] = 100.0 * sum(r['picked_from_opening'].get(c, 0) for r in rows) / max(
            1, sum(r['picked'].get(c, 0) for r in rows))
        out[c, 'aisles picked'] = sum(r['aisles_picked'].get(c, 0) for r in rows) / len(rows)
    return dict(out)


def table(results: list) -> str:
    sums = {r['rule']: summary(r) for r in results}
    rules = [r['rule'] for r in results]
    lines = [f'{"":28}' + ''.join(f'{r:>10}' for r in rules)]
    for c in ('store', 'fulfillment'):
        for what in ('packing', 'put-away', 'picking', 'cart swaps', 'handoffs'):
            if what == 'handoffs' and not any(sums[r].get((c, what)) for r in rules):
                continue
            lines.append(f'{c + " " + what + " h/day":28}' + ''.join(
                f'{sums[r].get((c, what), 0.0):10.2f}' for r in rules))
        for what in ('aisles picked', 'missed %', '% from opening'):
            lines.append(f'{c + " " + what:28}' + ''.join(f'{sums[r][c, what]:10.2f}' for r in rules))
    if any(sums[r].get(('site', 'handoffs')) for r in rules):
        lines.append(f'{"site handoffs h/day":28}' + ''.join(
            f'{sums[r].get(("site", "handoffs"), 0.0):10.2f}' for r in rules))
    lines.append(f'{"total h/day":28}' + ''.join(
        f'{sum(h for (_c, d), h in sums[r].items() if d not in ("missed %", "aisles picked", "% from opening")):10.2f}'
        for r in rules))
    return '\n'.join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--profile', required=True, help='a generated profile: inventory/ and affinity/ inside')
    ap.add_argument('--rules', nargs='+', default=list(RULES), choices=RULES)
    ap.add_argument('--out', help='write every day of every run here as JSON')
    for k, v in DEFAULTS.items():
        ap.add_argument('--' + k.replace('_', '-'), type=type(v), default=v)
    a = vars(ap.parse_args(argv))
    s = {k: a[k] for k in DEFAULTS}
    if not 0 <= s['warm'] < s['days']:
        ap.error('--warm must leave at least one day')
    cut = cut_catalogue(a['profile'], s['store_items'], s['ful_items'])
    with ProcessPoolExecutor(len(a['rules'])) as pool:
        results = list(pool.map(run, [cut] * len(a['rules']), a['rules'], [s] * len(a['rules'])))
    print(table(results))
    if a['out']:
        with open(a['out'], 'w', encoding='utf-8') as f:
            json.dump(results, f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
