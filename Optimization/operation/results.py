"""results.py -- the saved results of an experiment, and the only thing a report may read.

A folder holds one experiment: `description.json` and a file for each run, `runs/<run id>.json.gz`, with

    description     everything that decided the run (`experiment`)
    code            a hash of the source files a run can reach, the commit, whether any of those files was
                    changed since it, and the versions of Python and numpy
    times           each channel's inputs with unit and source, and every task's equations as text
    work            for each day, every different task event and how often it happened
    days            what each day came to: hours by department, channel and action, and the counts; the item and units
                    of each purchase, and of each part of a lot given to a channel
    levels          each channel's items with their reorder point and level
    seal            a hash of all the rest

A run can also leave a log of every pack, `packs/<run id>.json.gz`, from its bin to its last pick (`stock.PackLog`).  It is apart, since nothing in
a report needs it and it adds about two fifths to the size, and the run's own file is the same with or without.

A FILE STANDS ALONE.  `replay` prices the work again from the equations and inputs in the file, not from
today's task module, and every hour of labour must come out as it was saved.  So it can be rebuilt after
the code has changed.  WHAT WAS COUNTED CANNOT: units missed, aisles picked, the busiest aisle or when a
department finished are what the run found, and only running it again, with the same code, gives them again.

The same run saved twice from one commit is the same file, byte for byte on one computer: nothing in it
says when it was made or how long it took.  The seal finds a mistake or a damaged file, not someone who means to deceive.

NOTHING IS REPLACED.  A run already in the folder is kept if it was made by the same code, so a stopped
experiment goes on where it was; results of other code need another folder.  A file is put in place whole
or not at all.
"""
from __future__ import annotations

import gzip
import json
import math
import os
import platform
import subprocess
import zlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from typing import Callable, NamedTuple, Sequence

import numpy

from Optimization.operation.experiment import Experiment, Run
from Optimization.operation.small import DEPARTMENTS, table
from Optimization.simconfig.equation_python import compile_model
from Optimization.simconfig.equation_text import parse_model
from Schema.fingerprint import update_files
from Schema.provenance import repo_provenance

FORMAT = 2
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
#: Where the code a run can reach lives.  More than it uses, so that nothing it uses is left out.
SOURCES = ('Warehouse', 'Inbound', 'Schema', 'Optimization/config', 'Optimization/metrics', 'Optimization/operation',
           'Optimization/simconfig')
#: What `small.run` says that is about the computer and not the run.
_CLOCKS = ('fill_seconds', 'run_seconds')


# ── the code ─────────────────────────────────────────────────────────────────────────────────

def source_files() -> list:
    out = ['Optimization/__init__.py']
    for top in SOURCES:
        for folder, _dirs, names in os.walk(os.path.join(ROOT, top)):
            out += [os.path.relpath(os.path.join(folder, n), ROOT).replace(os.sep, '/') for n in names if n.endswith('.py')]
    return sorted(out)


def _changed_since() -> bool | None:
    """Whether a file a run can reach differs from the commit, new ones included; None if git cannot say."""
    try:
        got = subprocess.run(['git', 'status', '--porcelain', '--', 'Optimization/__init__.py', *SOURCES], cwd=ROOT,
                             capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return bool(got.stdout.strip()) if got.returncode == 0 else None


def code_version() -> dict:
    h = sha256()
    update_files(h, source_files(), ROOT)
    return {'commit': repo_provenance(ROOT)['repo_commit'], 'changed_since': _changed_since(), 'sources': h.hexdigest()[:16],
            'python': platform.python_version(), 'numpy': numpy.__version__}


def _same_code(a: dict, b: dict) -> bool:
    """The commit may differ where no file a run can reach does."""
    return all(a[k] == b[k] for k in ('sources', 'python', 'numpy'))


# ── one run's file ───────────────────────────────────────────────────────────────────────────

def _text(plain) -> str:
    return json.dumps(plain, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _seal(record: dict) -> str:
    return sha256(_text({k: v for k, v in record.items() if k != 'seal'}).encode()).hexdigest()


def _path(folder: str, run_id: str, kind: str = 'runs') -> str:
    return os.path.join(folder, kind, f'{run_id}.json.gz')


def _put(path: str, content: bytes) -> None:
    part = f'{path}.{os.getpid()}.part'
    with open(part, 'wb') as f:
        f.write(content)
    try:
        os.replace(part, path)
    except PermissionError:                             # Windows: another process has it open
        os.remove(part)
        if not os.path.exists(path):
            raise
        with open(path, 'rb') as f:                     # it made the same one first
            if f.read() != content:
                raise


def save(folder: str, experiment: Experiment, result: dict, code: dict) -> str:
    """Save one of `experiment`'s results (`Experiment.run`), after checking that it replays; and its log of packs, if it has one."""
    record = {'format': FORMAT, 'experiment': experiment.id, 'description': json.loads(experiment.to_text()), 'code': code,
              **{k: v for k, v in result.items() if k not in _CLOCKS and k != 'packs'}}
    record = json.loads(_text(record))                  # what will be read, not what was in memory
    replay(record)
    record['seal'] = _seal(record)
    if 'packs' in result:
        _save_packs(folder, record, result['packs'])
    path = _path(folder, record['id'])
    _put(path, gzip.compress(_text(record).encode(), mtime=0))
    return path


def read(path: str) -> dict:
    """One run's record, or a `ValueError` if it is not what was saved."""
    try:
        with gzip.open(path, 'rb') as f:
            record = json.loads(f.read())
        made, good = record['format'], record['seal'] == _seal(record)
    except (OSError, EOFError, ValueError, KeyError, TypeError, zlib.error) as e:
        raise ValueError(f'{path}: cannot be read as a saved run: {e}') from e
    if not good:
        raise ValueError(f'{path}: is not as it was saved')
    if type(made) is not int or made != FORMAT:
        raise ValueError(f'{path}: format {made!r} cannot be read here, only {FORMAT}')
    return record


def _of(record: dict) -> str:
    """What a log of packs belongs to: the run and what its days came to, whichever commit made the file."""
    return sha256(_text([record['id'], record['days']]).encode()).hexdigest()


def _save_packs(folder: str, record: dict, rows: dict) -> None:
    os.makedirs(os.path.join(folder, 'packs'), exist_ok=True)
    log = {'of': _of(record), 'packs': json.loads(_text(rows))}
    _put(_path(folder, record['id'], 'packs'), gzip.compress(_text({**log, 'seal': _seal(log)}).encode(), mtime=0))


def packs(folder: str, record: dict) -> dict:
    """`{channel: rows}` of `stock.PackLog` for a run of `load`, if it was run with them."""
    path = _path(folder, record['id'], 'packs')
    try:
        with gzip.open(path, 'rb') as f:
            log = json.loads(f.read())
        of, rows, good = log['of'], log['packs'], log['seal'] == _seal(log)
    except (OSError, EOFError, ValueError, KeyError, TypeError, zlib.error) as e:
        raise ValueError(f'{path}: holds no log of packs: {e}') from e
    if not good:
        raise ValueError(f'{path}: is not as it was saved')
    if of != _of(record):
        raise ValueError(f'{path}: is the log of another run')
    return rows


def packs_missing(folder: str, run_id: str) -> bool:
    """Whether a saved run has no log.  One that is there and cannot be read is refused."""
    if not os.path.exists(_path(folder, run_id, 'packs')):
        return True
    try:
        packs(folder, read(_path(folder, run_id)))
    except ValueError as e:
        raise ValueError(f'{e}.  Move it aside and run again to make it anew') from e
    return False


# ── a whole experiment ───────────────────────────────────────────────────────────────────────

class Saved(NamedTuple):
    description: dict
    runs: list              # records, every seed's strategies in the order described


def load(folder: str, of: Callable = lambda record: record) -> Saved:
    """Every run of the experiment in `folder`.  Refused if one is missing, or they are not all of this
    experiment and of one version of the code.  `of`: what to keep of each once it is read, its code at least, as all of many long runs is
    too much to hold."""
    try:
        with open(os.path.join(folder, 'description.json'), encoding='utf-8') as f:
            description = json.load(f)
        names = sorted(os.listdir(os.path.join(folder, 'runs')))
        wanted = [_key(how, seed) for seed in description['seeds'] for how in description['strategies']]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f'{folder}: does not hold a saved experiment: {e}') from e
    found = {}
    for name in names:
        if name.endswith('.json.gz'):
            r = read(os.path.join(folder, 'runs', name))
            if name != f'{r["id"]}.json.gz':
                raise ValueError(f'{name}: is not a run of this experiment: it holds run {r["id"]}')
            _check_owner(name, r, description)
            found[_key(r['strategy'], r['settings']['seed'])] = of(r)
    missing = [k for k in wanted if k not in found]
    if missing or len(found) > len(wanted):
        raise ValueError(f'{folder}: {len(missing)} of {len(wanted)} runs are not there yet; run it again to finish it')
    runs = [found[k] for k in wanted]
    if not all(_same_code(runs[0]['code'], r['code']) for r in runs):
        raise ValueError(f'{folder}: its runs were not all made by the same code')
    return Saved(description, runs)


def _check_owner(name: str, record: dict, description: dict) -> None:
    if record['description'] != description:
        raise ValueError(f'{name}: is not a run of this experiment: it was made from another description than '
                         'description.json, so one of the two was changed or put here by hand')


def _key(strategy: dict, seed: int) -> tuple:
    return tuple(sorted(strategy.items())), seed


def _one(job: tuple) -> str:
    folder, experiment, cut, one, code, with_packs = job
    result = experiment.run(cut, one, with_packs)
    if not _same_code(code, code_version()):
        raise ValueError('the code was changed while the experiment ran, so nothing says what made this run')
    if with_packs and os.path.exists(_path(folder, one.id)):            # saved before without: only the log is new
        record = read(_path(folder, one.id))
        if _text(record['days']) != _text(result['days']):
            raise ValueError(f'{one.id}: did not come out the same when run again for its log of packs')
        _save_packs(folder, record, result['packs'])
        return _path(folder, one.id)
    return save(folder, experiment, result, code)


def run_all(folder: str, experiment: Experiment, cut: dict, workers: int = 4, with_packs: bool = False) -> list:
    """Run what `folder` does not hold yet, saving each as it is done, with its log of packs if wanted.  Returns the runs that were needed."""
    if workers < 1:
        raise ValueError(f'workers: needs at least one, got {workers}')
    experiment.check_goods(cut)
    text, about, code = experiment.to_text(), os.path.join(folder, 'description.json'), code_version()
    if os.path.exists(about):
        with open(about, encoding='utf-8') as f:
            if f.read() != text:
                raise ValueError(f'{folder}: holds another experiment')
    elif os.path.exists(folder) and (not os.path.isdir(folder) or any(not n.endswith('.part') for n in os.listdir(folder))):
        raise ValueError(f'{folder}: must be a new or an empty folder')
    os.makedirs(folder, exist_ok=True)
    _put(about, text.encode())                          # first, so that a folder with anything in it says what it is
    os.makedirs(os.path.join(folder, 'runs'), exist_ok=True)
    needed = [r for r in experiment.runs if not _kept(folder, r, code, json.loads(text))
              or with_packs and packs_missing(folder, r.id)]
    if needed:
        with ProcessPoolExecutor(min(workers, len(needed))) as pool:
            list(pool.map(_one, [(folder, experiment, cut, r, code, with_packs) for r in needed]))
    return needed


def _kept(folder: str, run: Run, code: dict, description: dict) -> bool:
    path = _path(folder, run.id)
    if not os.path.exists(path):
        return False
    try:
        record = read(path)
    except ValueError as e:
        raise ValueError(f'{e}.  Move it aside and run again to make it anew') from e
    if not _same_code(record['code'], code):
        raise ValueError(f'{path}: was made by other code; use another folder')
    _check_owner(path, record, description)
    return True


# ── every hour, from its equations ───────────────────────────────────────────────────────────

@lru_cache(maxsize=None)
def _compiled(name: str, equations: str) -> tuple:
    model = parse_model(name, equations)
    return compile_model(model), model.inputs


def _priced(record: dict, group: dict) -> dict:
    """`{action: seconds}` of one group of `work`, from the equations and inputs in the record alone."""
    times = record['times'][group['channel']]
    task = times['tasks'][group['task']]
    run, uses = _compiled(group['task'], task['equations'])
    fixed = {n: i['value'] for n, i in times['inputs'].items() if n in uses}
    out: dict = defaultdict(float)
    for n, *event in group['rows']:
        got = run({**fixed, **dict(zip(group['columns'][1:], event))})
        for action in task['actions']:
            out[action] += n * got[action]
    return out


def replay(record: dict) -> None:
    """Rebuild every hour of every day from the work, or refuse the record."""
    if len(record['work']) != len(record['days']):
        raise ValueError(f'{record["id"]}: work and days do not match')
    for d, (work, day) in enumerate(zip(record['work'], record['days']), 1):
        got: dict = defaultdict(float)
        for group in work:
            for action, seconds in _priced(record, group).items():
                got[group['dept'], group['channel'], action] += seconds / 3600.0
        was = {tuple(k): h for *k, h in day['hours']}
        if len(was) < len(day['hours']):
            raise ValueError(f'{record["id"]}, day {d}: gives an hour twice')
        for k in {*got, *was}:
            if k not in was or not math.isclose(got.get(k, 0.0), was[k], rel_tol=1e-9, abs_tol=1e-12):
                raise ValueError(f'{record["id"]}, day {d}: {" ".join(k)} replays to {got.get(k, 0.0)!r} h, '
                                 f'saved {was.get(k)!r}')


# ── what a report prints ─────────────────────────────────────────────────────────────────────

#: Lines that are counted and not priced: `(what is counted, what it is a share of)`, each as what it is called
#: in a day and in words.  With no share it is so many a day.
COUNTS = {
    'missed %': (('missed', 'units short on the day ordered'), ('ordered', 'units ordered')),
    '% from opening': (('picked_from_opening', "units picked from the opening stock's bins"), ('picked', 'units picked')),
    'aisles picked': (('aisles_picked', "aisles picked in for the day's orders"), None),
    '% from store': (('from_store', "units of fulfillment's orders picked in the store"),
                     ('filled', "units picked for fulfillment's orders, in both")),
}


#: What every report ends with.
KNOW = ("Hours are rebuilt from each run's own events and equations.  A run tests how often a task happens, not how long\n"
        'it takes: each time is an input, with its source.  Units missed, aisles and shares are counted by the run, and\n'
        'only running it again with the same code gives them again.')


def made_by(runs: Sequence[dict]) -> str:
    """The commit or commits that made these runs, in words."""
    changed = {True: ' with files changed since', False: '', None: ' (not known if changed since)'}
    seen = dict.fromkeys(f'{r["code"]["commit"]}{changed[r["code"]["changed_since"]]}' for r in runs)
    return ' and '.join(seen)


def _count(day: dict, name: str, channel: str) -> int:
    if name == 'filled':
        return day['from_store'] + day['picked'].get('fulfillment', 0)
    return day[name] if name == 'from_store' else day[name].get(channel, 0)


def trace(record: dict, channel: str, what: str) -> str:
    """How a line of the summary came about: `what` is one of `DEPARTMENTS` (hours a day) or of `COUNTS`; or
    'all' and 'total'."""
    warm, days = record['settings']['warm'], record['days']
    span = f'days {warm + 1} to {len(days)}'
    code = record['code']
    out = [f'run {record["id"]}, seed {record["settings"]["seed"]}, ' + ', '.join(f'{k}: {v}' for k, v in record['strategy'].items()),
           f'code {made_by([record])}, sources {code["sources"]}, Python {code["python"]}, numpy {code["numpy"]}', '']
    if (channel, what) == ('all', 'total'):
        parts = _hours(record)
        return '\n'.join([*out, f'all total = {sum(parts.values()):.4g} h/day, over {span}', '',
                          *(f'    {" ".join(k):28} {h:.4g}' for k, h in sorted(parts.items())), '', 'Each can be traced by its name.'])
    if (channel, what) == ('fulfillment', 'items stocked') and 'stocking' in record:
        s = record['stocking']
        out += [f'fulfillment items stocked = {s["stocked"]}', f'of {s["sold"]} it sells', '']
        if s['worth']:
            space = record['settings']['ful_space']
            out += [f"stocks 'worth', ful_space {space:g}: an item stays where a filled bin saves picking time beyond what it costs to fill,",
                    'worked out again until all that are left do; and by most saved for a bin a day where the space is short.',
                    'An item left out has the figures of the round it left in.', '',
                    '    item    stocked  a filled bin saves  bins filled a day  bins it takes up  saved for each a day']
            rows = sorted(s['worth'], key=lambda r: (r[2] * r[4] / r[3], r[0]))
            shown = rows if len(rows) <= 10 else rows[:5] + rows[-5:]
            out += [f'    {sku:<8}{"yes" if yes else "no":9}{f"{saves:.1f} s":<20}{fills:<19.3g}{bins:<18}{saves * fills / bins:.3g} s'
                    for sku, yes, saves, bins, fills in shown]
            out += [f'    ({len(rows) - 10} between them are in the file)'] if len(rows) > 10 else []
        else:
            out.append('Every item it sells: ' + ('no item is sold by both.' if not record['shared_items'] else "stocks is 'all'."))
        return '\n'.join([*out, '', 'Chosen before the first day, from times estimated with the task equations and the building.'])
    if what in COUNTS:
        if channel not in record['items'] or (what == '% from store' and channel != 'fulfillment'):
            raise ValueError(f'{channel} {what}: is not a line of the summary')
        (top, says), under = COUNTS[what]
        n = sum(_count(r, top, channel) for r in days[warm:])
        out.append(f'{n} {says}, {span}')
        if under:
            m = sum(_count(r, under[0], channel) for r in days[warm:])
            out += [f'{m} {under[1]}', f'{channel} {what} = 100 x {n} / {m} = {100 * n / m:.4g}' if m else
                    f'{channel} {what} = -, as there is nothing to take a share of']
        else:
            out.append(f'{channel} {what} = {n} / {len(days) - warm} days = {n / (len(days) - warm):.4g} a day')
        return '\n'.join([*out, '', 'Counted by the run.  Only running it again gives it again.'])
    seconds, events = defaultdict(float), defaultdict(float)
    for work in record['work'][warm:]:
        for g in work:
            if (g['channel'], g['dept']) == (channel, what):
                events[g['task']] += sum(row[0] for row in g['rows'])
                for action, s in _priced(record, g).items():
                    seconds[g['task'], action] += s
    if what not in DEPARTMENTS or channel not in record['times']:
        raise ValueError(f'{channel} {what}: is not a line of the summary')
    if not events:
        return '\n'.join([*out, f'{channel} {what} = 0 h/day, over {span}', '', 'None of its tasks happened.'])
    per_day, times = 3600.0 * (len(days) - warm), record['times'][channel]
    total, used = sum(seconds.values()) / per_day, set()
    out.append(f'{channel} {what} = {total:.4g} h/day, over {span}')
    for task in sorted(events):
        text = times['tasks'][task]['equations']
        out += ['', f'{task}: {events[task] / (len(days) - warm):.4g} times a day', *('    ' + ln for ln in text.splitlines()),
                '  comes to ' + ', '.join(f'{a} {seconds[task, a] / per_day:.4g}' for a in times['tasks'][task]['actions']) + ' h/day']
        used |= _compiled(task, text)[1]
    out += ['', 'inputs'] + [f'    {n:14} {i["value"]:<10.6g} {i["unit"]:8} {i["source"]:9} {i["note"]}'.rstrip()
                             for n, i in times['inputs'].items() if n in used]
    return '\n'.join([*out, '', "Rebuilt from the run's own events with the equations above.  A run tests how often a task happens, not",
                      'how long it takes: each time is an input, with its source beside it.'])


def _hours(record: dict) -> dict:
    """`{(channel, department): hours a day}` after the warm days, from the events."""
    warm, out = record['settings']['warm'], defaultdict(float)
    for work in record['work'][warm:]:
        for g in work:
            out[g['channel'], g['dept']] += sum(_priced(record, g).values()) / 3600.0 / (len(record['days']) - warm)
    return dict(out)


def tables(runs: Sequence[dict]) -> str:
    """The runs' summary, a table for each seed and each trailer and pick rule."""
    groups: dict = {}
    for r in runs:
        groups.setdefault((r['settings']['seed'], r['strategy']['trailer'], r['strategy']['picks']), []).append(r)
    return '\n\n'.join(f'seed {seed} | {trailer} | {picks}\n{table(rows)}' for (seed, trailer, picks), rows in groups.items())
