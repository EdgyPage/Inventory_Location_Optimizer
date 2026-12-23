"""The naive put (`Warehouse/placement/naive.py`) and what it costs end to end.

Tiny sections with real distances: fulfillment bays are 16 in wide with 12 in shelves, store bays and
levels 48 in."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.simconfig import tasks
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.models.load import AisleBook, Prices
from Optimization.simconfig.models.put import cart_trip, stops_of
from Warehouse.picking.Pick import PickConfig
from Warehouse.placement.naive import naive_put

FF = tasks.channel_values(fulfillment_pick_config(), 'fulfillment', lane=2400.0).but(cw=0.0, cv=0.0)
STORE = tasks.channel_values(PickConfig(**{k: v for k, v in store().items() if k != 'name'}), 'store')


def by_aisle(bins):
    out = {}
    for b in bins:
        out.setdefault(b.location[0], []).append(b)
    return out


class Bins:
    """Free bins by size, each given as `(aisle, bay, level)`."""

    def __init__(self, step=(16, 12), **sizes):
        self.free = {s: [SimpleNamespace(location=loc, x_phys=step[0] * loc[1] - step[0] // 2,
                                         y_phys=step[1] * loc[2] - step[1] // 2)
                         for loc in locs] for s, locs in sizes.items()}

    def __call__(self, unit):
        return [by_aisle(self.free[unit.size])]

    def hold(self, unit, bin_):
        self.free[unit.size].remove(bin_)


def _unit(sku, size, category='fulfillment', weight=1.0, volume=5_000.0):
    return SimpleNamespace(size=size, quantity=1, unit_category=category,
                           order=SimpleNamespace(sku=sku, weight=weight, volume=lambda: volume))


def _put(bins, sizes, values=FF, category='fulfillment', **kw):
    puts = naive_put([_unit(i, s, category) for i, s in enumerate(sizes)], bins, bins.hold,
                     Prices(values, AisleBook({})).reach, **kw)
    return [(p.unit.order.sku, p.bin and p.bin.location, p.needed) for p in puts], puts


def test_a_fulfillment_cart_fills_a_bay_before_the_next():
    # a shelf up is 12 in at 4 ft/s = 1/4 s, a bay along 16 in at 2 ft/s = 2/3 s
    bins = Bins(small=[(3, 1, 1), (1, 2, 1), (1, 1, 2), (1, 1, 1)])
    got, _ = _put(bins, ['small'] * 4, one_way=True)
    assert [loc for _, loc, _ in got] == [(1, 1, 1), (1, 1, 2), (1, 2, 1), (3, 1, 1)]
    assert bins.free['small'] == []


def test_a_store_pallet_goes_along_the_floor_before_going_up():
    # a level up is 2 s of lift and 6 s of setting down; a bay along is 4 ft at 3 ft/s = 1 1/3 s
    # so six bays along cost what one level up does, and that tie goes to the nearer bay.
    upper = [(1, bay, level) for bay in range(1, 12) for level in range(2, 7)]
    for first_free_on_floor, want in ((1, (1, 1, 1)), (6, (1, 6, 1)), (7, (1, 1, 2)), (8, (1, 1, 2))):
        floor = [(1, bay, 1) for bay in range(first_free_on_floor, 12)]
        got, _ = _put(Bins(step=(48, 48), pallet=upper + floor), ['pallet'], STORE, 'pallet')
        assert got[0][1] == want


def test_the_nearest_aisle_comes_before_a_quicker_bin_farther_on():
    # aisle 1 has only a high, deep bin left; aisle 2 is empty from the floor up
    got, _ = _put(Bins(small=[(2, 1, 1), (1, 90, 5)]), ['small'])
    assert got[0][1] == (1, 90, 5)


MIXED = dict(small=[(1, b, 1) for b in range(1, 9)], large=[(2, b, 1) for b in range(1, 9)])


def test_the_naive_putter_finishes_an_aisle_first():
    got, puts = _put(Bins(**MIXED), ['small', 'large', 'small', 'large'])
    assert got == [(0, (1, 1, 1), False), (2, (1, 2, 1), True), (1, (2, 1, 1), False),
                   (3, (2, 2, 1), False)]
    trip = cart_trip(stops_of(puts), FF)
    # two aisles at 100 s, 6 in up and down in each (1/4 s), four stops of 5.1 s; item 2 is dug from
    # under two others, 10,000 of 25,000 cu in: 5 s x 0.4
    assert trip.aisles == 2 and trip.digging == pytest.approx(2.0)
    assert trip.seconds == pytest.approx(200 + 2 * 0.25 + 4 * 5.1 + 2.0)


def test_strictly_off_the_top_changes_aisle_whenever_the_size_changes():
    got, puts = _put(Bins(**MIXED), ['small', 'large', 'small', 'large'], way='top')
    assert [loc[0] for _, loc, _ in got] == [1, 2, 1, 2]
    assert cart_trip(stops_of(puts), FF) == pytest.approx((400 + 4 * 0.25 + 4 * 5.1, 401.0, 0.0, 4))


def test_a_one_way_aisle_is_never_walked_backwards():
    # the large pack goes first to bay 5; the only small bins there are behind it, at bay 1
    bins = dict(large=[(1, 5, 1)], small=[(1, 1, 1), (2, 3, 1)])
    for way in ('top', 'aisle'):
        _, puts = _put(Bins(**bins), ['large', 'small'], way=way, one_way=True)
        assert [p.bin.location for p in puts] == [(1, 5, 1), (1, 1, 1)]     # round again, aisle 1
        assert cart_trip(stops_of(puts), FF).aisles == 2


def test_a_bin_ahead_is_used_before_a_nearer_one_behind_only_when_the_aisle_is_one_way():
    bins = dict(large=[(1, 5, 1)], small=[(1, 4, 1), (1, 7, 1)])
    for one_way, bay in ((True, 7), (False, 4)):
        _, puts = _put(Bins(**bins), ['large', 'small'], one_way=one_way)
        assert puts[1].bin.location == (1, bay, 1)


def test_a_larger_bin_is_used_only_when_the_smaller_ones_are_full():
    bins = Bins(small=[(1, 1, 1)], large=[(1, 2, 1), (2, 1, 1)])
    puts = naive_put([_unit(i, 'small') for i in range(3)], lambda u: [by_aisle(bins.free['small']), by_aisle(bins.free['large'])],
                     lambda u, b: [f.remove(b) for f in bins.free.values() if b in f],
                     Prices(FF, AisleBook({})).reach, one_way=True)
    assert [p.bin.location for p in puts] == [(1, 1, 1), (1, 2, 1), (2, 1, 1)]


def test_goods_with_nowhere_to_go_are_returned_and_not_priced():
    got, puts = _put(Bins(small=[(1, 1, 1)], large=[]), ['large', 'small', 'small'])
    assert got == [(1, (1, 1, 1), False), (0, None, False), (2, None, False)]
    with pytest.raises(ValueError, match='has no bin'):
        stops_of(puts)
    with pytest.raises(ValueError, match='way must be'):
        naive_put([], None, None, None, way='random')
    assert naive_put([], None, None, None) == []
