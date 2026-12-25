"""The site without its bins (`Optimization/operation/units.py`), one item's stock as chances (`simconfig/models/stock.py`) and the
log of packs, each against the full site."""
from __future__ import annotations

import json
import math
import gzip
import pathlib
from collections import Counter, defaultdict

import numpy as np
import pytest

from Optimization.operation import experiment as ex
from Optimization.operation import results, small, units
from Optimization.operation.strategy import Strategy
from Optimization.simconfig.models.shelf import Item
from Optimization.simconfig.models.stock import stock_days
from Tests.unit.test_operation_experiment import CUT, SMALL, _experiment
from Warehouse.catalog.Demand import LineDistribution

BUSY = {**small.DEFAULTS, **SMALL, 'days': 25, 'store_lines': 0.6, 'ful_lines': 0.9, 'coverage_days': 3.0, 'putters': 6}
SAME = ('lines', 'items_ordered', 'ordered', 'missed', 'picked', 'from_store', 'can_pick', 'on_carts', 'bought', 'given', 'pallets_unloaded',
        'pallets_in_yard', 'pallets_unpacked')


def _held_up(result):
    """The first day, from 0, that goods wait for a putter or a bin, or else the last."""
    days = result['days']
    return next((i for i, d in enumerate(days) if sum(d['loads_left'].values()) or sum(d['no_bin'].values())), len(days) - 1)


# ── the site without bins ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('how', [{}, {'dock_load': 1.3}, {'packers': 1, 'day_hours': 1.0, 'putters': 40}, {'stocks': 'all', 'ful_space': 1.0},
                                 {'ful_space': 0.4}, {'units_spread': 3.0, 'day_swing': 0.5}, {'lead_days': (2, 5)}])
def test_it_is_the_full_site_where_goods_are_put_away_the_day_they_are_ready(how):
    s = {**BUSY, 'headroom': 2.0, **how}
    whole, without = small.run(CUT, Strategy(), s), units.run(CUT, Strategy(), s)
    # As long as nothing waited for a putter or a bin, every count is the same.
    until = _held_up(whole)
    assert until >= 5 and without['levels'] == whole['levels']
    for a, b in zip(whole['days'][:until + 1], without['days']):
        assert {k: a[k] for k in SAME} == {k: b[k] for k in SAME}
        packing = [{tuple(k): h for *k, h in d['hours'] if k[0] == 'packing'} for d in (a, b)]
        assert packing[0] == pytest.approx(packing[1])
    if not how:
        assert sum(sum(d['missed'].values()) for d in without['days']) > 0 and sum(d['from_store'] for d in without['days']) > 0


def test_an_item_where_nothing_waits_is_as_its_chances_say(monkeypatch):
    """Every pack its own load, a dock and packers without end: then the site is one item after another."""
    from Optimization.operation import packing
    from Optimization.operation.handoffs import Load
    monkeypatch.setattr(packing, 'fill_carts', lambda carts, packs, values, at=0.0: [Load(values.name, (u,), at) for u in packs])
    cut = {'orders': {'store': CUT['orders']['store'], 'fulfillment': [o for o in CUT['orders']['fulfillment'] if o.sku < 0]}, 'lift': {'store': {}, 'fulfillment': {}}}
    if not cut['orders']['fulfillment']:
        cut['orders']['fulfillment'] = CUT['orders']['fulfillment'][:1]
    alone = cut['orders']['fulfillment'][0].sku
    s = {**BUSY, 'days': 15, 'dock_load': 1e-6, 'packers': 5000, 'store_lines': 0.5, 'store_order_lines': 1.0, 'units_spread': 1.0, 'coverage_days': 2.0, 'safety_days': 0.0, 'floor_lines': 1.0}
    var, n = [], 60
    for seed in range(n):
        p = small.prepare(cut, {**s, 'seed': seed})
        site = units.Units(p, Strategy(), s)
        orders, total = cut['orders']['store'], sum(o.demand.relative_frequency for o in cut['orders']['store'])
        run = [site.run_day(d) for d in p.script]
        bought = sum(k for d in run for sku, k in d['bought'] if sku != alone)
        says = sum(stock_days(Item(0.5 * len(orders) * o.demand.relative_frequency / total, o.demand.line.cdf, 1.0, 1.0), o.demand.line.mean(),
                              *p.levels['store'][o.sku], s['lead_days'], 15).bought.sum() for o in orders if o.sku != alone)
        missed = sum(d['missed']['store'] for d in run)
        says_missed = sum(stock_days(Item(0.5 * len(orders) * o.demand.relative_frequency / total, o.demand.line.cdf, 1.0, 1.0), o.demand.line.mean(),
                                     *p.levels['store'][o.sku], s['lead_days'], 15).missed.sum() for o in orders if o.sku != alone)
        var.append((bought - says, missed - says_missed, missed))
    x = np.array(var)
    assert x[:, 2].mean() > 5
    # The one item both sell is left out of the formula and may add a little to what is missed.
    assert abs(x[:, 0].mean()) <= 4 * x[:, 0].std(ddof=1) / n ** 0.5 and abs(x[:, 1].mean()) <= 4 * x[:, 1].std(ddof=1) / n ** 0.5 + 0.1 * x[:, 2].mean() / len(orders) * 4


def test_what_it_hands_on_is_what_is_put_away_and_picked():
    s = {**BUSY, 'headroom': 2.0}
    out = small.run(CUT, Strategy(), s, packs=True)
    days, last = units.run(CUT, Strategy(), s)['days'], _held_up(out)
    assert last >= 6
    put, picked = defaultdict(Counter), defaultdict(Counter)
    for channel, rows in out['packs'].items():
        for sku, n, _aisle, _x, _y, day, picks, _moved in rows:
            put[day][channel, sku, n] += 1
            for d, k in picks:
                picked[d][channel, sku] += k
    for i in range(last):
        assert Counter((c, sku, n) for c, _pallet, _at, packs in days[i]['ready'] for sku, n in packs) == put[i + 1]
        assert {(c, sku): n for c, rows in days[i]['asked'].items() for sku, n in rows} == dict(picked[i + 1])
    for d in days:
        for c in ('store', 'fulfillment'):
            assert sum(n for _sku, n in d['asked'][c]) == d['picked'][c]
        assert all(len(packs) == 1 for _c, pallet, _at, packs in d['ready'] if pallet)


def test_goods_ready_after_the_day_ends_wait_a_day():
    values = small.usual_values(BUSY)
    slow = {n: v.but(landed_delay_s=9 * 3600.0) for n, v in values.items()}
    s = {**BUSY, 'day_hours': 10.0, 'headroom': 2.0}
    whole, without = small.run(CUT, Strategy(), s, slow), units.run(CUT, Strategy(), s, slow)
    assert [d['missed'] for d in whole['days'][:8]] == [d['missed'] for d in without['days'][:8]]
    late = {n: v.but(ready_delay_s=11 * 3600.0) for n, v in values.items()}
    whole, without = small.run(CUT, Strategy(), s, late), units.run(CUT, Strategy(), s, late)
    # Ready after ten hours: every load misses the day, so goods come to the shelf a day later than they would.
    assert [d['can_pick'] for d in whole['days'][:10]] == [d['can_pick'] for d in without['days'][:10]]
    assert [d['can_pick'] for d in without['days'][:10]] != [d['can_pick'] for d in units.run(CUT, Strategy(), s)['days'][:10]]


def test_many_seeds_are_the_same_as_one_by_one_and_moves_are_refused():
    s = {**BUSY, 'days': 6}
    many = units.several(CUT, Strategy(), s, [4, 2], workers=2)
    assert many == [units.run(CUT, Strategy(), {**s, 'seed': n}) for n in (4, 2)] and many[0] != many[1]
    with pytest.raises(ValueError, match='moved between channels are not covered'):
        units.run(CUT, Strategy(), {**s, 'store_keeps': 'point'})


def test_a_lost_unit_is_found():
    s = {**BUSY, 'days': 3}
    site = units.Units(small.prepare(CUT, s), Strategy(), s)
    sku = next(k for k, n in site.shelves['store'].here.items() if n)
    site.shelves['store'].here[sku] -= 1
    demand = small.prepare(CUT, s).script[0]
    with pytest.raises(AssertionError, match=f'store item {sku}'):
        site.run_day(demand)
    site = units.Units(small.prepare(CUT, s), Strategy(), s)
    site.stock.bought[sku] += 1
    with pytest.raises(AssertionError, match='bought and not packed do not match'):
        site.run_day(demand)


def test_the_loads_are_handed_on_as_put_away_gets_them(monkeypatch):
    """In order, with the time each is ready and its packs as they lie on the cart; and what handing over costs."""
    from Optimization.operation import day
    seen, live = [], []
    assign, run_day = day.PutAway.assign, day.Site.run_day
    monkeypatch.setattr(day.Site, 'run_day', lambda self, d: live.append(1) or seen.append([]) or run_day(self, d))
    monkeypatch.setattr(day.PutAway, 'assign', lambda self, loads: (live and seen[-1].extend(
        [x.channel, x.at, [[u.order.sku, u.quantity] for u in x.units]] for x in loads)) or assign(self, loads))
    s = {**BUSY, 'headroom': 3.0, 'packers': 3, 'day_hours': 1.0, 'putters': 300, 'days': 12}
    values = {n: v.but(landed_s=4.0, ready_s=5.0, pack_s=9.0) for n, v in small.usual_values(s).items()}
    whole = small.run(CUT, Strategy(), s, values)
    (without,) = units.several(CUT, Strategy(), s, [1], values, workers=1)
    assert [[[c, at, packs] for c, _pallet, at, packs in d['ready']] for d in without['days']] == seen
    for a, b in zip(whole['days'], without['days']):
        hours = [{tuple(k): h for *k, h in d['hours'] if k[0] in ('packing', 'handoffs')} for d in (a, b)]
        assert hours[0] == pytest.approx(hours[1])
    assert any(k[0] == 'handoffs' for d in without['days'] for k in d['hours']) and any(at > 0 for d in seen for _c, at, _p in d)


def test_transit_is_drawn_by_the_seed():
    draws = lambda seed, which: [getattr(small.prepare(CUT, {**BUSY, 'days': 1, 'seed': seed}), which)()._lead_days(n) for n in range(60)]
    assert draws(1, 'receiving') == draws(1, 'receiving') != draws(2, 'receiving')
    assert draws(1, 'receiving_before') != draws(1, 'receiving')
    values = small.usual_values(BUSY)
    with pytest.raises(ValueError, match='for the whole site'):
        units.run(CUT, Strategy(), BUSY, {**values, 'store': values['store'].but(landed_s=3.0)})


# ── how many bins ────────────────────────────────────────────────────────────────────────────

def test_the_building_has_the_bins_its_stock_settles_to():
    """Counted from the log of a run with room for all: the packs that hold a bin on each day, kind by kind."""
    s = {**BUSY, 'days': 40, 'headroom': 4.0, 'putters': 300}
    p = small.prepare(CUT, s)
    site, script = small.build(CUT, Strategy(), s)
    days = units.run(CUT, Strategy(), s)['days']
    kinds = {c.name: Counter() for c in site.channels}
    import random
    from Optimization.operation.strategy import BINS
    from Warehouse.inventory.inventory_common import binkey_of
    site.stock_up(random.Random('1/stock'), BINS['naive'])
    for day, demand in zip(days, script):
        site.run_day({c: x.units for c, x in demand.items()})
        for c in site.channels:
            here = Counter(binkey_of(b.storage) for a in c.shelves.aisles for b in a.bins if b.storage is not None)
            here.update(binkey_of(b) for b in c.shelves._emptied)                   # needed until tomorrow
            here.update(map(binkey_of, c.shelves.held.values()))                    # kept for a load ready too late today
            # Of two packs of one size in different kinds of bin, either may be emptied first.
            says = Counter({tuple(k): n for *k, n in day['bins'][c.name]})
            assert sum(says.values()) == sum(here.values()) and max(abs(says[k] - here[k]) for k in says | here) <= 2
            kinds[c.name] |= here
    # The most of the earlier days, which begin full, and what is built is `headroom` times that in whole aisles.
    need = units.bins_needed(p, s)
    opening = {c: Counter(binkey_of(u) for sku in rows for u in p.plan.stored(c, sku, p.choice.stocked)) for c, rows in p.levels.items()}
    for c in site.channels:
        built = Counter(binkey_of(b) for a in c.shelves.aisles for b in a.bins)
        assert set(built) == set(need[c.name])
        for kind, n in need[c.name].items():
            one = next(len(a.bins) for a in c.shelves.aisles if binkey_of(a.bins[0]) == kind)
            assert n >= opening[c.name][kind] and built[kind] == one * math.ceil(4.0 * n / one)
    assert any(n > opening[c][k] for c, rows in need.items() for k, n in rows.items())
    # The same for every strategy, and from the earlier days alone.
    assert units.bins_needed(small.prepare(CUT, {**s, 'days': 3}), s) == need
    assert small.run(CUT, Strategy(bins='least'), {**s, 'days': 3})['bins_needed'] == {
        c: [[*k, n] for k, n in sorted(rows.items())] for c, rows in need.items()}


# ── one item, as chances ─────────────────────────────────────────────────────────────────────

ONES = Item(0.5, lambda k: float(k >= 1), 1.0, 1.0)


def test_one_item_by_hand():
    """Level 2, bought back whenever one is sold, two days until it can be picked again."""
    out, p = stock_days(ONES, 1.0, 1, 2, [1], 6), lambda k, m=0.5: math.exp(-m) * m ** k / math.factorial(k)
    short = lambda n: 0.5 - sum(min(k, n) * p(k) for k in range(30))           # of a day, with n there
    assert out.missed[0] == pytest.approx(short(2)) and out.bought == pytest.approx([0.5] * 6)
    # On the second day what the first took is still coming.
    second = p(0) * short(2) + p(1) * short(1) + (1 - p(0) - p(1)) * short(0)
    assert out.missed[1:] == pytest.approx([second] * 5)
    assert out.clear[:2] == pytest.approx([2.0, 2 * p(0) + p(1)]) and out.position.sum(axis=1) == pytest.approx([1.0] * 7)


@pytest.mark.parametrize('lines, lam, point, level, leads', [(0.7, 1.0, 4, 9, (1, 1, 2)), (1.5, 2.0, 2, 6, (1, 2)), (3.0, 1.0, 14, 40, (2,)), (0.3, 1.0, 0, 3, (3, 4))])
def test_one_item_against_drawn_orders(lines, lam, point, level, leads):
    law, rng, n, days = LineDistribution.poisson(lam), np.random.default_rng(6), 60000, 12
    says = stock_days(Item(lines, law.cdf, 1.0, 1.0), law.mean(), point, level, leads, days)
    k = rng.poisson(lines, (n, days))
    sold = sum(np.where(k > i, np.maximum(1, rng.poisson(lam, (n, days))), 0) for i in range(k.max()))
    shelf, position, due = np.full(n, level), np.full(n, level), np.zeros((n, days + 8), int)
    for t in range(1, days + 1):
        shelf = shelf + due[:, t]
        there, units_ = np.maximum(shelf, 0), sold[:, t - 1]
        missed = np.maximum(0, units_ - there)
        shelf, position = shelf - units_, position - units_
        bought = np.where(position <= point, level - position, 0)
        position = position + bought
        due[np.arange(n), t + 1 + rng.choice(leads, n)] += bought
        for got, want in ((missed, says.missed), (bought, says.bought), (there, says.clear)):
            assert abs(got.mean() - want[t - 1]) <= 4.5 * got.std() / n ** 0.5 + 2e-4, t
    with pytest.raises(ValueError, match='no more than a day apart'):
        stock_days(ONES, 1.0, 1, 2, [1, 3], 3)
    for point, up_to, lead in ((-1, 2, 1), (3, 2, 1), (0, 0, 1)):
        with pytest.raises(ValueError, match='from 0 to the level'):
            stock_days(ONES, 1.0, point, up_to, [lead], 3)
    with pytest.raises(ValueError, match='at least 1'):
        stock_days(ONES, 1.0, 1, 2, [0, 1], 3)
    # At its level there is nothing to buy, so a point there is one lower.
    for a, b in zip(stock_days(ONES, 1.0, 2, 2, [1], 3), stock_days(ONES, 1.0, 1, 2, [1], 3)):
        assert (a == b).all()


# ── every pack to its last pick ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize('moves', [False, True])
def test_the_log_accounts_for_every_unit_and_changes_nothing(moves):
    from Tests.unit.test_operation_shared import SETTINGS, _cut
    s, cut = ({**SETTINGS, 'store_keeps': 'point'}, _cut(60, 250)) if moves else (BUSY, CUT)
    plain, logged = small.run(cut, Strategy(), s), small.run(cut, Strategy(), s, packs=True)
    assert (sum(d['moved'] for d in plain['days']) > 0) == moves
    assert plain['days'] == logged['days'] and 'packs' not in plain
    for c, rows in logged['packs'].items():
        picked, moved = Counter(), Counter()
        for sku, n, _aisle, x, y, day, picks, away in rows:
            assert n >= 1 and sum(k for _d, k in picks + away) <= n and all(d > day for d, _k in picks + away)
            for d, k in picks:
                picked[d] += k
            for d, k in away:
                moved[d] += k
        assert [picked[i + 1] for i in range(25)] == [d['picked'][c] for d in plain['days']]
        assert sum(moved.values()) == (sum(d['moved'] for d in plain['days']) if c == 'store' else 0)
        assert sum(n for _s, n, *_r in rows if _r[3] == 0) == sum(up for _sku, _at, up in plain['levels'][c])
        opening = Counter(d for row in rows if row[5] == 0 for d, k in row[6] for _ in range(k))
        assert [opening[i + 1] for i in range(25)] == [d['picked_from_opening'][c] for d in plain['days']]


def test_the_log_says_where_each_pack_is():
    import random
    from Optimization.operation.stock import PackLog
    from Optimization.operation.strategy import BINS
    site, script = small.build(CUT, Strategy(), BUSY)
    for c in site.channels:
        c.stock.log = PackLog()
    site.stock_up(random.Random('1/stock'), BINS['naive'])
    for demand in script[:12]:
        site.run_day({c: x.units for c, x in demand.items()})
        for c in site.channels:
            says = {(r[2], r[3], r[4], r[0], r[1] - sum(n for _d, n in r[6] + r[7])) for r in c.stock.log.rows}
            assert {x for x in says if x[4]} == {(b.location[0], b.x_phys, b.y_phys, b.storage.order.sku, b.storage.quantity)
                                                 for a in c.shelves.aisles for b in a.bins if b.storage is not None}


def test_the_log_is_saved_beside_the_run_and_read_with_it(tmp_path, monkeypatch):
    e = _experiment({'days': 5}, seeds=(1, 2))
    plain, logged = str(tmp_path / 'plain'), str(tmp_path / 'logged')
    results.run_all(plain, e, CUT, workers=2)
    results.run_all(logged, e, CUT, workers=2, with_packs=True)
    a, b = results.load(plain).runs, results.load(logged).runs
    assert a == b
    rows = results.packs(logged, b[0])
    assert rows == json.loads(json.dumps(e.run(CUT, e.runs[0], packs=True)['packs']))
    with pytest.raises(ValueError, match='holds no log of packs'):
        results.packs(plain, a[0])
    with pytest.raises(ValueError, match='log of another run'):
        results.packs(logged, b[1] | {'id': b[0]['id']})
    # Asked for later, the runs are made again for it and come out the same.
    assert results.run_all(plain, e, CUT, workers=2, with_packs=True) == e.runs and results.run_all(plain, e, CUT, with_packs=True) == []
    assert results.packs(plain, a[0]) == rows and results.load(plain).runs == a
    files = lambda folder: {p.name: p.read_bytes() for p in pathlib.Path(folder, 'packs').iterdir()}
    assert files(plain) == files(logged)
    # A log that was damaged or changed is refused wherever it is read, and not taken for one that is there.
    path = pathlib.Path(results._path(plain, a[0]['id'], 'packs'))
    good = path.read_bytes()
    flipped = bytearray(good)
    flipped[len(good) // 2] ^= 255
    changed = json.loads(gzip.decompress(good))
    changed['packs']['store'][0][1] += 5
    from Optimization.operation import __main__ as cli
    assert cli.main(['verify', plain]) == 0
    for bad in (good[:-40], b'', bytes(flipped), gzip.compress(b'{"of": 1}'), gzip.compress(json.dumps(changed).encode())):
        path.write_bytes(bad)
        with pytest.raises(ValueError, match='holds no log of packs|is not as it was saved'):
            results.packs(plain, a[0])
        with pytest.raises(ValueError, match='Move it aside'):
            results.run_all(plain, e, CUT, with_packs=True)
        assert cli.main(['verify', plain]) == 2
    path.unlink()
    assert results.run_all(plain, e, CUT, with_packs=True) == [e.runs[0]] and path.read_bytes() == good
    # Made for a run saved by an earlier commit of the same code, it leaves that run as it is.
    path.unlink()
    was = pathlib.Path(results._path(plain, a[0]['id'])).read_bytes()
    monkeypatch.setattr(results, 'code_version', lambda real=results.code_version: {**real(), 'commit': 'later'})
    results._one((plain, e, CUT, e.runs[0], results.code_version(), True))
    assert pathlib.Path(results._path(plain, a[0]['id'])).read_bytes() == was and path.read_bytes() == good
