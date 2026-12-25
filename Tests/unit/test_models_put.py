"""One cart put away (`Optimization/simconfig/models/put.py`): how far each stop is from the last,
what is still on the cart, and the way out of a one-way aisle.  The seconds themselves are tested in
`test_tasks.py`.  The numbers in the comments are the working."""
from __future__ import annotations

import dataclasses

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.simconfig import tasks
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.models.put import Stop, between_events, cart_trip, pallet_events
from Warehouse.picking.Pick import PickConfig

CART, FT = 25_000, 12.0
#: Fulfillment paces and stop, with nothing charged for weight or volume: 5 + 0.1 s a pack.
FF = tasks.channel_values(fulfillment_pick_config(), 'fulfillment', lane=200 * FT).but(cw=0.0, cv=0.0)
STORE = tasks.channel_values(PickConfig(**{k: v for k, v in store().items() if k != 'name'}), 'store')


def _pack(aisle, x_ft, y_ft=0.0, *, volume=CART / 2, needed=False):
    return Stop(aisle, x_ft * FT, y_ft * FT, weight=1.0, volume=volume, needed=needed)


def test_a_naive_cart_in_one_aisle():
    # out 20 ft (10 s) and up 4 ft (1 s); on 30 ft (15 s) and down 4 ft (1 s); then the last
    # 150 ft of the one-way aisle (75 s) = 102 s of travel.  Two packs at 5.1 s = 10.2 s.
    trip = cart_trip([_pack(1, 20, 4), _pack(1, 50)], FF)
    assert trip == pytest.approx((112.2, 102.0, 0.0, 1))


def test_digging_for_the_same_two_packs():
    # The other pack fills half the cart: the 5 s stop takes 2.5 s longer.  The last pack is alone.
    trip = cart_trip([_pack(1, 20, 4, needed=True), _pack(1, 50, needed=True)], FF)
    assert trip == pytest.approx((114.7, 102.0, 2.5, 1))


def test_walking_each_pack_to_its_own_aisle():
    # Two whole aisles at 100 s, and 4 ft up and down in the first (2 s), then 10.2 s of stops.
    assert cart_trip([_pack(1, 20, 4), _pack(2, 50)], FF) == pytest.approx((212.2, 202.0, 0.0, 2))


def test_digging_falls_as_the_cart_empties():
    # Ten packs fill the cart: 9, 8, ... 0 tenths of it are other goods, 4.5 carts in all.
    stops = [_pack(1, 10 * i, volume=CART / 10, needed=True) for i in range(1, 11)]
    assert cart_trip(stops, FF).digging == pytest.approx(5.0 * 4.5)
    assert cart_trip(stops, FF.but(dig=0.0)).digging == 0.0


def test_a_two_way_aisle_charges_no_walk_back_out_and_allows_turning_round():
    # 60 ft out, 30 ft back = 90 ft at 3 ft/s
    trip = cart_trip([_pack(1, 60), _pack(1, 30)], STORE)
    assert trip.travel == pytest.approx(30.0) and trip.aisles == 1


def test_digging_on_a_high_shelf_is_slowed_like_the_rest_of_the_stop():
    # Half of a store cart of other goods: 7.5 s x 1/2, x 1.2 above 8 ft
    half = STORE['cart'] / 2
    trip = cart_trip([_pack(1, 0, 10, volume=half, needed=True), _pack(1, 0, volume=half)], STORE)
    assert trip.digging == pytest.approx(4.5)


def test_going_back_in_a_one_way_aisle_means_walking_it_twice():
    # 200 ft twice at 2 ft/s, and two stops of 5.1 s
    assert cart_trip([_pack(1, 50), _pack(1, 20)], FF) == pytest.approx((210.2, 200.0, 0.0, 2))


def test_impossible_trips_are_refused():
    with pytest.raises(ValueError, match='does not fit'):
        cart_trip([_pack(1, 10, volume=CART), _pack(1, 20)], FF)
    with pytest.raises(ValueError, match='no bin at'):
        cart_trip([_pack(1, 201)], FF)
    assert cart_trip([], FF) == (0.0, 0.0, 0.0, 0)


def test_a_pallet_walks_a_one_way_aisle_to_its_end():
    # 60 ft in and 140 ft on at 3 ft/s, 20 ft up and down at 2 ft/s, and 30 s with 1.5 s a foot at the bin.
    lane = dataclasses.replace(STORE, lane=200 * FT)
    took = lambda values: sum(values.seconds(task, **event) for task, event in pallet_events(60 * FT, 20 * FT, values))
    assert took(lane) == pytest.approx(200 / 3 + 40 / 2 + 60.0) and took(STORE) == pytest.approx(60 / 3 + 20 / 2 + 60.0)
    with pytest.raises(ValueError, match='no bin at'):
        pallet_events(201 * FT, 0.0, lane)


def test_the_walk_between_aisles_is_charged_only_when_asked_for():
    # From aisle 2 to 5 and back to 4: four aisles of 8 ft at 2 ft/s.  Staying in one is no walk.
    aisles = (2, 2, 5, 4, 4)
    assert between_events(aisles, FF) == [] and between_events((), FF.but(between_aisles=1.0)) == []
    for share in (1.0, 0.5):
        values = FF.but(between_aisles=share)
        events = between_events(aisles, values)
        assert len(events) == 2 and sum(values.seconds(task, **event) for task, event in events) == pytest.approx(16.0 * share)
