"""The labour equation (`Optimization/operation/labour.py`), where the naive put's goods lie (`places.py`), and put-away held back by
putters and bins (`units.Limits`)."""
from __future__ import annotations

import dataclasses
import random
from collections import Counter, defaultdict
from types import SimpleNamespace

import numpy as np
import pytest

from Optimization.operation import small, units
from Optimization.operation.labour import labour, picking_seconds
from Optimization.operation.places import Asked, Naive
from Optimization.operation.strategy import Strategy
from Optimization.simconfig.models.pick import cart_changes, swap_inches
from Optimization.simconfig.tasks import PUT, PUT_PALLET, SWAP, WAY_OUT
from Tests.unit.test_operation_experiment import CUT, SMALL
from Tests.unit.test_operation_shared import SETTINGS, _cut
from Warehouse.catalog.Order import Order
from Warehouse.inventory.inventory_common import binkey_of

BUSY = {**small.DEFAULTS, **SMALL, 'days': 25, 'store_lines': 0.6, 'ful_lines': 0.9, 'coverage_days': 3.0, 'putters': 6}
VALUES = small.usual_values()


# ── where goods are ──────────────────────────────────────────────────────────────────────────

def _places(s=BUSY, cut=CUT, values=None):
    p = small.prepare(cut, s, values)
    return Naive(p, units.bins_needed(p, s)), p


def test_a_load_goes_where_the_naive_put_takes_it():
    """Pack by pack against `naive_put` itself, weighing a typical pack, over a building half full at random."""
    from Warehouse.placement.naive import naive_put
    s = {**BUSY, 'aisle_bays': 6, 'aisle_levels': 4}
    places, p = _places(s)
    rng = random.Random(5)
    for trial in range(60):
        channel = rng.choice(('store', 'fulfillment'))
        v = p.times[channel]
        kinds = sorted({k for c, k in places._packs if c == channel})
        free, bins = {}, {}
        for number, (kind, a) in enumerate((k, a) for k in kinds for a in range(2)):
            free.setdefault(kind, []).append(np.array([rng.random() < 0.15 for _ in p.plan.aisle(kind)[0]]))
            bins.setdefault(kind, {})[number] = [SimpleNamespace(x_phys=x, y_phys=y, location=(number, x, y), key=(kind, a, n))
                                                 for n, (x, y) in enumerate(p.plan.aisle(kind)[0]) if free[kind][a][n]]
        small_ones = [u for (c, k), packs in places._packs.items() if c == channel for u in packs if u.unit_category != 'pallet']
        pallets = [u for (c, k), packs in places._packs.items() if c == channel for u in packs if u.unit_category == 'pallet']
        load = rng.sample(small_ones, min(len(small_ones), rng.randint(2, 14))) if small_ones and (trial % 3 or not pallets) else [rng.choice(pallets)]
        inch, up = v.seconds(WAY_OUT, walked=1.0, lifted=0.0), v.seconds(WAY_OUT, walked=0.0, lifted=1.0)

        def reach(u, b, x, y):
            xs, ys, there = places.spots(channel, b.key[0])
            return abs(b.x_phys - x) * inch + abs(b.y_phys - y) * up + there[b.key[2]]
        from Optimization.operation.shelves import Shelves
        taken = set()
        offer = lambda u: [{n: row for n, row in ((n, [b for b in row if b.key not in taken]) for n, row in bins.get(k, {}).items()) if row}
                           for k in Shelves._suits(u)]
        want = naive_put(load, offer, lambda u, b: taken.add(b.key), reach, one_way=bool(v.lane))
        got, trip, left = places.place(channel, load, free)
        assert [id(load[i]) for i in left] == [id(q.unit) for q in want if q.bin is None]
        assert [got[i] for i in trip] == [q.bin.key for q in want if q.bin is not None]
        assert [id(load[i]) for i in trip] == [id(q.unit) for q in want if q.bin is not None] and got.count(None) == sum(q.bin is None for q in want)
        assert not any(free[k][a][n] for k, a, n in taken)


def test_a_pallet_and_a_cart_by_hand():
    """A cart with two packs for one aisle and one for another between them, put away as told: one has to be dug for."""
    places, p = _places()
    v = p.times['fulfillment']
    orders = list(p.items['fulfillment'].values())[:3]
    pack = lambda o, kind: SimpleNamespace(order=o, quantity=2, unit_category=kind)
    here, there = ('z',), ('a',)
    places.plan = SimpleNamespace(aisle=lambda kind: ({here: ((20.0, 24.0), (10.0, 48.0)), there: ((0.0, 0.0), (70.0, 48.0)), ('p',): ((5.0, 5.0), (300.0, 90.0))}[kind], 0.0))
    took = places.load('fulfillment', [pack(o, 'fulfillment') for o in orders], [(here, 0, 0), (there, 2, 1), (here, 0, 1)], (2, 0, 1))
    size = [o.volume() * 2 for o in orders]
    put = lambda i, walked, lifted, y, others, needed: v.seconds(PUT, walked=walked, lifted=lifted, y=y, w=orders[i].weight, vol=orders[i].volume(),
                                                                 q=2, others=others, needed=needed)
    out = lambda x, y: v.seconds(WAY_OUT, walked=v.lane - x, lifted=y)
    assert took == pytest.approx(put(2, 10.0, 48.0, 48.0, size[0] + size[1], 1) + put(0, 10.0, 24.0, 24.0, size[1], 0) + out(20.0, 24.0)
                                 + put(1, 70.0, 48.0, 48.0, 0.0, 0) + out(70.0, 48.0))
    assert places.load('store', (pack(orders[0], 'pallet'),), [(('p',), 1, 1)], (0,)) == pytest.approx(
        p.times['store'].seconds(PUT_PALLET, walked=300.0, lifted=90.0, y=90.0) + p.times['store'].seconds(WAY_OUT, walked=p.times['store'].lane - 300.0, lifted=90.0))


def test_a_runs_own_picks_are_priced_as_the_run_was():
    """Whatever the day's picks, in the order the site works them: to rounding, carts apart."""
    from Optimization.operation.picking import Picking
    seen, real = [], Picking.work

    def spy(self, takes, hours):
        before = sum(h for (dept, _c), h in hours.by('dept', 'channel').items() if dept == 'picking')
        out = real(self, takes, hours)
        took = sum(h for (dept, _c), h in hours.by('dept', 'channel').items() if dept == 'picking') - before
        seen.append((self.values, takes and [(q.bin.location[0], q.bin.x_phys, q.bin.y_phys, q.order.sku, q.units) for q in takes],
                     {q.order.sku: q.order for q in takes}, took, out.aisles))
        return out
    Picking.work = spy
    try:
        small.run(_cut(60, 250), Strategy(), {**SETTINGS, 'days': 15, 'store_lines': 0.5, 'ful_lines': 1.0, 'aisle_bays': 3, 'aisle_levels': 6})
    finally:
        Picking.work = real
    busy = 0
    for values, stops, items, took, aisles in seen:
        pick, _swap, opened = picking_seconds(values, items, stops, 1000.0)
        assert pick / 3600 == pytest.approx(took, abs=1e-9) and opened == aisles
        busy += len(stops) > len({q[:2] for q in stops})
    assert busy > 10                                                # days with two stops in one bay


@pytest.mark.parametrize('lane', [0.0, 1200.0])
def test_a_days_picking_by_hand(lane):
    o = Order.build(7, 'conveyable', 'food', 10, 10, 10, 5, 0.5, 1)
    v = VALUES['store'].but(vx=1.0, vy=2.0, stop_s=10.0, label_s=0.5, cw=0.0, cv=0.0, cart=5000.0)
    v = dataclasses.replace(v, lane=lane)
    stops = [(('a', 0), 600.0, 120.0, 7, 2), (('a', 0), 300.0, 48.0, 7, 3), (('a', 1), 60.0, 0.0, 7, 9)]
    pick, swap, opened = picking_seconds(v, {7: o}, stops, 1200.0)
    walks = ((lane or 600.0) + (lane or 60.0)) / 12 + (120.0 + (120.0 if lane else 0.0)) / 24
    # At 120 inches the height factor is 1.2.
    assert opened == 2 and pick == pytest.approx(walks + 1.2 * (10 + 2 * 0.5) + (10 + 3 * 0.5) + (10 + 9 * 0.5))
    # Nine of them do not fit a cart of five: that pick fills one.
    says = cart_changes(10000.0, 2000.0 ** 2 + 3000.0 ** 2 + 5000.0 ** 2, 2000.0 * 120 + 3000.0 * 48, 5000.0)
    assert swap == pytest.approx(says['changes'] * v.seconds(SWAP, walked=swap_inches(v, 1200.0), lifted=says['lifted']))
    assert picking_seconds(v, {7: o}, [], 1200.0) == (0.0, 0.0, 0)


# ── the whole chain ──────────────────────────────────────────────────────────────────────────

def _sums(days):
    out = Counter()
    for d in days:
        for dept, c, _action, h in d['hours']:
            out[dept, c] += h
    return out


@pytest.mark.parametrize('how', [{}, {'putters': 1, 'day_hours': 0.6}])
def test_the_hours_of_every_department_are_near_the_full_sites(how):
    cut = _cut(60, 250)
    s = {**SETTINGS, 'days': 20, 'putters': 8, 'store_lines': 0.3, 'ful_lines': 0.8, **how}
    handed = {n: v.but(landed_s=3.0, ready_s=4.0, shelved_s=1.0, picked_s=2.0) for n, v in VALUES.items()}
    says, whole = labour(cut, Strategy(), s, handed), small.run(cut, Strategy(), s, handed)['days']
    got, want = Counter(), _sums(whole)
    for d in says:
        got.update(d['hours'])
    assert {k for k, h in got.items() if h} == set(want)
    if not how:
        assert [d['missed'] for d in says] == [d['missed'] for d in whole] and [d['aisles'] for d in says] == [d['aisles_picked'] for d in whole]
        assert got == pytest.approx({**want, **{k: got[k] for k in got if k[0] in ('picking', 'put-away', 'cart swaps')}})     # packing, handoffs
    else:
        assert sum(sum(d['loads_left'].values()) for d in whole) > 10
    for (dept, c), near in {('picking', 'fulfillment'): 0.002, ('put-away', 'fulfillment'): 0.002, ('picking', 'store'): 0.02, ('put-away', 'store'): 0.02,
                            ('cart swaps', 'fulfillment'): 0.02, ('cart swaps', 'store'): 0.2}.items():
        assert got[dept, c] == pytest.approx(want[dept, c], rel=near if not how else 5 * near), (dept, c)


def test_the_hours_follow_the_task_times_given():
    s = {**BUSY, 'days': 8}
    slow = {n: v.but(pack_s=v['pack_s'] * 2, put_label=0.0) for n, v in VALUES.items()}
    a, b = labour(CUT, Strategy(), s), labour(CUT, Strategy(), s, slow)
    total = lambda rows, dept: sum(h for d in rows for (k, _c), h in d['hours'].items() if k == dept)
    assert total(b, 'packing') == pytest.approx(2 * total(a, 'packing')) and total(b, 'put-away') < total(a, 'put-away')
    # Carts that a single pick overflows are no reason to stop.
    tiny = {n: v.but(cart=v['cart'] / 8) for n, v in VALUES.items()}
    assert total(labour(CUT, Strategy(), s, tiny), 'cart swaps') > total(a, 'cart swaps')


# ── any rule for bins ────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('rule, how', [('least', {}), ('share', {'opening': 'own'}), ('least', {'putters': 1, 'day_hours': 0.4}), ('naive', {}),
                                       ('least', {'headroom': 1.0, 'aisle_bays': 2, 'aisle_levels': 1, 'putters': 300, 'history_days': 4})])
def test_the_rule_itself_is_asked_and_priced_as_the_full_site_does(monkeypatch, rule, how):
    """Each rule against the full site under the same rule: every hour but cart changes, every day, however many goods wait."""
    s, st = {**BUSY, 'days': 14, **how}, Strategy(bins=rule)
    if rule == 'naive':                                             # asked for it, too, and not only stated
        monkeypatch.setattr(units, 'limits', lambda p, strategy, s, need=None, real=units.limits: real(p, strategy, s, need)._replace(
            places=lambda: Asked(p, need or units.bins_needed(p, s), strategy, s)))
    says, whole = labour(CUT, st, s), small.run(CUT, st, s)['days']
    for a, b in zip(says, whole):
        want = _sums([b])
        assert a['missed'] == b['missed'] and a['aisles'] == b['aisles_picked']
        for key in {*a['hours'], *want}:
            if key[0] != 'cart swaps':
                assert a['hours'].get(key, 0.0) == pytest.approx(want[key], abs=1e-12), key
    waits = sum(sum(d['loads_left'].values()) + sum(d['no_bin'].values()) for d in whole)
    assert (waits > 0) == ('putters' in how)
    got = sum((Counter({k: h for k, h in d['hours'].items() if k[0] == 'cart swaps'}) for d in says), Counter())
    assert got['cart swaps', 'fulfillment'] == pytest.approx(_sums(whole)['cart swaps', 'fulfillment'], rel=0.12)


@pytest.mark.parametrize('look', ['pickable', '_stock', 'held', 'n_free'])
def test_a_rule_that_looks_at_what_is_not_kept_is_refused(monkeypatch, look):
    monkeypatch.setitem(small.BINS, 'nosy', lambda packs, channel: getattr(channel.shelves, look) and small.BINS['naive'](packs, channel))
    with pytest.raises(NotImplementedError, match=f'shelves.{look}` cannot be priced'):
        labour(CUT, SimpleNamespace(bins='nosy', trailer=Strategy.trailer, picks=Strategy.picks), {**BUSY, 'days': 6})


def test_a_rule_is_held_to_its_answer_as_the_full_site_holds_it(monkeypatch):
    naive = small.BINS['naive']

    def greedy(packs, channel):
        puts = naive(packs, channel)
        spare = next((b for aisles in channel.shelves.free(packs[0]) for bins in aisles.values() for b in bins), None)
        if spare is not None:
            channel.shelves.hold(packs[0], spare)
        return puts
    for rule, why in ((greedy, 'hold just the bins it gives'), (lambda packs, channel: naive(packs, channel)[1:], 'every unit of the load exactly once')):
        monkeypatch.setitem(small.BINS, 'faulty', rule)
        st = SimpleNamespace(bins='faulty', trailer=Strategy.trailer, picks=Strategy.picks)
        with pytest.raises(ValueError, match=why):
            labour(CUT, st, {**BUSY, 'days': 6})


def test_a_rule_that_works_the_cart_its_own_way_in_a_building_short_of_bins(monkeypatch):
    """What has no bin is tried again in the order the rule left it, and a run of units alone asks the same rule."""
    monkeypatch.setitem(small.BINS, 'bottom', lambda packs, channel: small.BINS['naive'](packs[::-1], channel))
    monkeypatch.setattr('Optimization.operation.strategy.Strategy.__post_init__', lambda self: None)
    s = {**BUSY, 'days': 30, 'headroom': 1.0, 'aisle_bays': 2, 'aisle_levels': 1, 'putters': 1, 'history_days': 4, 'day_hours': 0.6}
    for rule in ('bottom', 'share'):
        st = Strategy(bins=rule)
        whole, mine = small.run(CUT, st, s)['days'], units.run(CUT, st, s, limited=True)['days']
        for a, b in zip(whole, mine):
            for k in ('missed', 'picked', 'loads_left', 'no_bin', 'can_pick', 'bought'):
                assert a[k] == b[k], (rule, k)
        assert sum(sum(d['no_bin'].values()) for d in whole) > 10


def test_what_is_prepared_can_be_used_again():
    p = small.prepare(CUT, BUSY)
    with pytest.raises(ValueError, match='opening must be naive or own'):
        small.prepare(CUT, {**BUSY, 'opening': 'zzz'})
    held = units.limits(p, Strategy(bins='share'), {**BUSY, 'days': 3})
    runs = [[site.run_day(d) for d in p.script[:3]] for site in (units.Units(p, Strategy(bins='share'), BUSY, held) for _ in range(2))]
    assert runs[0] == runs[1]
    assert units.bins_needed(p, BUSY) == units.bins_needed(p, BUSY)
    twice = [[site.run_day(d) for d in p.script[:9]] for site in (units.Units(p, Strategy(), BUSY, units.limits(p, Strategy(), BUSY)) for _ in range(2))]
    assert twice[0] == twice[1]


def test_the_rules_shelves_are_the_sites():
    """Free bins, and what is known to be in each aisle, are the same after every day."""
    s, st = {**BUSY, 'days': 10, 'putters': 300}, Strategy(bins='least')
    p = small.prepare(CUT, s)
    site = units.Units(p, st, s, units.limits(p, st, s))
    full, script = small.build(CUT, st, s)
    full.stock_up(random.Random(f'{s["seed"]}/stock'), small.BINS['naive'])
    for demand in script:
        site.run_day(demand)
        full.run_day({c: x.units for c, x in demand.items()})
        for c in full.channels:
            mine, name = site.places.channels[c.name].shelves, c.name
            free = lambda shelves: {loc for aisles in shelves._free.values() for row in aisles.values() for loc in row}
            assert free(mine) == free(c.shelves) and not mine.held
            packs = lambda book: Counter({(a, *k): n for a, shelf in book._held.items() for k, n in shelf.items() if n})
            left = packs(mine.book)
            for bin_ in site.shelves[name].emptied:                 # the site forgets a pack the day it is picked, this the next morning
                b = site.places._bin[name, bin_]
                left[b.location[0], site.places._item[name, bin_], b.x_phys] -= 1
            assert +left == packs(c.shelves.book)


# ── held back by putters and bins ────────────────────────────────────────────────────────────

class Fixed(Naive):
    """The naive put's aisles, and every load the same time."""
    seconds = 100.0

    def load(self, *_a):
        return self.seconds


def _limited(s, **limits):
    p = small.prepare(CUT, s)
    held = units.limits(p, Strategy(), s)._replace(**limits)
    return units.Units(p, Strategy(), s, held), p


@pytest.mark.parametrize('how, seconds', [({'putters': 1, 'day_hours': 1.0}, 250.0), ({'putters': 2, 'day_hours': 0.5, 'packers': 6}, 100.0),
                                          ({'headroom': 1.0, 'aisle_bays': 2, 'aisle_levels': 1, 'putters': 300, 'history_days': 4}, 250.0),
                                          ({'headroom': 1.0, 'aisle_bays': 2, 'aisle_levels': 1, 'putters': 1, 'history_days': 4, 'day_hours': 1.0}, 250.0)])
def test_it_is_the_full_sites_put_away_when_a_load_takes_as_long_in_both(monkeypatch, how, seconds):
    """Then nothing is estimated, and every count is the same on every day, however many goods wait."""
    from Optimization.operation import putaway
    s = {**BUSY, 'days': 40, 'seed': 2, **how}
    book = putaway.Crew.book
    monkeypatch.setattr(putaway, 'Crew', type('Same', (putaway.Crew,), {'book': lambda self, start, _took: book(self, start, seconds)}))
    whole = small.run(CUT, Strategy(), s)['days']
    monkeypatch.undo()
    p = small.prepare(CUT, s)
    places = Fixed(p, units.bins_needed(p, s))
    places.seconds = seconds
    site = units.Units(p, Strategy(), s, units.limits(p, Strategy(), s)._replace(places=lambda: places))
    mine = [site.run_day(d) for d in p.script]
    same = ('missed', 'picked', 'from_store', 'bought', 'given', 'can_pick', 'on_carts', 'loads_left', 'no_bin', 'pallets_in_yard')
    assert [{k: d[k] for k in same} for d in mine] == [{k: d[k] for k in same} for d in whole]
    assert sum(sum(d['loads_left'].values()) + sum(d['no_bin'].values()) for d in whole) > 10


def test_enough_putters_and_bins_hold_nothing_back():
    s = {**BUSY, 'headroom': 2.0, 'putters': 300}
    a, b = units.run(CUT, Strategy(), s), units.run(CUT, Strategy(), s, limited=True)
    # Which of two equal packs goes first is all that knowing the place changes.
    strip = lambda days: [{k: v for k, v in d.items() if k != 'bins'} for d in days]
    assert strip(a['days']) == strip(b['days'])
    slow = {**BUSY, 'putters': 1, 'day_hours': 0.3}
    assert units.several(CUT, Strategy(), slow, [2], workers=1, limited=True) == [units.run(CUT, Strategy(), {**slow, 'seed': 2}, limited=True)]
    assert units.several(CUT, Strategy(), slow, [2], workers=1) != units.several(CUT, Strategy(), slow, [2], workers=1, limited=True)


def test_a_crew_puts_away_what_it_can_begin_before_the_day_ends():
    """Loads of 100 seconds and one putter in a day of 250: three are begun, the third ends late, and the rest wait."""
    s = {**BUSY, 'days': 3, 'packers': 60, 'day_hours': 250 / 3600}
    site, p = _limited(s, putters=1, places=lambda: Fixed(small.prepare(CUT, s), units.bins_needed(small.prepare(CUT, s), s)))
    from Optimization.operation.handoffs import Load
    from Optimization.operation.packing import packs_of
    orders = list(p.items['store'].values())[:6]
    site._assign([Load('store', (packs_of(o, 1)[0],), at) for o, at in zip(orders, (0.0, 10.0, 0.0, 120.0, 0.0, 240.0))])
    left = site._put_away()
    assert [w.units[0].order.sku for w in site.put] == [orders[i].sku for i in (0, 2, 4)] and left == {'store': 3, 'fulfillment': 0}
    assert [w.at for w in site.queue] == [10.0, 120.0, 240.0]


def test_a_pack_takes_the_smallest_kind_with_one_free_or_waits_for_it():
    s = {**BUSY, 'days': 3}
    site, p = _limited(s)
    from Optimization.operation.handoffs import Load
    from Optimization.operation.packing import packs_of
    o = next(o for o in p.items['fulfillment'].values() if binkey_of(packs_of(o, 1)[0])[2] == 'ff_small')
    pack = packs_of(o, 1)[0]
    small_, medium = binkey_of(pack), (*binkey_of(pack)[:2], 'ff_medium', 'fulfillment')
    mask = lambda kind, *free: np.isin(np.arange(len(p.plan.aisle(kind)[0])), free)
    site.free['fulfillment'] = {small_: [mask(small_), mask(small_, 2)], medium: [mask(medium, 3)]}
    site._assign([Load('fulfillment', (pack, pack, pack), 5.0)])
    (w,) = site.queue
    assert w.bins == ((small_, 1, 2), (medium, 0, 3)) and [len(x.units) for x in site.no_bin] == [1]
    # One set free is given to it first thing the next day.
    site.free['fulfillment'][small_][0][1] = True
    site.queue = []
    again, site.no_bin = site.no_bin, []
    site._assign(again)
    assert site.queue[0].bins == ((small_, 0, 1),) and not site.no_bin


@pytest.mark.parametrize('rule', ['naive', 'share'])
def test_every_bin_is_free_or_holds_one_pack(rule):
    """And one emptied today can be chosen from tomorrow."""
    s = {**BUSY, 'days': 8, 'putters': 1, 'day_hours': 1.0}
    p = small.prepare(CUT, s)
    site = units.Units(p, Strategy(bins=rule), s, units.limits(p, Strategy(bins=rule), s))
    for demand in p.script:
        site.run_day(demand)
        for c, shelf in site.shelves.items():
            taken = [q.bin for q in shelf.every if q.left] + [b for w in (*site.put, *site.queue) if w.channel == c for b in w.bins] + shelf.emptied
            assert len(taken) == len(set(taken))
            free = {(k, a, n) for k, aisles in site.free[c].items() for a, mask in enumerate(aisles) for n in np.flatnonzero(mask)}
            assert not free & set(taken) and len(free) + len(taken) == sum(map(sum, site.limits.bins[c].values()))


@pytest.mark.parametrize('how', [{'putters': 1, 'day_hours': 0.5}, {'headroom': 1.0, 'aisle_bays': 2, 'aisle_levels': 1, 'putters': 300, 'history_days': 4}])
def test_held_back_as_the_full_site_is(how):
    """Not the same day by day, since how long a load takes is an estimate; but as many goods wait, and as many units are missed."""
    s = {**BUSY, 'days': 40, 'headroom': 2.0, **how}
    whole, held, free = small.run(CUT, Strategy(), s)['days'], units.run(CUT, Strategy(), s, limited=True)['days'], units.run(CUT, Strategy(), s)['days']
    waits = lambda days: sum(sum(d['loads_left'].values()) + sum(d['no_bin'].values()) for d in days)
    missed = lambda days: sum(sum(d['missed'].values()) for d in days)
    assert waits(whole) > 20 and waits(held) == pytest.approx(waits(whole), rel=0.35)
    assert abs(missed(held) - missed(whole)) <= abs(missed(free) - missed(whole))


def test_every_pack_is_followed_as_the_full_site_does():
    s = {**BUSY, 'days': 60, 'headroom': 2.0, 'putters': 300}
    whole = small.run(CUT, Strategy(), s, packs=True)['packs']
    p = small.prepare(CUT, s)
    site = units.Units(p, Strategy(), s, units.limits(p, Strategy(), s))
    for demand in p.script:
        site.run_day(demand)
    site.end()
    number, first = {}, 1                                           # aisles are numbered through, kind by kind
    for c, kinds in site.limits.bins.items():
        for kind in sorted(kinds):
            number[c, kind], first = first, first + len(kinds[kind])
    for c, shelf in site.shelves.items():
        full, mine = [Counter() for _ in range(3)], [Counter() for _ in range(3)]
        for r in whole[c]:
            for k, x in enumerate(((r[0], r[1], r[5]), (r[0], r[1], r[5], r[2]), (r[0], r[1], r[5], r[2], len(r[6])))):
                full[k][x] += 1
        for q in shelf.every:
            a = number[c, q.bin[0]] + q.bin[1]
            for k, x in enumerate(((q.sku, q.units, q.day), (q.sku, q.units, q.day, a), (q.sku, q.units, q.day, a, len(q.picks)))):
                mine[k][x] += 1
        part = lambda k: sum((mine[k] & full[k]).values()) / sum(full[k].values())
        assert part(0) == 1.0 and part(1) > 0.99 and part(2) > 0.99, (c, part(1), part(2))   # the pack, its aisle, its visits
        days = lambda packs: Counter(d for picks in packs for d, _n in picks)
        assert days(q.picks for q in shelf.every) == days(r[6] for r in whole[c])           # as many stops every day


def test_which_of_two_equal_packs_goes_first():
    p = small.prepare(CUT, BUSY)
    o = next(iter(p.items['store'].values()))
    pack = SimpleNamespace(order=o, quantity=5)
    rows = {'low kind': (('a',), 3, 9), 'low aisle': (('b',), 0, 5), 'near': (('b',), 1, 1), 'far': (('b',), 1, 2)}
    days = {'low kind': 1, 'low aisle': 1, 'near': 1, 'far': 2}
    for newer, order in ((True, ['low kind', 'low aisle', 'near', 'far']), (False, ['low kind', 'low aisle', 'near', 'far'])):
        shelf = units.Packs(newer)
        for name, bin_ in rows.items():
            shelf.add(pack, bin_, days[name])
        shelf.take(o.sku, 18)
        assert [b for b, _s, _n in shelf.stops] == [rows[name] for name in order] and [n for _b, _s, n in shelf.stops] == [5, 5, 5, 3]
        assert shelf.emptied == [rows[name] for name in order[:3]]
        # Where places are not known, by age.
        shelf = units.Packs(newer)
        for day in (1, 2):
            shelf.add(pack, (('b',), 0, 0), day)
        shelf.take(o.sku, 5)
        assert [q.day for q in shelf.every if q.picks] == [2 if newer else 1]


def test_a_building_too_small_for_its_opening_stock_is_refused():
    s = {**BUSY, 'days': 2, 'headroom': 0.3, 'aisle_bays': 1, 'aisle_levels': 1}
    for go in (lambda: small.run(CUT, Strategy(), s), lambda: units.run(CUT, Strategy(), s, limited=True), lambda: labour(CUT, Strategy(), s)):
        with pytest.raises(ValueError, match='cannot hold its own opening stock'):
            go()
    # The bins of an aisle are those it has, whatever is to spare.
    p = small.prepare(CUT, {**s, 'headroom': 9.0})
    assert all(n == len(p.plan.aisle(kind)[0]) for kinds in units.limits(p, Strategy(), {**s, 'headroom': 9.0}).bins.values() for kind, row in kinds.items() for n in row)


def test_the_seconds_of_a_load_are_what_the_naive_put_takes(monkeypatch):
    """For all loads together, given the very bins they were put in and the order they were."""
    from Optimization.operation.putaway import PutAway
    cut, s = _cut(60, 250), {**SETTINGS, 'days': 20, 'store_lines': 0.3, 'ful_lines': 0.8, 'putters': 8}
    places, p = _places(s, cut)
    real, sums = PutAway.place, defaultdict(lambda: [0.0, 0.0, 0])

    def spy(self, load):
        puts, left = real(self, load)
        by, c = {id(q.unit): q.bin for q in puts}, self.values.name
        going = [u for u in load.units if id(u) in by]
        row = sums[c, going[0].unit_category == 'pallet']
        row[0] += sum(self.values.seconds(task, **e) for task, e in self._events(puts))
        at = {id(u): i for i, u in enumerate(going)}
        row[1] += places.load(c, going, [(binkey_of(b), b.location[0], p.plan.aisle(binkey_of(b))[0].index((b.x_phys, b.y_phys)))
                                         for b in (by[id(u)] for u in going)], [at[id(q.unit)] for q in puts])
        row[2] += sum(q.needed for q in puts)
        return puts, left
    monkeypatch.setattr(PutAway, 'place', spy)
    small.run(cut, Strategy(), s)
    assert sums['fulfillment', False][2] > 0
    for key, (took, says, _dug) in sums.items():
        assert says == pytest.approx(took, rel=1e-9), key


# ── which way the aisles run, and the walk from one to the next ──────────────────────────────

def _two_way(values):
    return {**values, 'store': dataclasses.replace(values['store'], lane=0.0)}


def _walked(values):
    return {n: v.but(between_aisles=1.0) for n, v in values.items()}


@pytest.mark.parametrize('rule, change, how', [('share', _walked, {}), ('share', _walked, {'putters': 1, 'day_hours': 0.4}), ('share', _two_way, {}),
                                               ('share', lambda v: _walked(_two_way(v)), {}), ('least', _walked, {'opening': 'own', 'days': 8})])
def test_the_walk_between_aisles_and_two_way_aisles_are_priced_as_the_full_site_does(rule, change, how):
    s, st, values = {**BUSY, 'days': 14, **how}, Strategy(bins=rule), change(VALUES)
    for a, b in zip(labour(CUT, st, s, values), small.run(CUT, st, s, values)['days']):
        want = _sums([b])
        assert a['missed'] == b['missed'] and a['aisles'] == b['aisles_picked']
        for key in {*a['hours'], *want}:
            if key[0] != 'cart swaps':
                assert a['hours'].get(key, 0.0) == pytest.approx(want[key], abs=1e-12), key


def test_charging_the_walk_between_aisles_moves_nothing_but_the_hours():
    """The same goods in the same bins, so what is added is that walk alone, and the number of pickers does not change it."""
    s, st = {**BUSY, 'days': 14, 'putters': 60}, Strategy(bins='share')
    off, on, one = (small.run(CUT, st, {**s, 'pickers': n}, v)['days'] for v, n in ((VALUES, 3), (_walked(VALUES), 3), (_walked(VALUES), 1)))
    counts = ('missed', 'picked', 'aisles_picked', 'can_pick', 'loads_put')
    assert [[d[k] for k in counts] for d in off] == [[d[k] for k in counts] for d in on]
    more = {k: _sums(on)[k] - _sums(off)[k] for k in _sums(on)}
    assert {k for k, h in more.items() if h > 1e-9} == {(dept, c) for dept in ('put-away', 'picking') for c in ('store', 'fulfillment')}
    assert all(h > -1e-9 for h in more.values()) and _sums(one) == pytest.approx(_sums(on))
