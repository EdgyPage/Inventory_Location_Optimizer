"""The pick model (`Optimization/simconfig/models/pick.py`): the task forms, the Palm
probability, the location value, and the drain-order switch -- each against a direct count.
The fill-root verification (S07: the script form sees fulfillment's co-location, the independent
form inverts it) lives in the study."""
from __future__ import annotations

import math
import random

import pytest

from Optimization.simconfig.models import pick


def _days(n=400, seed=2):
    rng = random.Random(seed)
    skus = list(range(30))
    out = []
    for _ in range(n):
        d = set(rng.sample(skus, 4))
        if 0 in d:                      # an affinity pair: 1 is drawn with 0
            d.add(1)
        out.append(d)
    return out


def test_independent_tasks_is_the_poisson_open_count():
    assert pick.tasks_independent([0.0, 0.5, 2.0]) == pytest.approx(
        (1 - math.exp(-0.5)) + (1 - math.exp(-2.0)))
    r = pick.TASK_MODEL.evaluate({'Lambda': [1.0, 1.0]})
    assert r['tasks'] == pytest.approx(2 * (1 - math.exp(-1)))


def test_colocation_delta_is_the_recount_difference():
    days = _days()
    where = {s: s % 10 for s in range(30)}
    base = pick.tasks_script(days, where)
    for new in (1 % 10, 3, 7):                       # moving SKU 0 next to its partner, and away
        moved = dict(where)
        moved[0] = new
        assert pick.tasks_script(days, moved) - base == pytest.approx(
            pick.colocation_delta(0, new, days, where))


def test_co_locating_an_affine_pair_saves_tasks_the_independent_form_cannot_see():
    days = _days()
    where = {s: s % 10 for s in range(30)}
    moved = dict(where)
    moved[0] = where[1]                              # put 0 in its partner's aisle
    assert pick.colocation_delta(0, where[1], days, where) < 0
    lam = lambda w: [sum(sum(1 for s in d if w.get(s) == a) for d in days) / len(days)
                     for a in range(10)]
    # the independent form reads the pair's co-draws as independent visits: it prices the
    # move as a small change of load shape, not as the saved task
    indep = pick.tasks_independent(lam(moved)) - pick.tasks_independent(lam(where))
    script = pick.tasks_script(days, moved) - pick.tasks_script(days, where)
    assert script < indep


def test_palm_open_and_location_value():
    days = [{1, 2}, {1}, {1, 3}, {2, 3}]
    where = {1: 0, 2: 0, 3: 1}
    assert pick.palm_open(1, 0, days, where) == pytest.approx(2 / 3)   # alone on {1}, {1,3}
    assert pick.palm_open(9, 0, days, where) is None
    g = pick.location_value(1, 0, x_b=100.0, h_b=10.0, days=days, where=where,
                            where_x={1: 100.0, 2: 40.0, 3: 0.0}, x_pace=0.5, t_new=50.0,
                            one_way=False)
    # lambda 3/4; P0 2/3; the one shared day overshoots 60 in two ways at 0.5 s/in = 60 s
    assert g == pytest.approx(0.75 * (10.0 + (2 / 3) * 50.0 + (1 / 3) * 60.0))
    assert pick.overshoot_travel(100.0, [40.0], 0.5, one_way=True) == 0.0


def test_drain_orders_differ_only_in_order():
    class _A:
        def __init__(self, key):
            self.key = key

    class _G:
        by_id = {1: _A(('c', 'food', 'small', 'pallet')), 2: _A(('c', 'food', 'small', 'pallet'))}

    bm = {7: [(2, 1, 1, 50), (1, 3, 1, 5)]}
    rec = pick.placement(bm, _G(), 'recorded').sites[7]
    small = pick.placement(bm, _G(), 'smallest').sites[7]
    assert [s.qty for s in small] == [5, 50]
    assert sorted(s.qty for s in rec) == [5, 50]
    with pytest.raises(ValueError):
        pick.placement(bm, _G(), 'largest')


# ── what one pack will cost to pick ──────────────────────────────────────────────────────────

def _values(channel):
    from Optimization.config.channels import fulfillment_pick_config
    from Optimization.simconfig import tasks
    from Optimization.simconfig.configs.store import store
    from Warehouse.picking.Pick import PickConfig
    if channel == 'store':
        cfg = PickConfig(**{k: v for k, v in store().items() if k != 'name'})
        return cfg, tasks.channel_values(cfg, channel)
    cfg = fulfillment_pick_config()
    return cfg, tasks.channel_values(cfg, channel, lane=2400.0)


def test_a_fulfillment_pack_by_hand():
    # 5 units by lines of 2: the first unit and, of the other 4, every second one starts a visit = 3.
    # Half the time the 100 s aisle is opened just for it: 50 s, and 4 ft up and down, half of 2 s.
    # 10 s at the bin each time, and 5 labels of 0.5 s.  3 x 61 + 2.5 = 185.5 s.
    values = _values('fulfillment')[1].but(cw=0.0, cv=0.0)
    got = pick.pack_picking(values, x=600, y=48, units=5, line=2, weight=1, volume=1,
                            alone=0.5, climb=0)
    assert got == pytest.approx((185.5, 3.0, 1.5))


def test_a_store_pack_by_hand():
    # never alone, 30 ft past the last stop (10 s), up 10 ft (5 s); at the bin 1.2 x (15 + 0.5)
    values = _values('store')[1].but(cw=0.0, cv=0.0)
    got = pick.pack_picking(values, x=1200, y=120, units=4, line=1, weight=1, volume=1,
                            alone=0.0, reach=360)
    assert got.seconds == pytest.approx(4 * (15 + 18.6)) and got.aisles == 0.0


def test_a_pack_costs_what_it_adds_to_the_expected_day():
    """`expected_pick` prices the whole day.  A slow item added to a busy one-way aisle raises that
    day by its lines times what `pack_picking` says one of its visits costs."""
    from types import SimpleNamespace

    from Optimization.simconfig import expected_travel as et
    from Warehouse.catalog.Demand import Demand

    cfg, values = _values('fulfillment')
    key = ('conveyable', 'food', 'ff_small', 'fulfillment')
    geometry = et.Geometry([et.AisleGeom(1, key, 150, 1, 16, 12)])

    def item(sku, share):
        return SimpleNamespace(sku=sku, weight=3.0, volume=lambda: 200.0,
                               demand=Demand.from_rates(share, 1.5))
    busy, slow = item(1, 1.0), item(2, 1e-5)
    where = {1: [(1, 10, 1, 500)], 2: [(1, 70, 1, 500)]}
    lines = 0.8

    def day(orders, n):
        rates = et.accumulate(orders, cfg, et.PlacementDist.initial(where, geometry), geometry)
        d = et.expected_pick(rates, geometry, cfg, n, 0.0)
        return d['total_s'] - d['swap_s'], d['tasks']

    before, after = day([busy], lines), day([busy, slow], lines * (1 + 1e-5))
    # a bin so deep that where its first line began does not matter
    one = pick.pack_picking(values, x=69 * 16 + 8, y=6, units=1e8, line=slow.demand.line.mean(),
                            weight=3.0, volume=200.0, alone=pick.alone_chance(lines), climb=0)
    assert (after[0] - before[0]) / (lines * 1e-5) == pytest.approx(one.seconds / one.visits, rel=1e-4)
    assert (after[1] - before[1]) / (lines * 1e-5) == pytest.approx(one.aisles / one.visits, rel=1e-4)


def test_how_often_a_bin_is_visited_when_lines_run_across_bins():
    """Lines of 1 to 6 units drawn from a long row of bins of 4: visits a bin, counted."""
    import itertools
    rng, bins, sizes = random.Random(6), 40_000, (1, 2, 6)
    visits, at = set(), 0
    for n in itertools.count():
        for _ in range(rng.choice(sizes)):
            visits.add((n, at // 4))
            at += 1
        if at >= 4 * bins:
            break
    got = pick.pack_picking(_values('fulfillment')[1], x=0, y=0, units=4, line=3.0, weight=1,
                            volume=1, alone=0.0)
    assert got.visits == 2.0 == pytest.approx(len(visits) / bins, rel=0.01)


def test_impossible_packs_are_refused():
    values = _values('fulfillment')[1]
    ok = dict(x=0, y=0, units=4, line=2, weight=1, volume=1, alone=0.5)
    for bad, why in ((dict(alone=1.2), 'chance'), (dict(units=0.5), 'at least one'),
                     (dict(line=0), 'at least one'), (dict(reach=10), 'walked whole')):
        with pytest.raises(ValueError, match=why):
            pick.pack_picking(values, **{**ok, **bad})
