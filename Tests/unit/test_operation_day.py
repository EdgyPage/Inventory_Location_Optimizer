"""The whole operation day by day (`Optimization/operation`): days worked by hand on a building of a
few bins, and the rules a day must keep.  The numbers in the comments are the working."""
from __future__ import annotations

import random

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation import small
from Optimization.operation.day import Channel, Day, Site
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


def _channel(name, orders, levels, *, rule='naive', putters=1, aisles=1, size='ff_small'):
    Aisle.next_aisle_id = 1
    if name == 'store':
        built = [Aisle('extra_large', 'conveyable', 'food', 'pallet', 2400, 480) for _ in range(aisles)]
        values = STORE
    else:
        built = [Aisle(size, FULFILLMENT, FULFILLMENT, 'fulfillment', 2400, 72, 16, FF_TIER_HEIGHTS[size])
                 for _ in range(aisles)]
        values = FF
    book = AisleBook({o.sku: Demand(0.5, 1.0) for o in orders})
    return Channel(name, {o.sku: o for o in orders}, levels, Shelves(built, book), Prices(values, book),
                   small.chooser(rule), putters)


def _site(*channels, dock=100.0, lead=1, day=DAY):
    return Site(channels, dock_pallets=dock, day_seconds=day, lead_days=lambda n: lead)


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
    assert (d.ordered['store'], d.missed['store'], c.owed[1]) == (3, 1, 1)
    # Stock 0 and one owed: three are reordered, to stand at two after the debt.  Day 4 they arrive;
    # goods put away today are not picked today, so the debt waits, and is not missed again.
    d = site.run_day({})
    assert d.missed['store'] == 0 and c.owed[1] == 1 and d.loads_put['store'] == 3
    d = site.run_day({})
    assert c.owed[1] == 0 and c.shelves.units()[1] == 2


def test_small_goods_wait_for_a_full_cart():
    # A 12 in tote is 1,728 cu in and a pack by itself: 14 are 24,192 of a cart's 25,000, and the
    # fifteenth does not fit.
    c = _channel('fulfillment', [_tote(1, 12)], {1: (0, 40)}, size='ff_medium')
    site, out = _site(c), Day()
    site.on_order[1] = site.bought[1] = 15
    site._pack(c, 1, 14, out)
    assert c.queue == [] and c.waiting()[1] == 14
    site._pack(c, 1, 1, out)
    assert [len(puts) for puts in c.queue] == [14] and c.waiting()[1] == 1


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
    seen = []
    pack = site._pack
    site._pack = lambda c, sku, units, out: (seen.append(sku), pack(c, sku, units, out))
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
    assert d.missed['store'] == 2 and c.owed[1] == 2                # 5 there, 3 owed, 2 of the 4 new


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
    # A building with one free bin to come: the older pallet gets it.
    c = _channel('store', [_cube(1), _cube(2)], {1: (0, 0), 2: (0, 0)})
    c.levels = {}
    site = _site(c)
    bins = [b for a in c.shelves.aisles for b in a.bins]
    out = Day()
    for b in bins[1:]:
        c.shelves.hold(viable_storage_units(_cube(1), 1)[0], b)     # everything but one bin is taken
    site.bought[1] = site.on_order[1] = 2
    site.bought[1] += len(bins) - 1
    site._pack(c, 1, 2, out)                                        # one fits, one waits
    assert len(c.queue) == 1 and len(c.no_bin) == 1
    old = c.no_bin[0][0]
    c.shelves.put_away(c.queue.pop()[0].unit, bins[0])
    c.shelves.open_day()
    c.shelves.pick(bins[0], 1)
    site.sold[1] += 1
    from Inbound.trailer import Trailer, Trailer53
    new = Trailer(Trailer53, 0)
    new.load(2, 1, 48 ** 3)
    site.road, site.bought[2], site.on_order[2] = [(1, 0, new)], 1, 1
    site.run_day({})
    assert bins[0].storage is old and c.no_bin[0][0].order.sku == 2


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
