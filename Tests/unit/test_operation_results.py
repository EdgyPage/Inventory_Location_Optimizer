"""Saved results: each file stands alone, every hour in it follows from its equations, and a report reads nothing
else (`Optimization/operation/results.py` and the commands)."""
from __future__ import annotations

import copy
from collections import Counter
import gzip
import json
import math
import os
import pathlib
import pickle
import subprocess
import sys

import pytest

from Optimization.operation import __main__ as cli
from Optimization.operation import experiment as ex
from Optimization.operation import results, small
from Optimization.operation.strategy import PICKS, TRAILERS, Strategy, aisle_by_aisle, first_to_arrive
from Optimization.simconfig import tasks
from Tests.unit.test_operation_experiment import CUT, ROOT, SMALL, _experiment

#: Enough orders that both channels put away, pick, change carts and miss something.
BUSY = {'days': 7, 'warm': 2, 'coverage_days': 3.0, 'store_lines': 0.6, 'ful_lines': 0.9, 'store.cart': 25000,
        'fulfillment.cart': 7000, 'landed_s': 4, 'ready_s': 5}
CODE = {'commit': 'abc', 'changed_since': False, 'sources': 's', 'python': '3', 'numpy': '1'}


def _busy(**kw):
    change = {k: v for k, v in BUSY.items() if not k.endswith('_s')}
    return _experiment({**change, **{f'{c}.{k}': v for c in ('store', 'fulfillment') for k, v in BUSY.items() if k.endswith('_s')}}, **kw)


@pytest.fixture(scope='module')
def folder(tmp_path_factory):
    """Two bin rules with two seeds, saved."""
    out = str(tmp_path_factory.mktemp('results') / 'one')
    e = _busy(strategies=(Strategy(), Strategy(bins='least')), seeds=(2, 1))
    assert results.run_all(out, e, CUT, workers=3) == e.runs
    return out, e


def _files(folder):
    return {p.name: p.read_bytes() for p in pathlib.Path(folder, 'runs').iterdir()}


# ── what is saved ────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('more', [{}, {'store_keeps': 'point'}, {'day_hours': 0.1, 'packers': 1, 'putters': 1, 'headroom': 1.0}])
def test_the_saved_counts_are_what_the_departments_had(monkeypatch, more):
    """Against the orders drawn, the trailers loaded, the bins and carts themselves and how each lot was shared out."""
    from Optimization.operation import day, receiving, shelves
    from Optimization.operation.stock import SiteStock
    s = {**small.DEFAULTS, **SMALL, 'days': 25, 'store_lines': 0.6, 'ful_lines': 0.9, 'coverage_days': 3.0, 'seed': 2, **more}
    site, script = small.build(CUT, Strategy(), s)
    bought, can, carts, shared, today, live = [], [], [], [], set(), []           # `live` once the run itself has begun
    send, serve, put, run_day, share = (receiving.Receiving.send, SiteStock.serve, shelves.Shelves.put_away, day.Site.run_day,
                                        SiteStock.share)

    def watched(self, demand):
        live.append(1), today.clear(), shared.append([])
        out = run_day(self, demand)
        carts.append({c.name: sum(u.quantity for (n, *_), us in self.packing.carts.items() if n == c.name for u in us)
                      for c in self.channels})
        return out

    def in_bins(self, demand):
        if live:
            can.append({n: sum(b.storage.quantity for a in t.shelves.aisles for b in a.bins if b.storage and id(b) not in today)
                        for n, t in self.stocks.items()})
        return serve(self, demand)

    def split(self, sku, units):
        out = share(self, sku, units)
        if live:
            shared[-1].extend([sku, c, n] for c, n in out.items() if n)
        return out
    monkeypatch.setattr(day.Site, 'run_day', watched)
    monkeypatch.setattr(SiteStock, 'serve', in_bins)
    monkeypatch.setattr(SiteStock, 'share', split)
    monkeypatch.setattr(receiving.Receiving, 'send', lambda self, b, d: (live and bought.append([[r.sku, r.units] for r in b])) or send(self, b, d))
    monkeypatch.setattr(shelves.Shelves, 'put_away', lambda self, u, b: today.add(id(b)) or put(self, u, b))
    r = small.run(CUT, Strategy(), s)
    got = lambda name: [d[name] for d in r['days']]
    assert got('lines') == [{c: sum(x.lines.values()) for c, x in d.items()} for d in script]
    assert got('items_ordered') == [{c: len(x.lines) for c, x in d.items()} for d in script]
    assert (got('bought'), got('given'), got('can_pick'), got('on_carts')) == (bought, shared, can, carts)
    assert r['levels'] == {c.name: [[k, *v] for k, v in sorted(c.stock.levels.items())] for c in site.channels}
    if 'day_hours' in more:                                         # work is left over, or this shows less than it says
        assert sum(got('pallets_unpacked')) and sum(sum(d.values()) for d in got('loads_left'))


def test_the_counts_a_formula_is_checked_against_agree_with_each_other(folder):
    """Units in, units out: levels, what was bought, given, picked and is left, and the day's order lines."""
    out, e = folder
    for r in results.load(out).runs:
        levels = {c: {sku: (at, up_to) for sku, at, up_to in rows} for c, rows in r['levels'].items()}
        opened = {c: sum(up for _at, up in rows.values()) for c, rows in levels.items()}
        assert all(0 < at <= up for rows in levels.values() for at, up in rows.values())
        assert sum(len(v) for v in levels['fulfillment'].items()) / 2 == r['stocking']['stocked']
        given, bought, picked, sent = Counter(), Counter(), Counter(), 0
        assert r['days'][0]['can_pick'] == opened
        for d, day in enumerate(r['days']):
            for c in opened:
                # What can be picked is what is there and not on a cart, waiting for a putter, or put away since.
                there = opened[c] + sum(n for (_s, to), n in given.items() if to == c) - picked[c] + (sent if c == 'fulfillment' else -sent)
                assert 0 <= day['can_pick'][c] <= there
                if d:
                    assert day['can_pick'][c] <= there - r['days'][d - 1]['on_carts'][c]
                    if not r['days'][d - 1]['loads_left'][c] and not r['days'][d - 1]['no_bin'][c]:
                        assert day['can_pick'][c] == there - r['days'][d - 1]['on_carts'][c]
                assert day['picked'][c] <= day['can_pick'][c]
                assert day['items_ordered'][c] <= day['lines'][c] <= day['ordered'][c]
            for sku, c, n in day['given']:
                given[sku, c] += n
            assert all(sum(n for (s, _c), n in given.items() if s == sku) <= bought[sku] for sku in {s for s, _c, _n in day['given']})
            for sku, n in day['bought']:
                bought[sku] += n
            picked.update(day['picked'])
            sent += day['moved']
            picked['store'] += 0
        assert sum(given.values()) > 100 and sum(n for d in r['days'] for n in d['on_carts'].values()) > 0


def test_a_saved_run_is_the_run(folder):
    out, e = folder
    saved = results.load(out)
    assert [r['id'] for r in saved.runs] == [r.id for r in e.runs] and saved.description == json.loads(e.to_text())
    for r, one in zip(saved.runs, e.runs):
        there = e.run(CUT, one)
        assert r['days'] == json.loads(json.dumps(there['days'])) and small.table([r]) == small.table([there])
        assert not {'fill_seconds', 'run_seconds'} & set(r)
        # Every input the equations use has its value, unit and source beside it.
        assert set(r['times']) == {'store', 'fulfillment', 'site'}
        assert r['times']['store']['inputs']['drop_s'] == e.values['store'].inputs['drop_s']._asdict()
    assert saved.runs[0]['code'] == results.code_version()


def test_the_same_run_is_the_same_file(folder, tmp_path):
    out, e = folder
    results.run_all(str(tmp_path / 'again'), e, CUT, workers=1)
    assert _files(tmp_path / 'again') == _files(out)


def test_a_stopped_experiment_goes_on_where_it_was(tmp_path):
    out, e = str(tmp_path / 'r'), _experiment(seeds=(1, 2, 3))
    results.run_all(out, e, CUT)
    before = _files(out)
    lost = pathlib.Path(out, 'runs', f'{e.runs[1].id}.json.gz')
    lost.rename(tmp_path / 'aside')
    pathlib.Path(out, 'runs', f'{e.runs[1].id}.json.gz.123.part').write_bytes(b'half')      # stopped while saving
    with pytest.raises(ValueError, match='1 of 3 runs are not there'):
        results.load(out)
    kept = [pathlib.Path(out, 'runs', f'{e.runs[i].id}.json.gz') for i in (0, 2)]
    times = [p.stat().st_mtime_ns for p in kept]
    assert results.run_all(out, e, CUT) == [e.runs[1]] and results.run_all(out, e, CUT) == []
    assert times == [p.stat().st_mtime_ns for p in kept] and {**_files(out), **before} == _files(out)
    assert len(results.load(out).runs) == 3


def test_a_folder_holds_one_experiment_of_one_version_of_the_code(folder, tmp_path, monkeypatch):
    out, e = folder
    with pytest.raises(ValueError, match='another experiment'):
        results.run_all(out, _experiment(), CUT)
    (tmp_path / 'mine').write_text('mine')
    with pytest.raises(ValueError, match='new or an empty folder'):
        results.run_all(str(tmp_path), e, CUT)
    code = results.code_version()
    for key in ('sources', 'python', 'numpy'):
        monkeypatch.setattr(results, 'code_version', lambda key=key: {**code, key: 'other'})
        with pytest.raises(ValueError, match='made by other code'):
            results.run_all(out, e, CUT)
    # Another commit is the same code where no file a run can reach is different.
    monkeypatch.setattr(results, 'code_version', lambda: {**code, 'commit': 'other', 'changed_since': True})
    assert results.run_all(out, e, CUT) == []


def test_wrong_goods_or_no_workers_leave_nothing_behind(tmp_path):
    out, e = str(tmp_path / 'r'), _experiment()
    with pytest.raises(ValueError, match='not the goods'):
        results.run_all(out, e, {**CUT, 'lift': {'store': {}, 'fulfillment': {}}})
    with pytest.raises(ValueError, match='at least one'):
        results.run_all(out, e, CUT, workers=0)
    with pytest.raises(ValueError, match='new or an empty folder'):
        (tmp_path / 'file').write_text('x')
        results.run_all(str(tmp_path / 'file'), e, CUT)
    assert not os.path.exists(out)


def test_as_many_runs_side_by_side_as_asked(tmp_path, monkeypatch):
    asked = []

    class Pool:
        def __init__(self, workers):
            asked.append(workers)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def map(self, f, jobs):
            return map(f, jobs)
    monkeypatch.setattr(results, 'ProcessPoolExecutor', Pool)
    e = _experiment(seeds=(1, 2, 3))
    results.run_all(str(tmp_path / 'a'), e, CUT, workers=2), results.run_all(str(tmp_path / 'b'), e, CUT, workers=9)
    assert asked == [2, 3]


def test_a_file_is_put_in_place_whole_or_not_at_all(tmp_path, monkeypatch):
    path = str(tmp_path / 'x')
    results._put(path, b'old')

    def stopped(part, to):
        assert pathlib.Path(part).read_bytes() == b'new' and pathlib.Path(to).read_bytes() == b'old'
        raise KeyboardInterrupt
    real = os.replace
    monkeypatch.setattr(os, 'replace', stopped)
    with pytest.raises(KeyboardInterrupt):
        results._put(path, b'new')
    assert pathlib.Path(path).read_bytes() == b'old'

    def in_use(part, to):                           # Windows, while another process reads or writes it
        raise PermissionError
    monkeypatch.setattr(os, 'replace', in_use)
    results._put(path, b'old')                      # the other made the same one
    for to, content in ((path, b'new'), (str(tmp_path / 'y'), b'new')):
        with pytest.raises(PermissionError):
            results._put(to, content)
    monkeypatch.setattr(os, 'replace', real)
    assert [n for n in os.listdir(tmp_path) if n.startswith('x.')] == [f'x.{os.getpid()}.part'] or os.listdir(tmp_path) == ['x']


def test_a_folder_stopped_at_the_start_can_go_on(tmp_path):
    out, e = tmp_path / 'r', _experiment()
    out.mkdir()
    (out / 'description.json.1.part').write_bytes(b'half')
    assert results.run_all(str(out), e, CUT) == e.runs
    # A damaged file is not made anew without a word, and a run saved from another description is not taken for one.
    path = pathlib.Path(results._path(str(out), e.runs[0].id))
    good = path.read_bytes()
    path.write_bytes(good[:-40])
    with pytest.raises(ValueError, match='Move it aside and run again'):
        results.run_all(str(out), e, CUT)
    other = ex.describe('first', 'another question', 'a profile', CUT, change=SMALL)
    assert other.runs == e.runs
    results.save(str(out), other, other.run(CUT, other.runs[0]), results.code_version())
    with pytest.raises(ValueError, match='another description'):
        results.run_all(str(out), e, CUT)
    for text in ('[]', '{}', '3', '{"seeds": 4, "strategies": []}'):
        (out / 'description.json').write_text(text)
        with pytest.raises(ValueError, match='does not hold'):
            results.load(str(out))


def test_a_run_during_which_the_code_changed_is_not_saved(tmp_path):
    e = _experiment()
    (tmp_path / 'runs').mkdir()
    with pytest.raises(ValueError, match='code was changed while'):
        results._one((str(tmp_path), e, CUT, e.runs[0], {**results.code_version(), 'sources': 'before'}, False))
    assert _files(tmp_path) == {}


def test_mixed_results_are_refused(tmp_path):
    e = _experiment(seeds=(1, 2))
    out = str(tmp_path / 'r')
    results.run_all(out, e, CUT)
    first, second = (e.run(CUT, r) for r in e.runs)
    results.save(out, e, second, CODE)
    with pytest.raises(ValueError, match='same code'):
        results.load(out)
    results.save(out, e, first, CODE)
    assert len(results.load(out).runs) == 2
    # A run of another experiment, or a file under another run's name.
    other = _experiment(seeds=(9,))
    path = results.save(out, other, other.run(CUT, other.runs[0]), CODE)
    with pytest.raises(ValueError, match='not a run of this experiment'):
        results.load(out)
    os.remove(path)
    a, b = (results._path(out, r.id) for r in e.runs)
    os.replace(a, b)
    with pytest.raises(ValueError, match='not a run of this experiment'):
        results.load(out)
    for bad in (tmp_path, tmp_path / 'nowhere'):
        with pytest.raises(ValueError, match='does not hold'):
            results.load(str(bad))


# ── the code it was made by ──────────────────────────────────────────────────────────────────

def test_every_file_a_run_loads_is_in_the_hash(tmp_path):
    (tmp_path / 'e.json').write_text(_experiment(strategies=(Strategy(bins='least'),)).to_text(), encoding='utf-8')
    (tmp_path / 'cut.pkl').write_bytes(pickle.dumps(CUT))
    code = ('import os, pickle, sys\n'
            'from Optimization.operation.experiment import Experiment\n'
            'e = Experiment.from_text(open(sys.argv[1], encoding="utf-8").read())\n'
            'e.run(pickle.load(open(sys.argv[2], "rb")), e.runs[0])\n'
            'import Warehouse.generation.generate_inventory\n'
            'here = os.getcwd()\n'
            'for m in list(sys.modules.values()):\n'
            '    f = getattr(m, "__file__", None)\n'
            '    if f and os.path.abspath(f).startswith(here): print(os.path.relpath(f, here).replace(os.sep, "/"))')
    out = subprocess.run([sys.executable, '-c', code, str(tmp_path / 'e.json'), str(tmp_path / 'cut.pkl')], cwd=ROOT,
                         capture_output=True, text=True, timeout=120, env={**os.environ, 'PYTHONPATH': str(ROOT)})
    loaded = set(out.stdout.split())
    assert out.returncode == 0 and 'Optimization/operation/day.py' in loaded
    assert loaded <= set(results.source_files())


def test_the_commit_and_whether_the_run_s_own_files_changed(tmp_path, monkeypatch):
    git = lambda *a: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *a], cwd=tmp_path, check=True,
                                    capture_output=True, text=True).stdout.strip()
    (tmp_path / 'Warehouse').mkdir()
    (tmp_path / 'Optimization').mkdir()
    for name in ('Warehouse/a.py', 'Optimization/__init__.py', 'notes.md'):
        (tmp_path / name).write_text('x = 1\n')
    git('init', '-q'), git('add', '.'), git('commit', '-q', '-m', 'one')
    monkeypatch.setattr(results, 'ROOT', str(tmp_path))
    code = results.code_version()
    assert git('rev-parse', 'HEAD').startswith(code['commit']) and len(code['commit']) >= 7 and code['changed_since'] is False
    (tmp_path / 'notes.md').write_text('a note is not code')
    assert results.code_version() == code
    (tmp_path / 'Warehouse' / 'new.py').write_text('y = 1\n')
    assert results.code_version()['changed_since'] is True
    monkeypatch.setattr(results, 'ROOT', str(tmp_path / 'nowhere'))
    assert results._changed_since() is None


def test_a_changed_file_changes_the_code_version(tmp_path, monkeypatch):
    for name in ('Warehouse', 'Optimization/operation'):
        (tmp_path / name).mkdir(parents=True)
    a, b = tmp_path / 'Warehouse' / 'a.py', tmp_path / 'Optimization' / 'operation' / 'b.py'
    a.write_text('x = 1\n'), b.write_text('y = 1\n')
    monkeypatch.setattr(results, 'ROOT', str(tmp_path))
    seen = [results.code_version()['sources']]
    for change in (lambda: a.write_text('x = 2\n'), lambda: b.write_text('y = 2\n'), lambda: b.rename(b.with_name('c.py'))):
        change()
        seen.append(results.code_version()['sources'])
    assert len(set(seen)) == 4
    (tmp_path / 'notes.md').write_text('no code')
    assert results.code_version()['sources'] == seen[-1]


# ── every hour follows from its equations ────────────────────────────────────────────────────

def _sealed(record):
    return {**record, 'seal': results._seal(record)}


def test_a_changed_file_is_found(folder, tmp_path):
    out, e = folder
    record = results.read(results._path(out, e.runs[0].id))
    path = str(tmp_path / 'x.json.gz')

    def written(r):
        results._put(path, gzip.compress(json.dumps(r).encode()))
        return path
    assert results.read(written(record)) == record

    def edits():
        yield lambda r: r['days'][3]['hours'][0].__setitem__(3, 9.0)
        yield lambda r: r['days'][3]['missed'].update(store=0, fulfillment=99)
        yield lambda r: r['times']['store']['inputs']['stop_s'].update(source='measured')
        yield lambda r: r['code'].update(commit='other')
        yield lambda r: r['description'].update(question='another')
    for edit in edits():
        bad = copy.deepcopy(record)
        edit(bad)
        with pytest.raises(ValueError, match='not as it was saved'):
            results.read(written(bad))
    for junk in (b'', b'not a file', gzip.compress(b'[]'), gzip.compress(b'{}'), pathlib.Path(results._path(out, e.runs[0].id)).read_bytes()[:-50]):
        results._put(path, junk)
        with pytest.raises(ValueError, match='cannot be read'):
            results.read(path)
    for old in (1, 3, True, 2.0):
        with pytest.raises(ValueError, match='cannot be read here, only 2'):
            results.read(written(_sealed({**record, 'format': old})))


def test_an_hour_that_does_not_follow_is_refused_even_with_a_good_seal(folder):
    out, e = folder
    record = results.read(results._path(out, e.runs[0].id))
    results.replay(record)
    pick = next(i for i, g in enumerate(record['work'][3]) if g['task'] == 'pick')
    for edit, why in (
            (lambda r: r['days'][3]['hours'][0].__setitem__(3, r['days'][3]['hours'][0][3] * (1 + 1e-7)), 'day 4'),
            (lambda r: r['days'][3]['hours'].pop(), 'day 4'),
            (lambda r: r['days'][3]['hours'].append(['picking', 'store', 'whistling', 1.0]), 'whistling'),
            (lambda r: r['days'][3]['hours'].append(list(r['days'][3]['hours'][0])), 'twice'),
            (lambda r: r['work'][3][pick]['rows'][0].__setitem__(0, 7), 'day 4'), (lambda r: r['work'][3].pop(pick), 'day 4'),
            (lambda r: r['times']['store']['inputs']['stop_s'].update(value=16.0), 'stop'),
            (lambda r: r['times']['store']['tasks']['pick'].update(
                equations=r['times']['store']['tasks']['pick']['equations'].replace('stop_s', '2 * stop_s')), 'stop'),
            (lambda r: r['work'].pop(), 'do not match')):
        bad = copy.deepcopy(record)
        edit(bad)
        with pytest.raises(ValueError, match=why):
            results.replay(bad)


def test_a_result_that_does_not_replay_is_never_saved(tmp_path):
    e = _experiment()
    (tmp_path / 'runs').mkdir()
    r = e.run(CUT, e.runs[0])
    day = next(d for d in r['days'] if d['hours'])
    day['hours'][0][3] += 1.0
    with pytest.raises(ValueError, match='replays to'):
        results.save(str(tmp_path), e, r, CODE)
    assert _files(tmp_path) == {}


def test_old_results_are_read_and_replayed_after_the_tasks_have_changed(folder, monkeypatch):
    out, _e = folder
    want = results.tables(results.load(out).runs)
    monkeypatch.setattr(tasks.Values, 'result', lambda *a, **k: pytest.fail('used the task module'))
    monkeypatch.setattr(tasks, 'ACTIONS', {})
    monkeypatch.setattr(tasks, 'TASKS', ())
    monkeypatch.setattr(small, 'USUAL', {})                         # and the inputs have other names
    monkeypatch.setattr(results, 'code_version', lambda: pytest.fail('compared with the code of today'))
    results._compiled.cache_clear()
    saved = results.load(out)
    for r in saved.runs:
        results.replay(r)
        assert 'h/day' in results.trace(r, 'store', 'picking')
    assert results.tables(saved.runs) == want


def test_the_work_is_all_the_work():
    """Hours by hand from the rows, for one task whose equation is short."""
    hours = tasks.Hours()
    v = _experiment().values['store']
    for y in (0.0, 24.0, 24.0):
        hours.charge('put-away', v, tasks.PUT_PALLET, walked=36.0, lifted=0.0, y=y)
    hours.charge('put-away', v, tasks.PUT_PALLET, times=2, walked=36.0, lifted=0.0, y=24.0)
    (group,) = hours.work()
    assert group == {'dept': 'put-away', 'channel': 'store', 'task': 'put pallet', 'columns': ['times', 'lifted', 'walked', 'y'],
                     'rows': [[1.0, 0.0, 36.0, 0.0], [4.0, 0.0, 36.0, 24.0]]}
    assert hours.total * 3600 == pytest.approx(5 * (1 + 30) + 4 * 2 * 1.5)


# ── a line of a report and how it came about ─────────────────────────────────────────────────

def test_every_line_of_the_summary_can_be_traced_to_its_number(folder):
    out, _e = folder
    traced = 0
    for r in results.load(out).runs:
        lines = {k: v for k, v in small.summary(r).items() if v is not None}
        lines['all', 'total'] = sum(v for (_c, what), v in lines.items() if what in results.DEPARTMENTS)
        assert f'{lines["all", "total"]:.2f}' in small.table([r]).splitlines()[-1]
        for (channel, what), value in lines.items():
            text = results.trace(r, channel, what)
            line = next(ln for ln in text.splitlines() if ln.startswith(f'{channel} {what} = '))
            number = float((line.split(' h/day')[0] if 'h/day' in line else line.removesuffix(' a day')).split('= ')[-1])
            assert math.isclose(number, value, rel_tol=1e-3, abs_tol=1e-3), (channel, what, line, value)
            assert r['id'] in text and r['code']['sources'] in text
            assert 'days 3 to 7' in text or what == 'items stocked'
            traced += 1
    departments = {what for c, what in small.summary(results.load(out).runs[0]) if what not in (*results.COUNTS, 'items stocked')}
    assert departments == {'packing', 'put-away', 'picking', 'cart swaps', 'handoffs'} and traced >= 4 * 16


def test_the_numbers_inside_a_trace(folder):
    out, _e = folder
    r = results.load(out).runs[0]
    text = results.trace(r, 'fulfillment', 'picking')
    # Two tasks, five days counted.  How often: the first column, not the number of rows.
    for task in ('pick', 'way out'):
        rows = [row for work in r['work'][2:] for g in work if (g['channel'], g['dept'], g['task']) == ('fulfillment', 'picking', task)
                for row in g['rows']]
        assert f'\n{task}: {sum(row[0] for row in rows) / 5:.4g} times a day\n' in text
    vx, pace = (r['times']['fulfillment']['inputs'][n]['value'] for n in ('vx', 'pace_walk'))
    g = [g for work in r['work'][2:] for g in work if (g['channel'], g['dept'], g['task']) == ('fulfillment', 'picking', 'way out')]
    walk = sum(row[0] * row[x['columns'].index('walked')] for x in g for row in x['rows']) / 12 / vx * pace / 3600 / 5
    assert f'comes to walk {walk:.4g}, lift' in text
    listed = {ln.split()[0] for ln in text.split('\ninputs\n')[1].splitlines() if ln.startswith('    ')}
    assert {'stop_s', 'label_s', 'vx', 'vy'} <= listed              # of both tasks, not of the last alone
    # A task that happens the same way more than once counts each time.
    twice = copy.deepcopy(r)
    for work in twice['work']:
        for x in work:
            for row in x['rows']:
                row[0] *= 2
    total = lambda rec: float(next(ln for ln in results.trace(rec, 'store', 'picking').splitlines() if ' h/day, over' in ln).split()[3])
    assert total(twice) == pytest.approx(2 * total(r), rel=1e-3)


def test_nothing_happened_and_nothing_to_share_are_said_so(folder):
    out, _e = folder
    r = copy.deepcopy(results.load(out).runs[0])
    assert 'store moves = 0 h/day' in results.trace(r, 'store', 'moves')
    for d in r['days']:
        d['picked'], d['picked_from_opening'] = {}, {}
    text, table = results.trace(r, 'store', '% from opening'), small.table([r]).splitlines()
    assert 'store % from opening = -, as there is nothing' in text
    assert next(ln for ln in table if ln.startswith('store % from opening')).split()[-1] == '-'


def test_a_report_says_what_cannot_be_rebuilt_and_every_commit(folder, capsys, tmp_path):
    out, e = folder
    assert cli.main(['report', out]) == 0
    said = capsys.readouterr().out
    assert said.startswith(f'first: experiment {e.id}\ndoes it repeat?\n4 runs, made by commit ')
    assert results.KNOW in said and 'seed 2 | first to arrive | aisle by aisle' in said
    other = _experiment(seeds=(1, 2))
    mixed = str(tmp_path / 'm')
    results.run_all(mixed, other, CUT)
    for one, about in zip(other.runs, ({'commit': 'aaa', 'changed_since': True}, {'commit': 'bbb', 'changed_since': None})):
        results.save(mixed, other, other.run(CUT, one), {**CODE, **about})
    assert cli.main(['report', mixed]) == 0
    assert 'by commit aaa with files changed since and bbb (not known if changed since)\n' in capsys.readouterr().out
    assert results.made_by([{'code': CODE}]) == 'abc'


def test_verify_finds_a_bad_hour_in_any_run(folder, tmp_path, capsys):
    out, e = folder
    saved = results.load(out)
    for bad in (0, 3):
        copied = tmp_path / str(bad)
        (copied / 'runs').mkdir(parents=True)
        (copied / 'description.json').write_bytes(pathlib.Path(out, 'description.json').read_bytes())
        for i, record in enumerate(saved.runs):
            record = copy.deepcopy(record)
            if i == bad:
                record['days'][4]['hours'][0][3] += 0.5
            results._put(results._path(str(copied), record['id']), gzip.compress(json.dumps(_sealed(record)).encode()))
        assert cli.main(['verify', str(copied)]) == 2
        assert f'{saved.runs[bad]["id"]}, day 5' in capsys.readouterr().err


def test_a_trace_shows_the_equations_the_inputs_and_where_they_came_from(folder):
    out, _e = folder
    r = results.load(out).runs[0]
    text = results.trace(r, 'fulfillment', 'cart swaps')
    assert 'drop [s] = pace_drop * drop_s' in text and 'swap: ' in text
    assert any(ln.split()[:4] == ['drop_s', '30', 's', 'assumed'] for ln in text.splitlines())
    assert 'stop_s' not in text                                     # an input this line does not use
    text = results.trace(r, 'store', 'missed %')
    missed = sum(d['missed']['store'] for d in r['days'][2:])
    assert f'{missed} units short on the day ordered' in text and 'Only running it again' in text
    for channel, what in (('store', 'juggling'), ('moon', 'picking'), ('store', '% from store'), ('moon', 'missed %')):
        with pytest.raises(ValueError):
            results.trace(r, channel, what)


# ── the command ──────────────────────────────────────────────────────────────────────────────

def _profile(tmp_path):
    (tmp_path / 'some' / 'profile' / 'inventory').mkdir(parents=True)
    (tmp_path / 'some' / 'profile' / 'inventory' / 'inventory.db').touch()
    return ['--profile', str(tmp_path / 'some' / 'profile')]


def test_the_command_writes_checks_and_runs_a_file(tmp_path, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: asked.append(a) or CUT)
    file, out, where = str(tmp_path / 'e.json'), str(tmp_path / 'out'), _profile(tmp_path)
    write = ['write', file, *where, '--name', 'n', '--question', 'what for?', '--bins', 'naive', 'least', '--seeds', '1', '2',
             '--set', 'days=4', 'warm=1', 'store.drop_s=20', 'lead_days=[1,2]', '--set', 'opening=own', 'history_days=60',
             'items=51']
    assert cli.main(write) == 0
    text = pathlib.Path(file).read_text(encoding='utf-8')
    e = ex.Experiment.from_text(text)
    assert (e['days'], e['lead_days'], e['opening'], e.values['store']['drop_s']) == (4, (1, 2), 'own', 20.0)     # both --set
    assert e.profile == 'profile' and str(tmp_path) not in text and len(e.runs) == 4 and asked[-1][1:] == (51, 'fits')
    capsys.readouterr()
    assert cli.main(['check', file, *where]) == 0 and asked[-1][1:] == (51, 'fits')
    said = capsys.readouterr().out
    assert all(r.id in said for r in e.runs) and e.id in said and 'what for?' in said
    assert cli.main(['run', file, *where, '--out', out, '--workers', '2']) == 0
    printed, saved = capsys.readouterr().out, results.load(out)
    assert [r['id'] for r in saved.runs] == [r.id for r in e.runs] and saved.runs[0]['experiment'] == e.id
    assert ex.Experiment.from_text(json.dumps(saved.description)) == e and '4 runs made, 0 already' in printed
    for seed in (1, 2):                                             # a table for each seed, of its own runs
        assert small.table([r for r in saved.runs if r['settings']['seed'] == seed]) in printed
    seen = []
    with monkeypatch.context() as m:
        m.setattr(results, 'run_all', lambda folder, e, cut, workers, packs: seen.append((workers, packs)) or [])
        assert cli.main(['run', file, *where, '--out', out, '--workers', '3']) == 0
        assert cli.main(['run', file, *where, '--out', out, '--packs']) == 0 and seen == [(3, False), (4, True)]
    capsys.readouterr()
    # What reads results needs neither the goods nor the description's file.
    pathlib.Path(file).unlink()
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: pytest.fail('read the goods'))
    assert cli.main(['report', out]) == 0
    assert capsys.readouterr().out.strip() in printed
    assert cli.main(['verify', out]) == 0 and 'every hour of labour follows' in capsys.readouterr().out
    assert cli.main(['trace', out, 'store', 'picking', '--seed', '2', '--bins', 'least']) == 0
    assert f'run {e.runs[3].id}, seed 2, bins: least' in capsys.readouterr().out
    for argv, why in ((['trace', out, 'store', 'picking', '--seed', '9'], 'no such run'),
                      (['trace', out, 'store', 'picking', '--picks', 'backwards'], 'no such run'),
                      (['trace', out, 'store', 'juggling'], 'not a line'), (['report', str(tmp_path / 'none')], 'does not hold'),
                      (['check', str(tmp_path / 'none.json'), *where], 'none.json')):
        assert cli.main(argv) == 2                                  # one line, and no traceback
        said = capsys.readouterr()
        assert said.err.startswith('refused: ') and why in said.err and said.err.count('\n') == 1 and not said.out
    # With nothing asked for it is the first described.
    assert cli.main(['trace', out, 'all', 'total']) == 0 and f'run {e.runs[0].id},' in capsys.readouterr().out
    pathlib.Path(file).write_text(text, encoding='utf-8')
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: {**CUT, 'lift': {'store': {}, 'fulfillment': {}}})
    assert cli.main(['check', file, *where]) == 2 and 'not the goods' in capsys.readouterr().err


def test_the_command_refuses_before_it_starts(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: pytest.fail('it started'))
    where, file = _profile(tmp_path), str(tmp_path / 'e.json')
    write = ['write', file, *where, '--name', 'n', '--question', 'q']
    old = tmp_path / 'old.json'
    old.write_text('mine', encoding='utf-8')
    run = ['run', file, *where]
    for argv, why in (([*write, '--set', 'days=3', '--set', 'days=4'], 'twice'), ([*write, '--set', 'days'], 'not name=value'),
                      (['write', str(old), *write[2:]], 'new file'), (['write', str(tmp_path / 'no' / 'e.json'), *write[2:]], 'new file'),
                      (run, '--out'),
                      ([*run, '--out', 'x', '--workers', '0'], 'at least 1'), (['check', file, '--profile', str(tmp_path / 'nowhere')], 'no inventory')):
        with pytest.raises(SystemExit):
            cli.main(argv)
        assert why in capsys.readouterr().err, argv
    assert old.read_text(encoding='utf-8') == 'mine'


def test_the_command_takes_rules_of_every_kind(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(TRAILERS, 'newest', first_to_arrive)
    monkeypatch.setitem(PICKS, 'backwards', aisle_by_aisle)
    monkeypatch.setattr(small, 'cut_catalogue', lambda *a: CUT)
    file, where = str(tmp_path / 'e.json'), _profile(tmp_path)
    sizes = [f'{n}={json.dumps(v)}' for n, v in {**SMALL, 'days': 3}.items()]
    assert cli.main(['write', file, *where, '--name', 'n', '--question', 'q', '--trailer', 'newest', '--picks', 'backwards',
                    '--set', *sizes]) == 0
    e = ex.Experiment.from_text(pathlib.Path(file).read_text(encoding='utf-8'))
    assert e.strategies == (Strategy('newest', 'naive', 'backwards'),) and e.seeds == (1,)
    # Runs that differ in more than their bins get a table each, not an error after all the work.
    mixed = _experiment({'days': 3}, strategies=(Strategy(), Strategy(picks='backwards')))
    assert results.tables([mixed.run(CUT, r) for r in mixed.runs]).count('total h/day') == 2
