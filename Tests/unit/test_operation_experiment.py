"""One description of an experiment always gives the same runs (`Optimization/operation/experiment.py`)."""
from __future__ import annotations

import copy
import json
import os
import pathlib
import pickle
import random
import subprocess
import sys

import pytest

from Optimization.operation import experiment as ex
from Optimization.operation import small
from Optimization.operation.strategy import PICKS, TRAILERS, Strategy, aisle_by_aisle, first_to_arrive
from Warehouse.catalog.Demand import Demand, LineDistribution
from Warehouse.catalog.Order import Order
from Warehouse.generation.generate_inventory import fits_fulfillment
from Warehouse.kernel.regime import FULFILLMENT

ROOT = pathlib.Path(__file__).resolve().parents[2]
SMALL = {'items': 51, 'days': 6, 'warm': 1, 'store_lines': 0.2, 'ful_lines': 0.5, 'history_days': 60,
         'aisle_bays': 8, 'aisle_levels': 3}                         # short aisles, so that a run is quick


def _cut(big=25, little=26, shared='fits'):
    """`big` items of any size and `little` ones that fit a fulfillment bin, each with a demand in every channel that
    sells it."""
    rng = random.Random(3)
    size = lambda hi: [rng.randint(3, hi) for _ in range(3)]
    items = [Order.build(i, 'conveyable', 'food', *size(40), rng.randint(1, 60), rng.random(), rng.randint(1, 4)) for i in range(big)]
    items += [Order.build(100 + i, 'conveyable', 'food', *size(14), rng.randint(1, 9), rng.random(), rng.randint(1, 4))
              for i in range(little)]
    there = {o.sku: Order.build(o.sku, FULFILLMENT, FULFILLMENT, o.length, o.width, o.height, o.weight, rng.random(), rng.randint(1, 2))
             for o in items if fits_fulfillment(o)}
    return small.sold(items, there, {(0, 1): 3.0, (2, 5): 2.0, (100, 101): 4.0, (102, 104): 2.5}, shared)


CUT = _cut()


def _experiment(change=None, **kw):
    return ex.describe('first', 'does it repeat?', 'a profile', CUT, change={**SMALL, **(change or {})}, **kw)


def _numbers(result):
    """A result without how long the computer took."""
    return {k: v for k, v in result.items() if k not in ('fill_seconds', 'run_seconds')}


def _edited(e, edit):
    d = json.loads(e.to_text())
    edit(d)
    return json.dumps(d)


# ── the same runs ────────────────────────────────────────────────────────────────────────────

def test_a_description_survives_its_file():
    e = _experiment({'store.drop_s': 0.1 + 0.2, 'lead_days': [1, 3]}, seeds=(3, 1), strategies=(Strategy(bins='least'), Strategy()))
    back = ex.Experiment.from_text(e.to_text())
    assert back == e and back.id == e.id and back.runs == e.runs and back.to_text() == e.to_text()
    assert back.values['store']['drop_s'] == 0.1 + 0.2 and back['lead_days'] == (1, 3)
    assert back.values['fulfillment'].lane == back.values['store'].lane == 8 * 48.0
    assert [(r.seed, r.strategy.bins) for r in e.runs] == [(3, 'least'), (3, 'naive'), (1, 'least'), (1, 'naive')]


def test_the_same_file_gives_the_same_numbers_in_another_program(tmp_path):
    """Two fresh programs with different hash seeds, and this one."""
    e = _experiment(strategies=(Strategy(bins='share'),))
    (tmp_path / 'e.json').write_text(e.to_text(), encoding='utf-8')
    (tmp_path / 'cut.pkl').write_bytes(pickle.dumps(CUT))
    code = ('import json, pickle, sys\n'
            'from Optimization.operation.experiment import Experiment\n'
            'e = Experiment.from_text(open(sys.argv[1], encoding="utf-8").read())\n'
            'r = e.run(pickle.load(open(sys.argv[2], "rb")), e.runs[0])\n'
            'print(json.dumps({k: v for k, v in r.items() if k not in ("fill_seconds", "run_seconds")}, sort_keys=True))')
    going = [subprocess.Popen([sys.executable, '-c', code, str(tmp_path / 'e.json'), str(tmp_path / 'cut.pkl')], cwd=ROOT,
                              stdout=subprocess.PIPE, text=True, env={**os.environ, 'PYTHONHASHSEED': seed, 'PYTHONPATH': str(ROOT)})
             for seed in ('1', '2')]
    there = [p.communicate(timeout=120)[0].strip() for p in going]
    assert [p.returncode for p in going] == [0, 0]
    here = json.dumps(_numbers(e.run(CUT, e.runs[0])), sort_keys=True)
    assert there == [here, here] and '"days"' in here


def test_runs_do_not_touch_one_another():
    e = _experiment(strategies=(Strategy(), Strategy(bins='least')), seeds=(1, 2))
    before = ex.fingerprint(CUT)
    forward = [_numbers(e.run(CUT, r)) for r in e.runs]
    back = [_numbers(e.run(CUT, r)) for r in reversed(e.runs)][::-1]
    assert forward == back
    assert ex.fingerprint(CUT) == before and [r['id'] for r in forward] == [r.id for r in e.runs]
    # One seed is one set of orders for every strategy; another seed is another.
    ordered = [[d['ordered'] for d in r['days']] for r in forward]
    assert ordered[0] == ordered[1] != ordered[2] == ordered[3]


def test_a_description_changed_nothing_about_the_run():
    e = _experiment()
    plain = small.run(CUT, Strategy(), {**small.DEFAULTS, **SMALL, 'seed': 1})
    assert _numbers(e.run(CUT, e.runs[0]))['days'] == plain['days']


def test_the_order_links_are_listed_in_changes_nothing():
    turned = {**CUT, 'lift': {n: dict(reversed(list(rows.items()))) for n, rows in CUT['lift'].items()}}
    e = _experiment(strategies=(Strategy(bins='least'),))
    assert list(turned['lift']['store']) != list(CUT['lift']['store']) and ex.fingerprint(turned) == e.goods
    assert _numbers(e.run(turned, e.runs[0])) == _numbers(e.run(CUT, e.runs[0]))


# ── every input counts ───────────────────────────────────────────────────────────────────────

def _other(name, value):
    """Another value of a setting, far enough off to change a run."""
    return {'warm': 2, 'lead_days': [2, 3], 'store_lines': 0.9, 'ful_lines': 0.9, 'headroom': 3.0,
            'ful_space': 0.4, 'store_order_lines': 1.0, 'ful_order_lines': 6.0, 'dock_load': 3.0, 'day_hours': 0.3, 'day_swing': 0.9, 'units_spread': 3.0, 'floor_lines': 6.0, 'pickers': 1, 'putters': 1,
            'packers': 1, 'aisle_bays': 20, 'aisle_levels': 4, 'ful_aisle_in': 36, 'days': 7, 'history_days': 200,
            'part_pallet': 0.0, 'unseen_orders': 5.0, 'shelf_days': 6.0,
            }.get(name) or (value * 3 if type(value) in (int, float) else next(w for w in ex.WORDS[name] if w != value))


def test_every_setting_and_time_is_in_the_id_except_the_warm_days():
    base = _experiment()
    seen = {base.runs[0].id}
    items = {'items', 'shared'}                                     # cannot change without other goods
    for name in set(small.USUAL) - items:
        e = _experiment({name: _other(name, base[name])})
        assert e.id != base.id, name
        assert (e.runs[0].id == base.runs[0].id) == (name == 'warm'), name
        seen.add(e.runs[0].id)
    times = 0
    for channel, v in base.values.items():
        for name, i in v.inputs.items():
            if name not in ex.SITE_WIDE:
                seen.add(_experiment({f'{channel}.{name}': i.value + 1}).runs[0].id)
                times += 1
    for name in ex.SITE_WIDE:
        seen.add(_experiment({f'store.{name}': 1, f'fulfillment.{name}': 1}).runs[0].id)
    assert len(seen) == 1 + len(small.USUAL) - len(items) - 1 + times + len(ex.SITE_WIDE)
    # The strategy, the seed, the goods, the equations and which way the aisles run are in it too.
    for how in ({'seeds': (2,)}, {'strategies': (Strategy(bins='least'),)}):
        seen.add(_experiment(**how).runs[0].id)
    way = base.values['store'].height
    for edit in (lambda d: d['goods'].update(fingerprint='another'), lambda d: d['times']['store'].update(one_way=False),
                 lambda d: d['times']['store'].update(hands='2 * (' + d['times']['store']['hands'] + ')'),
                 lambda d: d['times']['store'].update(height='2 * (' + way + ')')):
        seen.add(ex.Experiment.from_text(_edited(base, edit)).runs[0].id)
    assert len(seen) == 1 + len(small.USUAL) - len(items) - 1 + times + len(ex.SITE_WIDE) + 6
    assert all(len(x) == 16 for x in seen)


def test_the_trailer_and_pick_rules_are_in_the_id(monkeypatch):
    monkeypatch.setitem(TRAILERS, 'newest', first_to_arrive)
    monkeypatch.setitem(PICKS, 'backwards', aisle_by_aisle)
    e = _experiment(strategies=(Strategy(), Strategy(trailer='newest'), Strategy(picks='backwards')))
    assert len({r.id for r in e.runs}) == 3


def test_every_setting_reaches_the_run():
    """A setting in the file that the run ignored would be a lie.  Each is tried where it can show."""
    calm = {'days': 12, 'coverage_days': 4.0}
    left_over = {**calm, 'day_hours': 0.25, 'packers': 1, 'putters': 2, 'pickers': 2, 'dock_load': 1.2}
    fast = {**calm, 'store_lines': 0.6, 'ful_lines': 0.9, 'coverage_days': 20.0, 'days': 20}
    short_aisles = {**calm, 'aisle_bays': 2, 'aisle_levels': 1}
    together = {**calm, 'store_lines': 0.6, 'ful_lines': 0.9, 'dock_load': 0.05, 'day_hours': 1.0}      # pallets, side by side
    where = {'packers': (together, 1), 'putters': (left_over, 1), 'pickers': (left_over, 1), 'day_hours': (left_over, 0.1),
             'dock_load': (left_over, 3.0), 'safety_days': (fast, 6.0), 'headroom': (short_aisles, 3.0), 'days': (calm, 13),
             'coverage_days': (calm, 9.0)}
    where['stocks'] = ({**calm, 'ful_space': 0.4}, 'all')           # with room for all, all may be worth it
    plain: dict = {}

    def days(change, bins='naive'):
        e = _experiment(change, strategies=(Strategy(bins=bins),))
        return e.run(CUT, e.runs[0])['days']
    ignored = []
    for name in sorted(set(small.USUAL) - {'items', 'shared', 'warm', 'store_keeps', 'opening'}):
        base, other = where.get(name, (calm, _other(name, small.USUAL[name].value)))
        if id(base) not in plain:
            plain[id(base)] = days(base)
        if days({**base, name: other}) == plain[id(base)]:
            ignored.append(name)
    assert ignored == []
    # The opening rule only differs for a strategy that is not naive.  What the store keeps is in its own tests.
    assert days({**calm, 'opening': 'own'}, 'least') != days(calm, 'least')


def test_every_task_time_reaches_the_run():
    """Small carts, so that they are changed; everything else as usual."""
    base = {'days': 9, 'coverage_days': 3.0, 'ful_lines': 0.9, 'store_lines': 0.6, 'store.cart': 25000, 'fulfillment.cart': 7000}

    def hours(change, edit=lambda d: None):
        e = ex.Experiment.from_text(_edited(_experiment({**base, **change}), edit))
        return [(d['hours'], d['finish_h']) for d in e.run(CUT, e.runs[0])['days']]
    plain, usual, ignored = hours({}), small.usual_values(), []
    for channel, v in usual.items():
        for name, i in v.inputs.items():
            both = ('store', 'fulfillment') if name in ex.SITE_WIDE else (channel,)
            if hours({f'{c}.{name}': i.value * 2 + 1 for c in both}) == plain:
                ignored.append((channel, name))
    # Handoffs cost nothing yet, so their pace shows nothing; goods shelved today are picked tomorrow, however late
    # that was; and the naive put digs for little.
    quiet = {'pace_handoff', 'shelved_delay_s', 'pace_digging', 'dig'}
    # Nothing in fulfillment is that heavy or long, and it has no pallets.
    assert {n for c, n in ignored if c == 'fulfillment'} <= quiet | {'load_s', 'load_s_per_ft', 'pace_equipment',
                                                                     'heavy_weight', 'long_side', 'long_ratio', 'awkward_extra'}
    assert {n for c, n in ignored if c == 'store'} <= quiet | {'long_ratio'}        # nothing is 3 to 7 times as long as wide
    for edit in (lambda d: d['times']['store'].update(hands='2 * (' + d['times']['store']['hands'] + ')'),
                 lambda d: d['times']['store'].update(height='2 * (' + d['times']['store']['height'] + ')'),
                 lambda d: d['times']['fulfillment'].update(one_way=False)):
        assert hours({}, edit) != plain


def test_every_run_input_that_was_once_fixed_in_the_code_can_be_read_back():
    e = _experiment({'aisle_bays': 20})
    assert e.values['fulfillment'].lane == ex.Experiment.from_text(e.to_text()).values['fulfillment'].lane == 960.0


def test_the_usual_values_and_the_walk_to_change_a_cart():
    """Pinned, so that changing one is a decision and not a slip."""
    s = {n: i.value for n, i in small.USUAL.items()}
    assert s == dict(
        items=500, store_lines=0.012, ful_lines=0.7, store_order_lines=6.0, ful_order_lines=2.0, days=40, warm=10, history_days=400, shared='fits', stocks='worth', ful_space=1.0,
        opening='naive', store_keeps='level', coverage_days=10.0, aisle_bays=50, aisle_levels=10, day_swing=0.0, units_spread=2.0, safety_days=2.0,
        floor_lines=2.0, headroom=1.25, day_hours=10.0, packers=2, putters=2, pickers=3, dock_load=0.75,
        lead_days=(1, 1, 2), shelf_days=1.0, unseen_orders=0.5, part_pallet=0.5, ful_aisle_in=72)
    assert {n for n, i in small.USUAL.items() if i.source == 'assumed'} == {
        'day_swing', 'units_spread', 'safety_days', 'floor_lines', 'headroom', 'day_hours', 'packers', 'putters', 'pickers', 'dock_load',
        'store_order_lines', 'ful_order_lines', 'lead_days', 'shelf_days', 'unseen_orders', 'part_pallet', 'ful_aisle_in'}
    values = small.usual_values()
    assert [(v['swap_group'], v['spacing_ft'], v.inputs['spacing_ft'].source) for v in values.values()] == [
        (10.0, 15.0, 'assumed'), (10.0, 8.0, 'assumed')]
    site, _script = small.build(CUT, Strategy(), {**small.DEFAULTS, **SMALL, 'aisle_bays': 50})
    assert site.packing.packers == 2 and {(c.put_away.putters, c.picking.pickers) for c in site.channels} == {(2, 3)}
    assert all(v.lane == 2400.0 for v in values.values())
    # Half of ten aisles, 75 or 40 ft, and round by the next lane: 400 ft and 15^2 / 75 or 8^2 / 40 more.
    assert [c.picking.swap_inches for c in site.channels] == pytest.approx([12 * 478.0, 12 * 441.6])


def test_what_does_not_decide_a_number_is_not_in_the_id():
    e = _experiment(strategies=(Strategy(), Strategy(bins='least')), seeds=(1, 2))

    def edit(d):
        d.update(name='second', question='and now?', seeds=[2, 1], strategies=d['strategies'][::-1])
        d['goods']['profile'] = 'moved'
        d['settings']['days'].update(source='measured', note='a new note')
        d['settings']['dock_load']['value'] = 0.75
        d['settings']['coverage_days']['value'] = 10                    # 10 and 10.0 are one value
        d['times']['store']['inputs']['drop_s'].update(value=30, source='measured', note='timed')
        d['times']['store']['hands'] = '( ' + d['times']['store']['hands'] + ' )'          # the same equation
        d['settings'] = dict(reversed(d['settings'].items()))
    other = ex.Experiment.from_text(_edited(e, edit))
    assert other != e and other.id == e.id and {r.id for r in other.runs} == {r.id for r in e.runs}
    # A run shared by two experiments has one id in both.
    assert _experiment(seeds=(2,)).runs[0].id in {r.id for r in e.runs}
    # Nor is a setting that the others switch off, and 0 is 0.
    alone, apart = {**SMALL, 'shared': 'none', 'safety_days': 0}, _cut(shared='none')
    ids = {ex.describe('n', 'q', 'p', apart, change={**alone, **more}).id for more in ({}, {'store_keeps': 'point'}, {'stocks': 'all'}, {'ful_space': 0.5}, {'safety_days': -0.0})}
    assert len(ids) == 1
    assert _experiment({'stocks': 'all'}).id == _experiment({'stocks': 'all', 'ful_space': 0.5}).id != _experiment().id


def test_the_goods_are_checked_and_every_part_of_them_counts():
    e = _experiment()
    prints = {e.goods}
    for attr, value in (('weight', 99), ('length', 5), ('height', 5), ('width', 5), ('_sku', 77)):
        other = copy.deepcopy(CUT)
        setattr(other['orders']['store'][3], attr, value)
        prints.add(ex.fingerprint(other))
        with pytest.raises(ValueError, match='not the goods'):
            e.run(other, e.runs[0])
    o = CUT['orders']['store'][3]
    build = lambda **kw: Order.build(**{**dict(sku=o.sku, handling='conveyable', category='food', length=o.length, width=o.width,
                                              height=o.height, weight=o.weight, relative_frequency=o.demand.relative_frequency,
                                              qty_rate=o.demand.quantity_rate), **kw})
    planned = build()
    planned.stock_plan = [(False, 1, 3)]                            # how it is packed
    law = LineDistribution.poisson(o.demand.quantity_rate)
    law.params['lam'] += 1.0
    lined = build()
    lined.demand = Demand.from_rates(o.demand.relative_frequency, o.demand.quantity_rate, law)
    for new, fresh in ((build(), False), (planned, True), (lined, True), (build(handling='bulky'), True), (build(relative_frequency=0.001), True), (build(qty_rate=9), True),
                       (build(category='toys'), True)):
        other = {**CUT, 'orders': {**CUT['orders'], 'store': [new if x is o else x for x in CUT['orders']['store']]}}
        assert (ex.fingerprint(other) not in prints) == fresh
        prints.add(ex.fingerprint(other))
    for lift in ({(0, 1): 3.0001, (2, 5): 2.0}, {(0, 1): 3.0}):
        prints.add(ex.fingerprint({**CUT, 'lift': {**CUT['lift'], 'store': lift}}))
    turned = {**CUT, 'orders': {**CUT['orders'], 'store': CUT['orders']['store'][::-1]}}
    prints.add(ex.fingerprint(turned))                               # the sampler goes by their order
    assert len(prints) == 1 + 5 + 6 + 2 + 1
    with pytest.raises(ValueError, match='not the goods'):
        e.run(turned, e.runs[0])
    # How many there are, and whether both channels sell some, is said in the file and must be so.
    for change, why in (({'items': 7}, 'items: says 7, and there are 51'), ({'shared': 'none'}, "shared: says 'none', and")):
        with pytest.raises(ValueError, match=why):
            _experiment(change)
        wrong = ex.Experiment.from_text(_edited(e, lambda d: d['settings'][next(iter(change))].update(value=next(iter(change.values())))))
        with pytest.raises(ValueError, match=why):
            wrong.run(CUT, wrong.runs[0])
    apart = _cut(shared='none')
    assert not {o.sku for o in apart['orders']['store']} & {o.sku for o in apart['orders']['fulfillment']}
    with pytest.raises(ValueError, match="shared: says 'fits', and 0"):
        ex.describe('n', 'q', 'p', apart, change=SMALL)


# ── nothing is filled in ─────────────────────────────────────────────────────────────────────

def test_a_file_that_is_not_complete_is_refused():
    e = _experiment()
    settings, times = lambda d: d['settings'], lambda d: d['times']['store']
    for edit, why in (
            (lambda d: d.pop('seeds'), 'missing'), (lambda d: d.update(extra=1), 'unknown'),
            (lambda d: d.update(format=1), 'format 1'), (lambda d: d.update(format=3), 'format 3'),
            (lambda d: settings(d).pop('headroom'), r"settings: missing \['headroom'\]"),
            (lambda d: settings(d).update(speed=settings(d)['days']), r"unknown \['speed'\]"),
            (lambda d: settings(d)['days'].pop('source'), 'missing'), (lambda d: settings(d)['days'].update(value=5.5), 'whole number'),
            (lambda d: settings(d)['days'].update(value=True), 'whole number'),
            (lambda d: settings(d)['days'].update(value=0), 'above 0'), (lambda d: settings(d)['headroom'].update(value='1.2'), 'a number'),
            (lambda d: settings(d)['dock_load'].update(value=-1), '0 or more'), (lambda d: settings(d)['warm'].update(value=6), 'at least one day'),
            (lambda d: settings(d)['shared'].update(value='some'), 'one of'), (lambda d: settings(d)['ful_order_lines'].update(value=0.5), 'at least 1'),
            (lambda d: settings(d)['store_order_lines'].update(value=0.5), 'at least 1'), (lambda d: settings(d)['units_spread'].update(value=0.9), 'at least 1'),
            (lambda d: settings(d)['lead_days'].update(value=[0, 1]), 'whole days'), (lambda d: settings(d)['lead_days'].update(value=[]), 'whole days'),
            (lambda d: settings(d)['days'].update(source='guessed'), 'source'),
            (lambda d: times(d)['inputs'].pop('drop_s'), r"store times: missing \['drop_s'\]"),
            (lambda d: times(d)['inputs']['drop_s'].update(value=None), 'a number'), (lambda d: times(d).pop('one_way'), 'missing'),
            (lambda d: times(d).update(one_way=0), 'true or false'), (lambda d: times(d).update(hands='w +'), 'expected a value'),
            (lambda d: times(d).update(hands='w * mystery'), 'mystery'),
            (lambda d: d['times'].pop('store'), 'channels: missing'), (lambda d: d.update(seeds=[1, 1]), 'none twice'),
            (lambda d: d.update(seeds=[]), 'at least one'), (lambda d: d.update(seeds=[1.5]), 'whole numbers'),
            (lambda d: d.update(strategies=[]), 'at least one'), (lambda d: d['strategies'][0].update(bins='luck'), 'bins must be'),
            (lambda d: d['strategies'][0].pop('picks'), 'missing'), (lambda d: d.update(question=''), 'question'),
            # another unit, or words that are not words
            (lambda d: settings(d)['day_hours'].update(unit='min'), "in 'h', not 'min'"),
            (lambda d: times(d)['inputs']['drop_s'].update(unit='min'), "in 's', not 'min'"),
            (lambda d: settings(d)['days'].update(unit=None), 'must be words'), (lambda d: settings(d)['days'].update(note=[5]), 'must be words'),
            (lambda d: d.update(name=5), 'name: must be words'), (lambda d: d.update(name=' '), 'name: must be words'),
            (lambda d: d['goods'].update(profile=None), 'profile'), (lambda d: d['goods'].update(fingerprint=None), 'goods'),
            (lambda d: d['goods'].update(more=1), 'unknown'), (lambda d: d.update(format=True), 'format True'),
            (lambda d: d.update(format=0), 'format 0'), (lambda d: d.update(format=2.0), 'format 2.0'),
            # laid out some other way
            (lambda d: d.update(settings=None), 'laid out'), (lambda d: d.update(seeds=None), 'laid out'),
            (lambda d: settings(d).update(days=5), 'laid out|missing'), (lambda d: times(d).update(hands=None), 'laid out'),
            # numbers that no run could use
            (lambda d: settings(d)['headroom'].update(value=10 ** 400), 'a number'), (lambda d: d.update(seeds=[True]), 'whole numbers'),
            (lambda d: settings(d)['lead_days'].update(value=[1.5]), 'whole days'),
            (lambda d: times(d)['inputs']['drop_s'].update(value=True), 'a number'),
            *[(lambda d, n=n: settings(d)[n].update(value=0), 'above 0') for n in ('headroom', 'day_hours', 'pickers', 'dock_load')],
            *[(lambda d, n=n: times(d)['inputs'][n].update(value=0), 'above 0') for n in ex.NOT_ZERO],
            (lambda d: times(d)['inputs']['landed_s'].update(value=9), 'whole site'),
            (lambda d: times(d).update(height='1'), "must use .*'y'"), (lambda d: times(d).update(hands='w'), 'must use')):
        with pytest.raises(ValueError, match=why):
            ex.Experiment.from_text(_edited(e, edit))
    text = e.to_text()
    with pytest.raises(ValueError, match='given twice'):
        ex.Experiment.from_text(text.replace('"format": 2,', '"format": 2, "name": "x",'))
    with pytest.raises(ValueError, match='swing of days'):
        far = _experiment({'day_swing': 1e200})
        far.run(CUT, far.runs[0])
    with pytest.raises(ValueError, match='NaN'):
        ex.Experiment.from_text(text.replace('"value": 1.25', '"value": NaN'))
    with pytest.raises(ValueError, match='a number'):
        ex.Experiment.from_text(text.replace('"value": 1.25', '"value": 1e999'))
    # What may be 0, and a file's own equation and order of days, are read as they are.
    assert 'ful_space' in ex.MAY_BE_ZERO
    e = _experiment({**{n: 0 for n in ex.MAY_BE_ZERO}, 'lead_days': [3, 1]})
    way = '2 * (' + e.values['store'].height + ')'
    back = ex.Experiment.from_text(_edited(e, lambda d: d['times']['store'].update(height=way)))
    assert back['lead_days'] == (3, 1) and back.values['store'].height == way and not any(back[n] for n in ex.MAY_BE_ZERO)


def test_a_usual_value_that_changes_later_leaves_an_old_file_alone(monkeypatch):
    e = _experiment()
    text = e.to_text()
    monkeypatch.setitem(small.USUAL, 'headroom', small.USUAL['headroom']._replace(value=3.0))
    monkeypatch.setitem(small.DEFAULTS, 'headroom', 3.0)
    monkeypatch.setitem(small.DEFAULTS, 'aisle_bays', 7)
    back = ex.Experiment.from_text(text)
    assert back.id == e.id and back['headroom'] == 1.25
    assert _experiment().id != e.id


def test_a_change_says_it_was_declared_and_must_name_an_input():
    e = _experiment({'store.drop_s': 20, 'headroom': 1.5})
    assert small.USUAL['headroom'].source == 'assumed'
    # Its note was about the old value, and says so; changed again, it still tells of the first.
    drop = e.values['store'].inputs['drop_s']
    assert drop.note == 'changed from 30.0 assumed: no published time found' and drop.changed(5).note == drop.note
    assert e.settings['headroom'].note.startswith('changed from 1.25 assumed: ')
    assert e.settings['headroom'].source == e.values['store'].inputs['drop_s'].source == 'declared'
    assert e.values['fulfillment'].inputs['drop_s'] == small.usual_values()['fulfillment'].inputs['drop_s']
    for bad in ({'speed': 1}, {'store.speed': 1}, {'moon.drop_s': 1}, {'store.drop_s': 'slow'}):
        with pytest.raises(ValueError):
            _experiment(bad)


def test_the_ranges_to_try_are_values_an_experiment_takes():
    """On both sides of the usual one, each accepted and kept as it is."""
    size = lambda v: sum(v) / len(v) if isinstance(v, tuple) else v
    for name, (low, high) in small.RANGES.items():
        usual = small.USUAL[name]
        assert size(low) < size(usual.value) < size(high), name
        for value in (low, high):
            assert ex.setting(name, usual.changed(value)).value == value


def test_the_task_times_to_try_are_changes_an_experiment_takes():
    """Each in both channels, on its own side of the usual one, and nothing else changed."""
    usual = _experiment().values
    for what, sides in small.TIME_RANGES.items():
        for change, way in zip(sides, (-1, 1)):
            values = _experiment(change).values
            moved = {f'{c}.{n}': (values[c][n], usual[c][n]) for c in usual for n in usual[c].inputs if values[c][n] != usual[c][n]}
            assert set(moved) == set(change) and {k.split('.')[0] for k in change} == {'store', 'fulfillment'}, what
            assert all((new - old) * way > 0 for new, old in moved.values()), what
    walk = small.WALK_BETWEEN_AISLES
    assert set(walk) == {'store.between_aisles', 'fulfillment.between_aisles'} and all(v['between_aisles'] == 1.0 for v in _experiment(walk).values.values())
    assert all(low == pytest.approx(0.7 * usual[k.split('.')[0]]['cart']) for k, low in small.TIME_RANGES['cart filled to 70%'][0].items())
