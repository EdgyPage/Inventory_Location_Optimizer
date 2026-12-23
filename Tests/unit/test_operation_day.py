"""The whole operation day by day (`Optimization/operation`): days worked by hand on a building of a
few bins, and the rules a day must keep.  The numbers in the comments are the working."""
from __future__ import annotations

import ast
import pathlib
import random

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation import small
from Optimization.operation.day import Channel, Site
from Optimization.operation.handoffs import Landed, Load, Restock, Shelved
from Optimization.operation.packing import Packing
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.simconfig import tasks
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.models.load import AisleBook, Demand, Prices
from Warehouse.catalog.Order import Order
from Warehouse.kernel.regime import FULFILLMENT
from Warehouse.layout.Aisle_Dimensions import FF_TIER_HEIGHTS
from Warehouse.layout.Aisle_Storage import Aisle
from Warehouse.layout.Storage_Primitive import viable_storage_units
from Warehouse.picking.Pick import PickConfig

#: No seconds for an item's weight or volume, so every stop is a round number.
STORE = tasks.channel_values(PickConfig(**{k: v for k, v in store().items() if k != 'name'}),
                             'store').but(cw=0.0, cv=0.0)
FF = tasks.channel_values(fulfillment_pick_config(), 'fulfillment', lane=2400.0).but(cw=0.0, cv=0.0)
DAY = 36_000.0


def _cube(sku, side=48):
    """A cube that fills a store pallet bin by itself: one item, one pallet."""
    return Order.build(sku, 'conveyable', 'food', side, side, side, 10, 0.5, 1)


def _tote(sku, side=6):
    return Order.build(sku, FULFILLMENT, FULFILLMENT, side, side, side, 1, 0.5, 1)


def _channel(name, orders, levels, *, rule='naive', putters=1, aisles=1, size='ff_small', values=None):
    Aisle.next_aisle_id = 1
    if name == 'store':
        built = [Aisle('extra_large', 'conveyable', 'food', 'pallet', 2400, 480) for _ in range(aisles)]
        values = values or STORE
    else:
        built = [Aisle(size, FULFILLMENT, FULFILLMENT, 'fulfillment', 2400, 72, 16, FF_TIER_HEIGHTS[size])
                 for _ in range(aisles)]
        values = values or FF
    book = AisleBook({o.sku: Demand(0.5, 1.0) for o in orders})
    return Channel(name, {o.sku: o for o in orders}, levels, Shelves(built, book), Prices(values, book),
                   small.chooser(rule), putters)


def _site(*channels, dock=100.0, lead=1, day=DAY):
    return Site(channels, Receiving(dock_pallets=dock, lead_days=lambda n: lead), day_seconds=day)


def _stocked(site):
    site.stock_up(random.Random(1))
    return site


# ── worked by hand ───────────────────────────────────────────────────────────────────────────

def test_one_pallet_item_through_four_days():
    # Two in stock, reorder at one.  Each unit is a pallet of its own.  They stand on the floor at
    # bays 1 and 2: x = 24 and 72 in, y = 24 in.
    c = _channel('store', [_cube(1)], {1: (1, 2)})
    site = _stocked(_site(c))
    # Day 1: one is ordered.  2 ft along (2/3 s), 2 ft up (1 s), stop 15 s, label 0.5 s.
    d = site.run_day({'store': {1: 1}})
    assert d.hours.by('dept') == pytest.approx({'picking': (2 / 3 + 1 + 15.5) / 3600})
    assert dict(d.ordered) == {'store': 1} and d.missed['store'] == 0
    # The unit reordered that evening leaves for a day.  Day 2: it is unloaded, packed (heavy and
    # awkward: neither, 5 s) and put in the free bin at bay 1: 1 2/3 s of travel, 30 s, 2 ft x 1.5 s.
    d = site.run_day({})
    assert d.pallets_unloaded == 1
    assert d.hours.by('dept') == pytest.approx({'packing': 5 / 3600, 'put-away': (5 / 3 + 33) / 3600})
    # Day 3: both can be picked again; three are ordered, so one is missed and owed.
    d = site.run_day({'store': {1: 3}})
    assert (d.ordered['store'], d.missed['store'], c.stock.owed[1]) == (3, 1, 1)
    # Stock 0 and one owed: three are reordered, to stand at two after the debt.  Day 4 they arrive;
    # goods put away today are not picked today, so the debt waits, and is not missed again.
    d = site.run_day({})
    assert d.missed['store'] == 0 and c.stock.owed[1] == 1 and d.loads_put['store'] == 3
    d = site.run_day({})
    assert c.stock.owed[1] == 0 and c.shelves.units()[1] == 2


def test_small_goods_wait_for_a_full_cart():
    # A 12 in tote is 1,728 cu in and a pack by itself: 14 are 24,192 of a cart's 25,000, and the
    # fifteenth does not fit.  5 s to pack each.
    packing, hours = Packing({1: _tote(1, 12)}, FF), tasks.Hours()
    assert packing.pack([(1, 14)], hours) == [] and packing.units() == {1: 14}
    load, = packing.pack([(1, 1)], hours)
    assert len(load.units) == 14 and packing.units() == {1: 1}
    assert hours.by('dept') == pytest.approx({'packing': 15 * 5 / 3600})


def test_picks_share_an_aisle_and_the_way_out():
    # Two items side by side at the front of one aisle: 8 in along, then 16 in further or a shelf up.
    # The aisle is walked once, 200 ft at 2 ft/s, for two stops of 10.5 s.
    c = _channel('fulfillment', [_tote(1), _tote(2)], {1: (0, 1), 2: (0, 1)})
    site = _stocked(_site(c))
    d = site.run_day({'fulfillment': {1: 1, 2: 1}})
    rows = d.hours.by('dept', 'action')
    assert rows['picking', 'walk'] == pytest.approx(100 / 3600)
    assert rows['picking', 'stop'] + rows['picking', 'label'] == pytest.approx(21 / 3600)
    assert d.aisles_picked['fulfillment'] == 1


# ── the rules of a day ───────────────────────────────────────────────────────────────────────

def test_a_trailer_empties_last_in_first_out_within_the_dock_limit():
    items = [_cube(i) for i in range(1, 6)]
    c = _channel('store', items, {o.sku: (1, 2) for o in items})
    site = _stocked(_site(c, dock=2.0))
    site.run_day({'store': {o.sku: 1 for o in items}})              # five pallets, loaded 1 to 5
    seen, unload = [], site.receiving.unload

    def watched(day):
        landed = unload(day)
        seen.extend(sku for pallet in landed for sku, _units in pallet.lots)
        return landed
    site.receiving.unload = watched
    days = [site.run_day({}) for _ in range(3)]
    assert seen == [5, 4, 3, 2, 1]
    assert [d.pallets_unloaded for d in days] == [2, 2, 1]
    assert [d.pallets_in_yard for d in days] == [3, 1, 0]


def test_part_of_a_pallet_of_dock_time_carries_but_a_quiet_dock_does_not_save_up():
    c = _channel('store', [_cube(i) for i in range(1, 9)], {i: (1, 2) for i in range(1, 9)})
    site = _stocked(_site(c, dock=1.5))
    for _ in range(5):
        site.run_day({})                                             # nothing to unload
    site.run_day({'store': {i: 1 for i in range(1, 9)}})
    # 1.5, then 0.5 + 1.5 = 2, 1.5, 0.5 + 1.5 = 2
    assert [site.run_day({}).pallets_unloaded for _ in range(4)] == [1, 2, 1, 2]


def test_put_away_not_started_today_waits_and_can_cause_a_miss():
    # Each put takes 34.67 s or more.  In a 40 s day the putter starts two; the third waits.
    items = [_cube(i) for i in (1, 2, 3)]
    c = _channel('store', items, {i: (1, 2) for i in (1, 2, 3)})
    site = _stocked(_site(c, day=40.0))
    site.run_day({'store': {1: 2, 2: 2, 3: 2}})
    d = site.run_day({})
    assert d.loads_put['store'] == 2 and d.loads_left['store'] == 4
    fast = _channel('store', [_cube(i) for i in (1, 2, 3)], {i: (1, 2) for i in (1, 2, 3)}, putters=3)
    ample = _stocked(_site(fast, day=40.0))
    ample.run_day({'store': {1: 2, 2: 2, 3: 2}})
    ample.run_day({})
    demand = {'store': {1: 2, 2: 2, 3: 2}}
    slow_day, fast_day = site.run_day(demand), ample.run_day(demand)
    assert slow_day.missed['store'] == 4 and fast_day.missed['store'] == 0


def test_debts_are_paid_before_new_orders_and_missed_once():
    c = _channel('store', [_cube(1)], {1: (1, 2)})
    site = _stocked(_site(c, lead=3))
    assert site.run_day({'store': {1: 5}}).missed['store'] == 3
    assert [site.run_day({}).missed['store'] for _ in range(3)] == [0, 0, 0]
    # five arrive (three owed, two for the shelf) on day 4 and are picked from day 5
    d = site.run_day({'store': {1: 4}})
    assert d.missed['store'] == 2 and c.stock.owed[1] == 2                # 5 there, 3 owed, 2 of the 4 new


def test_a_bad_site_is_refused():
    c = _channel('store', [_cube(1)], {1: (1, 2)})
    with pytest.raises(ValueError, match='one channel'):
        _site(c, c)
    with pytest.raises(ValueError, match='putter'):
        _channel('store', [_cube(1)], {1: (1, 2)}, putters=0)
    site = _stocked(_site(c, lead=0))
    with pytest.raises(ValueError, match='at least a day'):
        site.run_day({'store': {1: 1}})
    with pytest.raises(ValueError, match='not held'):
        c.shelves.put_away(object(), c.shelves.aisles[0].bins[5])


# ── the small warehouse ──────────────────────────────────────────────────────────────────────

def _cut():
    rng = random.Random(3)
    size = lambda hi: [rng.randint(3, hi) for _ in range(3)]
    return {'orders': {
        'store': [Order.build(i, 'conveyable', 'food', *size(40), rng.randint(1, 60), rng.random(),
                              rng.randint(1, 4)) for i in range(40)],
        'fulfillment': [Order.build(100 + i, FULFILLMENT, FULFILLMENT, *size(14), rng.randint(1, 9),
                                    rng.random(), rng.randint(1, 4)) for i in range(40)]},
        'lift': {'store': {}, 'fulfillment': {(100, 101): 4.0, (102, 103): 4.0}}}


SETTINGS = {**small.DEFAULTS, 'days': 8, 'warm': 2, 'store_lines': 0.1, 'ful_lines': 0.2}


def test_every_rule_starts_from_the_same_building_unless_told_otherwise():
    cut = _cut()

    def layout(rule, opening):
        s = {**SETTINGS, 'opening': opening}
        site, _script = small.build(cut, rule, s)
        site.stock_up(random.Random(1), small.chooser('naive') if opening == 'naive' else None)
        return [sorted((sku, at) for sku, shelf in ((b.storage.order.sku, b.location) for b in c.shelves._today)
                       for at in [shelf]) for c in site.channels]
    assert layout('naive', 'naive') == layout('least', 'naive') == layout('share', 'naive')
    assert layout('least', 'own') != layout('naive', 'own')


def test_goods_without_a_bin_are_placed_before_newer_goods():
    # Every bin but one is taken.  Two older pallets are ready: one fits, one waits.
    c = _channel('store', [_cube(1), _cube(2)], {1: (-9, 0), 2: (-9, 0)})
    pallet = lambda sku: viable_storage_units(c.orders[sku], 1)[0]
    bins = [b for a in c.shelves.aisles for b in a.bins]
    for b in bins[1:]:
        c.shelves.hold(pallet(1), b)
    fits, waits, newer = pallet(1), pallet(1), pallet(2)
    c.put_away.assign([Load((fits,)), Load((waits,))])
    assert [load.units for load in c.put_away.no_bin] == [(waits,)]
    c.put_away.queue.clear()
    c.stock.receive([Shelved(fits, bins[0])])
    c.stock.open_day()
    c.shelves.pick(bins[0], 1)                                      # and now that bin is free
    c.put_away.retry()
    c.put_away.assign([Load((newer,))])
    assert [p.unit for puts in c.put_away.queue for p in puts] == [waits]
    assert [load.units for load in c.put_away.no_bin] == [(newer,)]


# ── the handoffs ─────────────────────────────────────────────────────────────────────────────

def test_a_handoff_costs_nothing_until_it_is_priced_and_then_only_its_own_line():
    def two_days(values):
        c = _channel('store', [_cube(1)], {1: (1, 2)}, values=values)
        site = _stocked(_site(c))
        return [site.run_day(d).hours.by('dept') for d in ({'store': {1: 1}}, {})]
    free = two_days(STORE)
    assert all('handoffs' not in day for day in free)
    priced = two_days(STORE.but(landed_s=60.0, ready_s=90.0, shelved_s=5.0, picked_s=7.0))
    # Day 1: one bin picked from.  Day 2: one pallet landed, one load ready, one pack shelved.
    assert [day.pop('handoffs') for day in priced] == pytest.approx([7 / 3600, 155 / 3600])
    assert priced == free


def test_no_department_knows_another():
    departments = {'receiving', 'packing', 'putaway', 'stock', 'picking'}
    folder = pathlib.Path(small.__file__).parent
    for name in departments:
        tree = ast.parse((folder / f'{name}.py').read_text(encoding='utf-8'))
        seen = {n.module.rsplit('.', 1)[-1] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        seen |= {a.name.rsplit('.', 1)[-1] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                 for a in n.names}
        assert 'handoffs' in seen and not seen & (departments - {name} | {'day', 'small'}), name


def test_receiving_works_alone():
    r = Receiving(dock_pallets=1.0, lead_days=lambda n: 2)
    r.send([Restock('a', 1, 48 ** 3), Restock('b', 2, 48 ** 3 // 2)], day=5)
    assert r.units() == {'a': 1, 'b': 2}
    assert r.unload(6) == []
    assert r.unload(7) == [Landed((('b', 2),))] and r.pallets_in_yard == 1
    assert r.unload(8) == [Landed((('a', 1),))] and r.units() == {}


def test_a_purchase_too_big_for_a_trailer_fills_the_next():
    r = Receiving(dock_pallets=100.0, lead_days=lambda n: 1 + n)     # the second a day later
    r.send([Restock('a', 30, 48 ** 3)], day=0)                       # a trailer holds 26 pallets
    assert [len(r.unload(d)) for d in (1, 2)] == [26, 4]


def test_stock_buys_back_what_it_owes_too():
    c = _channel('store', [_cube(1)], {1: (1, 3)})
    _stocked(_site(c))
    c.stock.open_day()
    assert c.stock.serve({1: 5})[1:] == (5, 2, 3)                   # ordered, missed, from the opening
    assert c.stock.reorder() == [Restock(1, 5, 48 ** 3)]            # 3 for the shelf and 2 owed
    assert c.stock.reorder() == []                                  # it is on its way


def test_both_rules_meet_the_same_goods_and_the_same_run_repeats():
    cut = _cut()
    naive, least, again = (small.run(cut, r, SETTINGS) for r in ('naive', 'least', 'least'))
    assert again['days'] == least['days']
    for a, b in zip(naive['days'], least['days']):
        assert a['ordered'] == b['ordered'] and a['pallets_unloaded'] == b['pallets_unloaded']
        packing = [[r for r in d['hours'] if r[0] == 'packing'] for d in (a, b)]
        assert packing[0] == packing[1]
    assert sum(d['pallets_unloaded'] for d in naive['days']) > 0
    assert naive['days'] != least['days']
    text = small.table([naive, least])
    assert 'total h/day' in text and 'least' in text


def test_the_rates_a_rule_knows_are_not_the_days_it_is_run_on():
    cut = _cut()
    site, script = small.build(cut, 'naive', SETTINGS)
    known = site.channels[1].prices.book.demand
    counts = {s: sum(s in day['fulfillment'] for day in script) / len(script) for s in known}
    assert any(abs(known[s].lines - counts[s]) > 0.05 for s in known)
    assert sum(d.lines for d in known.values()) == pytest.approx(0.2 * 40, rel=0.15)
