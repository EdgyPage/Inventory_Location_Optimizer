"""Items both channels sell (`Optimization/operation/stock.py`, `packing.py`): who gets a lot, whose shelf
fills an order, and when the site buys.  Days worked by hand on one item of 6 in cubes."""
from __future__ import annotations

import random
from collections import Counter

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.operation import small
from Optimization.operation.day import Channel, Site
from Optimization.operation.handoffs import Landed, Load, Restock
from Optimization.operation.packing import Goods, Packing, fill_carts
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.operation.stock import top_off
from Optimization.operation.strategy import BINS, Strategy
from Optimization.simconfig import tasks
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.models.load import AisleBook, Demand, Prices
from Warehouse.catalog.Order import Order
from Warehouse.inventory.inventory_common import binkey_of
from Warehouse.kernel.regime import FULFILLMENT
from Warehouse.layout.Aisle_Dimensions import FF_TIER_HEIGHTS
from Warehouse.layout.Aisle_Storage import Aisle
from Warehouse.layout.Storage_Primitive import viable_storage_units
from Warehouse.picking.Pick import PickConfig
from Warehouse.placement.naive import Put

STORE = tasks.channel_values(PickConfig(**{k: v for k, v in store().items() if k != 'name'}), 'store')
FF = tasks.channel_values(fulfillment_pick_config(), 'fulfillment', lane=2400.0)
DAY = 36_000.0


def _item(sku, name, side=6, weight=1):
    kind = (FULFILLMENT, FULFILLMENT) if name == 'fulfillment' else ('conveyable', 'food')
    return Order.build(sku, *kind, side, side, side, weight, 0.5, 1)


def _channel(name, levels, **item):
    Aisle.next_aisle_id = 1 if name == 'store' else 50
    aisles = ([Aisle('singleton', 'conveyable', 'food', 'singleton', 2400, 480),
               Aisle('extra_large', 'conveyable', 'food', 'pallet', 2400, 480)] if name == 'store' else
              [Aisle('ff_large', FULFILLMENT, FULFILLMENT, 'fulfillment', 2400, 72, 16, FF_TIER_HEIGHTS['ff_large'])])
    values = STORE if name == 'store' else FF
    book = AisleBook({sku: Demand(0.5, 1.0) for sku in levels})
    return Channel(name, {sku: _item(sku, name, **item) for sku in levels}, levels, Shelves(aisles, book),
                   Prices(values, book), BINS['naive'], 1, 1)


def _site(in_store, in_ful, lead=1, day=DAY, keeps='level', **item):
    """Stocked to its levels, `{sku: (reorder point, level)}` in each channel."""
    site = Site([_channel('store', in_store, **item), _channel('fulfillment', in_ful, **item)],
                Receiving(dock_pallets=100.0, lead_days=lambda n: lead), packers=1, day_seconds=day, store_keeps=keeps)
    site.stock_up(random.Random(1))
    return site


def _opened(site):
    for c in site.channels:
        c.stock.open_day()
    return site


def _on_shelf(site, sku=1):
    return tuple(sum(b.storage.quantity for b in c.shelves._stock[sku].values()) for c in site.channels)


# ── whose shelf ──────────────────────────────────────────────────────────────────────────────

def test_what_fulfillment_cannot_fill_is_picked_in_the_store_the_same_day():
    # Six ordered of fulfillment's four: two come from the store's eight, in one bin, with its own three.
    site = _site({1: (1, 8)}, {1: (1, 4)})
    d = site.run_day({'fulfillment': {1: 6}, 'store': {1: 3}})
    assert (d.missed, d.from_store) == ({'store': 0, 'fulfillment': 0}, 2)
    assert d.picked == {'store': 5, 'fulfillment': 4} and d.ordered == {'store': 3, 'fulfillment': 6}
    assert _on_shelf(site) == (3, 0) and site.channels[1].stock.owed[1] == 0
    # Five units from one bin are one visit of a store picker.
    (b,) = site.channels[0].shelves._stock[1].values()
    alone = STORE.seconds(tasks.PICK, walked=b.x_phys, lifted=b.y_phys, y=b.y_phys, q=5, w=1, vol=216)
    assert d.hours.by('dept', 'channel')['picking', 'store'] == pytest.approx(alone / 3600)
    # With fulfillment empty its next order opens no fulfillment aisle at all.
    d = site.run_day({'fulfillment': {1: 1}})
    assert d.from_store == 1 and set(d.hours.by('dept', 'channel')) == {('picking', 'store')}


def test_the_stores_own_orders_and_debts_come_first():
    site = _site({1: (-99, 10)}, {1: (-99, 4)})                      # nothing is ever bought
    # The store needs seven of its ten; fulfillment is five short and gets three.
    d = site.run_day({'fulfillment': {1: 9}, 'store': {1: 7}})
    assert d.from_store == 3 and d.missed == {'store': 0, 'fulfillment': 2}
    assert _on_shelf(site) == (0, 0) and site.channels[1].stock.owed[1] == 2
    # A store that comes short itself gives nothing up.
    d = _site({1: (-99, 3)}, {1: (-99, 1)}).run_day({'fulfillment': {1: 2}, 'store': {1: 5}})
    assert d.from_store == 0 and d.missed == {'store': 2, 'fulfillment': 1}
    # What it still owes from earlier days counts as its own need too.
    site = _site({1: (-99, 10)}, {1: (-99, 4)})
    site.channels[0].stock.owed[1] = 8
    d = site.run_day({'fulfillment': {1: 9}})
    assert d.from_store == 2 and d.missed['fulfillment'] == 3


def test_the_store_pays_fulfillments_debts_too():
    site = _site({1: (-99, 10)}, {1: (-99, 4)})
    site.channels[1].stock.owed[1] = 3
    d = site.run_day({'fulfillment': {1: 4}})                        # four there for three owed and four new
    assert (d.from_store, d.missed['fulfillment'], site.channels[1].stock.owed[1]) == (3, 0, 0)


def test_an_item_only_fulfillment_sells_never_goes_to_the_store():
    site = _site({1: (-99, 10)}, {2: (-99, 1)})
    site.run_day({'fulfillment': {2: 3}})
    d = site.run_day({'fulfillment': {2: 1}})
    assert d.from_store == 0 and d.missed['fulfillment'] == 1 and site.stock.shared == []


# ── what moves: a 12 in cube is a bin of fulfillment's by itself, and fourteen fill its cart ──

def _big(keeps='point', **kw):
    """Sixty in the store, point 5; thirty in fulfillment, point 20."""
    return _site({1: (5, 60)}, {1: (20, 30)}, keeps=keeps, side=12, **kw)


def test_a_full_cart_moves_after_the_days_picks_and_is_picked_from_tomorrow():
    site = _big()
    store_side, ful = site.channels
    loaded, load = [], store_side.picking.load
    store_side.picking.load = lambda takes, at, hours: loaded.append((list(takes), at)) or load(takes, at, hours)
    # Fifteen left of thirty, so fifteen are wanted.  The fifteenth does not fit the cart: it stays.
    d = site.run_day({'fulfillment': {1: 15}, 'store': {1: 6}})
    assert d.moved == 14 and _on_shelf(site) == (60 - 6 - 14, 15) and site.receiving.units() == {}
    (takes, at), = loaded
    assert at == d.finish_s['store picking'] and sum(t.units for t in takes) == 14
    assert d.finish_s['moves'] < d.finish_s['fulfillment put-away'] and d.loads_put['fulfillment'] == 1
    # The store's half: each bin on the round, and a cart left and one collected where it ends.
    x = y = seconds = 0.0
    (aisle,) = store_side.picking.plan(takes, STORE)
    for t in aisle:
        seconds += STORE.seconds(tasks.PICK, walked=abs(t.bin.x_phys - x), lifted=abs(t.bin.y_phys - y),
                                 y=t.bin.y_phys, q=t.units, w=1, vol=1728)
        x, y = t.bin.x_phys, t.bin.y_phys
    seconds += STORE.seconds(tasks.SWAP, walked=store_side.picking.swap_inches, lifted=2 * y)
    rows = d.hours.by('dept', 'channel')
    assert rows['moves', 'store'] == pytest.approx(seconds / 3600) and d.finish_s['moves'] == pytest.approx(at + seconds)
    # Fulfillment's half is one cart put away, and none of it is on the put-away line.  (Its pickers change
    # carts once: fifteen do not fit theirs either.)  The store's running cart is not touched.
    assert rows['moves', 'fulfillment'] == pytest.approx((d.finish_s['fulfillment put-away'] - d.finish_s['moves']) / 3600)
    assert set(rows) == {('picking', 'store'), ('picking', 'fulfillment'), ('cart swaps', 'fulfillment'),
                         ('moves', 'store'), ('moves', 'fulfillment')}
    assert store_side.picking._cart_left == STORE['cart'] - 6 * 1728
    # Tomorrow they are fulfillment's to pick: twenty-nine, so nothing comes from the store.
    d = site.run_day({'fulfillment': {1: 29}})
    assert d.from_store == 0 and d.picked['fulfillment'] == 29


def test_goods_short_of_a_cart_stay_where_they_can_be_picked():
    site = _big()
    d = site.run_day({'fulfillment': {1: 10}})                       # at its point, and ten are wanted
    assert d.moved == 0 and 'moves' not in d.finish_s and _on_shelf(site) == (60, 20)
    assert site.stock.to_move() == [(1, 10)]
    assert _big().run_day({'fulfillment': {1: 9}}).moved == 0        # not at its point: nothing wanted
    # The day's orders come first: 45 leave fifteen, five of them kept, and ten are no cart.
    assert _big().run_day({'fulfillment': {1: 15}, 'store': {1: 45}}).moved == 0


def test_what_the_store_keeps_is_a_choice():
    assert _big('level').run_day({'fulfillment': {1: 15}}).moved == 0           # sixty is its level
    site = _big('level')
    site.channels[0].stock.levels[1] = (5, 40)                       # now twenty are above it
    assert site.run_day({'fulfillment': {1: 15}}).moved == 14
    with pytest.raises(ValueError, match='its level or its point'):
        _big('nothing')


def test_what_is_coming_is_not_moved_as_well():
    site = _opened(_big())
    site.stock.bought[1] += 10
    site.channels[1].stock.sold[1] += 15
    assert site.stock.to_move() == []                                # fifteen and ten coming: above its point
    site.channels[1].stock.sold[1] += 5
    assert site.stock.to_move() == [(1, 10)]                         # ten and ten coming, of thirty


def test_no_cart_is_begun_after_the_day_and_none_takes_goods_without_a_bin():
    late = _big(day=5.0).run_day({'fulfillment': {1: 15}, 'store': {1: 1}})
    assert late.finish_s['store picking'] > 5.0 and late.moved == 0
    site = _big()
    ful = site.channels[1]
    spare = [b for a in ful.shelves.aisles for b in a.bins if b.storage is None and b.location not in ful.shelves.held]
    for b in spare[3:]:
        ful.shelves._free[binkey_of(b)][b.location[0]].pop(b.location)
    d = site.run_day({'fulfillment': {1: 15}})                       # the bins picks empty today are not free yet
    assert d.moved == 3 and _on_shelf(site)[0] == 57 and ful.put_away.no_bin == []


def test_the_emptiest_item_is_wanted_first():
    # By the share of its level it has: 8 of 10, 12 of 24, though the second has more and wants more.
    site = _opened(_site({1: (0, 20), 2: (0, 20), 3: (0, 20)}, {1: (9, 10), 2: (23, 24), 3: (3, 4)}, keeps='point'))
    site.channels[1].stock.sold.update({1: 2, 2: 12, 3: 3})
    assert site.stock.to_move() == [(3, 3), (2, 12), (1, 2)]


def test_an_idle_putter_takes_the_moved_cart_before_a_load_that_is_ready_later():
    site = _big()
    ful = site.channels[1]
    late = lambda at: Load('fulfillment', tuple(viable_storage_units(ful.orders[1], 1)), at)
    # A packed load ready one second before the day ends.  It is on the ledger as the site's own would be.
    ful.stock.given[1] += 1
    site.stock.bought[1] += 1
    ful.put_away.open_day = lambda real=ful.put_away.open_day: (real(), ful.put_away.assign([late(DAY - 1)]))
    d = site.run_day({'fulfillment': {1: 16}})
    assert d.moved == 14 and d.loads_put['fulfillment'] == 2 and d.loads_left['fulfillment'] == 0
    del ful.put_away.open_day
    site.run_day({})
    assert _on_shelf(site)[1] == 30 - 16 + 14 + 1


def test_a_cart_nobody_reaches_today_waits_and_stays_on_the_moves_line():
    # Three hundred seconds: long enough to begin loading, not to finish, so it is put away tomorrow.
    site = _big(day=300.0)
    d = site.run_day({'fulfillment': {1: 15}})
    assert d.finish_s['moves'] > 300.0 and (d.moved, d.loads_put['fulfillment'], d.loads_left['fulfillment']) == (14, 0, 1)
    assert ('moves', 'fulfillment') not in d.hours.by('dept', 'channel')
    d = site.run_day({})
    rows = d.hours.by('dept', 'channel')
    assert d.loads_put['fulfillment'] == 1 and set(rows) == {('moves', 'fulfillment')}
    assert rows['moves', 'fulfillment'] == pytest.approx(d.finish_s['fulfillment put-away'] / 3600)     # from 0
    assert _on_shelf(site)[1] == 15
    site.run_day({})
    assert _on_shelf(site)[1] == 29


def test_two_carts_can_move_in_a_day_one_after_the_other():
    site = _site({1: (5, 60)}, {1: (30, 45)}, keeps='point', side=12)
    d = site.run_day({'fulfillment': {1: 35}})
    assert d.moved == 28 and d.loads_put['fulfillment'] == 2 and _on_shelf(site) == (32, 10)


def test_a_moved_cart_pays_the_handoff_of_a_ready_load():
    site = _big()
    ful = site.channels[1]
    ful.values = ful.values.but(ready_s=50.0, ready_delay_s=500.0)
    d = site.run_day({'fulfillment': {1: 15}})
    assert d.hours.by('dept')['handoffs'] == pytest.approx(50 / 3600)
    put = d.hours.by('dept', 'channel')['moves', 'fulfillment'] * 3600
    assert d.finish_s['fulfillment put-away'] == pytest.approx(d.finish_s['moves'] + 500.0 + put)


def test_what_the_store_keeps_is_on_its_shelf_and_ready_to_pick():
    site = _opened(_site({1: (5, 20)}, {1: (20, 30)}, keeps='point', side=12))
    shop, ful = (c.stock for c in site.channels)
    ful.sold[1] = 30
    assert site.stock.to_move() == [(1, 15)]                         # five stay
    shop.given[1] += 100                                             # on their way to a bin: not on the shelf
    assert site.stock.to_move() == [(1, 15)]
    shop.owed[1] = 3                                                 # what it owes is not spare
    assert site.stock.to_move() == [(1, 12)]


def test_moving_down_to_the_reorder_point_makes_the_site_buy():
    site = _opened(_site({1: (5, 20)}, {1: (20, 30)}, keeps='point', side=12))
    site.channels[1].stock.sold[1] = 10                              # twenty and twenty, against 25
    site.stock.move({1: 14})
    assert site.stock.reorder() == []                                # six left in the store
    site.stock.move({1: 1})
    assert site.stock.reorder() == [Restock(1, 15, 1728)]


def test_moves_are_counted_in_units_whatever_a_pack_holds():
    # 6 in cubes, several to a pack: 25,000 cu in is 115 of them, less what the last pack does not fit.
    site = _site({1: (5, 300)}, {1: (150, 200)}, keeps='point')
    before = site.channels[1].stock.given[1]
    d = site.run_day({'fulfillment': {1: 180}})
    assert 90 < d.moved <= 115 and d.moved == site.channels[1].stock.given[1] - before
    assert _on_shelf(site)[0] == 300 - d.moved


def test_a_round_for_loading_is_checked_like_any_other():
    site = _big()
    site.channels[0].picking.plan = lambda takes, values, real=site.channels[0].picking.plan: real(takes, values) * 2
    with pytest.raises(ValueError, match='exactly once'):
        site.run_day({'fulfillment': {1: 15}})


def test_a_cart_filled_exactly_is_not_over_full():
    packs = [viable_storage_units(_item(1, 'fulfillment', side=12), 1)[0] for _ in range(15)]
    carts, values = {('fulfillment', FULFILLMENT, FULFILLMENT): []}, FF.but(cart=14.0 * 1728)
    assert fill_carts(carts, packs[:14], values) == []
    (load,) = fill_carts(carts, packs[14:], values, 7.0)
    assert len(load.units) == 14 and load.at == 7.0


def test_only_the_goods_without_a_bin_wait_for_one():
    ful = _big().channels[1]
    packs = tuple(viable_storage_units(ful.orders[1], 1)[0] for _ in range(3))
    real = ful.put_away.choose
    ful.put_away.choose = lambda units: [*real(units[:2]), Put(units[2], None)]
    ful.put_away.assign([Load('fulfillment', packs)])
    assert [x.units for x in ful.put_away.no_bin] == [packs[2:]] and len(ful.put_away.queue[-1].puts) == 2


def test_the_site_buys_after_moving():
    # Before the move fulfillment stands at 15 and the store at 60; nothing about buying changes with it, but
    # a purchase made first would fill fulfillment, and nothing would move.
    site = _site({1: (5, 60)}, {1: (70, 80)}, keeps='point', side=12)
    d = site.run_day({'fulfillment': {1: 70}})                       # ten left and sixty: 70 against 75
    assert d.moved == 42 and site.receiving.units() == {1: 70}


# ── when to buy ──────────────────────────────────────────────────────────────────────────────

def test_fulfillment_running_low_buys_nothing_while_the_store_can_cover_it():
    # Points 2 and 3, levels 10 and 6.  Fulfillment empties: 10 in all, against 5 for the two points.
    site = _site({1: (2, 10)}, {1: (3, 6)})
    site.run_day({'fulfillment': {1: 6}})
    assert site.stock.bought[1] == 16 and site.receiving.units() == {}
    site.run_day({'fulfillment': {1: 4}})                            # from the store: 6 left, still above 5
    assert site.receiving.units() == {}
    site.run_day({'fulfillment': {1: 1}})                            # 5 left: both levels are bought back
    assert site.receiving.units() == {1: 11}


def test_the_store_running_low_buys_even_when_fulfillment_is_full():
    # The store cannot sell from fulfillment's shelves, so eleven units there do not help it.
    site = _site({1: (2, 10)}, {1: (3, 11)})
    site.run_day({'store': {1: 7}})
    assert site.receiving.units() == {}
    site.run_day({'store': {1: 1}})
    assert site.receiving.units() == {1: 8}


def test_what_is_coming_counts_for_the_channel_that_will_get_it():
    # Nine coming, and fulfillment six short of its level: the store will get three.  It stands at 2 + 3,
    # above its point of 4, so nothing more is bought; one unit less and it is.
    for store_has, buys in ((2, []), (1, [Restock(1, 16 - 1 - 9, 216)])):
        site = _site({1: (4, 10)}, {1: (0, 6)})
        for c, has in zip(site.channels, (store_has, 0)):
            c.stock.sold[1] = c.stock.given[1] - has
        site.stock.bought[1] += 9
        assert site.stock.reorder() == buys


def test_the_store_is_restocked_when_fulfillment_stands_above_its_level():
    # As when a lot covered a debt of eight that the store's shelf then paid: fulfillment has twelve
    # against a level of four, the store two.  Together they are at both levels, yet the store buys.
    site = _site({1: (2, 10)}, {1: (1, 4)})
    shop, ful = (c.stock for c in site.channels)
    ful.given[1], shop.given[1] = 12, 2
    site.stock.bought[1] = 14
    assert site.stock.reorder() == [Restock(1, 8, 216)] and site.stock.reorder() == []


def test_what_the_store_has_to_spare_is_not_bought_again_for_fulfillment():
    # Levels 10 and 6, points 2 and 9.  The store stands three above its level and fulfillment owes one:
    # 12 in all against 11, then 11.  Seven short, less the three to spare.
    site = _site({1: (2, 10)}, {1: (9, 6)})
    shop, ful = (c.stock for c in site.channels)
    shop.given[1] += 3
    site.stock.bought[1] += 3
    ful.sold[1], ful.owed[1] = 6, 1
    assert site.stock.reorder() == []
    ful.owed[1] = 2
    assert site.stock.reorder() == [Restock(1, 5, 216)]


def test_sold_out_means_nothing_to_pick_whatever_is_on_its_way():
    # Four arrive for fulfillment on day 2 and wait on a cart: the shelf is still empty on day 2 and 3.
    site = _site({1: (7, 8)}, {1: (3, 4)})
    site.run_day({'fulfillment': {1: 4}, 'store': {1: 1}})
    for left in (6, 5):
        d = site.run_day({'fulfillment': {1: 1}})
        assert (d.from_store, d.missed['fulfillment']) == (1, 0) and _on_shelf(site) == (left, 0)
    assert site.packing.on_carts('fulfillment')[1] >= 4


def test_opening_stock_picked_for_the_other_channel_still_counts_as_opening_stock():
    site = _site({1: (-99, 8)}, {1: (-99, 1)})
    d = site.run_day({'fulfillment': {1: 4}, 'store': {1: 1}})
    assert d.picked_from_opening == d.picked == {'store': 4, 'fulfillment': 1}
    # A bin picked twice is still opening stock the second time, and none once it is empty, however emptied.
    d = site.run_day({'store': {1: 2}})
    assert d.picked_from_opening['store'] == 2 and len(site.channels[0].stock.opening) == 1
    site.stock.move({1: 2})
    assert site.channels[0].stock.opening == set() and _on_shelf(site)[0] == 0


def test_a_day_whose_units_do_not_add_up_is_refused():
    for spoil, why in ((lambda s: s.channels[1].stock.given.__setitem__(1, 5), 'fulfillment item 1: given 5'),
                       (lambda s: s.stock.bought.__setitem__(1, 99), 'bought and not packed')):
        site = _site({1: (-99, 8)}, {1: (-99, 4)})
        spoil(site)
        with pytest.raises(AssertionError, match=why):
            site.run_day({})


# ── who gets it ──────────────────────────────────────────────────────────────────────────────

def test_fulfillment_is_topped_off_and_the_store_takes_the_rest():
    assert top_off(5, [7, 1]) == [5, 0] and top_off(9, [7, 1]) == [7, 2] and top_off(4, [-3, 1]) == [0, 4]
    site = _site({1: (2, 10)}, {1: (1, 4)})
    ful, shop = site.channels[1].stock, site.channels[0].stock
    ful.sold[1], ful.owed[1] = 4, 3                                  # empty and three owed: seven short
    site.stock.bought[1] += 20
    assert list(site.stock.share(1, 5).items()) == [('fulfillment', 5), ('store', 0)]    # and packed first
    assert site.stock.share(1, 15) == {'fulfillment': 2, 'store': 13}        # past the store's own level
    assert (ful.stands_at(1), shop.stands_at(1), site.stock.coming(1)) == (4, 23, 0)


def test_a_lot_is_shared_when_it_is_packed_and_packed_each_channels_way():
    asked = []

    def share(sku, units):
        asked.append((sku, units))
        return {'store': units - 2, 'fulfillment': 2}
    goods = {1: {'store': Goods(_item(1, 'store'), STORE), 'fulfillment': Goods(_item(1, 'fulfillment'), FF)}}
    p, hours = Packing(goods, 1, share), tasks.Hours()
    p.work([Landed(((1, 8),), 0.0), Landed(((1, 5),), 39.0)], 40.0, hours)   # 8 x 5 s, then the day is over
    assert asked == [(1, 8)] and p.unpacked() == {1: 5}
    assert p.on_carts('fulfillment') == {1: 2} and p.on_carts('store') == {1: 6}
    assert {k: v * 3600 for k, v in hours.by('channel').items()} == pytest.approx({'fulfillment': 10, 'store': 30})
    assert list(p.carts) == [('store', 'conveyable', 'food'), (FULFILLMENT,) * 3]       # named first, packed first
    kinds = {kind[0]: {u.unit_category for u in cart} for kind, cart in p.carts.items()}
    assert kinds == {'fulfillment': {'fulfillment'}, 'store': {'singleton'}}
    for bad in ({'store': 4}, {'store': 6, 'fulfillment': -1}, {'store': 4, 'moon': 1}):
        with pytest.raises(ValueError, match='cannot be shared out'):
            Packing(goods, 1, lambda sku, units, bad=bad: bad).work([Landed(((1, 5),))], DAY, tasks.Hours())


def test_a_shared_item_must_be_one_item():
    ful = _channel('fulfillment', {1: (1, 4)})
    receiving = Receiving(dock_pallets=1.0, lead_days=lambda n: 1)
    make = lambda *channels: Site(channels, receiving, packers=1, day_seconds=DAY)
    for other in (dict(side=5), dict(weight=2)):
        with pytest.raises(ValueError, match='one size and weight'):
            make(_channel('store', {1: (1, 4)}, **other), ful)
    bare = _channel('store', {1: (1, 4)})
    bare.stock.levels = {}
    with pytest.raises(ValueError, match='level in both'):
        make(bare, ful)
    outlet = _channel('store', {1: (1, 4)})
    outlet.name = 'outlet'
    with pytest.raises(ValueError, match='only fulfillment and one other'):
        make(_channel('store', {1: (1, 4)}), outlet)


# ── the small warehouse ──────────────────────────────────────────────────────────────────────

def _cut(ful=40):
    rng = random.Random(3)
    size = lambda hi: [rng.randint(3, hi) for _ in range(3)]
    return {'orders': {
        'store': [Order.build(i, 'conveyable', 'food', *size(40), rng.randint(1, 60), rng.random(), rng.randint(1, 4))
                  for i in range(60)],
        'fulfillment': [Order.build(100 + i, FULFILLMENT, FULFILLMENT, *size(14), rng.randint(1, 9), rng.random(),
                                    rng.randint(1, 4)) for i in range(ful)]},
        'lift': {'store': {(0, 1): 3.0}, 'fulfillment': {(100, 101): 4.0}}}


SETTINGS = {**small.DEFAULTS, 'days': 25, 'warm': 2, 'store_lines': 0.1, 'ful_lines': 0.4}


def test_size_decides_what_both_channels_sell():
    cut = _cut()
    both = small.share_items(cut, 'fits', 0.7)
    items = {n: {o.sku: o for o in os_} for n, os_ in both['orders'].items()}
    assert set(items['store']) == set(range(60)) | set(range(100, 140))      # the store takes everything
    shared = set(items['store']) & set(items['fulfillment'])
    fits = lambda o: sorted((o.length, o.width, o.height))[1] <= 16 and max(o.length, o.width, o.height) <= 18
    assert shared == {sku for sku, o in items['store'].items() if fits(o)} and 40 < len(shared) < 100
    for sku in shared:
        a, b = items['store'][sku], items['fulfillment'][sku]
        assert (a.volume(), a.weight, a.demand.line) == (b.volume(), b.weight, b.demand.line)
        assert b.storage_handle_config.handling == FULFILLMENT != a.storage_handle_config.handling
    assert both['lift']['store'] == {(0, 1): 3.0, (100, 101): 4.0}
    assert small.share_items(cut, 'none', 0.7) is cut
    for bad in (('maybe', 0.7), ('fits', 1.5)):
        with pytest.raises(ValueError, match='shared must be'):
            small.share_items(cut, *bad)


def test_popularity_goes_together_as_closely_as_asked():
    cut = _cut()

    def agreement(popularity):
        own = {o.sku: o.demand.relative_frequency for o in cut['orders']['fulfillment']}
        there = {o.sku: o.demand.relative_frequency for o in small.share_items(cut, 'fits', popularity)['orders']['store']}
        rank = lambda d: {sku: i for i, sku in enumerate(sorted(own, key=lambda s: (d[s], own[s])))}
        a, b = rank(own), rank(there)
        return 1 - 6 * sum((a[s] - b[s]) ** 2 for s in own) / (40 * (40 ** 2 - 1))
    assert agreement(1.0) == pytest.approx(1.0) and agreement(0.0) < 0.5 < agreement(0.9)


def test_a_site_with_shared_items_keeps_every_unit_and_repeats():
    """The site itself refuses a day whose units do not add up."""
    cut = _cut()
    for how in (dict(), dict(day_hours=1.5, packers=1, putters=1, dock_load=1.4, coverage_days=4.0)):
        r = small.run(cut, Strategy(), {**SETTINGS, **how})
        assert r['shared_items'] > 40 and r['items']['store'] == 100
        assert sum(d['from_store'] for d in r['days']) > 0 and not any(d['moved'] for d in r['days'])
        assert small.run(cut, Strategy(), {**SETTINGS, **how})['days'] == r['days']
    assert '% from store' in small.table([r]) and 'moves' not in small.table([r])
    r = small.run(_cut(ful=250), Strategy(), {**SETTINGS, 'store_keeps': 'point'})       # enough wanted for a cart
    assert sum(d['moved'] for d in r['days']) > 0 and 'store moves h/day' in small.table([r])


def test_each_channel_keeps_its_lines_a_day():
    cut = _cut()
    lines = {}
    for how in ('none', 'fits'):
        _site_, script = small.build(cut, Strategy(), {**SETTINGS, 'days': 60, 'shared': how})
        lines[how] = Counter({n: sum(len(day[n]) for day in script) / 60 for n in ('store', 'fulfillment')})
    assert lines['none'] == pytest.approx({'store': 6.0, 'fulfillment': 16.0}, rel=0.1)
    assert lines['fits'] == pytest.approx(lines['none'], rel=0.1)


def test_the_dock_is_sized_for_both_channels_goods():
    cut = _cut()
    rate = lambda **how: small.build(cut, Strategy(), {**SETTINGS, **how})[0].receiving.dock_pallets * 0.75 - 0.5
    both, no_ful, no_store = rate(), rate(ful_lines=1e-9), rate(store_lines=1e-9)
    least = rate(ful_lines=1e-9, store_lines=1e-9)                   # an item never seen still has a small rate
    assert min(no_ful, no_store) > 1.5 * least and both == pytest.approx(no_ful + no_store - least, rel=0.02)


def test_the_summary_and_its_total():
    day = {'hours': [['picking', 'store', 'walk', 2.0], ['put-away', 'fulfillment', 'walk', 1.0]],
           'ordered': {'store': 10, 'fulfillment': 20}, 'missed': {'store': 1, 'fulfillment': 5},
           'picked': {'store': 16, 'fulfillment': 12}, 'from_store': 4, 'picked_from_opening': {'store': 8, 'fulfillment': 3},
           'aisles_picked': {'store': 2, 'fulfillment': 1}}
    r = {'strategy': {'trailer': 't', 'bins': 'naive', 'picks': 'p'}, 'settings': {'warm': 1},
         'days': [{**day, 'from_store': 900}, day, day]}
    s = small.summary(r)
    assert [s['fulfillment', k] for k in ('% from store', '% from opening', 'missed %')] == [25.0, 25.0, 25.0]
    assert s['store', '% from opening'] == 50.0 and s['store', 'missed %'] == 10.0
    rows = {line[:28].strip(): line[28:].strip() for line in small.table([r]).splitlines()}
    assert rows['total h/day'] == '3.00' and rows['fulfillment % from store'] == '25.00'
