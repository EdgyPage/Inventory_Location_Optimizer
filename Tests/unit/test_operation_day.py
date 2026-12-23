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
from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Landed, Load, Restock, Shelved, Take, hand_over
from Optimization.operation.packing import Goods, Packing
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


def _channel(name, orders, levels, *, rule='naive', putters=1, pickers=1, aisles=1, size='ff_small', values=None):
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
                   small.chooser(rule), putters, pickers)


def _site(*channels, dock=100.0, lead=1, day=DAY, packers=1):
    return Site(channels, Receiving(dock_pallets=dock, lead_days=lambda n: lead), packers=packers, day_seconds=day)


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
    packing, hours = Packing({1: Goods(_tote(1, 12), FF)}, 1), tasks.Hours()
    assert packing.work([Landed(((1, 14),))], DAY, hours) == ([], 70.0) and packing.units() == {1: 14}
    (load,), done = packing.work([Landed(((1, 1),), at=100.0)], DAY, hours)
    assert (load.channel, len(load.units), load.at, done) == ('fulfillment', 14, 105.0, 105.0)
    assert packing.units() == {1: 1}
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

    def watched(day, day_seconds):
        landed = unload(day, day_seconds)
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
        (load,), finish = Packing(goods, packers).work(pallets, DAY, tasks.Hours())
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
        r = small.run(cut, 'naive', {**SETTINGS, 'putters': putters, 'pickers': pickers, 'packers': 1,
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
    with pytest.raises(ValueError, match='one channel'):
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
            out.append([p.at for p in r.unload(day, 100.0)])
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
    assert sum(len(r.unload(day, 100.0)) for day in range(1, 11)) == 12


def test_a_cart_leaves_when_it_is_full_and_not_when_the_lot_is_done():
    # 30 totes in one lot, 5 s each: the 15th does not fit the first cart, the 29th the second.
    loads, done = Packing({1: Goods(_tote(1, 12), FF)}, 1).work([Landed(((1, 30),))], DAY, tasks.Hours())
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
    p = Packing({i: Goods(_cube(i), STORE) for i in (1, 2, 3)}, 1)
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
        Packing(goods, packers).work(pallets, DAY, hours)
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
    c.put_away.assign([Load('store', (fits,)), Load('store', (waits,))])
    assert [load.units for load in c.put_away.no_bin] == [(waits,)]
    c.put_away.queue.clear()
    c.stock.receive([Shelved(fits, bins[0])])
    c.stock.open_day()
    c.shelves.pick(bins[0], 1)                                      # and now that bin is free
    c.put_away.open_day()
    c.put_away.assign([Load('store', (newer,))])
    assert [p.unit for _at, puts in c.put_away.queue for p in puts] == [waits]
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
    assert r.unload(6, DAY) == []
    assert r.unload(7, DAY) == [Landed((('b', 2),), at=DAY)] and r.pallets_in_yard == 1
    assert r.unload(8, DAY) == [Landed((('a', 1),), at=DAY)] and r.units() == {}


def test_a_purchase_too_big_for_a_trailer_fills_the_next():
    r = Receiving(dock_pallets=100.0, lead_days=lambda n: 1 + n)     # the second a day later
    r.send([Restock('a', 30, 48 ** 3)], day=0)                       # a trailer holds 26 pallets
    assert [len(r.unload(d, DAY)) for d in (1, 2)] == [26, 4]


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
