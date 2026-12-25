"""Which items fulfillment stocks (`Optimization/operation/stocking.py`), and an item that is sold there and
stocked only in the store (`stock.py`, `small.py`).  Times worked by hand from the task equations."""
from __future__ import annotations

import dataclasses
import math
import random
from collections import namedtuple

import pytest

from Optimization.operation import results, small, stocking
from Optimization.operation.day import Site
from Optimization.operation.handoffs import Restock
from Optimization.operation.receiving import Receiving
from Optimization.operation.stocking import Lot, Rack, Shelf, choose
from Optimization.operation.strategy import BINS, Strategy
from Optimization.simconfig import tasks
from Tests.unit.test_operation_experiment import _cut
from Tests.unit.test_operation_shared import FF, STORE, _channel, _on_shelf
from Warehouse.catalog.Order import Order
from Warehouse.kernel.regime import FULFILLMENT
from Warehouse.layout.Storage_Primitive import viable_storage_units

#: Weight and volume cost nothing by hand here, so a pick is its walk, its stop and its labels.
S, F = STORE.but(cw=0.0, cv=0.0), FF.but(cw=0.0, cv=0.0)
#: The same with no walk to speak of, so that no item is dearer or cheaper for the company it keeps.
QUICK = S.but(vx=2e6, vy=2e6), F.but(vx=2e6, vy=2e6)


Pack = namedtuple('Pack', 'quantity unit_category')


def _lot(name, units, *, bins=1, rate=1.0, visit=1.0, side=6, sku=1):
    kind = (FULFILLMENT, FULFILLMENT) if name == 'fulfillment' else ('conveyable', 'food')
    return Lot(Order.build(sku, *kind, side, side, side, 1, 0.5, 1), (Pack(units, 'small'),) * bins, (name,) * bins, rate, visit, bins)


# ── the times ────────────────────────────────────────────────────────────────────────────────

def test_a_pick_in_fulfillment_by_hand():
    # Four units in a bin 24 in up, picked one at a time: four stops a filled bin, so four a day at four units a day,
    # in two aisles: two stops an aisle.  Each pays (1 - e^-2) / 2 of a 200 ft walk at 2 ft/s.
    lot, racks = _lot('fulfillment', 4, rate=4.0), {'fulfillment': Rack(2, 2400.0, (24.0,))}
    part = (1 - math.exp(-2)) / 2
    lift = part * 2 * 2 / 4                                         # up 2 ft and down again at 4 ft/s, once an aisle
    swap = (2 * 200 + 40 + 1.6) / 2 + 2 * 2 / 4 + 75                # to the exchange point and back, drop and collect
    want = part * 100 + lift + 10 + 0.5 + swap * 216 / 25000
    assert Shelf(F, [lot], racks).pick(lot) == pytest.approx(want)
    # Two units at a visit: two and a half visits for the four units, as `pack_picking` counts them.
    lot = lot._replace(visit=2.0)
    stops = 2.5 / 2
    part = (1 - math.exp(-stops)) / stops
    want = (2.5 * (part * 100 + part + 10) + 4 * 0.5) / 4 + swap * 216 / 25000
    assert Shelf(F, [lot], racks).pick(lot) == pytest.approx(want)


def test_a_put_in_fulfillment_by_hand():
    # 6 in cubes, four to a pack of 864 cu in: 28.9 packs on a cart, all in one aisle.  They split its 200 ft, the
    # way out with the last, and each stop is 5 s and a tenth of a second a label.
    lot, racks = _lot('fulfillment', 4), {'fulfillment': Rack(1, 2400.0, (24.0, 48.0))}
    n = 25000 / 864
    walk = 200 / (n + 1) / 2
    want = (walk + 1.0 / 4 + 5 + 4 * 0.1 + (walk + 3 / 4) / n) / 4       # from 2 ft to 4 or back, half the time; 3 ft down
    assert Shelf(F, [lot], racks).put(lot) == pytest.approx(want)
    # Another kind of bin on the cart, filled nine times as often: a tenth of the packs share the one aisle's walk, on
    # the carts that have any, and nine tenths the other's.
    both = {'fulfillment': racks['fulfillment'], 'other': racks['fulfillment']}
    other = lot._replace(kinds=('other',), rate=9.0)
    for one, part in ((lot, 0.1), (other, 0.9)):
        stops = n * part / (1 - (1 - part) ** n)
        walk = 200 / (stops + 1) / 2
        want = (walk + 1.0 / 4 + 5 + 4 * 0.1 + (walk + 3 / 4) / stops) / 4
        assert Shelf(F, [lot, other], both).put(one) == pytest.approx(want)
    # Pallets go one at a time and are on no cart.
    big = lot._replace(packs=(Pack(4, 'pallet'),), kinds=('other',), rate=500.0)
    assert Shelf(F, [lot, big], both).put(lot) == pytest.approx(Shelf(F, [lot], racks).put(lot))


def test_how_many_of_a_carts_packs_share_an_aisle():
    rng = random.Random(3)
    for n, part in ((12, 0.04), (12, 0.55), (5, 0.3)):
        seen = [k for k in (sum(rng.random() < part for _ in range(n)) for _ in range(60000)) if k]
        assert stocking._together(n, part) == pytest.approx(sum(seen) / len(seen), rel=0.02)
    assert stocking._together(7.5, 1.0) == 7.5 and stocking._together(1.0, 0.2) == pytest.approx(1.0)


def test_weight_volume_and_priced_handoffs_are_in_the_times():
    racks = {'fulfillment': Rack(1, 2400.0, (24.0,))}
    lot = _lot('fulfillment', 4, rate=4.0)
    heavy = lot._replace(order=Order.build(1, FULFILLMENT, FULFILLMENT, 6, 6, 6, 9, 0.5, 1))
    hand = 0.7 * math.log(9) + 0.09 * math.log(216)                 # beside nothing for weight 1 and no volume
    assert Shelf(FF, [heavy], racks).pick(heavy) - Shelf(F, [lot], racks).pick(lot) == pytest.approx(hand)
    assert Shelf(FF, [heavy], racks).put(heavy) - Shelf(F, [lot], racks).put(lot) == pytest.approx(hand)
    # Four visits for four units; a pack; and a cart of 28.9 packs.
    dear = F.but(picked_s=8.0, shelved_s=20.0, ready_s=289.351852)
    assert Shelf(dear, [lot], racks).pick(lot) - Shelf(F, [lot], racks).pick(lot) == pytest.approx(8.0)
    assert Shelf(dear, [lot], racks).put(lot) - Shelf(F, [lot], racks).put(lot) == pytest.approx((20 + 10) / 4)


def test_a_pallet_and_a_two_way_aisle_by_hand():
    o = Order.build(1, 'conveyable', 'food', 24, 24, 24, 10, 0.5, 1)
    (pack,) = [p for p in viable_storage_units(o, 8) if p.unit_category == 'pallet'][:1]
    lot = Lot(o, (pack,), ('pallet',), float(pack.quantity), 1.0, 1)
    shelf = Shelf(S, [lot], {'pallet': Rack(4, 2400.0, (24.0, 120.0))})
    lift, up = 1.0, 5.0                                             # 2 and 10 ft at 2 ft/s
    assert shelf.put(lot) == pytest.approx((100 / 3 + (lift + up) / 2 + 30 + 1.5 * (2 + 10) / 2) / pack.quantity)
    # One way, it is 100 ft on to the end, and down again.
    lane = Shelf(dataclasses.replace(S, lane=2400.0), [lot], {'pallet': Rack(4, 2400.0, (24.0, 120.0))})
    assert (lane.put(lot) - shelf.put(lot)) * pack.quantity == pytest.approx(100 / 3 + (lift + up) / 2)
    # Eight stops a day in four aisles, to the farthest of two on average, at random places.
    n = pack.quantity / 4
    share = (1 - math.exp(-n)) / n
    walk = (1 - share) / n * 200 / 3
    pick = [walk + (share * y + (1 - share) * 48) / 24 + m * 15.5 for y, m in ((24.0, 1.0), (120.0, 1.2))]
    swap = (200 + 75) / 3 + 2 * 6 / 2 + 75
    assert shelf.pick(lot) == pytest.approx(sum(pick) / 2 + swap * 24 ** 3 / 125000)


def test_the_farthest_of_so_many_stops():
    rng = random.Random(1)
    for mean in (0.3, 2.0, 9.0):
        walked = stops = 0.0
        for _ in range(60000):
            n, p = 0, rng.random()
            while p > math.exp(-mean):
                n, p = n + 1, p * rng.random()
            walked += max((rng.random() for _ in range(n)), default=0.0)
            stops += n
        assert stocking._farthest(mean) == pytest.approx(walked / stops, rel=0.02)
    assert stocking._farthest(0.0) == stocking._farthest(1e-7) == 0.5 == pytest.approx(stocking._farthest(1e-4), rel=1e-3)


def test_an_item_priced_beside_a_shelf_shares_the_walk_as_if_it_were_there():
    racks, a, b = {'store': Rack(2, 2400.0, (24.0, 120.0))}, _lot('store', 5, rate=9.0, visit=2.0), _lot('store', 8, rate=3.0, sku=2)
    assert Shelf(S, [a], racks).pick(b, besides=True) == pytest.approx(Shelf(S, [a, b], racks).pick(b))
    assert Shelf(S, [], racks).pick(b, besides=True) == pytest.approx(Shelf(S, [b], racks).pick(b))
    assert Shelf(S, [b], racks).pick(b) < Shelf(S, [], racks).pick(b)


# ── the choice ───────────────────────────────────────────────────────────────────────────────

def _choose(ful, there, space=1.0, aisles=lambda bins: 1, values=(S, F)):
    """`ful` and `there` are `{sku: Lot}`: in fulfillment, and its orders if picked in the store."""
    return choose(ful, lambda stocked: ({}, there), {'store': values[0], 'fulfillment': values[1]},
                  lambda lots: {name: Rack(aisles(sum(map(len, (lot.packs for lot in lots)))), 2400.0, (24.0,))
                                for name in ('store', 'fulfillment')}, space)


def test_an_item_stays_where_a_filled_bin_saves_more_than_it_costs():
    # The same twelve units a day one at a time.  Eight in a bin: refilled 1.5 times a day.  One in a bin: twelve times.
    ful = {1: _lot('fulfillment', 8, rate=12.0), 2: _lot('fulfillment', 1, rate=12.0, sku=2, side=12)}
    there = {1: _lot('store', 8, rate=12.0), 2: _lot('store', 1, rate=12.0, sku=2, side=12)}
    got = _choose(ful, there)
    shelf = Shelf(F, [ful[s] for s in sorted(got.stocked)], {'fulfillment': Rack(1, 2400.0, (24.0,))})
    away = Shelf(S, [there[s] for s in {1, 2} - got.stocked], {'store': Rack(1, 2400.0, (24.0,))})
    for s in got.stocked:
        n = ful[s].packs[0].quantity
        saved = n * (away.pick(there[s], besides=True) - shelf.pick(ful[s])) - n * (shelf.put(ful[s]) - away.put(there[s]))
        assert got.worth[s] == (pytest.approx(saved), 1, 12.0 / n) and saved > 0
    assert got.stocked and all(got.worth[s][0] <= 0 for s in {1, 2} - got.stocked)
    # Density alone: where stops cost fulfillment dear, the bin that serves more of them for one filling is the last to go.
    first = [_choose(ful, there, values=(QUICK[0], QUICK[1].but(put_stop=x))).stocked for x in [k / 4 for k in range(2, 60)]]
    assert first[0] == {1, 2} and frozenset({1}) in first and frozenset({2}) not in first and first[-1] == frozenset()
    assert all(b <= a for a, b in zip(first, first[1:]))


def test_what_was_left_to_the_store_is_on_its_shelves_when_the_rest_is_priced():
    ful = {1: _lot('fulfillment', 8, rate=2.0), 2: _lot('fulfillment', 1, rate=30.0, sku=2, side=12)}
    there = {1: _lot('store', 8, rate=2.0), 2: _lot('store', 1, rate=30.0, sku=2, side=12)}
    for put_stop in range(1, 40):
        got = _choose(ful, there, values=(S, QUICK[1].but(put_stop=put_stop)))
        if got.stocked == {1}:
            break
    rack = {n: Rack(1, 2400.0, (24.0,)) for n in ('store', 'fulfillment')}
    here, away = Shelf(QUICK[1].but(put_stop=put_stop), [ful[1]], rack), Shelf(S, [there[2]], rack)
    want = 8 * (away.pick(there[1], besides=True) + away.put(there[1]) - here.pick(ful[1]) - here.put(ful[1]))
    assert got.stocked == {1} and got.worth[1][0] == pytest.approx(want)
    assert away.pick(there[1], besides=True) < Shelf(S, [], rack).pick(there[1], besides=True) - 1.0


def test_the_aisles_are_for_the_bins_an_item_takes_up_and_not_for_one_lot():
    cut = _cut(20, 60)
    plan = small._Plan({n: {o.sku: o for o in os_} for n, os_ in cut['orders'].items()}, {}, SETTINGS)
    o = cut['orders']['fulfillment'][0]
    packs = tuple(viable_storage_units(o, 1))
    kind = small.binkey_of(packs[0])
    lot = Lot(o, packs, (kind,), 1.0, 1.0, 5000)
    one = len(small.build_aisles({kind: 1}, 1.0, *plan.building[1:])[0].bins)
    assert plan.racks([lot, lot])[kind].aisles == math.ceil(10000 * SETTINGS['headroom'] / one) > 5


def test_units_in_a_bin_may_differ_between_the_channels():
    # Three to a bin in fulfillment, seven in the store: a filled bin saves for its own three.
    ful, there = {1: _lot('fulfillment', 3, rate=6.0)}, {1: _lot('store', 7, rate=6.0)}
    got = _choose(ful, there, values=QUICK)
    here, away = Shelf(QUICK[1], [ful[1]], {'fulfillment': Rack(1, 2400.0, (24.0,))}), Shelf(QUICK[0], [], {'store': Rack(1, 2400.0, (24.0,))})
    saved = away.pick(there[1], besides=True) + away.put(there[1]) - here.pick(ful[1]) - here.put(ful[1])
    assert got.worth[1] == (pytest.approx(3 * saved), 1, 2.0)


def test_saving_nothing_is_not_enough_and_the_worse_half_goes_first(monkeypatch):
    kinds = {name: Rack(1, 2400.0, (24.0,)) for name in ('store', 'fulfillment')}
    ful = {k: _lot('fulfillment', 1, sku=k) for k in range(1, 8)}
    saves, rounds = {1: 0.0, 2: -1.0, 3: -5.0, 4: -4.0, 5: 1e-6, 6: 9.0, 7: -3.0}, []

    class Told:
        """Fulfillment costs nothing and the store what is told; each round it tells of what is left."""
        def __init__(self, values, lots, racks):
            if values is F:
                rounds.append(sorted(lot.order.sku for lot in lots))
        def pick(self, lot, besides=False):
            return saves[lot.order.sku] if besides else 0.0
        def put(self, lot):
            return 0.0
    monkeypatch.setattr(stocking, 'Shelf', Told)
    got = choose(ful, lambda stocked: ({}, ful), {'store': S, 'fulfillment': F}, lambda lots: kinds)
    assert rounds == [[1, 2, 3, 4, 5, 6, 7], [1, 2, 5, 6], [1, 5, 6], [5, 6]] and got.stocked == {5, 6}
    # Space is only shared out among those that pay.
    rounds.clear()
    assert choose(ful, lambda stocked: ({}, ful), {'store': S, 'fulfillment': F}, lambda lots: kinds, 1 / 7).stocked == {6}
    assert rounds == [[1, 2, 3, 4, 5, 6, 7], [1, 2, 5, 6], [1, 5, 6], [5, 6], [6]]


def test_what_leaves_makes_it_dearer_for_the_rest(monkeypatch):
    """Two items share an aisle's walk.  One pays only while the other is there, and goes in a second round."""
    ful = {1: _lot('fulfillment', 8, rate=2.0), 2: _lot('fulfillment', 1, rate=30.0, sku=2, side=12)}
    there = {1: _lot('store', 8, rate=2.0), 2: _lot('store', 1, rate=30.0, sku=2, side=12)}
    seen, real = [], stocking.Shelf

    class Seen(real):
        def __init__(self, values, lots, racks):
            if values is not S:
                seen.append(sorted(lot.order.sku for lot in lots))
            super().__init__(values, lots, racks)
    monkeypatch.setattr(stocking, 'Shelf', Seen)
    # The second item's stop is dear; the first one's walk is, once alone.
    for put_stop in [x / 4 for x in range(2, 80)]:
        seen.clear()
        got = _choose(ful, there, values=(S, F.but(put_stop=put_stop)))
        if seen == [[1, 2], [1]] and not got.stocked:
            break
    else:
        pytest.fail('no such case')
    assert got.worth[1][0] < 0 and _choose({1: ful[1], 2: ful[2]}, there, values=(S, F)).stocked == {1, 2}


def test_short_shelves_go_to_the_most_saved_for_each_bin_a_day():
    # Alike but for how fast they sell, so a filled bin of each saves the same, and three bins each.
    ful = {k: _lot('fulfillment', 8, bins=3, rate=float(k), sku=k) for k in range(1, 6)}
    there = {k: _lot('store', 8, bins=3, rate=float(k), sku=k) for k in ful}
    everything = _choose(ful, there, values=QUICK)
    assert everything.stocked == set(ful) and max(v for v, *_ in everything.worth.values()) < 1.01 * min(v for v, *_ in everything.worth.values())
    assert [sorted(_choose(ful, there, space, values=QUICK).stocked) for space in (1.0, 0.8, 0.79, 0.2, 0.19, 0.0)] == [
        [1, 2, 3, 4, 5], [2, 3, 4, 5], [3, 4, 5], [5], [], []]
    # For each bin, not for the item or for each filling: 2 sells twice as fast from four times the bins.
    pair = {1: _lot('fulfillment', 8, bins=1, rate=1.0), 2: _lot('fulfillment', 8, bins=4, rate=2.0, sku=2)}
    away = {1: _lot('store', 8, rate=1.0), 2: _lot('store', 8, rate=2.0, sku=2)}
    assert _choose(pair, away, 0.8, values=QUICK).stocked == {1}
    # One too big for the room left does not keep out a smaller one.
    ful[4] = _lot('fulfillment', 8, bins=9, rate=4.0 * 3, sku=4)
    there[4] = _lot('store', 8, bins=9, rate=4.0 * 3, sku=4)
    assert sorted(_choose(ful, there, 7 / 21, values=QUICK).stocked) == [3, 5]
    with pytest.raises(ValueError, match='space'):
        _choose(ful, there, -0.1)
    assert _choose({}, {}).stocked == frozenset()


# ── sold and not stocked ─────────────────────────────────────────────────────────────────────

def _store_only(level=(2, 10), lead=1):
    """Item 1 is sold by both and stocked by the store; item 2 is fulfillment's own."""
    store, ful = _channel('store', {1: level}), _channel('fulfillment', {1: (0, 1), 2: (1, 4)})
    del ful.stock.levels[1]
    site = Site([store, ful], Receiving(dock_pallets=100.0, lead_days=lambda n: lead), packers=1, day_seconds=36_000.0)
    site.stock_up(random.Random(1))
    return site


def test_the_store_fills_all_of_its_orders():
    site = _store_only()
    shop, ful = (c.stock for c in site.channels)
    assert ful.given[1] == 0 and _on_shelf_after_opening(site) == (10, 0)
    d = site.run_day({'fulfillment': {1: 3}, 'store': {1: 2}})
    assert (d.from_store, d.missed) == (3, {'store': 0, 'fulfillment': 0}) and d.picked == {'store': 5, 'fulfillment': 0}
    assert d.ordered == {'store': 2, 'fulfillment': 3} and site.receiving.units() == {} and d.moved == 0
    # The store has five; its own two come first, and one of fulfillment's four waits, missed once and owed.
    d = site.run_day({'fulfillment': {1: 4}, 'store': {1: 2}})
    assert (d.from_store, d.missed) == (3, {'store': 0, 'fulfillment': 1}) and ful.owed[1] == 1
    # The debt is bought for too: ten for the shelf and one owed.
    assert site.receiving.units() == {1: 11}
    # All of a lot is the store's, whatever fulfillment owes, and the store pays the debt from it.
    for _ in range(3):
        d = site.run_day({})
        assert d.missed['fulfillment'] == 0 and ful.given[1] == ful.sold[1]
    assert site.stock.share(1, 0) == {'store': 0} and site.packing.on_carts('fulfillment').get(1, 0) == 0
    assert shop.stands_at(1) == 11 or (shop.stands_at(1), ful.owed[1]) == (10, 0)


def _on_shelf_after_opening(site):
    for c in site.channels:
        c.stock.open_day()
    return _on_shelf(site)


def test_when_to_buy_counts_what_fulfillment_owes():
    site = _store_only(level=(4, 10))
    shop, ful = (c.stock for c in site.channels)
    shop.sold[1] = 5                                                # five left, one above the point
    assert site.stock.reorder() == []
    ful.owed[1] = 1
    assert site.stock.reorder() == [Restock(1, 6, 216)] and site.stock.reorder() == []


def test_nothing_is_moved_to_a_shelf_it_does_not_have():
    site = _store_only()
    site.stock.store_keeps = 'point'
    site.channels[1].stock.owed[1] = 3
    assert site.stock.to_move() == []


# ── the small warehouse ──────────────────────────────────────────────────────────────────────

SETTINGS = {**small.DEFAULTS, 'days': 12, 'warm': 2, 'store_lines': 0.2, 'ful_lines': 1.0, 'history_days': 80, 'coverage_days': 4.0,
            'aisle_bays': 10, 'aisle_levels': 4}


def test_the_store_plans_for_the_orders_it_will_fill():
    cut = _cut(20, 60)
    site, _ = small.build(cut, Strategy(), {**SETTINGS, 'ful_space': 0.4})
    everything, _ = small.build(cut, Strategy(), {**SETTINGS, 'stocks': 'all'})
    shop, ful = (c.stock for c in site.channels)
    sold, stocked = set(ful.orders), set(ful.levels)
    assert set() < stocked < sold and set(shop.levels) == set(shop.orders)
    book = {c.name: c.prices.book.demand for c in site.channels}
    rate = lambda name, sku: book[name][sku].lines * book[name][sku].units
    before = everything.channels[0].stock.levels
    for sku in shop.levels:
        if sku in sold - stocked:
            there = everything.channels[1].stock.levels[sku]
            assert shop.levels[sku] == (before[sku][0] + there[0], before[sku][1] + there[1])     # what the two would hold
            assert shop.levels[sku][1] >= 4.0 * (rate('store', sku) + rate('fulfillment', sku)) - 1
        else:
            assert shop.levels[sku] == before[sku]
    assert {s: ful.levels[s] for s in stocked} == {s: everything.channels[1].stock.levels[s] for s in stocked}
    # The dock is for the same goods, whoever keeps them, and the shelves only for what is kept.
    assert site.receiving.dock_pallets == everything.receiving.dock_pallets
    assert site.channels[1].shelves.n_bins < everything.channels[1].shelves.n_bins
    bins = lambda levels: sum(len(viable_storage_units(ful.orders[s], up_to)) for s, (_at, up_to) in levels.items())
    assert bins(ful.levels) <= 0.4 * bins(everything.channels[1].stock.levels)


def test_leaving_items_to_the_store_does_not_cost_availability():
    """The rule that comes before any saving.  The same orders and trailers, over four seeds."""
    cut, missed = _cut(20, 60), {}
    for how in ({'stocks': 'all'}, {'ful_space': 0.5}, {'ful_space': 0.0}):
        missed[tuple(how.items())] = sum(sum(sum(d['missed'].values()) for d in small.run(
            cut, Strategy(), {**SETTINGS, **how, 'days': 40, 'seed': seed, 'coverage_days': 8.0})['days']) for seed in range(1, 5))
    stocked, half, none = missed.values()
    assert stocked > 100 and half <= stocked and none <= stocked


def test_the_choice_goes_by_the_times_given_and_a_wrong_word_is_refused():
    cut = _cut(20, 60)
    pick = lambda values=None, **how: small.build(cut, Strategy(), {**SETTINGS, **how}, values)[0].stocking
    usual = small.usual_values(SETTINGS)
    dear = {**usual, 'fulfillment': usual['fulfillment'].but(stop_s=600)}
    assert pick()['stocked'] > 40 and pick(dear)['stocked'] == 0
    assert pick({**usual, 'fulfillment': usual['fulfillment'].but(shelved_s=6000)})['stocked'] == 0
    with pytest.raises(ValueError, match='worth or all'):
        pick(stocks='alll')


def test_the_plan_prices_fulfillments_own_orders_in_the_store():
    cut = _cut(20, 60)
    s = {**SETTINGS, 'headroom': 1.25}
    seen, real = [], small.choose
    small.choose = lambda *a: seen.append(a) or real(*a)
    try:
        site, _ = small.build(cut, Strategy(), s)
    finally:
        small.choose = real
    ful, store, _times, racks, space = seen[0]
    known = {c.name: c.prices.book.demand for c in site.channels}
    sku = max(ful, key=lambda k: known['fulfillment'][k].lines)
    others = frozenset(ful) - {sku}
    d = known['fulfillment'][sku]
    for stocked in (frozenset(ful), others):
        kept, orders = store(stocked)
        away = orders[sku]
        assert (away.rate, away.visit) == (d.lines * d.units, d.visit) != (kept[sku].rate, kept[sku].visit)
        assert away.order is cut['orders']['store'][[o.sku for o in cut['orders']['store']].index(sku)]
        assert away.bins == store(others)[0][sku].bins >= store(frozenset(ful))[0][sku].bins       # as it would be held there
    # A lot is what is sold from the level to the reorder point, and half a visit; its bins are for the level.
    at, up_to = site.channels[1].stock.levels[sku]
    assert sum(p.quantity for p in ful[sku].packs) == max(1, min(up_to, round(up_to - at + d.visit / 2)))
    assert ful[sku].bins == len(viable_storage_units(site.channels[1].stock.orders[sku], up_to))
    # And the building is as big as the one that is built, headroom and all.
    assert sum(r.aisles for r in racks([ful[k] for k in ful]).values()) == pytest.approx(len(site.channels[1].shelves.aisles), abs=1)


def test_a_site_of_one_or_two_items():
    """Where the store may keep nothing in a kind of bin that fulfillment's orders would need there."""
    cut = _cut(20, 60)
    for skus in ({100}, {101}, {102, 5}, {103, 104}, {110, 7}):
        few = {'orders': {n: [o for o in os_ if o.sku in skus] for n, os_ in cut['orders'].items()}, 'lift': {'store': {}, 'fulfillment': {}}}
        for lines in (0.05, 0.9, 6.0):
            assert len(small.run(few, Strategy(), {**SETTINGS, 'days': 3, 'ful_lines': lines})['days']) == 3


def test_a_site_runs_whatever_fulfillment_stocks():
    """The site itself refuses a day whose units do not add up."""
    cut, seen = _cut(20, 60), {}
    for how in ({'stocks': 'all'}, {}, {'ful_space': 0.5}, {'ful_space': 0.0},
                {'ful_space': 0.5, 'day_hours': 0.3, 'packers': 1, 'dock_load': 1.3, 'store_keeps': 'point'}):
        r = small.run(cut, Strategy(bins='least' if how == {'ful_space': 0.5} else 'naive'), {**SETTINGS, **how})
        s = r['stocking']
        seen[tuple(how.items())] = s['stocked'], sum(d['from_store'] for d in r['days']), sum(d['ordered']['fulfillment'] for d in r['days'])
        assert s['stocked'] == sum(yes for _sku, yes, *_ in s['worth']) or how == {'stocks': 'all'}
        assert small.table([r]).splitlines()[-2].split() == ['fulfillment', 'items', 'stocked', str(s['stocked'])]
    all_, worth, half, none, _busy = seen.values()
    assert all_[0] == s['sold'] >= worth[0] > half[0] > none[0] == 0 and all_[2] == none[2]
    # With no shelf of its own every order it fills is picked in the store.
    r = small.run(cut, Strategy(), {**SETTINGS, 'ful_space': 0.0})
    assert all(d['picked']['fulfillment'] == 0 and d['aisles_picked']['fulfillment'] == 0 for d in r['days'])
    assert r['bins']['fulfillment'] == 0 and none[1] >= 0.9 * none[2]
    assert small.run(cut, Strategy(), {**SETTINGS, 'ful_space': 0.0})['days'] == r['days']


def test_with_no_item_in_common_fulfillment_stocks_all_it_sells():
    r = small.run(_cut(20, 60, shared='none'), Strategy(), {**SETTINGS, 'shared': 'none'})
    assert r['stocking'] == {'rule': 'worth', 'sold': 62, 'stocked': 62, 'worth': []} or r['stocking']['sold'] == r['stocking']['stocked'] > 50


def test_the_choice_does_not_depend_on_the_strategy_or_the_days_run():
    cut = _cut(20, 60)
    pick = lambda bins='naive', **how: small.build(cut, Strategy(bins=bins), {**SETTINGS, 'ful_space': 0.6, **how})[0].stocking['worth']
    assert pick() == pick('share') == pick(days=3) == pick(opening='own') != pick(seed=2)


def test_the_times_it_goes_by_are_near_what_a_run_comes_to():
    """A coarse check that nothing is missing, not a fit: hours a day of picking and cart changes in fulfillment."""
    cut, s = _cut(20, 120), {**SETTINGS, 'days': 30, 'warm': 10, 'stocks': 'all', 'aisle_bays': 25}
    site, _ = small.build(cut, Strategy(), s)
    c = site.channels[1]
    plan = small._Plan({n: {o.sku: o for o in os_} for n, os_ in cut['orders'].items()}, {x.name: x.prices.book.demand for x in site.channels}, s)
    lots = plan.lots('fulfillment', frozenset(plan.shared))
    shelf = Shelf(c.values, list(lots.values()), plan.racks(lots.values()))
    r = small.run(cut, Strategy(), s)
    got = sum(h for d in r['days'][10:] for dept, ch, _a, h in d['hours'] if ch == 'fulfillment' and dept in ('picking', 'cart swaps')) / 20
    assert sum(shelf.pick(lot) * lot.rate for lot in lots.values()) / 3600 == pytest.approx(got, rel=0.2)


def test_the_number_stocked_can_be_traced():
    cut = _cut(20, 60)
    record = {**small.run(cut, Strategy(), {**SETTINGS, 'ful_space': 0.5}), 'id': 'x', 'code': {
        'commit': 'c', 'changed_since': False, 'sources': 's', 'python': '3', 'numpy': '1'}}
    text = results.trace(record, 'fulfillment', 'items stocked')
    s = record['stocking']
    assert f'fulfillment items stocked = {s["stocked"]}\nof {s["sold"]} it sells' in text and 'ful_space 0.5' in text
    # Sorted by what decides where space is short: saved for each bin a day.  The five lowest and highest are shown.
    rows = sorted(s['worth'], key=lambda row: (row[2] * row[4] / row[3], row[0]))
    shown = [ln.split() for ln in text.split('for each a day\n')[1].splitlines()[:10]]
    assert [ln[0] for ln in shown] == [str(row[0]) for row in rows[:5] + rows[-5:]]
    for ln, row in zip(shown, rows[:5] + rows[-5:]):
        assert ln[1:4] == ['yes' if row[1] else 'no', f'{row[2]:.1f}', 's'] and float(ln[6]) == pytest.approx(row[2] * row[4] / row[3], rel=0.01)
    assert f'({len(rows) - 10} between them' in text
    assert max(r[2] * r[4] / r[3] for r in rows if not r[1]) <= max(r[2] * r[4] / r[3] for r in rows if r[1])
    # Results saved before there was a choice are read all the same.
    old = {k: v for k, v in record.items() if k != 'stocking'}
    assert small.table([old]).splitlines() == [ln for ln in small.table([record]).splitlines() if 'items stocked' not in ln]
    with pytest.raises(ValueError, match='not a line'):
        results.trace(old, 'fulfillment', 'items stocked')
    record = {**record, 'stocking': {'rule': 'all', 'sold': 3, 'stocked': 3, 'worth': []}}
    assert "stocks is 'all'" in results.trace(record, 'fulfillment', 'items stocked')
    with pytest.raises(ValueError, match='not a line'):
        results.trace(record, 'store', 'items stocked')
