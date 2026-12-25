"""The commands of `Optimization.operation`:

    python -m Optimization.operation write first.json --profile <folder> --name first --question "..."
    python -m Optimization.operation check first.json --profile <folder>
    python -m Optimization.operation run first.json --profile <folder> --out <results folder>
    python -m Optimization.operation report <results folder>
    python -m Optimization.operation trace <results folder> store picking        (or: all total)
    python -m Optimization.operation verify <results folder>
    python -m Optimization.operation confirm <results folder> [<another> ...]
    python -m Optimization.operation compare <results folder> [<another> ...]

`write` makes a description from the usual values (`experiment`), and `run` runs all of it and saves every run
(`results`).  The others read only what was saved: the summary, how one line of it came about, a
check that every file is as it was saved and every hour follows from its equations, how far the formulas are
from the runs (`confirm`), and each strategy against the first one described (`compare`).  What is refused is said in one
line, and the command ends with 2.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

if __package__ in (None, ''):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from Optimization.operation import compare, confirm, results, small
from Optimization.operation.experiment import Experiment, describe, setting
from Optimization.operation.strategy import BINS, PICKS, TRAILERS, Strategy


def _change(text: str) -> tuple:
    key, eq, value = text.partition('=')
    if not eq:
        raise argparse.ArgumentTypeError(f'{text!r} is not name=value')
    try:
        return key, json.loads(value)
    except json.JSONDecodeError:
        return key, value


def _args(argv):
    ap = argparse.ArgumentParser(prog='python -m Optimization.operation', description='Describe, run and report an experiment.')
    todo = ap.add_subparsers(dest='todo', required=True)
    for name, what in (('write', 'write a description from the usual values'),
                       ('check', 'read one, check its goods, list its runs'), ('run', 'run all of it and save every run')):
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
            p.add_argument('--packs', action='store_true', help='also save every pack from its bin to its last pick')
            p.add_argument('--out', required=True, help='the results folder: new, or this experiment not yet finished')
    for name, what in (('report', 'the summary of saved results'), ('trace', 'how one line of the summary came about'),
                       ('verify', 'check every file, and every hour against its equations')):
        p = todo.add_parser(name, help=what)
        p.add_argument('folder')
        if name == 'trace':
            p.add_argument('channel', help="store, fulfillment, site, or 'all' for the total")
            p.add_argument('what', help=f"one of {', '.join((*results.DEPARTMENTS, *results.COUNTS, 'items stocked'))}, or 'total'".replace('%', '%%'))
            p.add_argument('--seed', type=int, help='the first described, if left out')
            for choice in ('bins', 'trailer', 'picks'):
                p.add_argument('--' + choice, help='the first described, if left out')
    p = todo.add_parser('confirm', help='the formulas against the runs, with what chance allows')
    p.add_argument('folders', nargs='+', help='experiments with the same seeds and one strategy each')
    p = todo.add_parser('compare', help='each strategy against the first one described, period by period')
    p.add_argument('folders', nargs='+', help='experiments with the same seeds and two strategies or more each')
    p.add_argument('--start', type=int, help='days in the first period; as many as the experiment leaves out of its summary, if left out')
    a = ap.parse_args(argv)
    for what, usual in (('bins', [Strategy.bins]), ('seeds', [1]), ('change', [])):
        if a.todo == 'write':                               # an option given twice adds to itself
            setattr(a, what, [x for part in getattr(a, what) or [usual] for x in part])
    twice = [k for k, n in Counter(k for k, _v in getattr(a, 'change', [])).items() if n > 1]
    if twice:
        ap.error(f'--set gives {sorted(twice)} twice')
    if getattr(a, 'workers', 1) < 1:
        ap.error('--workers must be at least 1')
    if hasattr(a, 'profile') and not os.path.isfile(small.catalogue_files(a.profile)[0]):
        ap.error(f'--profile {a.profile}: there is no inventory in it')
    if a.todo == 'write' and (os.path.exists(a.file) or not os.path.isdir(os.path.dirname(os.path.abspath(a.file)))):
        ap.error(f'{a.file}: must be a new file in a folder that is there')     # an old description is never overwritten
    return a


def _write(a) -> None:
    change = dict(a.change)
    size = [setting(n, small.USUAL[n]._replace(value=change.get(n, small.USUAL[n].value))).value for n in ('items', 'shared')]
    e = describe(a.name, a.question, os.path.basename(os.path.normpath(a.profile)), small.cut_catalogue(a.profile, *size),
                 seeds=a.seeds, change=change, strategies=[Strategy(a.trailer, b, a.picks) for b in a.bins])
    with open(a.file, 'x', encoding='utf-8', newline='\n') as f:
        f.write(e.to_text())
    print(f'{a.file}: experiment {e.id}, {len(e.runs)} runs')


def _heading(description: dict, runs: list) -> str:
    return (f'{description["name"]}: experiment {runs[0]["experiment"]}\n{description["question"]}\n'
            f'{len(runs)} runs, made by commit {results.made_by(runs)}')


def main(argv=None) -> int:
    a = _args(argv)
    try:
        return _do(a)
    except (ValueError, OSError) as e:
        print(f'refused: {e}', file=sys.stderr)
        return 2


def _do(a) -> int:
    if a.todo == 'write':
        _write(a)
        return 0
    if a.todo in ('check', 'run'):
        with open(a.file, encoding='utf-8') as f:
            e = Experiment.from_text(f.read())
        cut = small.cut_catalogue(a.profile, e['items'], e['shared'])
        e.check_goods(cut)
        if a.todo == 'check':
            print(f'{e.name}: experiment {e.id}\n{e.question}')
            for r in e.runs:
                print(f'{r.id}  seed {r.seed}  {r.strategy.trailer} | {r.strategy.bins} | {r.strategy.picks}')
            return 0
        done = results.run_all(a.out, e, cut, a.workers, a.packs)
        print(f'{len(done)} runs made, {len(e.runs) - len(done)} already there\n')
        a.folder = a.out
    if a.todo == 'confirm':
        loaded = [results.load(f) for f in a.folders]
        rows = confirm.confirm([(f'{d["name"]} ({runs[0]["experiment"]})', runs) for d, runs in loaded])
        for d, runs in loaded:
            print(_heading(d, runs) + '\n')
        print(confirm.table(rows, len(loaded[0].runs)))
        return 0
    if a.todo == 'compare':
        loaded = [results.load(f, compare.light) for f in a.folders]
        rows = compare.compare([(f'{d["name"]} ({runs[0]["experiment"]})', runs) for d, runs in loaded], a.start)
        for d, runs in loaded:
            print(_heading(d, runs) + '\n')
        print(compare.table(rows, len(loaded[0].description['seeds'])))
        return 0
    saved = results.load(a.folder)
    if a.todo == 'trace':
        fits = [r for r in saved.runs if a.seed in (None, r['settings']['seed'])
                and all(getattr(a, k) in (None, v) for k, v in r['strategy'].items())]
        if not fits:
            raise ValueError('there is no such run in these results')
        print(results.trace(fits[0], a.channel, a.what))
        return 0
    print(_heading(*saved))
    if a.todo == 'verify':
        for r in saved.runs:
            results.replay(r)
            if os.path.exists(results._path(a.folder, r['id'], 'packs')):
                results.packs(a.folder, r)
        print('every file is as it was saved, and every hour of labour follows from its equations\n\n' + results.KNOW)
        return 0
    print(f'\n{results.tables(saved.runs)}\n\n{results.KNOW}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
