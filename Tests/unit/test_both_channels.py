"""Items sold in both channels: who sells what, their demand in each, the catalogue file
(`Warehouse/generation/generate_inventory.py`), and how customers' orders are drawn from it
(`Optimization/operation/orders.py`)."""
from __future__ import annotations

import json
import math
import random
import sqlite3
from collections import Counter

import pytest

from Optimization.operation import small
from Optimization.operation.orders import Customers
from Optimization.operation.strategy import Strategy
from Optimization.simconfig.coverage import line_floor
from Optimization.simconfig.models import load
from Optimization.simconfig.models.load import AisleBook, Demand
from Optimization.simconfig.models.pick import FairShare, alone_chance, fair_share
from Schema import dataset
from Tests.unit.test_operation_experiment import _cut
from Warehouse.catalog.Order import Order
from Warehouse.generation import generate_inventory as g
from Warehouse.generation import generate_mixed_profile as mixed
from Warehouse.kernel.regime import FULFILLMENT, regime_of
from Warehouse.layout.Storage_Primitive import viable_storage_units

PLAN = [*mixed.CREATION_PLAN[:3], *g.fulfillment_families(0.4)]
HOW = {'seed': 5, 'popularity': 0.7}


@pytest.fixture(scope='module')
def drawn():
    return g.build_inventory_from_plan(3000, PLAN, 5)


@pytest.fixture(scope='module')
def both(drawn):
    return g.sell_in_both_channels(drawn, PLAN, **HOW)


def _facts(o):
    return o.sku, o.storage_type, o.length, o.width, o.height, o.weight, o.demand.relative_frequency, o.demand.quantity_rate


# ── who sells what ───────────────────────────────────────────────────────────────────────────

def test_one_unit_that_fits_a_bin_decides():
    item = lambda *size, weight=1: Order.build(1, 'conveyable', 'food', *size, weight, 0.5, 1)
    assert g.fits_fulfillment(item(16, 16, 18)) and g.fits_fulfillment(item(16, 18, 16)) and g.fits_fulfillment(item(18, 16, 16))
    assert g.fits_fulfillment(item(3, 3, 3)) and g.fits_fulfillment(item(16, 16, 18, weight=200))      # weight is no limit
    assert not g.fits_fulfillment(item(17, 17, 3)) and not g.fits_fulfillment(item(19, 3, 3)) and not g.fits_fulfillment(item(16, 17, 18))


def test_the_store_sells_everything_and_fulfillment_everything_that_fits(drawn, both):
    store, there = both
    assert [o.sku for o in store.orders] == [o.sku for o in drawn.orders]
    assert not any(regime_of(o) == FULFILLMENT for o in store.orders) and all(regime_of(o) == FULFILLMENT for o in there.values())
    assert set(there) == {o.sku for o in store.orders if g.fits_fulfillment(o)} and 900 < len(there) < 3000
    for o in store.orders:
        assert viable_storage_units(o, 1)
        if o.sku in there:
            f = there[o.sku]
            assert (o.length, o.width, o.height, o.weight) == (f.length, f.width, f.height, f.weight) and viable_storage_units(f, 1)
    # A goods type is drawn by the store families' shares and handling, and demand from that family's own.
    given = [now for was, now in zip(drawn.orders, store.orders) if regime_of(was) == FULFILLMENT]
    shares = {f.category: f.share for f in PLAN if not f.handling_override}
    for f in PLAN[:3]:
        mine = [o for o in given if o.storage_type[1] == f.category]
        assert len(mine) / len(given) == pytest.approx(f.share / sum(shares.values()), abs=0.03)
        assert sum(o.storage_type[0] == 'conveyable' for o in mine) / len(mine) == pytest.approx(f.handling_split[0], abs=0.04)
    food = [o.demand for o in given if o.storage_type[1] == 'food']
    assert min(d.relative_frequency for d in food) >= 0.3 and {d.quantity_rate for d in food} == set(range(1, 21))
    # An item drawn as a store item is what it was; one drawn as a fulfillment item gets a store goods type and demand.
    store_families = {(h, f.category) for f in PLAN if not f.handling_override for h in ('conveyable', 'non-conveyable')}
    for was, now in zip(drawn.orders, store.orders):
        if regime_of(was) == FULFILLMENT:
            assert now.storage_type in store_families and now.subtype == was.subtype
        else:
            assert now is was


def test_its_demand_there_is_its_own(both):
    store, there = both
    own = {o.sku: o for o in store.orders}
    mean = lambda xs: sum(xs) / len(xs)
    assert mean([f.demand.line.mean() for f in there.values()]) == pytest.approx(1 + math.exp(-1))
    assert mean([own[s].demand.line.mean() for s in there]) > 5
    assert sum(own[s].demand.relative_frequency == there[s].demand.relative_frequency for s in there) == 0
    lines = g.sell_in_both_channels(g.build_inventory_from_plan(300, PLAN, 5), PLAN, **HOW, line_spec={'dist': 'fixed', 'value': 4},
                                    freq_spec={'dist': 'uniform', 'low': 0.2, 'high': 0.3})[1]
    assert {f.demand.quantity_rate for f in lines.values()} == {4}
    assert all(0.2 <= f.demand.relative_frequency <= 0.3 for f in lines.values())


@pytest.mark.parametrize('popularity', [0.0, 0.7, 1.0])
def test_ranks_go_together_as_closely_as_asked(drawn, popularity):
    store, there = g.sell_in_both_channels(drawn, PLAN, seed=5, popularity=popularity)
    rank = lambda rate: {s: i for i, s in enumerate(sorted(rate, key=lambda s: (rate[s], s)))}
    a = rank({o.sku: o.demand.relative_frequency for o in store.orders if o.sku in there})
    b = rank({s: f.demand.relative_frequency for s, f in there.items()})
    n = len(a)
    spearman = 1 - 6 * sum((a[s] - b[s]) ** 2 for s in a) / (n * (n * n - 1))
    # What normal scores correlated by `popularity` give in ranks.
    assert spearman == pytest.approx(6 / math.pi * math.asin(popularity / 2), abs=0.05)


def test_a_demand_asked_for_all_families_is_every_items_store_demand():
    asked = ({'dist': 'fixed', 'value': 0.5}, {'dist': 'fixed', 'value': 7})
    inv = g.build_inventory_from_plan(600, PLAN, 5, demand_override=asked)
    store, there = g.sell_in_both_channels(inv, PLAN, **HOW, demand_override=asked)
    assert {(o.demand.relative_frequency, o.demand.quantity_rate) for o in store.orders} == {(0.5, 7)}
    assert {o.demand.quantity_rate for o in there.values()} == {1}


def test_what_an_item_carries_besides_goes_with_it():
    inv = g.build_inventory_from_plan(300, PLAN, 5, lead_time_range=(1, 5))
    store, there = g.sell_in_both_channels(inv, PLAN, **HOW)
    was = {o.sku: (o.lead_time_mean, o.supply_cv) for o in inv.orders}
    assert all(was[o.sku] == (o.lead_time_mean, o.supply_cv) for o in [*store.orders, *there.values()])
    assert len({x for x, _cv in was.values()}) == 5


def test_it_repeats_and_refuses(drawn, both):
    again = g.sell_in_both_channels(g.build_inventory_from_plan(3000, PLAN, 5), PLAN, **HOW)
    assert [_facts(o) for o in again[0].orders] == [_facts(o) for o in both[0].orders]
    assert [_facts(o) for o in again[1].values()] == [_facts(o) for o in both[1].values()]
    other = g.sell_in_both_channels(drawn, PLAN, seed=6, popularity=0.7)
    assert [_facts(o) for o in other[1].values()] != [_facts(o) for o in both[1].values()]
    # Each of the two draws goes by the seed, not only one of them.
    small_only = [o.sku for o in drawn.orders if regime_of(o) == FULFILLMENT]
    side = lambda got: [_facts(o) for o in got[0].orders if o.sku in set(small_only)]
    assert side(other) != side(both)
    plain = g.build_inventory_from_plan(500, PLAN[:3], 5)           # no store side to draw
    a, b = (g.sell_in_both_channels(plain, PLAN, seed=s, popularity=0.7)[1] for s in (5, 6))
    assert [_facts(o) for o in a.values()] != [_facts(o) for o in b.values()]
    with pytest.raises(ValueError, match='popularity'):
        g.sell_in_both_channels(drawn, PLAN, seed=5, popularity=1.5)
    with pytest.raises(ValueError, match='no store family'):
        g.sell_in_both_channels(drawn, g.fulfillment_families(1.0), **HOW)


# ── the file ─────────────────────────────────────────────────────────────────────────────────

def test_the_catalogue_file_holds_both_demands(both, tmp_path):
    store, there = both
    path = str(tmp_path / 'inventory.db')
    g.save_inventory_to_db(store, path, {}, there)
    back = g.load_inventory_from_db(path)
    assert [_facts(o) for o in back.orders] == [_facts(o) for o in store.orders]
    f = g.load_fulfillment_items(path, back)
    assert {s: _facts(o) for s, o in f.items()} == {s: _facts(o) for s, o in there.items()}
    assert all(o.demand.line.params == there[s].demand.line.params for s, o in f.items())
    assert all((o.lead_time_mean, o.supply_cv) == (there[s].lead_time_mean, there[s].supply_cv) for s, o in f.items())
    assert len({o.supply_cv for o in f.values()}) > 100
    few = g.load_inventory_from_db(path, limit=50)
    assert set(g.load_fulfillment_items(path, few)) == {o.sku for o in few.orders} & set(there)
    # A catalogue of items with one channel each says so, and one no item of which the store sells is refused.
    g.save_inventory_to_db(store, path, {})
    assert g.load_fulfillment_items(path, back) == {}
    with pytest.raises(ValueError, match='the store does not sell'):
        g.save_inventory_to_db(store, path, {}, {99_999: next(iter(there.values()))})


def test_a_catalogue_from_before_still_opens_and_has_no_such_item(both, tmp_path):
    path = str(tmp_path / 'inventory.db')
    g.save_inventory_to_db(both[0], path, {})
    con = sqlite3.connect(path)
    con.execute('DROP TABLE fulfillment_items')
    con.execute('DELETE FROM run_metadata WHERE key LIKE ?', ('%schema%',))
    con.commit(), con.close()
    with dataset.bind(path, 'inventory_db') as ds:
        assert ds.schema_id.startswith(g.PRE_BOTH_CHANNELS_INVENTORY_SCHEMA_ID) if hasattr(ds, 'schema_id') else True
    back = g.load_inventory_from_db(path)
    assert len(back.orders) == 3000 and g.load_fulfillment_items(path, back) == {}


def test_the_command_makes_a_catalogue_the_small_warehouse_can_use(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr('sys.argv', ['x', '--num-skus', '1500', '--lead-times', '0', '--name', 'p', '--fulfillment-fraction', '0.4',
                                     '--out-dir', str(tmp_path), '--popularity', '1.0', '--ff-line-spec', '{"dist": "fixed", "value": 2}'])
    mixed.main()
    profile = tmp_path / 'p' / 'mixed_realistic_lt0'
    asked = json.loads((profile / 'inventory' / 'params.json').read_text())['both_channels']
    assert (asked['popularity'], asked['line_spec']) == (1.0, {'dist': 'fixed', 'value': 2}) and 'freq_spec' in asked
    cut = small.cut_catalogue(str(profile), 80)
    store, there = ({o.sku: o for o in cut['orders'][n]} for n in ('store', 'fulfillment'))
    assert len(store) == 80 and set(there) == {s for s, o in store.items() if g.fits_fulfillment(o)} and len(there) > 20
    assert len({o.storage_type for o in store.values()}) == 1 and {o.demand.quantity_rate for o in there.values()} == {2}
    # Links join items however big they are, since both kinds share a store goods type.
    assert any((a in there) != (b in there) for a, b in cut['lift']['store'])
    apart = small.cut_catalogue(str(profile), 80, 'none')
    assert {o.sku for o in apart['orders']['fulfillment']} == set(there) and len(apart['orders']['store']) == 80 - len(there)
    with pytest.raises(ValueError, match='not 1500'):
        small.cut_catalogue(str(profile), 1500)
    monkeypatch.setattr('sys.argv', ['x', '--num-skus', '200', '--lead-times', '0', '--name', 'q', '--fulfillment-fraction', '0.4',
                                     '--out-dir', str(tmp_path), '--one-channel'])
    mixed.main()
    with pytest.raises(ValueError, match='one channel'):
        small.cut_catalogue(str(tmp_path / 'q' / 'mixed_realistic_lt0'), 10)


def test_the_settled_rules_are_what_the_command_does_unasked(tmp_path, monkeypatch):
    """Ranks at 0.7, one unit on most lines, frequencies of the profile, and size alone decides, even with no small family."""
    asked = []
    monkeypatch.setattr(mixed, '_inv_run', lambda **kw: asked.append(kw) or (_ for _ in ()).throw(KeyboardInterrupt))

    def command(*more):
        monkeypatch.setattr('sys.argv', ['x', '--num-skus', '10', '--out-dir', str(tmp_path), *more])
        with pytest.raises(KeyboardInterrupt):
            mixed.main()
        return asked[-1]
    usual = command()['both_channels']
    assert usual == {'popularity': 0.7, 'line_spec': {'dist': 'fixed', 'value': 1}, 'freq_spec': g.DEFAULT_FREQ_SPEC}
    assert command('--fulfillment-fraction', '0.4', '--freq-profile', 'bell')['both_channels']['freq_spec'] == mixed.BELL_FF_FREQ
    fixed = command('--freq-spec', '{"dist": "fixed", "value": 0.5}')
    assert fixed['both_channels']['freq_spec'] == fixed['demand_override'][0] == {'dist': 'fixed', 'value': 0.5}
    assert command('--one-channel')['both_channels'] is None


def test_a_run_draws_both_channels_by_its_own_seed(tmp_path):
    def there(seed):
        run = g.generate_run('i', 200, seed=seed, out_dir=str(tmp_path / str(seed)), creation_plan=PLAN, verbose=False,
                             both_channels={'popularity': 0.7})
        path = f'{run}/inventory.db'
        return [_facts(o) for o in g.load_fulfillment_items(path, g.load_inventory_from_db(path)).values()]
    inv = g.build_inventory_from_plan(200, PLAN, 9)
    assert there(9) == [_facts(o) for o in g.sell_in_both_channels(inv, PLAN, seed=9, popularity=0.7)[1].values()]
    with pytest.raises(ValueError, match='needs a creation plan'):
        g.generate_run('j', 20, out_dir=str(tmp_path), verbose=False, both_channels={'popularity': 0.7})


def test_the_cut_is_items_linked_to_one_another_of_one_goods_type(tmp_path, monkeypatch):
    size = dict(length=4, width=4, height=4, weight=1, relative_frequency=0.5, qty_rate=1)
    kinds = [('conveyable', 'food')] * 12 + [('non-conveyable', 'food')] * 9 + [('conveyable', 'toys')] * 5
    items = [Order.build(i, *kind, **size) for i, kind in enumerate(kinds)]
    there = {i: Order.build(i, FULFILLMENT, FULFILLMENT, **size) for i in (0, 9, 11)}
    pairs = {(0, 9): 1.5, (9, 11): 4.0, (11, 3): 1.2}

    class Links:
        def __init__(self, path):
            self._sku_to_idx = {i: i for i in range(len(items))}
            row = [sorted({b if a == i else a for a, b in pairs if i in (a, b)}) for i in range(len(items))]
            self._matrix = type('M', (), {'indptr': [sum(map(len, row[:i])) for i in range(len(items) + 1)],
                                          'indices': [j for one in row for j in one]})

        def load_for_skus(self, skus, min_lift, max_lift):
            return {p: v for p, v in pairs.items() if set(p) <= skus and min_lift <= v <= max_lift}
    monkeypatch.setattr(small, 'AffinityStore', Links)
    monkeypatch.setattr(g, 'load_run_inventory', lambda path: type('I', (), {'orders': items}))
    monkeypatch.setattr(g, 'load_fulfillment_items', lambda path, inventory: there)
    cut = small.cut_catalogue(str(tmp_path), 4)
    assert [o.sku for o in cut['orders']['store']] == [0, 3, 9, 11]         # by links from the first, in item order
    assert cut['lift'] == {'store': pairs, 'fulfillment': {(0, 9): 1.5, (9, 11): 4.0}}
    assert [o.sku for o in small.cut_catalogue(str(tmp_path), 12)['orders']['store']] == list(range(12))
    with pytest.raises(ValueError, match='has 12 items of one goods type'):         # not the other food
        small.cut_catalogue(str(tmp_path), 13)


# ── what customers order ─────────────────────────────────────────────────────────────────────

def _items(*freq, qty=1):
    return [Order.build(i, 'conveyable', 'food', 4, 4, 4, 1, f, qty) for i, f in enumerate(freq)]


def test_an_item_is_ordered_as_often_as_its_share_however_many_lines():
    # Shares 1/2, 1/4, 1/8, 1/8, at one line to five for each item a day.
    for lines in (4, 20):
        n = Counter()
        for d in Customers(_items(0.8, 0.4, 0.2, 0.2)).days('a', 4000, lines, 0.0, 1.0):
            n.update(d.lines)
        assert [n[i] / (4000 * lines) for i in range(4)] == pytest.approx([0.5, 0.25, 0.125, 0.125], abs=0.01)


def test_the_next_line_of_an_order_goes_by_frequency_times_lift():
    """Every order of two, against the chance worked out for each pair; and one of three with two lifts at once."""
    f = [0.4, 0.3, 0.2, 0.1]
    lift = {(0, 3): 5.0, (1, 3): 2.0, (1, 2): 3.0}
    times = lambda i, j: lift.get((i, j)) or lift.get((j, i)) or 1.0
    c, rng, n, N = Customers(_items(*f), lift), random.Random(2), Counter(), 120_000
    for _ in range(N):
        got = c.order(rng, 3)
        assert len(set(got)) == 3
        n[tuple(got)] += 1
    for a in range(4):
        rest = [i for i in range(4) if i != a]
        w = {b: f[b] * times(a, b) for b in rest}
        for b in rest:
            last = [i for i in rest if i != b]
            v = {x: f[x] * times(a, x) * times(b, x) for x in last}
            for x in last:
                want = f[a] / sum(f) * w[b] / sum(w.values()) * v[x] / sum(v.values())
                assert n[a, b, x] / N == pytest.approx(want, abs=4 * math.sqrt(want / N) + 1e-4)


def test_a_day_is_so_many_lines_in_orders_of_so_many():
    c = Customers(_items(*[0.5] * 50, qty=3))
    days = c.days('b', 3000, 30.0, 0.2, 4.0)
    size = [sum(d.lines.values()) for d in days]
    mean = sum(size) / len(size)
    assert mean == pytest.approx(30.0, abs=0.5) and math.sqrt(sum((x - mean) ** 2 for x in size) / len(size)) == pytest.approx(6.0, rel=0.08)
    # Units are drawn for each line and added up.
    assert sum(sum(d.units.values()) for d in days) / sum(size) == pytest.approx(c.items[0].demand.line.mean(), rel=0.02)
    assert all(set(d.units) == set(d.lines) and all(d.units[s] >= n for s, n in d.lines.items()) for d in days)
    # Each day has its own stream, and orders are of the size asked.
    assert c.days('b', 10, 30.0, 0.2, 4.0) == days[:10] and c.days('c', 10, 30.0, 0.2, 4.0) != days[:10]
    seen, real = [], c.order
    c.order = lambda rng, k: seen.append(k) or real(rng, k)
    c.days('b', 400, 300.0, 0.0, 4.0)
    assert sum(seen) / len(seen) == pytest.approx(4.0, abs=0.1)


def test_an_order_cannot_hold_more_than_there_is():
    c = Customers(_items(0.5, 0.5, 1e-6))
    assert sorted(c.order(random.Random(1), 9)) == [0, 1, 2]
    day = c.day(random.Random(1), 40.0, 0.0, 30.0)
    assert sum(day.lines.values()) == 40
    for bad, why in ((lambda: Customers([]), 'nothing here'), (lambda: Customers(_items(0.5, 0.5), {(0, 1): 0.5}), 'below 1'),
                     (lambda: c.days('x', 1, 5.0, 0.0, 0.5), 'at least one line')):
        with pytest.raises(ValueError, match=why):
            bad()


def test_what_buying_together_comes_to_over_a_day():
    """Against counted days: pairs bought together, with a day that is one order and one that is many."""
    rng = random.Random(4)
    items = _items(*[rng.uniform(0.1, 1.0) for _ in range(120)])
    lift = {(i, j): rng.uniform(2.0, 5.0) for i in range(120) for j in range(i + 1, 120) if i // 12 == j // 12}
    c = Customers(items, lift)
    for lines, together, near, linked_near in ((6.0, 6.0, 0.08, 0.17), (24.0, 2.0, 0.03, 0.03)):
        says, total, on, seen = c.day_lift(lines, together), Counter(), Counter(), Counter()
        days = c.days('d', 12000, lines, 0.0, together)
        for d in days:
            total.update(d.lines), on.update(d.lines.keys())
            for i in d.lines:
                for j, n in d.lines.items():
                    if i != j:
                        seen[i // 12 == j // 12] += n
        got = {}
        for linked in (True, False):
            usual = [(on[i] * total[j] / len(days), says(i, j)) for i in range(120) for j in range(120)
                     if i != j and (i // 12 == j // 12) == linked]
            got[linked] = seen[linked] / sum(u for u, _ in usual)
            assert sum(u * s for u, s in usual) / sum(u for u, _ in usual) == pytest.approx(
                got[linked], rel=linked_near if linked else near), (lines, linked, got)
        assert got[True] > 1.05 and got[False] < 0.98
    # A day of one line has no other.
    assert Customers(items).day_lift(1.0, 3.0)(0, 1) == 0.0


def test_a_day_of_few_lines_keeps_its_number():
    days = Customers(_items(0.5, 0.5, 0.5)).days('r', 20000, 6.0, 0.1, 1.0)
    size = Counter(sum(d.lines.values()) for d in days)
    assert sum(k * n for k, n in size.items()) / 20000 == pytest.approx(6.0, abs=0.03) and set(size) >= {5, 6, 7}


# ── what it means for a rule ─────────────────────────────────────────────────────────────────

def test_fair_shares_add_up_to_the_aisles_opened_when_items_have_many_lines():
    """Charged once for each item picked, against aisles counted day by day, from rare items to several lines a day."""
    rng = random.Random(1)
    items = _items(*[rng.uniform(0.05, 1.0) for _ in range(60)])
    c = Customers(items)
    aisle = {o.sku: o.sku % 12 for o in items}                     # five items to an aisle
    # A day of few lines has nearly a set number of them, so its visits spread over a few more aisles.
    for lines, near in ((3.0, 0.04), (40.0, 0.012), (150.0, 0.012)):
        known = small.usual_rates(items, c.days('before', 3000, lines, 0.1, 2.0), 0.5)
        book = AisleBook(known)
        for sku, a in aisle.items():
            book.add(sku, a, 100.0)
        charged = sum(known[s].days * book.visit(s, a, 100.0, fair_share)[0] for s, a in aisle.items())
        days = c.days('then', 3000, lines, 0.1, 2.0)
        opened = sum(len({aisle[s] for s in d.lines}) for d in days) / 3000
        assert charged == pytest.approx(opened, rel=near), lines
        # And the chance that nothing else opens it still goes by lines.
        alone = sum(1 for d in days if not any(aisle[s] == 0 for s in d.lines)) / 3000
        assert book.visit('new', 0, 100.0, alone_chance)[0] == pytest.approx(alone, abs=0.03)


def test_the_even_split_is_the_mean_of_one_over_all_who_are_there():
    rng = random.Random(5)
    for n, top in ((0, 1.0), (1, 1.0), (4, 1.0), (12, 0.9), (300, 0.9), (300, 0.01)):
        chances, split = [rng.uniform(0.0, top) for _ in range(n)], FairShare()
        there = [1.0]                                               # there[k]: the chance that k others are
        for p in chances:
            split.add(p)
            there = [(there[k] if k < len(there) else 0.0) * (1 - p) + (there[k - 1] * p if k else 0.0) for k in range(len(there) + 1)]
        assert split.share == pytest.approx(sum(q / (1 + k) for k, q in enumerate(there)), rel=1e-4)
    assert split.share == pytest.approx(fair_share(sum(chances)), rel=0.01)         # many, each rare


def test_a_link_makes_an_item_likelier_to_be_there_but_never_more_than_sure():
    d = Demand(2.0, 1.4, 0.8)
    assert d.ordered() == 0.8 and d.ordered(2.0) == pytest.approx(0.96) and d.ordered(0.0) == 0.0
    assert Demand(0.1, 1.0).ordered() == 0.1 and Demand(3.0, 1.0).ordered() == 1.0


def test_a_rule_is_told_of_a_days_visit_and_a_days_links(monkeypatch):
    cut = _cut(20, 60)
    s = {**small.DEFAULTS, 'days': 3, 'store_lines': 0.3, 'ful_lines': 1.5, 'history_days': 80, 'coverage_days': 4.0}
    site, script = small.build(cut, Strategy(), s)
    for c, lines, together in zip(site.channels, (s['store_lines'], s['ful_lines']), (s['store_order_lines'], s['ful_order_lines'])):
        orders, book = cut['orders'][c.name], c.prices.book
        want = Customers(orders, cut['lift'][c.name]).day_lift(lines * len(orders), together)
        (a, b) = next(iter(cut['lift'][c.name]))
        assert book._lift(a, b) == want(a, b) != 1.0 and book._lift(b, a) == want(b, a)
        # The picker takes a day's units of an item at one visit.
        seen, real = [], load.pack_picking
        monkeypatch.setattr(load, 'pack_picking', lambda values, **kw: seen.append(kw['line']) or real(values, **kw))
        o = max(orders, key=lambda o: book.demand[o.sku].lines)
        unit = viable_storage_units(o, 2)[0]
        c.prices.picking(unit, next(iter(next(bins for size in c.shelves.free(unit) for bins in size.values()))))
        monkeypatch.undo()
        d = book.demand[o.sku]
        assert seen == [d.visit] and (d.visit > 1.2 * d.units) == (c.name == 'fulfillment')
        # Stock is planned on units a day, however many visits they are.
        up_to = c.stock.levels[o.sku][1]
        assert up_to <= 1 + max(line_floor(o.demand.line, s['floor_lines']), 4.0 * d.lines * d.units) + 3 * d.lines * d.units
    # The days the rates come from are not the days that are run.
    before = Customers(cut['orders']['store'], cut['lift']['store']).days('1/store/before', 3, 0.3 * len(cut['orders']['store']), 0.1, 6.0)
    assert [d['store'] for d in script] != [d.units for d in before]
    counted = []
    real = small.usual_rates
    monkeypatch.setattr(small, 'usual_rates', lambda orders, history, unseen: counted.append(history) or real(orders, history, unseen))
    _site, script = small.build(cut, Strategy(), s)
    assert all(day[name] not in [d.units for d in history] for history, name in zip(counted, ('store', 'fulfillment')) for day in script)


def test_the_rates_a_rule_knows_count_days_and_lines_apart():
    from Optimization.operation.orders import Day
    a, b, c = _items(0.5, 0.5, 0.5, qty=2)
    history = [Day({0: 9, 1: 2}, {0: 3, 1: 1}), Day({0: 2}, {0: 1}), Day({}, {}), Day({0: 4}, {0: 2})]
    known = small.usual_rates([a, b, c], history, 0.5)
    assert (known[0].lines, known[0].days) == (6 / 4, 3 / 4) and known[0].units == a.demand.line.mean()
    assert known[0].visit == pytest.approx(2 * a.demand.line.mean())        # two lines on a day it is ordered
    assert (known[1].lines, known[1].visit) == (1 / 4, b.demand.line.mean())
    assert (known[2].lines, known[2].days) == (0.5 / 4, 0.5 / 4)            # never seen
