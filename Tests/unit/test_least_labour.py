"""The least-labour rule (`Warehouse/placement/least_labour.py`) and the prices it reads
(`Optimization/simconfig/models/load.py`): by hand, and against every possible plan of small loads."""
from __future__ import annotations

import itertools
import dataclasses
import math
import random
from types import SimpleNamespace

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.simconfig import tasks
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.models import pick
from Optimization.simconfig.models.load import AisleBook, Demand, Prices
from Warehouse.picking.Pick import PickConfig
from Warehouse.placement.least_labour import _Cost, _sequence, least_labour
from Warehouse.placement.naive import Put

FF = tasks.channel_values(fulfillment_pick_config(), 'fulfillment', lane=2400.0)
STORE = tasks.channel_values(PickConfig(**{k: v for k, v in store().items() if k != 'name'}), 'store')


def _bin(aisle, bay, level, step=(16, 12)):
    return SimpleNamespace(location=(aisle, bay, level), x_phys=step[0] * bay - step[0] // 2,
                           y_phys=step[1] * level - step[1] // 2)


def _unit(sku, category='fulfillment', *, size='a', weight=5.0, volume=500.0, quantity=2):
    return SimpleNamespace(size=size, quantity=quantity, unit_category=category,
                           order=SimpleNamespace(sku=sku, weight=weight, volume=lambda: volume))


def _by_aisle(bins):
    out = {}
    for b in bins:
        out.setdefault(b.location[0], []).append(b)
    return out


def _plan(load, bins, prices, **kw):
    """`bins`: size -> its free bins; a unit's `size` lists the sizes that fit it, smallest first.  Returns the plan and what it held."""
    held = []
    p = least_labour(load, lambda u: [_by_aisle(bins[s]) for s in u.size], lambda u, b: held.append((u, b)), prices.reach,
                     prices.picking, prices.trip, prices.digging, one_way=bool(prices.values.lane), **kw)
    assert [(id(u), id(b)) for u, b in held] == [(id(q.unit), id(q.bin)) for q in p.puts if q.bin]
    return p


# ── the chance an aisle is already open ──────────────────────────────────────────────────────

DEMAND = {'s': Demand(0.1, 2.0), 'busy': Demand(1.0, 1.0), 'slow': Demand(0.2, 1.0),
          'mate': Demand(0.2, 1.0)}


def test_the_chance_of_opening_an_aisle_alone():
    book = AisleBook(DEMAND, lift=lambda s, i: 5.0 if i == 'mate' else 1.0)
    assert book.visit('s', 1, 100.0) == (1.0, 0.0)                      # an empty aisle
    book.add('slow', 1, 40.0)
    book.add('s', 1, 60.0)                                              # its own packs do not count
    assert book.visit('s', 1, 100.0)[0] == pytest.approx(math.exp(-0.2))
    book.add('mate', 2, 40.0)                                           # as slow, but ordered with s
    assert book.visit('s', 2, 100.0)[0] == pytest.approx(math.exp(-1.0))
    book.remove('mate', 2, 40.0)
    assert book.visit('s', 2, 100.0) == (1.0, 0.0)


def test_the_walk_past_the_farthest_other_stop():
    # `busy` at 40 in, `slow` at 70 in; a visit to 100 in.
    #   slow comes (1 - e^-0.2):                 30 in past it
    #   only busy comes e^-0.2 (1 - e^-1):       60 in
    #   nobody e^-1.2:                           alone, all 100 in
    book = AisleBook(DEMAND)
    book.add('busy', 1, 40.0)
    book.add('slow', 1, 70.0)
    alone, reach = book.visit('s', 1, 100.0)
    slow, busy = 1 - math.exp(-0.2), 1 - math.exp(-1.0)
    assert alone == pytest.approx(math.exp(-1.2))
    assert reach * (1 - alone) == pytest.approx(30 * slow + 60 * (1 - slow) * busy)
    assert book.visit('s', 1, 30.0)[1] == pytest.approx(0.0)            # nearer than either


def test_fair_shares_add_up_to_the_aisles_opened():
    # three items, 0.5 + 1 + 0.2 lines a day: each line's share of the opening, times the lines
    lines = {'a': 0.5, 'b': 1.0, 'c': 0.2}
    book = AisleBook({k: Demand(v, 1.0) for k, v in lines.items()})
    for k, x in (('a', 10.0), ('b', 50.0), ('c', 90.0)):
        book.add(k, 1, x)
    rng, days = random.Random(8), 60_000
    paid = opened = 0.0
    for _ in range(days):
        out = [k for k, v in lines.items() if rng.random() < v / 10]       # rare enough to be Poisson
        opened += bool(out)
    small_book = AisleBook({k: Demand(v / 10, 1.0) for k, v in lines.items()})
    for k, x in (('a', 10.0), ('b', 50.0), ('c', 90.0)):
        small_book.add(k, 1, x)
        paid += lines[k] / 10 * small_book.visit(k, 1, x, pick.fair_share)[0]
    assert paid == pytest.approx(opened / days, rel=0.03)
    # and in a busy aisle a pack still pays, where the chance of being alone is next to nothing
    book.demand['b'] = Demand(20.0, 1.0)
    book._others.clear()
    assert book.visit('a', 1, 10.0)[0] < 1e-6 < 0.04 < book.visit('a', 1, 10.0, pick.fair_share)[0]


def test_an_item_kept_in_two_places_counts_once_at_the_farther_one():
    book = AisleBook(DEMAND)
    book.add('busy', 1, 20.0)
    book.add('busy', 1, 80.0)
    alone, reach = book.visit('s', 1, 100.0)
    assert (alone, reach) == pytest.approx((math.exp(-1.0), 20.0))


# ── a pallet ─────────────────────────────────────────────────────────────────────────────────

def _store_prices(weight_free=False):
    values = STORE.but(cw=0.0, cv=0.0) if weight_free else STORE
    return Prices(values, AisleBook({'s': Demand(1.0, 1.0)}))


def test_a_pallet_takes_a_farther_bin_when_the_picker_gains_more():
    # Level 3 at bay 1 or the floor at bay 20 of the same empty aisle.  40 units, 1 a visit.
    # putter:  2 ft + 10 ft up = 2/3 + 5 + 45 s = 50.67 s;   78 ft along + 2 ft up = 26 + 1 + 33 s = 60 s
    # picker a visit:  2/3 + 5 + 1.2 x 15.5 = 24.27 s;       26 + 1 + 15.5 = 42.5 s
    high, far = _bin(1, 1, 3, (48, 48)), _bin(1, 20, 1, (48, 48))
    unit, prices = _unit('s', 'pallet', quantity=40), _store_prices(weight_free=True)
    p = _plan([unit], {'a': [high, far]}, prices)
    assert p.puts[0].bin is high and p.seconds == pytest.approx(50.6667 + 40 * 24.2667, abs=0.01)
    # Goods that take 60 s each to handle turn it round: 1.2 x 60 against 60 is 12 s more a visit,
    # still less than the 18.2 s of walking; at 120 s it is 24 s more.
    for hands, want in ((60.0, high), (120.0, far)):
        heavy = Prices(STORE.but(cw=hands / 8.0, cv=0.0), prices.book)         # 4^1.5 = 8
        assert _plan([_unit('s', 'pallet', quantity=40, weight=4.0)], {'a': [high, far]},
                     heavy).puts[0].bin is want


def test_a_pallet_choice_is_the_least_there_is():
    rng = random.Random(5)
    demand = {i: Demand(rng.uniform(0.02, 2.0), rng.randint(1, 3)) for i in range(30)}
    for _ in range(40):
        book = AisleBook(demand)
        for i in range(30):
            book.add(i, rng.randint(1, 4), rng.uniform(0, 2400))
        prices = Prices(STORE, book)
        bins = [_bin(a, b, lv, (48, 48)) for a in range(1, 5) for b in range(1, 51)
                for lv in range(1, 11) if rng.random() < 0.05]
        unit = _unit(rng.randrange(30), 'pallet', weight=rng.uniform(1, 60), quantity=rng.randint(3, 40))
        p = _plan([unit], {'a': bins}, prices)
        assert p.seconds == pytest.approx(min(
            prices.reach(unit, b, 0, 0) + prices.picking(unit, b) for b in bins))
        assert p.seconds <= p.naive_seconds


# ── a cart ───────────────────────────────────────────────────────────────────────────────────

def test_goods_ordered_together_draw_a_pack_to_their_aisle_when_it_pays():
    # Aisles 1 and 2 are equally busy; aisle 2 holds an item ordered with s ten times as often as
    # chance.  Either aisle is one 100 s walk for the putter, so only the picker's side differs.
    demand = {'s': Demand(0.5, 1.0), 'x': Demand(0.2, 1.0), 'mate': Demand(0.2, 1.0)}
    bins = {'a': [_bin(1, 1, 1), _bin(2, 1, 1)]}
    for lift, want in ((1.0, 1), (10.0, 2)):
        book = AisleBook(demand, lambda s, i: lift if i == 'mate' else 1.0)
        book.add('x', 1, 8.0)
        book.add('mate', 2, 8.0)
        p = _plan([_unit('s', quantity=4)], bins, Prices(FF, book))
        assert p.puts[0].bin.location[0] == want
    # 4 visits x 100 s x (e^-0.2 - e^-2), and the same share of 6 in up and down
    assert p.naive_seconds - p.seconds == pytest.approx(
        4 * 100.25 * (math.exp(-0.2) - math.exp(-2)) - 4 * 0.125 * (math.exp(-0.2) - math.exp(-2)))


def test_a_second_aisle_is_walked_only_when_the_picking_saved_covers_it():
    # The naive putter puts both packs in quiet aisle 1.  s1 would save up to 100 s a visit in busy
    # aisle 2, and the extra aisle costs the putter 100 s: not worth it for 1 visit, worth it for 5.
    demand = {'s0': Demand(0.1, 1.0), 's1': Demand(0.1, 1.0), 'busy': Demand(9.0, 1.0)}
    book = AisleBook(demand)
    book.add('busy', 2, 8.0)
    for visits, aisles in ((1, {1}), (5, {1, 2})):
        load = [_unit('s0', quantity=1), _unit('s1', size='b', quantity=visits)]
        bins = {'a': [_bin(1, 1, 1)], 'b': [_bin(1, 2, 1), _bin(2, 1, 1)]}
        p = _plan(load, bins, Prices(FF, book))
        assert {q.bin.location[0] for q in p.puts} == aisles


def test_the_step_by_step_cost_is_the_cost_of_the_whole_trip():
    """The search prices a plan from remembered steps; `trip` prices it from the start."""
    rng = random.Random(12)
    for values, category in ((FF, 'fulfillment'), (STORE, 'singleton')):
        prices = Prices(values, AisleBook({i: Demand(0.3, 2.0) for i in range(12)}))
        for _ in range(60):
            load = [_unit(i, category, quantity=rng.randint(1, 5), weight=rng.uniform(1, 30)) for i in range(12)]
            spots = rng.sample([(a, b, lv) for a in range(1, 4) for b in range(1, 140) for lv in range(1, 6)], 11)
            where = {id(u): _bin(*at, (16, 12 if values.lane else 48)) for u, at in zip(load, spots)}
            puts = _sequence(where, load)                       # the last pack has no bin
            whole = prices.trip(puts) + sum(prices.picking(p.unit, p.bin) for p in puts)
            assert _Cost(load, prices.reach, prices.picking, prices.trip, prices.digging)(
                where) == pytest.approx(whole, rel=1e-9)


def _every_plan(load, bins, prices):
    """The least total over every way of giving the load bins and every order of the aisles, each
    aisle worked outwards."""
    best = math.inf
    for chosen in itertools.product(*(bins[u.size] for u in load)):
        if len({id(b) for b in chosen}) < len(load):
            continue
        picking = sum(prices.picking(u, b) for u, b in zip(load, chosen))
        for aisles in itertools.permutations({b.location[0] for b in chosen}):
            left, puts = list(range(len(load))), []
            for i in sorted(left, key=lambda i: (aisles.index(chosen[i].location[0]), chosen[i].location)):
                puts.append(Put(load[i], chosen[i], needed=i != left[0]))
                left.remove(i)
            best = min(best, prices.trip(puts) + picking)
    return best


@pytest.mark.parametrize('values, category', [(FF, 'fulfillment'), (STORE, 'singleton')])
def test_a_cart_plan_lies_between_the_best_possible_and_the_naive_put(values, category):
    rng = random.Random(9)
    demand = {i: Demand(rng.uniform(0.02, 1.5), 1.0) for i in range(20)}
    saved = possible = better = 0.0
    for _ in range(12):
        book = AisleBook(demand, lambda s, i: 6.0 if (s + i) % 5 == 0 else 1.0)
        for i in range(20):
            book.add(i, rng.randint(1, 4), rng.uniform(0, 2300))
        prices = Prices(values, book)
        step = (16, 12) if values.lane else (16, 48)
        bins = {s: [_bin(a, rng.randint(1, 140), rng.randint(1, 5), step) for a in aisles for _ in (0, 1)]
                for s, aisles in (('a', (1, 2)), ('b', (3, 4)))}
        load = [_unit(rng.randrange(20), category, size=rng.choice('ab'), quantity=rng.randint(1, 6),
                      weight=rng.uniform(1, 30)) for _ in range(3)]
        p = _plan(load, bins, prices)
        least = _every_plan(load, bins, prices)
        assert least - 1e-6 <= p.seconds <= p.naive_seconds + 1e-6
        puts = [q for q in p.puts if q.bin]
        assert p.seconds == pytest.approx(prices.trip(puts) + sum(prices.picking(q.unit, q.bin) for q in puts))
        better += p.seconds < p.naive_seconds - 1e-6
        saved += p.naive_seconds - p.seconds
        possible += p.naive_seconds - least
    assert better >= 6 and saved > 0.95 * possible        # it does something, and nearly all there is


def test_the_same_load_always_gets_the_same_plan():
    book = AisleBook({i: Demand(0.3, 1.0) for i in range(6)})
    bins = {'a': [_bin(a, b, 1) for a in (3, 1, 2) for b in (5, 2, 9)]}
    prices = Prices(FF, book)
    load = [_unit(i) for i in range(5)]
    one = [(q.unit.order.sku, q.bin.location) for q in _plan(load, bins, prices).puts]
    two = [(q.unit.order.sku, q.bin.location)
           for q in _plan(load, {'a': bins['a'][::-1]}, prices).puts]
    assert one == two


def test_a_larger_bin_is_used_when_the_smaller_ones_run_out_and_not_before():
    # two packs, one small bin; the larger bins are in the busy aisle, which picking would prefer
    book = AisleBook({0: Demand(0.1, 1.0), 1: Demand(0.1, 1.0), 'busy': Demand(9.0, 1.0)})
    book.add('busy', 2, 8.0)
    bins = {'a': [_bin(1, 1, 1)], 'b': [_bin(2, 1, 1), _bin(2, 2, 1)]}
    p = _plan([_unit(i, size='ab', quantity=6) for i in (0, 1)], bins, Prices(FF, book))
    assert sorted(q.bin.location[0] for q in p.puts) == [1, 2]
    alone = _plan([_unit(0, size='ab', quantity=6)], bins, Prices(FF, book))
    assert alone.puts[0].bin.location == (1, 1, 1)


def test_a_pack_with_no_bin_stays_behind_and_nothing_is_dug_out_from_under_it():
    # four equal bays in one aisle, so nothing can be improved; 1 has no bin, so the cart leaves without it
    prices = Prices(FF, AisleBook({i: Demand(0.3, 1.0) for i in range(4)}))
    load = [_unit(0), _unit(1, size='b'), _unit(2), _unit(3)]
    p = _plan(load, {'a': [_bin(1, b, 1) for b in range(1, 5)], 'b': []}, prices)
    assert [(q.unit.order.sku, q.needed) for q in p.puts if q.bin] == [(0, False), (2, False), (3, False)]
    assert p.seconds == p.naive_seconds


def test_a_new_aisle_is_found_however_many_are_already_on_the_trip():
    # eight packs fill the front of aisles 1 to 8; the ninth can go deep into aisle 8 or to the
    # front of empty aisle 9
    prices = Prices(STORE, AisleBook({i: Demand(0.1, 1.0) for i in range(9)}))
    load = [_unit(i, 'singleton', size=str(min(i, 8))) for i in range(9)]
    bins = {str(i): [_bin(i + 1, 1, 1, (16, 48))] for i in range(8)}
    bins['8'] = [_bin(8, 140, 1, (16, 48)), _bin(9, 1, 1, (16, 48))]
    p = _plan(load, bins, prices)
    assert {q.unit.order.sku: q.bin.location for q in p.puts}[8] == (9, 1, 1)


def test_the_extra_walk_past_other_stops_reaches_the_price():
    # `busy` is all but certain to be out at 40 in: a visit to 400 in walks 360 in past it, 10 s
    prices = Prices(STORE, AisleBook({'s': Demand(1.0, 1.0), 'busy': Demand(50.0, 1.0)}))
    prices.book.add('busy', 1, 40.0)
    unit, near, far = _unit('s', 'singleton', quantity=1), _bin(1, 3, 1), _bin(1, 25, 1)
    far.x_phys, near.x_phys = 400.0, 40.0
    assert prices.picking(unit, far) - prices.picking(unit, near) == pytest.approx(10.0)


def test_what_does_not_fit_is_returned_without_a_bin():
    prices = Prices(FF, AisleBook({i: Demand(0.3, 1.0) for i in range(3)}))
    p = _plan([_unit(i) for i in range(3)], {'a': [_bin(1, 1, 1), _bin(2, 1, 1)]}, prices)
    assert [q.bin is None for q in p.puts] == [False, False, True]
    empty = _plan([_unit(0)], {'a': []}, prices)
    assert empty.puts[0].bin is None and empty.seconds == empty.naive_seconds == 0.0
    with pytest.raises(ValueError, match='twice'):
        _plan([_unit(0)] * 2, {'a': [_bin(1, 1, 1)]}, prices)
    with pytest.raises(ValueError, match='look'):
        _plan([], {}, prices, look=0)
    with pytest.raises(ValueError, match='by itself'):
        _store_prices().trip([SimpleNamespace(unit=_unit('s', 'pallet'), bin=_bin(1, 1, 1))] * 2)


def test_a_pallets_trip_in_a_one_way_aisle_has_its_way_out():
    lane = dataclasses.replace(STORE, lane=2400.0)
    prices, unit, bin_ = Prices(lane, AisleBook({'s': Demand(1.0, 1.0)})), _unit('s', 'pallet'), _bin(1, 20, 3, (48, 48))
    out = lane.seconds(tasks.WAY_OUT, walked=2400.0 - bin_.x_phys, lifted=bin_.y_phys)
    assert prices.trip([Put(unit, bin_)]) == pytest.approx(prices.reach(unit, bin_, 0.0, 0.0) + out)


def test_a_rule_is_not_told_of_the_walk_between_aisles():
    """A busy aisle a long way along is worth going to, whether or not the walk there is charged."""
    demand, where = {'s0': Demand(0.1, 1.0), 's1': Demand(0.1, 1.0), 'busy': Demand(9.0, 1.0)}, []
    for share in (0.0, 1.0):
        book = AisleBook(demand)
        book.add('busy', 200, 8.0)
        load = [_unit('s0', quantity=1), _unit('s1', size='b', quantity=5)]
        bins = {'a': [_bin(1, 1, 1)], 'b': [_bin(1, 2, 1), _bin(200, 1, 1)]}
        where.append([p.bin.location for p in _plan(load, bins, Prices(FF.but(between_aisles=share), book)).puts])
    assert where[0] == where[1] and where[0][-1][0] == 200
