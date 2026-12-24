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
from Warehouse.kernel.regime import FULFILLMENT

ROOT = pathlib.Path(__file__).resolve().parents[2]
SMALL = {'store_items': 25, 'ful_items': 26, 'days': 6, 'warm': 1, 'store_lines': 0.2, 'ful_lines': 0.5, 'history_days': 60,
         'aisle_bays': 8, 'aisle_levels': 3}                         # short aisles, so that a run is quick


def _cut():
    rng = random.Random(3)
    size = lambda hi: [rng.randint(3, hi) for _ in range(3)]
    return {'orders': {
        'store': [Order.build(i, 'conveyable', 'food', *size(40), rng.randint(1, 60), rng.random(), rng.randint(1, 4))
                  for i in range(25)],
        'fulfillment': [Order.build(100 + i, FULFILLMENT, FULFILLMENT, *size(14), rng.randint(1, 9), rng.random(),
                                    rng.randint(1, 4)) for i in range(26)]},
        'lift': {'store': {(0, 1): 3.0, (2, 5): 2.0}, 'fulfillment': {(100, 101): 4.0, (102, 104): 2.5}}}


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
    assert back.values['fulfillment'].lane == 8 * 48.0 and back.values['store'].lane == 0.0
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
    assert forward == back == [_numbers(r) for r in ex.run_all(e, CUT, workers=2)]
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
    return {'warm': 2, 'shared_popularity': 0.1, 'lead_days': [2, 3], 'store_lines': 0.9, 'ful_lines': 0.9, 'headroom': 3.0,
            'shared_draw': 2, 'dock_load': 3.0, 'day_hours': 0.3, 'lines_cv': 0.9, 'floor_lines': 6.0, 'pickers': 1, 'putters': 1,
            'packers': 1, 'aisle_bays': 20, 'aisle_levels': 4, 'ful_aisle_in': 36, 'days': 7, 'history_days': 200,
            'part_pallet': 0.0, 'unseen_orders': 5.0, 'shelf_days': 6.0,
            }.get(name) or (value * 3 if type(value) in (int, float) else next(w for w in ex.WORDS[name] if w != value))


def test_every_setting_and_time_is_in_the_id_except_the_warm_days():
    base = _experiment()
    seen = {base.runs[0].id}
    items = {'store_items', 'ful_items'}                            # cannot change without other goods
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
    for edit in (lambda d: d['goods'].update(fingerprint='another'), lambda d: d['times']['store'].update(one_way=True),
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
    plain: dict = {}

    def days(change, bins='naive'):
        e = _experiment(change, strategies=(Strategy(bins=bins),))
        return e.run(CUT, e.runs[0])['days']
    ignored = []
    for name in sorted(set(small.USUAL) - {'store_items', 'ful_items', 'warm', 'store_keeps', 'opening'}):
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
    base = {'days': 6, 'coverage_days': 3.0, 'ful_lines': 0.9, 'store_lines': 0.6, 'store.cart': 25000, 'fulfillment.cart': 7000}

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
        store_items=300, ful_items=300, store_lines=0.02, ful_lines=0.126, days=40, warm=10, history_days=400, shared='fits',
        opening='naive', store_keeps='level', coverage_days=10.0, aisle_bays=50, aisle_levels=10, lines_cv=0.1, safety_days=2.0,
        floor_lines=2.0, headroom=1.25, day_hours=10.0, packers=2, putters=2, pickers=3, dock_load=0.75, shared_popularity=0.7,
        shared_draw=1, lead_days=(1, 1, 2), shelf_days=1.0, unseen_orders=0.5, part_pallet=0.5, ful_aisle_in=72)
    assert {n for n, i in small.USUAL.items() if i.source == 'assumed'} == {
        'lines_cv', 'safety_days', 'floor_lines', 'headroom', 'day_hours', 'packers', 'putters', 'pickers', 'dock_load',
        'shared_popularity', 'shared_draw', 'lead_days', 'shelf_days', 'unseen_orders', 'part_pallet', 'ful_aisle_in'}
    values = small.usual_values()
    assert [(v['swap_group'], v['spacing_ft'], v.inputs['spacing_ft'].source) for v in values.values()] == [
        (10.0, 15.0, 'assumed'), (10.0, 8.0, 'assumed')]
    site, _script = small.build(CUT, Strategy(), {**small.DEFAULTS, **SMALL, 'aisle_bays': 50})
    assert site.packing.packers == 2 and {(c.put_away.putters, c.picking.pickers) for c in site.channels} == {(2, 3)}
    # Half of ten aisles, 75 ft, and back up a 200 ft aisle; or 40 ft and round by the next lane, 400 + 1.6.
    assert [c.picking.swap_inches for c in site.channels] == pytest.approx([12 * 275.0, 12 * 441.6])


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
    alone = {'shared': 'none', 'safety_days': 0}
    ids = {_experiment({**alone, **more}).id for more in ({}, {'shared_popularity': 0.1}, {'store_keeps': 'point'}, {'shared_draw': 9},
                                                          {'safety_days': -0.0})}
    assert len(ids) == 1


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
        ex.run_all(e, turned)
    # How many there are is said once in the file and must be so.
    with pytest.raises(ValueError, match='store_items: says 7'):
        _experiment({'store_items': 7})
    wrong = ex.Experiment.from_text(_edited(e, lambda d: d['settings']['ful_items'].update(value=300)))
    with pytest.raises(ValueError, match='ful_items: says 300'):
        wrong.run(CUT, wrong.runs[0])


# ── nothing is filled in ─────────────────────────────────────────────────────────────────────

def test_a_file_that_is_not_complete_is_refused():
    e = _experiment()
    settings, times = lambda d: d['settings'], lambda d: d['times']['store']
    for edit, why in (
            (lambda d: d.pop('seeds'), 'missing'), (lambda d: d.update(extra=1), 'unknown'),
            (lambda d: d.update(format=2), 'format 2'),
            (lambda d: settings(d).pop('headroom'), r"settings: missing \['headroom'\]"),
            (lambda d: settings(d).update(speed=settings(d)['days']), r"unknown \['speed'\]"),
            (lambda d: settings(d)['days'].pop('source'), 'missing'), (lambda d: settings(d)['days'].update(value=5.5), 'whole number'),
            (lambda d: settings(d)['days'].update(value=True), 'whole number'),
            (lambda d: settings(d)['days'].update(value=0), 'above 0'), (lambda d: settings(d)['headroom'].update(value='1.2'), 'a number'),
            (lambda d: settings(d)['dock_load'].update(value=-1), '0 or more'), (lambda d: settings(d)['warm'].update(value=6), 'at least one day'),
            (lambda d: settings(d)['shared'].update(value='some'), 'one of'), (lambda d: settings(d)['shared_popularity'].update(value=1.1), '0 to 1'),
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
            (lambda d: d.update(format=0), 'format 0'), (lambda d: d.update(format=1.0), 'format 1.0'),
            # laid out some other way
            (lambda d: d.update(settings=None), 'laid out'), (lambda d: d.update(seeds=None), 'laid out'),
            (lambda d: settings(d).update(days=5), 'laid out|missing'), (lambda d: times(d).update(hands=None), 'laid out'),
            # numbers that no run could use
            (lambda d: settings(d)['store_lines'].update(value=2.0), '0 to 1'), (lambda d: settings(d)['ful_lines'].update(value=1.5), '0 to 1'),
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
        ex.Experiment.from_text(text.replace('"format": 1,', '"format": 1, "name": "x",'))
    with pytest.raises(ValueError, match='NaN'):
        ex.Experiment.from_text(text.replace('"value": 1.25', '"value": NaN'))
    with pytest.raises(ValueError, match='a number'):
        ex.Experiment.from_text(text.replace('"value": 1.25', '"value": 1e999'))
    # What may be 0, and a file's own equation and order of days, are read as they are.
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
    assert e.settings['headroom'].source == e.values['store'].inputs['drop_s'].source == 'declared'
    assert e.values['fulfillment'].inputs['drop_s'] == small.usual_values()['fulfillment'].inputs['drop_s']
    for bad in ({'speed': 1}, {'store.speed': 1}, {'moon.drop_s': 1}, {'store.drop_s': 'slow'}):
        with pytest.raises(ValueError):
            _experiment(bad)


# ── the command ──────────────────────────────────────────────────────────────────────────────

def _profile(tmp_path):
    (tmp_path / 'some' / 'profile' / 'inventory').mkdir(parents=True)
    (tmp_path / 'some' / 'profile' / 'inventory' / 'inventory.db').touch()
    return ['--profile', str(tmp_path / 'some' / 'profile')]


def test_the_command_writes_checks_and_runs_a_file(tmp_path, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: asked.append(a) or CUT)
    file, out, where = str(tmp_path / 'e.json'), str(tmp_path / 'out.json'), _profile(tmp_path)
    write = ['write', file, *where, '--name', 'n', '--question', 'what for?', '--bins', 'naive', 'least', '--seeds', '1', '2',
             '--set', 'days=4', 'warm=1', 'store.drop_s=20', 'lead_days=[1,2]', '--set', 'shared=none', 'history_days=60',
             'store_items=25', 'ful_items=26']
    assert ex.main(write) == 0
    text = pathlib.Path(file).read_text(encoding='utf-8')
    e = ex.Experiment.from_text(text)
    assert (e['days'], e['lead_days'], e['shared'], e.values['store']['drop_s']) == (4, (1, 2), 'none', 20.0)     # both --set
    assert e.profile == 'profile' and str(tmp_path) not in text and len(e.runs) == 4 and asked[-1][1:] == (25, 26)
    capsys.readouterr()
    assert ex.main(['check', file, *where]) == 0 and asked[-1][1:] == (25, 26)
    said = capsys.readouterr().out
    assert all(r.id in said for r in e.runs) and e.id in said and 'what for?' in said
    assert ex.main(['run', file, *where, '--out', out, '--workers', '2']) == 0
    printed, saved = capsys.readouterr().out, json.loads(pathlib.Path(out).read_text(encoding='utf-8'))
    assert [r['id'] for r in saved['runs']] == [r.id for r in e.runs] and saved['id'] == e.id
    assert ex.Experiment.from_text(json.dumps(saved['experiment'])) == e
    for seed in (1, 2):                                             # a table for each seed, of its own runs
        assert small.table([r for r in saved['runs'] if r['settings']['seed'] == seed]) in printed
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: {**CUT, 'lift': {'store': {}, 'fulfillment': {}}})
    with pytest.raises(ValueError, match='not the goods'):
        ex.main(['check', file, *where])


def test_the_command_refuses_before_it_starts(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: pytest.fail('it started'))
    where, file = _profile(tmp_path), str(tmp_path / 'e.json')
    write = ['write', file, *where, '--name', 'n', '--question', 'q']
    old = tmp_path / 'old.json'
    old.write_text('mine', encoding='utf-8')
    run = ['run', file, *where]
    for argv, why in (([*write, '--set', 'days=3', '--set', 'days=4'], 'twice'), ([*write, '--set', 'days'], 'not name=value'),
                      (['write', str(old), *write[2:]], 'new file'), (['write', str(tmp_path / 'no' / 'e.json'), *write[2:]], 'new file'),
                      ([*run, '--out', str(old)], 'new file'), ([*run, '--out', str(tmp_path / 'no' / 'x.json')], 'new file'),
                      ([*run, '--workers', '0'], 'at least 1'), (['check', file, '--profile', str(tmp_path / 'nowhere')], 'no inventory')):
        with pytest.raises(SystemExit):
            ex.main(argv)
        assert why in capsys.readouterr().err, argv
    assert old.read_text(encoding='utf-8') == 'mine'


def test_the_command_takes_rules_of_every_kind(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(TRAILERS, 'newest', first_to_arrive)
    monkeypatch.setitem(PICKS, 'backwards', aisle_by_aisle)
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: CUT)
    file, where = str(tmp_path / 'e.json'), _profile(tmp_path)
    sizes = [f'{n}={json.dumps(v)}' for n, v in {**SMALL, 'days': 3}.items()]
    assert ex.main(['write', file, *where, '--name', 'n', '--question', 'q', '--trailer', 'newest', '--picks', 'backwards',
                    '--set', *sizes]) == 0
    e = ex.Experiment.from_text(pathlib.Path(file).read_text(encoding='utf-8'))
    assert e.strategies == (Strategy('newest', 'naive', 'backwards'),) and e.seeds == (1,)
    # Runs that differ in more than their bins get a table each, not an error after all the work.
    mixed = _experiment({'days': 3}, strategies=(Strategy(), Strategy(picks='backwards')))
    pathlib.Path(file).write_text(mixed.to_text(), encoding='utf-8')
    monkeypatch.setattr(ex, 'run_all', lambda e, cut, workers: [e.run(cut, r) for r in e.runs])
    capsys.readouterr()
    assert ex.main(['run', file, *where]) == 0
    assert capsys.readouterr().out.count('total h/day') == 2
