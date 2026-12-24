"""experiment.py -- one description of an experiment, which always gives the same runs.

    python -m Optimization.operation.experiment write first.json --name first --question "..." --profile <folder>
    python -m Optimization.operation.experiment check first.json --profile <folder>
    python -m Optimization.operation.experiment run first.json --profile <folder> --out <file>

A description is a JSON file with everything that decides a run except the code: which goods, every
setting of the warehouse and its demand (`small.USUAL`), every task time of each channel
(`tasks.Values`), the strategies by name, and the random seeds.  Its runs are every strategy with every
seed; two strategies with one seed meet the same orders, trailers and opening stock.

NOTHING IS FILLED IN.  `write` starts from the usual values and writes all of them out, each with its
unit and where it came from; reading refuses a value that is missing, unknown, given twice or of the
wrong kind, or in another unit.  So a usual value that changes later cannot change an old experiment.

THE GOODS ARE NAMED BY WHAT THEY ARE.  `fingerprint` is taken from the items and links the runs use, and a
catalogue that does not match is refused.  The folder is given when it is run, since it differs from one
computer to the next.  To change how many items there are, write a new file: that is other goods.

ONE ID IS NEVER TWO DIFFERENT RUNS.  It comes from the goods, settings, task times, strategy and seed, and
not from the name, the question, a source or a note, the warm days, which only a summary leaves out, or a
setting the others switch off.  So one run in two experiments has one id, though the same numbers can also
come from inputs that differ, and then have two.  THE CODE IS NOT IN IT: the same id gives the same numbers
only from the same code, which also holds the sizes of bins, pallets and trailers and how far a rule looks.

It holds no prediction and no rule for what counts as a win; those are for the experiment's design.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from typing import Mapping, NamedTuple, Sequence

if __package__ in (None, ''):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from Optimization.operation import small
from Optimization.operation.strategy import BINS, PICKS, TRAILERS, Strategy
from Optimization.simconfig.equation_text import parse_expr, to_text
from Optimization.simconfig.tasks import SOURCES, TASKS, Input, Values
from Warehouse.layout.Aisle_Dimensions import aisle_width_for

FORMAT = 1
#: Settings that are one of a few words.
WORDS = {'shared': ('fits', 'none'), 'opening': ('naive', 'own'), 'store_keeps': ('level', 'point')}
#: Settings that may be 0; every other number is above it.
MAY_BE_ZERO = {'warm', 'lines_cv', 'safety_days', 'shared_popularity', 'shelf_days', 'part_pallet'}
#: Settings that cannot be more than 1.  An item has at most one order line a day.
AT_MOST_ONE = {'shared_popularity', 'store_lines', 'ful_lines'}
#: Settings that do nothing when no item is shared.
ONLY_IF_SHARED = {'shared_popularity', 'shared_draw', 'store_keeps'}
#: Task times that divide or hold something, so cannot be 0; and those the whole site has one of.
NOT_ZERO = ('vx', 'vy', 'cart', 'swap_group', 'spacing_ft')
SITE_WIDE = ('landed_s', 'landed_delay_s')


def _hash(plain) -> str:
    return hashlib.sha256(json.dumps(plain, sort_keys=True, allow_nan=False).encode()).hexdigest()[:16]


def fingerprint(cut: dict) -> str:
    """Of `small.cut_catalogue`'s items and links: all of them that a run can depend on, in their order."""
    def item(o):
        return [o.sku, *o.storage_handle_config, o.length, o.width, o.height, o.weight,
                o.demand.relative_frequency, o.demand.quantity_rate, o.demand.line.family, o.demand.line.params,
                getattr(o, 'stock_plan', None)]
    return _hash({name: [[item(o) for o in orders], sorted([i, j, float(v)] for (i, j), v in cut['lift'][name].items())]
                  for name, orders in cut['orders'].items()})


class Run(NamedTuple):
    id: str
    strategy: Strategy
    seed: int


@dataclass(frozen=True)
class Experiment:
    name: str
    question: str
    profile: str                        # the folder's name, for the reader
    goods: str                          # `fingerprint` of its cut
    settings: Mapping[str, Input]       # every one in `small.USUAL`
    values: Mapping[str, Values]        # each channel's task times
    strategies: tuple
    seeds: tuple

    def __post_init__(self):
        for what in ('name', 'question', 'profile', 'goods'):
            if type(getattr(self, what)) is not str or not getattr(self, what).strip():
                raise ValueError(f'{what}: must be words, got {getattr(self, what)!r}')
        _same_names('settings', self.settings, small.USUAL)
        object.__setattr__(self, 'settings', {n: _setting(n, self.settings[n]) for n in small.USUAL})
        if self['warm'] >= self['days']:
            raise ValueError('warm: must leave at least one day')
        usual = small.usual_values()
        _same_names('channels', self.values, usual)
        for name, v in self.values.items():
            _same_names(f'{name} times', v.inputs, usual[name].inputs)
            for task in TASKS:
                if task.parts:                                  # an equation that cannot be read is refused here
                    known = usual[name]
                    given, uses = (task.model(x.hands, x.height).inputs - set(known.inputs) for x in (known, v))
                    if uses != given:
                        raise ValueError(f'{name} {task.name}: its equations must use {sorted(given)}, all of them and '
                                         f'nothing else, got {sorted(uses)}')
            for n, i in v.inputs.items():
                _same_unit(f'{name} {n}', i, usual[name].inputs[n])
        object.__setattr__(self, 'values', {name: replace(self.values[name], inputs={
            n: i._replace(value=_number(f'{name} {n}', i.value)) for n, i in self.values[name].inputs.items()})
            for name in usual})
        for name, v in self.values.items():
            for n in NOT_ZERO:
                if not v[n]:
                    raise ValueError(f'{name} {n}: must be above 0')
        for n in SITE_WIDE:
            if len({v[n] for v in self.values.values()}) > 1:
                raise ValueError(f'{n}: is for the whole site, so every channel must have the same')
        for what, rows in (('strategies', self.strategies), ('seeds', self.seeds)):
            if not rows or len(set(rows)) < len(rows):
                raise ValueError(f'{what}: needs at least one, and none twice')
        if any(type(n) is not int for n in self.seeds):
            raise ValueError(f'seeds: must be whole numbers, got {list(self.seeds)}')

    def __getitem__(self, setting: str):
        return self.settings[setting].value

    # ── its runs ─────────────────────────────────────────────────────────────────────────────

    def _decides(self) -> dict:
        """What every run of it shares, apart from the strategy and the seed."""
        idle = {'warm'} | (ONLY_IF_SHARED if self['shared'] == 'none' else set())
        same = lambda text: to_text(parse_expr(text))     # however it was spaced or bracketed
        return {'goods': self.goods, 'settings': {n: i.value for n, i in self.settings.items() if n not in idle},
                'times': {name: {'inputs': {n: i.value for n, i in v.inputs.items()}, 'hands': same(v.hands),
                                 'height': same(v.height), 'one_way': bool(v.lane)} for name, v in self.values.items()}}

    @property
    def runs(self) -> list:
        shared = self._decides()
        return [Run(_hash([shared, asdict(how), seed]), how, seed) for seed in self.seeds for how in self.strategies]

    @property
    def id(self) -> str:
        """Of its runs and the days a summary leaves out, whatever order they are listed in."""
        return _hash([sorted(r.id for r in self.runs), self['warm']])

    def check_goods(self, cut: dict) -> None:
        if fingerprint(cut) != self.goods:
            raise ValueError(f'these are not the goods {self.name!r} was written for (from {self.profile!r}): '
                             f'{fingerprint(cut)}, not {self.goods}')
        for setting, name in (('store_items', 'store'), ('ful_items', 'fulfillment')):
            if self[setting] != len(cut['orders'][name]):
                raise ValueError(f'{setting}: says {self[setting]}, and there are {len(cut["orders"][name])}')

    def run(self, cut: dict, one: Run) -> dict:
        """One of its runs: `small.run`'s result under the run's id."""
        self.check_goods(cut)
        s = {**{n: i.value for n, i in self.settings.items()}, 'seed': one.seed}
        return {'id': one.id, **small.run(cut, one.strategy, s, dict(self.values))}

    # ── as a file ────────────────────────────────────────────────────────────────────────────

    def to_text(self) -> str:
        return json.dumps({
            'format': FORMAT, 'name': self.name, 'question': self.question,
            'goods': {'profile': self.profile, 'fingerprint': self.goods},
            'strategies': [asdict(how) for how in self.strategies], 'seeds': list(self.seeds),
            'settings': {n: i._asdict() for n, i in self.settings.items()},
            'times': {name: {'one_way': bool(v.lane), 'hands': v.hands, 'height': v.height,
                             'inputs': {n: i._asdict() for n, i in v.inputs.items()}} for name, v in self.values.items()},
        }, indent=2, allow_nan=False) + '\n'

    @classmethod
    def from_text(cls, text: str) -> 'Experiment':
        """The description in `text`, or a `ValueError` that says what is wrong with it."""
        d = json.loads(text, object_pairs_hook=_no_repeats, parse_constant=_no_constant)
        try:
            return cls._from_plain(d)
        except (TypeError, AttributeError) as e:
            raise ValueError(f'this is not laid out as a description: {e}') from e

    @classmethod
    def _from_plain(cls, d: dict) -> 'Experiment':
        _same_names('description', d, ('format', 'name', 'question', 'goods', 'strategies', 'seeds', 'settings', 'times'))
        if type(d['format']) is not int or d['format'] != FORMAT:
            raise ValueError(f'format {d["format"]!r} cannot be read here, only {FORMAT}')
        _same_names('goods', d['goods'], ('profile', 'fingerprint'))
        settings = _inputs('settings', d['settings'])
        _same_names('settings', settings, small.USUAL)
        values = {}
        for name, v in d['times'].items():
            _same_names(f'{name} times', v, ('one_way', 'hands', 'height', 'inputs'))
            if type(v['one_way']) is not bool:
                raise ValueError(f'{name} one_way: must be true or false')
            lane = float(aisle_width_for(_setting('aisle_bays', settings['aisle_bays']).value)) if v['one_way'] else 0.0
            values[name] = Values(name, _inputs(f'{name} times', v['inputs']), hands=v['hands'], height=v['height'],
                                  lane=lane)
        for how in d['strategies']:
            _same_names('strategy', how, ('trailer', 'bins', 'picks'))
        return cls(d['name'], d['question'], d['goods']['profile'], d['goods']['fingerprint'], settings, values,
                   tuple(Strategy(**how) for how in d['strategies']), tuple(d['seeds']))


# ── what is refused ──────────────────────────────────────────────────────────────────────────

def _same_names(what: str, got, wanted) -> None:
    missing, unknown = sorted(set(wanted) - set(got)), sorted(set(got) - set(wanted))
    if missing or unknown:
        raise ValueError(f'{what}: ' + '; '.join(f'{w} {names}' for w, names in (('missing', missing), ('unknown', unknown)) if names))


def _no_repeats(pairs: list) -> dict:
    out = dict(pairs)
    if len(out) < len(pairs):
        raise ValueError(f'given twice: {sorted({k for k, _ in pairs if sum(k == j for j, _ in pairs) > 1})}')
    return out


def _no_constant(name: str):
    raise ValueError(f'{name} is not a number that can be used')


def _inputs(what: str, rows: Mapping) -> dict:
    for n, row in rows.items():
        _same_names(f'{what} {n}', row, Input._fields)
        if any(type(row[k]) is not str for k in ('unit', 'source', 'note')):
            raise ValueError(f'{what} {n}: its unit, source and note must be words')
    return {n: Input(**row) for n, row in rows.items()}


def _same_unit(what: str, given: Input, usual: Input) -> None:
    if given.unit != usual.unit:
        raise ValueError(f'{what}: is in {usual.unit or "no unit"!r}, not {given.unit!r}')


def _number(what: str, value) -> float:
    if type(value) not in (int, float) or not 0 <= value < 1e300:           # a longer whole number fits no float
        raise ValueError(f'{what}: must be a number, 0 or more, got {value!r}')
    return float(value) or 0.0                                              # and never -0.0


def _setting(name: str, given: Input) -> Input:
    """`given` with its value checked against the usual one's kind, so that 10 and 10.0 are one value."""
    value, usual = given.value, small.USUAL[name].value
    if given.source not in SOURCES:
        raise ValueError(f'{name}: its source must be one of {list(SOURCES)}, got {given.source!r}')
    _same_unit(name, given, small.USUAL[name])
    if name in WORDS:
        if value not in WORDS[name]:
            raise ValueError(f'{name}: must be one of {list(WORDS[name])}, got {value!r}')
    elif name == 'lead_days':
        if not isinstance(value, (list, tuple)) or not value or any(type(d) is not int or d < 1 for d in value):
            raise ValueError(f'{name}: must be whole days, each at least 1, got {value!r}')
        value = tuple(value)
    else:
        if type(usual) is int and type(value) is not int:
            raise ValueError(f'{name}: must be a whole number, got {value!r}')
        number = _number(name, value)
        if not number and name not in MAY_BE_ZERO:
            raise ValueError(f'{name}: must be above 0')
        if number > 1 and name in AT_MOST_ONE:
            raise ValueError(f'{name}: must be 0 to 1, got {value!r}')
        value = value if type(usual) is int else number
    return given._replace(value=value)


# ── writing and running one ──────────────────────────────────────────────────────────────────

def describe(name: str, question: str, profile: str, cut: dict, *, strategies: Sequence[Strategy] = (Strategy(),),
             seeds: Sequence[int] = (1,), change: Mapping | None = None) -> Experiment:
    """The usual warehouse with some inputs changed: `change` is `{'days': 60, 'store.drop_s': 20.0}`, a
    setting or a channel's task time.  What is changed is marked `declared`."""
    settings, times = dict(small.USUAL), {}
    for key, value in (change or {}).items():
        channel, _, time = key.rpartition('.')
        if channel:
            times.setdefault(channel, {})[time] = _number(key, value)
        elif key in settings:
            settings[key] = settings[key]._replace(value=value, source='declared')
        else:
            raise ValueError(f'there is no setting {key!r}')
    values = small.usual_values({n: _setting(n, i).value for n, i in settings.items()})
    _same_names('channels', {**values, **times}, values)
    out = Experiment(name, question, profile, fingerprint(cut), settings,
                     {n: v.but(**times.get(n, {})) for n, v in values.items()}, tuple(strategies), tuple(seeds))
    out.check_goods(cut)
    return out


def _one(job: tuple) -> dict:
    experiment, cut, one = job
    return experiment.run(cut, one)


def run_all(experiment: Experiment, cut: dict, workers: int = 4) -> list:
    """Every run's result, in the order of `experiment.runs` however many work side by side."""
    if workers < 1:
        raise ValueError(f'workers: needs at least one, got {workers}')
    experiment.check_goods(cut)
    jobs = [(experiment, cut, one) for one in experiment.runs]
    with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
        return list(pool.map(_one, jobs))


def _change(text: str) -> tuple:
    key, eq, value = text.partition('=')
    if not eq:
        raise argparse.ArgumentTypeError(f'{text!r} is not name=value')
    try:
        return key, json.loads(value)
    except json.JSONDecodeError:
        return key, value


def _args(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    todo = ap.add_subparsers(dest='todo', required=True)
    for name, what in (('write', 'write a description from the usual values'),
                       ('check', 'read one, check its goods, list its runs'), ('run', 'run all of it')):
        p = todo.add_parser(name, help=what)
        p.add_argument('file')
        p.add_argument('--profile', required=True, help='a generated profile: inventory/ and affinity/ inside')
        if name == 'write':
            p.add_argument('--name', required=True)
            p.add_argument('--question', required=True)
            p.add_argument('--bins', nargs='+', action='append', choices=BINS, help='one strategy for each')
            p.add_argument('--trailer', default=Strategy.trailer, choices=TRAILERS)
            p.add_argument('--picks', default=Strategy.picks, choices=PICKS)
            p.add_argument('--seeds', nargs='+', action='append', type=int)
            p.add_argument('--set', nargs='+', action='append', type=_change, dest='change', metavar='NAME=VALUE',
                           help='a setting (days=60) or a task time (store.drop_s=20)')
        if name == 'run':
            p.add_argument('--workers', type=int, default=4)
            p.add_argument('--out', help='write every day of every run to this new file as JSON')
    a = ap.parse_args(argv)
    for what, usual in (('bins', [Strategy.bins]), ('seeds', [1]), ('change', [])):
        if hasattr(a, what):                                # an option given twice adds to itself
            setattr(a, what, [x for part in getattr(a, what) or [usual] for x in part])
    twice = [k for k, n in Counter(k for k, _v in getattr(a, 'change', [])).items() if n > 1]
    if twice:
        ap.error(f'--set gives {sorted(twice)} twice')
    if getattr(a, 'workers', 1) < 1:
        ap.error('--workers must be at least 1')
    if not os.path.isfile(os.path.join(a.profile, 'inventory', 'inventory.db')):
        ap.error(f'--profile {a.profile}: there is no inventory/inventory.db in it')
    new = a.file if a.todo == 'write' else getattr(a, 'out', None)
    if new and (os.path.exists(new) or not os.path.isdir(os.path.dirname(os.path.abspath(new)))):
        ap.error(f'{new}: must be a new file in a folder that is there')       # said before any work is done
    return a


def main(argv=None) -> int:
    a = _args(argv)
    if a.todo == 'write':
        change = dict(a.change)
        size = [_setting(n, small.USUAL[n]._replace(value=change.get(n, small.USUAL[n].value))).value
                for n in ('store_items', 'ful_items')]
        e = describe(a.name, a.question, os.path.basename(os.path.normpath(a.profile)),
                     small.cut_catalogue(a.profile, *size), seeds=a.seeds, change=change,
                     strategies=[Strategy(a.trailer, b, a.picks) for b in a.bins])
        with open(a.file, 'x', encoding='utf-8', newline='\n') as f:
            f.write(e.to_text())
        print(f'{a.file}: experiment {e.id}, {len(e.runs)} runs')
        return 0
    with open(a.file, encoding='utf-8') as f:
        e = Experiment.from_text(f.read())
    cut = small.cut_catalogue(a.profile, e['store_items'], e['ful_items'])
    e.check_goods(cut)
    print(f'{e.name}: experiment {e.id}\n{e.question}')
    if a.todo == 'check':
        for r in e.runs:
            print(f'{r.id}  seed {r.seed}  {r.strategy.trailer} | {r.strategy.bins} | {r.strategy.picks}')
        return 0
    results = run_all(e, cut, a.workers)
    if a.out:
        with open(a.out, 'x', encoding='utf-8') as f:
            json.dump({'experiment': json.loads(e.to_text()), 'id': e.id, 'runs': results}, f)
    tables: dict = {}                                       # a table holds runs that differ in their bins alone
    for r in results:
        tables.setdefault((r['settings']['seed'], r['strategy']['trailer'], r['strategy']['picks']), []).append(r)
    for (seed, trailer, picks), rows in tables.items():
        print(f'\nseed {seed} | {trailer} | {picks}\n{small.table(rows)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
