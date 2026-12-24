"""One bin and one shelf day by day (`Optimization/simconfig/models/shelf.py`), by hand, by counting every case and against
the simulator's own shelves, stock and pickers."""
from __future__ import annotations

import dataclasses
import itertools
import math
import random

import numpy as np
import pytest

from Optimization.operation import small
from Optimization.operation.handoffs import Shelved
from Optimization.operation.orders import Customers
from Optimization.operation.picking import Picking
from Optimization.operation.shelves import Shelves
from Optimization.operation.stock import Stock
from Optimization.operation.strategy import aisle_by_aisle
from Optimization.simconfig.models.load import AisleBook, Demand
from Optimization.simconfig.models.shelf import Item, Place, Selling, a_day, shelf_days, shelves_days
from Optimization.simconfig.tasks import Hours
from Warehouse.catalog.Order import Order
from Warehouse.kernel.regime import FULFILLMENT
from Warehouse.layout.Aisle_Dimensions import FF_TIER_HEIGHTS
from Warehouse.layout.Aisle_Storage import Aisle
from Warehouse.layout.Storage_Primitive import viable_storage_units

VALUES = small.usual_values()
ONES = Item(0.5, lambda k: float(k >= 1), 1.0, 1.0)             # every line takes one unit


def _poisson(m, k):
    return math.exp(-m) * m ** k / math.factorial(k)


# ── one bin ──────────────────────────────────────────────────────────────────────────────────

def test_one_bin_when_every_line_takes_one_unit():
    """Then what is sold in t days is a Poisson draw of t / 2."""
    s = Selling(ONES, 5, 6)
    for t in range(7):
        at_most = lambda n: sum(_poisson(0.5 * t, k) for k in range(n + 1))
        # Two units before it, three of its own.
        assert s.free(2, 3)[t] == pytest.approx(1 - at_most(4))
        assert s.left(2, 3)[t] == pytest.approx(at_most(2) + at_most(3) + at_most(4))
    # On the first day it is reached by the third unit; on a later one if it is not yet empty and enough is sold.
    assert s.visited(2, 3)[0] == pytest.approx(1 - _poisson(0.5, 0) - _poisson(0.5, 1) - _poisson(0.5, 2))
    third = sum(_poisson(1.0, c) * (1 - sum(_poisson(0.5, k) for k in range((0 if c >= 2 else 2 - c) + 1))) for c in range(5))
    assert s.visited(2, 3)[2] == pytest.approx(third)


def test_a_day_of_lines_of_many_units():
    """Against lines drawn out one number of lines at a time."""
    item = Item(1.3, lambda k: {0: 0.0, 1: 0.2, 2: 0.7}.get(k, 1.0), 1.0, 1.0)
    law, want, some = np.array([0, 0.2, 0.5, 0.3]), np.zeros(9), np.eye(1, 9)[0]
    for n in range(30):
        want += _poisson(1.3, n) * some
        some = np.convolve(some, law)[:9]
    assert a_day(item, 8) == pytest.approx(want)
    with pytest.raises(ValueError, match='at least one unit'):
        a_day(Item(1.0, lambda k: 0.5, 1.0, 1.0), 3)


def test_bins_of_one_item_need_nothing_together():
    """Two of an item's three bins, against every way two days can go."""
    s = Selling(ONES, 6, 2)
    some = [(0, 1), (3, 2)]
    want = 0.0
    for a, b in itertools.product(range(25), repeat=2):
        units = set(range(a, a + b))
        if not units & {0, 3, 4}:
            want += _poisson(0.5, a) * _poisson(0.5, b)
    assert s.untouched(some)[1] == pytest.approx(want) and s.untouched([])[1] == pytest.approx(1.0)
    assert s.untouched(some[::-1])[1] == s.untouched(some)[1]


# ── one shelf ────────────────────────────────────────────────────────────────────────────────

def _simulated(channel, days, repeats, columns):
    """A shelf emptied by the simulator's own parts: `(places, items, values, counts of each day)`."""
    rng, Aisle.next_aisle_id = random.Random(5), 1
    if channel == 'store':
        aisle, size, most = Aisle('extra_large', 'conveyable', 'food', 'pallet', 2400, 480), (12, 12, 12), (3, 12, 6, 20)
        kind, n = ('conveyable', 'food'), 8
    else:
        aisle, size, most = Aisle('ff_large', FULFILLMENT, FULFILLMENT, 'fulfillment', 2400, 72, 16, FF_TIER_HEIGHTS['ff_large']), (5, 5, 4), (1, 2, 4, 12)
        kind, n = (FULFILLMENT, FULFILLMENT), 15
    orders = [Order.build(i, *kind, *size, rng.randint(1, 20), rng.uniform(0.3, 1), rng.randint(*most[:2])) for i in range(n)]
    across = sorted({b.x_phys for b in aisle.bins})
    bins = rng.sample([b for b in aisle.bins if b.x_phys in across[:columns]], 2 * n)
    values = VALUES[channel]
    values = dataclasses.replace(values, lane=2400.0 if values.lane else 0.0)
    packs = [(o, viable_storage_units(o, rng.randint(*most[2:]))[0].quantity, b) for o, b in zip(orders * 2, bins)]
    places, rate = [], n / 3
    for o in orders:
        ahead = 0
        for q, _at, b in sorted((q, b.location, b) for p, q, b in packs if p is o):
            places.append(Place(o.sku, ahead, q, b.x_phys, b.y_phys))
            ahead += q
    places.sort(key=lambda p: (p.x, p.y))
    share = sum(o.demand.relative_frequency for o in orders)
    items = {o.sku: Item(rate * o.demand.relative_frequency / share, o.demand.line.cdf, o.weight, o.volume()) for o in orders}
    out = []
    for r in range(repeats):
        for b in bins:
            b.storage = None
        shelves = Shelves([aisle], AisleBook({o.sku: Demand(1, 1) for o in orders}))
        stock = Stock({o.sku: o for o in orders}, {}, shelves)
        for o, q, b in packs:
            (unit,) = viable_storage_units(o, q)
            shelves.hold(unit, b)
            stock.receive([Shelved(unit, b)])
        shelves.open_day()
        picking, rows = Picking(aisle_by_aisle, values, 2400.0, 1), []
        for day in Customers(orders).days(str(r), days, rate, 0.0, 1.0):
            hours = Hours()
            takes = stock.serve(day.units).takes
            done = picking.work(takes, hours)
            events = [(g['task'], dict(zip(g['columns'], x))) for g in hours.work() if g['dept'] == 'picking' for x in g['rows']]
            rows.append([done.aisles, sum(e['times'] for t, e in events if t == 'pick'), sum(t.units for t in takes),
                         *(sum(e['times'] * e[k] for _t, e in events) for k in ('walked', 'lifted')),
                         3600 * hours.by('dept').get('picking', 0.0)])
        out.append(rows)
    return places, items, values, np.array(out)


@pytest.mark.parametrize('channel, columns', [('store', 60), ('store', 3), ('fulfillment', 100), ('fulfillment', 14)])
def test_a_shelf_against_the_simulators_own(channel, columns):
    """Few columns put many stops in one, where the platform goes whichever way is nearer."""
    places, items, values, counted = _simulated(channel, 12, 500, columns)
    says = np.array(shelf_days(places, items, values, 12)).T
    for days in (slice(0, 1), slice(1, 4), slice(4, 12)):
        got = counted[:, days].mean(axis=1)
        off = got.mean(axis=0) - says[days].mean(axis=0)
        allowed = 4.0 * got.std(axis=0, ddof=1) / len(got) ** 0.5
        allowed[4] += 0.1 * got[:, 4].mean()                        # the lift takes columns to be apart
        assert (abs(off) <= allowed + 1e-9).all(), (days, off / got.mean(axis=0))


def test_a_shelf_by_hand():
    # One bin on a one-way aisle: opened when any is sold, end to end, up and down.
    fast = VALUES['fulfillment'].but(vx=1.0, vy=2.0, stop_s=10.0, label_s=0.5, cw=0.0, cv=0.0)
    fast = dataclasses.replace(fast, lane=1200.0)
    day = shelf_days([Place('a', 0, 100, 600.0, 48.0)], {'a': ONES}, fast, 1)
    p = 1 - math.exp(-0.5)
    assert (day.opened[0], day.stops[0], day.units[0]) == pytest.approx((p, p, 0.5))
    assert (day.walked[0], day.lifted[0]) == pytest.approx((1200 * p, 96 * p))
    assert day.seconds[0] == pytest.approx(p * (100 + 4 + 10) + 0.5 * 0.5)
    # On a two-way one the walk is to the farthest stop: 600 if the far item is wanted, else 200.
    store = dataclasses.replace(fast, lane=0.0)
    two = [Place('a', 0, 100, 200.0, 0.0), Place('b', 0, 100, 600.0, 0.0)]
    items = {'a': ONES, 'b': ONES._replace(lines=1.0)}
    q = 1 - math.exp(-1.0)
    assert shelf_days(two, items, store, 1).walked[0] == pytest.approx(600 * q + 200 * (1 - q) * p)
    with pytest.raises(ValueError, match='nearest first'):
        shelf_days(two[::-1], items, store, 1)


def test_shelves_add_up_and_an_item_may_lie_in_several():
    store = VALUES['store']
    items = {'a': ONES._replace(lines=2.0), 'b': ONES}
    here, there = [Place('a', 0, 3, 100.0, 24.0), Place('b', 0, 2, 300.0, 72.0)], [Place('a', 3, 4, 50.0, 24.0)]
    both = shelves_days({1: here, 2: there, 3: []}, items, store, 5)
    one, two = shelf_days(here, items, store, 5), shelf_days(there, items, store, 5)
    for a, b, c in zip(both, one, two):
        assert a == pytest.approx(b + c)
    # The second aisle's bin is not needed before the first one's three units are gone.
    assert two.opened[0] == pytest.approx(1 - sum(_poisson(2.0, k) for k in range(4))) and max(both.opened) > 1.0
