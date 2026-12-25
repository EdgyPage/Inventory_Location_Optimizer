"""The whole operation day by day (`Optimization/operation`): days worked by hand on a building of a
few bins, and the rules a day must keep.  The numbers in the comments are the working."""
from __future__ import annotations

import ast
import pathlib
import random

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation import small, strategy
from Optimization.operation.day import Channel, Site
from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Landed, Load, Restock, Shelved, Take, hand_over
from Optimization.operation.packing import Goods, Packing
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.operation.strategy import BINS, PICKS, TRAILERS, Strategy, aisle_by_aisle, first_to_arrive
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
FIRST = lambda yard, landed: first_to_arrive(yard, landed, None)


def _cube(sku, side=48):
    """A cube that fills a store pallet bin by itself: one item, one pallet."""
    return Order.build(sku, 'conveyable', 'food', side, side, side, 10, 0.5, 1)


def _tote(sku, side=6):
    return Order.build(sku, FULFILLMENT, FULFILLMENT, side, side, side, 1, 0.5, 1)


def _channel(name, orders, levels, *, rule='naive', putters=1, pickers=1, aisles=1, size='ff_small', values=None,
             plan=aisle_by_aisle):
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
                   BINS[rule], putters, pickers, plan)


def _site(*channels, dock=100.0, lead=1, day=DAY, packers=1, next_trailer=first_to_arrive):
    return Site(channels, Receiving(dock_pallets=dock, lead_days=lambda n: lead), packers=packers, day_seconds=day,
                next_trailer=next_trailer)


def _packing(goods, packers):
    """`goods` is `{sku: Goods}`, each item sold by one channel."""
    return Packing({sku: {g.values.name: g} for sku, g in goods.items()}, packers,
                   lambda sku, units: {goods[sku].values.name: units})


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
    packing, hours = _packing({1: Goods(_tote(1, 12), FF)}, 1), tasks.Hours()
    assert packing.work([Landed(((1, 14),))], DAY, hours) == ([], 70.0) and packing.on_carts('fulfillment') == {1: 14}
    (load,), done = packing.work([Landed(((1, 1),), at=100.0)], DAY, hours)
    assert (load.channel, len(load.units), load.at, done) == ('fulfillment', 14, 105.0, 105.0)
    assert packing.on_carts('fulfillment') == {1: 1} and packing.on_carts('store') == packing.unpacked() == {}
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

    def watched(*args):
        landed = unload(*args)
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
    # 1.5, then the half begun and 1.5 = 2, 1.5, 2
    assert [site.run_day({}).pallets_unloaded for _ in range(4)] == [1, 2, 1, 2]


def test_put_away_not_started_today_waits_and_can_cause_a_miss():
    # Each put takes 34.67 s or more, and six packers have every pallet ready within 10 s.  In a 40 s
    # day the putter starts two; the rest wait.
    items = [_cube(i) for i in (1, 2, 3)]
    c = _channel('store', items, {i: (1, 2) for i in (1, 2, 3)})
    site = _stocked(_site(c, day=40.0, dock=1e6, packers=6))
    site.run_day({'store': {1: 2, 2: 2, 3: 2}})
    d = site.run_day({})
    assert d.loads_put['store'] == 2 and d.loads_left['store'] == 4
    fast = _channel('store', [_cube(i) for i in (1, 2, 3)], {i: (1, 2) for i in (1, 2, 3)}, putters=6)
    ample = _stocked(_site(fast, day=40.0, dock=1e6, packers=6))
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


# ── the clock ────────────────────────────────────────────────────────────────────────────────

def test_a_worker_waits_for_goods_and_goods_wait_for_a_worker():
    crew = Crew(2, until=100.0)
    assert crew.book(crew.start(10.0), 50.0) == 60.0                # goods ready at 10: starts then
    assert crew.book(crew.start(0.0), 70.0) == 70.0                 # the other worker is free
    assert crew.start(20.0) == 60.0                                 # both busy until 60
    assert crew.book(crew.start(90.0), 40.0) == 130.0               # begun before the end, so finished
    assert crew.start(0.0) == 70.0 and crew.start(100.0) is None
    assert crew.finish == 130.0


def test_departments_overlap_through_one_day():
    # Two pallets land halfway through and at the end of a 100 s day's dock (2 a day): 50 and 100 s.
    # Each is one 48 in cube: 5 s to pack, then 2 ft along or 6 ft (2/3 or 2 s), 2 ft up (1 s) and
    # 33 s to set down.
    orders = [_cube(1), _cube(2)]
    c = _channel('store', orders, {1: (1, 2), 2: (1, 2)})
    site = _stocked(_site(c, dock=2.0, day=100.0))
    site.run_day({'store': {1: 1, 2: 1}})
    d = site.run_day({})
    # The first is packed by 55 and away by 55 + 34.67 or 36.  The second lands as the day ends, so
    # no packer begins it: it waits, landed and unpacked, and tomorrow it is ready at 0.
    assert d.finish_s['packing'] == 55.0
    assert 89.6 < d.finish_s['store put-away'] < 91.1
    assert d.pallets_unpacked == 1 and d.loads_put['store'] == 1
    d = site.run_day({})
    assert d.finish_s['packing'] == 5.0 and 39.6 < d.finish_s['store put-away'] < 41.1


def test_packers_side_by_side_fill_a_cart_in_the_order_they_finish():
    # Item 1: 10 totes from 0, done at 50.  Item 2: 5 totes landing at 10; alone the packer reaches it
    # at 50 (done at 75), with a second packer it is done at 35 and lies underneath.
    goods = {i: Goods(_tote(i, 12), FF) for i in (1, 2)}
    pallets = [Landed(((1, 10),), 0.0), Landed(((2, 5),), 10.0)]
    for packers, at, done, on_top in ((1, 75.0, 75.0, 2), (2, 50.0, 50.0, 1)):
        (load,), finish = _packing(goods, packers).work(pallets, DAY, tasks.Hours())
        assert (load.at, finish, load.units[0].order.sku) == (at, done, on_top)


def test_a_handoff_can_take_time_as_well_as_work():
    def second_day(**values):
        c = _channel('store', [_cube(1)], {1: (1, 2)}, values=STORE.but(**values))
        site = _stocked(_site(c, dock=1.0, day=1000.0))
        site.run_day({'store': {1: 1}})
        return site.run_day({})
    # The pallet lands at 1,000 of 1,000 s with one a day: too late.  So look at the third day.
    plain, late = (second_day(**v) for v in ({}, {'landed_delay_s': 5.0}))
    assert plain.pallets_unpacked == late.pallets_unpacked == 1
    c = _channel('store', [_cube(1)], {1: (1, 2)}, values=STORE.but(landed_delay_s=60.0, ready_delay_s=200.0))
    site = _stocked(_site(c, dock=10.0, day=1000.0))
    site.run_day({'store': {1: 1}})
    d = site.run_day({})                                            # lands at 100
    assert d.finish_s['packing'] == 165.0
    assert d.finish_s['store put-away'] == pytest.approx(365.0 + 5 / 3 + 33)
    assert 'handoffs' not in d.hours.by('dept')                     # a wait is nobody's work


def test_worker_counts_change_when_and_never_how_much():
    """With time enough to finish every day, any number of workers gives the same hours, picks and
    misses; only the finish times move.  One packer, since more would fill carts in another order."""
    cut, seen = _cut(), []
    for putters, pickers in ((1, 1), (3, 7)):
        r = small.run(cut, Strategy(), {**SETTINGS, 'putters': putters, 'pickers': pickers, 'packers': 1,
                                     'day_hours': 48.0})
        assert all(not any(d['loads_left'].values()) and not d['pallets_unpacked'] for d in r['days'][:-1])
        seen.append(r['days'])
    for one, many in zip(*seen):
        slow, fast = one.pop('finish_h'), many.pop('finish_h')
        assert one == many
        assert all(fast[k] <= slow[k] + 1e-12 for k in slow)
        assert fast['store picking'] >= max(one['busiest_aisle_h']['store'], 0) - 1e-12


def test_a_bad_site_is_refused():
    c = _channel('store', [_cube(1)], {1: (1, 2)})
    with pytest.raises(ValueError, match='its own name'):
        _site(c, c)
    for crew in ('putter', 'picker'):
        with pytest.raises(ValueError, match=crew):
            _channel('store', [_cube(1)], {1: (1, 2)}, **{f'{crew}s': 0})
    with pytest.raises(ValueError, match='packer'):
        _site(c, packers=0)
    with pytest.raises(ValueError, match='whole site'):
        _site(c, _channel('fulfillment', [_tote(2)], {2: (0, 1)}, values=FF.but(landed_s=1.0)))
    with pytest.raises(ValueError, match='before they are sent'):
        hand_over('ready', [Load('store', ())], STORE.but(ready_delay_s=-1.0), tasks.Hours())
    site = _stocked(_site(c, lead=0))
    with pytest.raises(ValueError, match='at least a day'):
        site.run_day({'store': {1: 1}})
    with pytest.raises(ValueError, match='not held'):
        c.shelves.put_away(object(), c.shelves.aisles[0].bins[5])


def test_an_idle_dock_saves_nothing_and_a_pallet_half_off_is_finished():
    def landings(rate, sent):
        r = Receiving(dock_pallets=rate, lead_days=lambda n: 1)
        out = []
        for day in range(1, 7):
            out.append([p.at for p in r.unload(day, 100.0, FIRST)])
            r.send([Restock('a', sent.get(day, 0), 48 ** 3)] if day in sent else [], day)
        return out
    # 0.8 a day, one pallet arriving on day 3: 80 of its 100 parts are off that day, the rest by 25 s.
    assert landings(0.8, {2: 1}) == [[], [], [], pytest.approx([25.0]), [], []]
    # 1.5 a day: the yard runs dry on day 2, so day 3 starts from nothing.
    assert landings(1.5, {1: 1, 2: 2}) == [[], pytest.approx([200 / 3]), pytest.approx([200 / 3]),
                                          pytest.approx([100 / 3]), [], []]
    # Ten days at 1.2 with goods always there are exactly 12 pallets, whatever the rounding.
    r = Receiving(dock_pallets=1.2, lead_days=lambda n: 1)
    r.send([Restock('a', 20, 48 ** 3)], 0)
    assert sum(len(r.unload(day, 100.0, FIRST)) for day in range(1, 11)) == 12


def test_a_cart_leaves_when_it_is_full_and_not_when_the_lot_is_done():
    # 30 totes in one lot, 5 s each: the 15th does not fit the first cart, the 29th the second.
    loads, done = _packing({1: Goods(_tote(1, 12), FF)}, 1).work([Landed(((1, 30),))], DAY, tasks.Hours())
    assert [x.at for x in loads] == pytest.approx([75.0, 145.0]) and done == pytest.approx(150.0)


def test_pickers_take_an_aisle_each():
    # Three aisles of 100 s and one stop of 10.5 s each: one picker 331.5 s, two 221 s, three 110.5 s.
    for pickers, finish in ((1, 331.5), (2, 221.0), (3, 110.5), (9, 110.5)):
        c = _channel('fulfillment', [_tote(1)], {1: (0, 1)}, aisles=3, pickers=pickers)
        takes = [Take(c.orders[1], a.bins[0], 1) for a in c.shelves.aisles]
        lifts = 2 * takes[0].bin.y_phys / 48                        # up and down at 4 ft/s
        got = c.picking.work(takes, tasks.Hours())
        assert got.finish_s == pytest.approx(finish + lifts * round(finish / 110.5))
        assert got.busiest_aisle_s == pytest.approx(110.5 + lifts)
    late = [t._replace(at=1000.0) for t in takes[:1]] + takes[1:]
    assert c.picking.work(late, tasks.Hours()).finish_s == pytest.approx(1110.5 + lifts)


def _two_aisles_apart():
    """A stop in aisle 1 and one in aisle 3, 16 ft on at 2 ft/s: 8 s of walking between them."""
    c = _channel('fulfillment', [_tote(1)], {1: (0, 1)}, aisles=3, values=FF.but(between_aisles=1.0))
    return c, [Take(c.orders[1], c.shelves.aisles[i].bins[0], 1) for i in (0, 2)]


def test_the_walk_between_aisles_takes_the_picker_time():
    c, takes = _two_aisles_apart()
    hours, lifts = tasks.Hours(), 2 * takes[0].bin.y_phys / 48
    got = c.picking.work(takes, hours)
    assert got.finish_s == pytest.approx(2 * (110.5 + lifts) + 8) == pytest.approx(3600 * hours.by('dept')['picking'])
    assert got.busiest_aisle_s == pytest.approx(110.5 + lifts + 8)


def test_the_walk_between_aisles_of_a_move_is_the_moves():
    c, takes = _two_aisles_apart()
    hours = tasks.Hours()
    end = c.picking.load(takes, 100.0, hours)
    assert set(hours.by('dept')) == {'moves'} and end - 100.0 == pytest.approx(3600 * hours.by('dept')['moves'])
    assert 3600 * hours.by('dept', 'task')['moves', 'between aisles'] == pytest.approx(8.0)


def test_what_yesterday_left_goes_first_and_is_ready_at_once():
    # A 30 s day: the putter starts one put, of 34.67 s at bay 1 and 36 s at bay 2.
    c = _channel('store', [_cube(i) for i in range(1, 5)], {})
    loads = [Load('store', (viable_storage_units(c.orders[i], 1)[0],), 5.0 * i) for i in range(1, 5)]
    c.put_away.assign(loads[:3])
    first, n, finish = c.put_away.work(30.0, tasks.Hours())
    assert [s.unit.order.sku for s in first] == [1] and n == 1 and first[0].at == finish == pytest.approx(5 + 104 / 3)
    c.put_away.open_day()
    c.put_away.assign(loads[3:])
    second, _n, finish = c.put_away.work(30.0, tasks.Hours())
    assert [s.unit.order.sku for s in second] == [2] and finish == pytest.approx(36.0)   # from 0, not 10
    # Packing the same way: two left from yesterday, landed late, come before today's.
    p = _packing({i: Goods(_cube(i), STORE) for i in (1, 2, 3)}, 1)
    assert p.work([Landed(((1, 1),), 99.0), Landed(((2, 1),), 100.0)], 50.0, tasks.Hours()) == ([], 0.0)
    p.open_day()
    loads, _done = p.work([Landed(((3, 1),), 0.0)], 50.0, tasks.Hours())
    assert [(x.units[0].order.sku, x.at) for x in loads] == [(1, 5.0), (2, 10.0), (3, 15.0)]


def test_the_site_opens_every_department_each_morning():
    # At 1.02 a day the pallet lands at 98.04 of 100 s and is packed at 103.04: put away tomorrow, from 0.
    c = _channel('store', [_cube(1)], {1: (1, 2)})
    site = _stocked(_site(c, dock=1.02, day=100.0))
    site.run_day({'store': {1: 1}})
    assert site.run_day({}).loads_put['store'] == 0
    assert site.run_day({}).finish_s['store put-away'] == pytest.approx(104 / 3)


def test_goods_that_had_no_bin_are_ready_at_once_when_they_get_one():
    c = _channel('store', [_cube(1)], {})
    c.put_away.no_bin = [Load('store', (viable_storage_units(c.orders[1], 1)[0],), 5_000.0)]
    c.put_away.open_day()
    assert c.put_away.no_bin == [] and c.put_away.work(DAY, tasks.Hours())[2] == pytest.approx(104 / 3)


def test_a_handoff_is_paid_for_each_thing_passed():
    hours = tasks.Hours()
    rows = hand_over('ready', [Load('store', (), at) for at in (1.0, 2.0, 3.0)],
                     STORE.but(ready_s=10.0, ready_delay_s=4.0), hours)
    assert [r.at for r in rows] == [5.0, 6.0, 7.0] and hours.total == pytest.approx(30 / 3600)


def test_packing_takes_the_same_hours_whoever_does_it():
    goods = {i: Goods(_tote(i, 12), FF) for i in range(1, 6)}
    pallets = [Landed(((i, 10 * i),), 7.0 * i) for i in goods]
    for packers in (1, 2, 5):
        hours = tasks.Hours()
        _packing(goods, packers).work(pallets, DAY, hours)
        assert hours.total == pytest.approx(150 * 5 / 3600)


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


SETTINGS = {**small.DEFAULTS, 'shared': 'none', 'days': 8, 'warm': 2, 'store_lines': 0.1, 'ful_lines': 0.2}


def test_every_rule_starts_from_the_same_building_unless_told_otherwise():
    cut = _cut()

    def layout(rule, opening):
        s = {**SETTINGS, 'opening': opening}
        site, _script = small.build(cut, Strategy(bins=rule), s)
        site.stock_up(random.Random(1), BINS['naive'] if opening == 'naive' else None)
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
    c.put_away.assign([Load('store', (fits,)), Load('store', (waits,))])
    assert [load.units for load in c.put_away.no_bin] == [(waits,)]
    c.put_away.queue.clear()
    c.stock.receive([Shelved(fits, bins[0])])
    c.stock.open_day()
    c.shelves.pick(bins[0], 1)                                      # and that bin is free, from tomorrow
    assert not any(c.shelves.free(newer)) and c.shelves.n_free == 1
    c.stock.open_day()
    c.put_away.open_day()
    c.put_away.assign([Load('store', (newer,))])
    assert [p.unit for q in c.put_away.queue for p in q.puts] == [waits]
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
    assert r.unload(6, DAY, FIRST) == []
    assert r.unload(7, DAY, FIRST) == [Landed((('b', 2),), at=DAY)] and r.pallets_in_yard == 1
    assert r.unload(8, DAY, FIRST) == [Landed((('a', 1),), at=DAY)] and r.units() == {}


def test_a_purchase_too_big_for_a_trailer_fills_the_next():
    r = Receiving(dock_pallets=100.0, lead_days=lambda n: 1 + n)     # the second a day later
    r.send([Restock('a', 30, 48 ** 3)], day=0)                       # a trailer holds 26 pallets
    assert [len(r.unload(d, DAY, FIRST)) for d in (1, 2)] == [26, 4]


def test_stock_buys_back_what_it_owes_too():
    c = _channel('store', [_cube(1)], {1: (1, 3)})
    site = _stocked(_site(c))
    c.stock.open_day()
    assert c.stock.serve({1: 5})[1:] == (5, 2, 3)                   # ordered, missed, from the opening
    assert site.stock.reorder() == [Restock(1, 5, 48 ** 3)]         # 3 for the shelf and 2 owed
    assert site.stock.reorder() == []                               # it is on its way


def test_both_rules_meet_the_same_goods_and_the_same_run_repeats():
    cut = _cut()
    naive, least, again = (small.run(cut, Strategy(bins=r), SETTINGS) for r in ('naive', 'least', 'least'))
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
    site, script = small.build(cut, Strategy(), SETTINGS)
    known = site.channels[1].prices.book.demand
    counts = {s: sum(s in day['fulfillment'].units for day in script) / len(script) for s in known}
    assert max(counts.values()) > 0 and any(abs(known[s].lines - counts[s]) > 0.05 for s in known)
    assert sum(d.lines for d in known.values()) == pytest.approx(0.2 * 40, rel=0.15)


# ── the strategy's three choices ─────────────────────────────────────────────────────────────

def _yard(rate, *trailers):
    """Trailers arriving on days 1, 2, ...; each named item is a pallet of its own."""
    r = Receiving(dock_pallets=rate, lead_days=lambda n: 1 + n)
    for skus in trailers:
        r.send([Restock(sku, 1, 48 ** 3) for sku in skus], day=0)
    return r


def test_another_trailer_can_be_chosen_and_is_emptied_before_the_next():
    def days(choose, rate=2.0):
        r = _yard(rate, 'abc', 'def', 'ghi')
        return [''.join(p.lots[0][0] for p in r.unload(day, 100.0, choose)) for day in range(1, 7)]
    newest = lambda yard, landed: yard[-1]
    assert days(FIRST) == ['cb', 'af', 'ed', 'ih', 'g', '']
    # Day 2 finishes the trailer begun on day 1, though a newer one is there; then the newest each time.
    assert days(newest) == ['cb', 'af', 'ed', 'ih', 'g', '']
    r = _yard(3.0, 'abc', 'def', 'ghi')
    seen = [r.unload(3, 100.0, newest) for _ in range(3)]
    assert [''.join(p.lots[0][0] for p in day) for day in seen] == ['ihg', 'fed', 'cba']


def test_a_trailer_is_chosen_only_when_the_dock_is_free_and_knowing_what_is_off():
    asked = []

    def choose(yard, landed):
        asked.append((len(yard), [p.lots[0][0] for p in landed]))
        return yard[-1]
    r = _yard(2.5, 'ab', 'cd')
    r.unload(2, 100.0, choose)
    # 'd' and 'c' come off; the half pallet of dock time left is begun on the other trailer today.
    assert asked == [(2, []), (1, ['d', 'c'])] and r.at_dock is r.yard[0]
    r.road.append((3, 9, _yard(1.0, 'z').road[0][2]))
    assert [p.lots[0][0] for p in r.unload(3, 100.0, choose)] == ['b', 'a', 'z']
    assert asked[2:] == [(1, ['b', 'a'])]


def test_a_trailer_that_is_not_there_is_refused():
    r = _yard(1.0, 'a', 'b')
    with pytest.raises(ValueError, match='not in the yard'):
        r.unload(1, 100.0, lambda yard, landed: r.road[0][2])
    with pytest.raises(ValueError, match='not in the yard'):
        r.unload(1, 100.0, lambda yard, landed: None)


def test_the_site_asks_its_strategy_which_trailer():
    # A pallet of each item is sent on day 1 and on day 2, a trailer each day, one pallet off a day.
    asked = []

    def newest(yard, landed, site):
        asked.append((site.day, len(yard)))
        return yard[-1]
    c = _channel('store', [_cube(1), _cube(2)], {1: (1, 2), 2: (1, 2)})
    leads = iter((2, 1))
    site = Site([c], Receiving(dock_pallets=1.0, lead_days=lambda n: next(leads)), packers=1,
                day_seconds=DAY, next_trailer=newest)
    _stocked(site)
    site.run_day({'store': {1: 1}})
    site.run_day({'store': {2: 1}})
    site.run_day({})                                                # both here: the second is taken
    assert asked == [(3, 2)] and site.receiving.units() == {1: 1}


def _three_aisles(plan, orders=None):
    orders = orders or [_tote(1)]
    c = _channel('fulfillment', orders, {o.sku: (0, 1) for o in orders}, aisles=3, plan=plan)
    return c, [Take(c.orders[1], b, 1) for a in c.shelves.aisles for b in (a.bins[0], a.bins[-1])]


def test_the_order_of_aisles_is_the_strategys():
    # Goods for the first aisle are ready last: one picker who starts there waits for them.
    ready = lambda takes: [t._replace(at=500.0) for t in takes[:2]] + takes[2:]
    last_first = lambda takes, values: aisle_by_aisle(takes, values)[::-1]
    finish, hours = {}, {}
    for name, plan in (('usual', aisle_by_aisle), ('last first', last_first)):
        c, takes = _three_aisles(plan)
        hours[name] = tasks.Hours()
        finish[name] = c.picking.work(ready(takes), hours[name]).finish_s
    assert finish['last first'] < finish['usual'] - 200.0
    assert hours['usual'].total == pytest.approx(hours['last first'].total)


def test_a_pick_plan_cannot_lose_repeat_split_or_turn_back():
    usual = lambda takes, values: aisle_by_aisle(takes, values)
    c, takes = _three_aisles(usual)
    assert c.picking.work(takes, tasks.Hours()).aisles == 3 and c.picking.work([], tasks.Hours()).aisles == 0
    for bad, why in (
            (lambda ts, c: usual(ts, c)[1:], 'exactly once'),
            (lambda ts, c: usual(ts, c) + usual(ts, c)[:1], 'exactly once'),
            (lambda ts, c: usual(ts, c) + [[]], 'one list for each aisle'),
            (lambda ts, c: [[t] for t in ts], 'one list for each aisle'),
            (lambda ts, c: [list(ts)], 'one list for each aisle'),
            (lambda ts, c: [ts[:3], ts[3:4], ts[4:]], 'one list for each aisle'),    # as many lists as aisles
            (lambda ts, c: [a[::-1] for a in usual(ts, c)], 'turns back')):
        c, takes = _three_aisles(bad)
        hours = tasks.Hours()
        with pytest.raises(ValueError, match=why):
            c.picking.work(takes, hours)
        assert hours.total == 0.0                                   # refused before a second is charged


def test_two_picks_from_one_bin_are_never_quietly_merged():
    c, takes = _three_aisles(aisle_by_aisle)
    with pytest.raises(ValueError, match='exactly once'):
        c.picking.work([*takes, takes[0]._replace(units=2)], tasks.Hours())


def test_a_strategy_is_three_names(monkeypatch):
    assert Strategy() == Strategy('first to arrive', 'naive', 'aisle by aisle')
    for what in ('trailer', 'bins', 'picks'):
        with pytest.raises(ValueError, match=f'{what} must be one of'):
            Strategy(**{what: 'nearest star'})
    # A choice added to a table reaches the run by its name, and the units still balance every day.
    calls = {'newest': 0, 'backwards': 0}

    def newest(yard, landed, site):
        calls['newest'] += 1
        return yard[-1]

    def backwards(takes, values):
        calls['backwards'] += 1
        return aisle_by_aisle(takes, values)[::-1]
    monkeypatch.setitem(TRAILERS, 'newest', newest)
    monkeypatch.setitem(PICKS, 'backwards', backwards)
    cut = _cut()
    other = small.run(cut, Strategy('newest', 'naive', 'backwards'), SETTINGS)
    assert other['strategy'] == {'trailer': 'newest', 'bins': 'naive', 'picks': 'backwards'}
    assert calls['newest'] and calls['backwards'] == 2 * SETTINGS['days']
    with pytest.raises(ValueError, match='more than their bins'):
        small.table([other, small.run(cut, Strategy(), SETTINGS)])


def test_the_usual_trailer_is_the_one_that_came_first():
    # One pallet a day.  On day 3 the second trailer has waited a day and the third has just come.
    r = _yard(1.0, 'ab', 'cd', 'ef')
    assert ''.join(r.unload(day, 100.0, FIRST)[0].lots[0][0] for day in range(1, 7)) == 'badcfe'


def test_the_site_tells_the_trailer_choice_what_is_already_off():
    asked = []

    def choose(yard, landed, site):
        asked.append((site.day, len(yard), len(landed)))
        return yard[0]
    c = _channel('store', [_cube(1), _cube(2)], {1: (1, 2), 2: (1, 2)})
    leads = iter((2, 1))
    site = Site([c], Receiving(dock_pallets=5.0, lead_days=lambda n: next(leads)), packers=1,
                day_seconds=DAY, next_trailer=choose)
    _stocked(site)
    for demand in ({'store': {1: 1}}, {'store': {2: 1}}, {}):
        site.run_day(demand)
    assert asked == [(3, 2, 0), (3, 1, 1)]


def test_aisle_by_aisle_goes_up_one_bay_and_down_the_next():
    c = _channel('fulfillment', [_tote(1)], {1: (0, 1)}, aisles=2)
    first, second = c.shelves.aisles
    at = lambda aisle, bay, level: next(b for b in aisle.bins if b.location[1:3] == (bay, level))
    want = [at(first, 1, 1), at(first, 1, 3), at(first, 4, 3), at(first, 4, 1), at(second, 1, 2), at(second, 2, 2)]
    takes = [Take(c.orders[1], want[i], 1) for i in (5, 3, 1, 4, 2, 0)]
    assert [t.bin.location for picks in aisle_by_aisle(takes, FF) for t in picks] == [b.location for b in want]


def test_the_picker_walks_the_plan_and_may_turn_back_where_the_aisle_is_two_way():
    # Near, far, middle, then a bay further on, at 3 ft/s, all on the lowest level.
    c = _channel('store', [_cube(1)], {1: (1, 2)}, plan=lambda takes, values: [takes])
    near, *_, mid, on, _b, _c, far = sorted((b for b in c.shelves.aisles[0].bins if b.location[2] == 1), key=lambda b: b.x_phys)[:9]
    hours = tasks.Hours()
    c.picking.work([Take(c.orders[1], b, 1) for b in (near, far, mid, on)], hours)
    walked = near.x_phys + (far.x_phys - near.x_phys) + (far.x_phys - mid.x_phys) + (on.x_phys - mid.x_phys)
    assert hours.by('dept', 'action')['picking', 'walk'] == pytest.approx(walked / 36.0 / 3600)
    assert near.x_phys < mid.x_phys < on.x_phys < far.x_phys


def test_an_aisle_waits_for_the_last_of_its_picks():
    c, takes = _three_aisles(aisle_by_aisle)
    ready = c.picking.work(takes[:2], tasks.Hours()).finish_s
    takes[1] = takes[1]._replace(at=500.0)
    assert c.picking.work(takes[:2], tasks.Hours()).finish_s == pytest.approx(500.0 + ready)


def test_a_cart_runs_on_from_one_aisle_to_the_next():
    c, takes = _three_aisles(aisle_by_aisle)
    c.picking._cart_left = 3.5 * c.orders[1].volume()                # full at the fourth of six picks
    hours = tasks.Hours()
    c.picking.work(takes, hours)
    one = tasks.Hours()
    c.picking._cart_left = 0.0
    c.picking.work(takes[3:4], one)                                 # the same pick, swapping there
    assert hours.by('dept')['cart swaps'] == pytest.approx(one.by('dept')['cart swaps'])


# ── a bin choice is checked too ──────────────────────────────────────────────────────────────

def _cart_of(c, skus):
    return Load('fulfillment', tuple(viable_storage_units(c.orders[s], 1)[0] for s in skus))


def test_a_bin_choice_cannot_lose_goods_or_bins():
    real = BINS['naive']

    def hoard(packs, c):
        puts = real(packs, c)
        (open_bins,) = c.shelves.free(packs[0])[0].values()
        c.shelves.hold(packs[0], next(iter(open_bins)))
        return puts

    def swapped(packs, c):
        a, b, *rest = real(packs, c)
        return [a._replace(bin=b.bin), b._replace(bin=a.bin), *rest]
    for bad, why in ((lambda p, c: real(p, c)[1:], 'exactly once'),
                     (lambda p, c: (lambda puts: puts + puts[:1])(real(p, c)), 'exactly once'),
                     (lambda p, c: [real(p, c)[0]] * len(p), 'exactly once'),
                     (lambda p, c: [q._replace(bin=None) for q in real(p, c)], 'just the bins'),
                     (hoard, 'just the bins'), (swapped, 'just the bins')):
        c = _channel('fulfillment', [_tote(1), _tote(2)], {})
        c.put_away.choose = lambda units, c=c, bad=bad: bad(units, c)
        with pytest.raises(ValueError, match=why):
            c.put_away.assign([_cart_of(c, (1, 2))])
        assert c.put_away.queue == [] and c.put_away.no_bin == []


def test_a_bin_must_suit_the_goods():
    c = _channel('fulfillment', [_tote(1), _tote(2, 14)], {}, size='ff_small')
    big = viable_storage_units(c.orders[2], 1)[0]
    assert not any(c.shelves.free(big))
    with pytest.raises(ValueError, match='does not suit'):
        c.shelves.hold(big, c.shelves.aisles[0].bins[0])


def test_digging_is_worked_out_and_not_taken_from_the_bin_choice():
    def seconds(choose):
        c = _channel('fulfillment', [_tote(i) for i in (1, 2, 3)], {})
        c.put_away.choose = lambda units: choose(units, c)
        c.put_away.assign([_cart_of(c, (1, 2, 3))])
        hours = tasks.Hours()
        c.put_away.work(DAY, hours)
        return hours.by('action').get('digging', 0.0)
    bottom_first = lambda packs, c: BINS['naive'](packs[::-1], c)
    lying = lambda packs, c: [p._replace(needed=False) for p in bottom_first(packs, c)]
    # Off the top nothing is dug for.  From the bottom, two are, whatever the rule says of itself.
    assert seconds(BINS['naive']) == 0.0
    assert seconds(lying) == seconds(bottom_first) > 0.0


def test_the_lowest_total_rules_differ_in_who_opens_an_aisle_and_know_its_direction(monkeypatch):
    seen = []
    real = strategy.least_labour

    def watched(load, free, hold, reach, picking, *args, **kw):
        plan = real(load, free, hold, reach, picking, *args, **kw)
        seen.append((kw['one_way'], picking(load[0], plan.puts[0].bin)))
        return plan
    monkeypatch.setattr(strategy, 'least_labour', watched)
    for rule in ('least', 'share'):
        c = _channel('fulfillment', [_tote(1), _tote(2)], {}, rule=rule)
        c.shelves.hold(_cart_of(c, (2,)).units[0], c.shelves.aisles[0].bins[0])     # company in the aisle
        c.put_away.assign([_cart_of(c, (1,))])
    c = _channel('store', [_cube(1)], {}, rule='least')
    c.put_away.assign([Load('store', (viable_storage_units(c.orders[1], 1)[0],))])
    (ff, alone), (_ff, share), (store_way, _s) = seen
    assert ff is True and store_way is False and alone != share
