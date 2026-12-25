"""confirm.py -- the formulas against the runs, with what chance allows and no margin.

A CHECK is one number that a formula predicts and a run counts, for one channel, over the days after `warm`.  Its
error in a run is what the run came to less what the formula says of that run, so a day more or less busy
than usual is not an error.  One run is one observation, because its days are not independent.

ALL INTERVALS HOLD TOGETHER.  `intervals` draws whole seeds again and again, keeps the largest distance of any
check from its own mean in each draw, measured in its own standard error, and makes every interval as wide as
95 draws in 100 stay within.  So the chance that any one of them misses its true error is about 5%, however
many there are, and checks that go together cost less.  Experiments confirmed together need the same seeds.

WHAT IT SAYS.  Zero inside: `none found`, and the interval is how large an error could still be there.  Zero
outside: `measured`, and between what.  It never says a formula is right.  NOT JUDGED, with the reason, is a check
the formula does not cover, or one that comes out the same in so many runs that chance cannot be told from
them: that would give no width, or a false one, and it is left out of the rest.  AN INTERVAL IS FOR THE SETTINGS IT WAS
RUN AT, and for these goods.

WHAT EACH CHECK TAKES FROM THE RUN is said beside it.  A formula given the run's own picks is tested on what it adds
to them, and not on whether the picks could have been foreseen.
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Callable, NamedTuple, Sequence

import numpy as np

from Optimization.operation.experiment import Experiment
from Optimization.operation.results import _priced
from Optimization.simconfig.models.pick import cart_changes, swap_inches
from Warehouse.layout.Aisle_Dimensions import aisle_width_for

#: Draws of whole seeds, and the chance that every interval holds.
DRAWS, SURE = 20000, 0.95
#: Fewer seeds than this say too little of chance.
SEEDS = 10
#: The most often a draw may hold one value only in any of the checks judged together.  Such a draw has no width of its own to be measured
#: in; were it left to each check by itself, enough of them would make every interval endless.
ALIKE = 0.01


class NotCovered(Exception):
    """A run the formula says nothing about."""


def _rows(record: dict, dept: str, channel: str, task: str):
    """Every event of `task` after the first days, as `(times, {column: value})`."""
    for work in record['work'][record['settings']['warm']:]:
        for g in work:
            if (g['dept'], g['channel'], g['task']) == (dept, channel, task):
                for n, *event in g['rows']:
                    yield n, dict(zip(g['columns'][1:], event))


# ── the checks ───────────────────────────────────────────────────────────────────────────────

def _cart_changes(record: dict, channel: str) -> dict:
    """What `models.pick.cart_changes` says of the run's own picks, and what the run came to."""
    e = Experiment.from_text(json.dumps(record['description']))
    values, warm = e.values[channel], record['settings']['warm']
    if not any((g['dept'], g['channel']) == ('cart swaps', channel) for work in record['work'][:warm] for g in work):
        raise NotCovered('its cart was not yet changed when counting began, and the first one starts empty')
    volume = squares = climbs = 0.0
    for n, pick in _rows(record, 'picking', channel, 'pick'):
        v = pick['q'] * pick['vol']
        if v > values['cart']:
            raise NotCovered('a pick is larger than the cart')
        volume, squares, climbs = volume + n * v, squares + n * v * v, climbs + n * v * pick['y']
    says = cart_changes(volume, squares, climbs, values['cart'])
    # Priced with the equations saved in the run, as its own changes were.
    walked = swap_inches(values, float(aisle_width_for(e['aisle_bays'])))
    seconds = sum(_priced(record, {'channel': channel, 'task': 'swap', 'columns': ['times', 'lifted', 'walked'],
                                   'rows': [[says['changes'], says['lifted'], walked]]}).values())
    days = len(record['days']) - warm
    hours = sum(h for day in record['days'][-days:] for dept, name, _action, h in day['hours'] if (dept, name) == ('cart swaps', channel))
    return {'cart changes a day': (says['changes'] / days, sum(n for n, _e in _rows(record, 'cart swaps', channel, 'swap')) / days),
            'hours of cart changes a day': (seconds / 3600.0 / days, hours / days)}


class Formula(NamedTuple):
    says: Callable          # (record, channel) -> {name of a check: (predicted, counted)}, or raises NotCovered
    given: str              # what it takes from the run


FORMULAS: dict = {
    'cart changes': Formula(_cart_changes, "the volume and height of every pick the run made; the times of a change are inputs"),
}


# ── chance ───────────────────────────────────────────────────────────────────────────────────

def _alike(values: Sequence[float]) -> float:
    """How often a draw of these runs holds one value only."""
    x = np.asarray(values, dtype=float)
    near = 1e-12 * np.abs(x).max()
    commonest = max(int((np.abs(x - v) <= near).sum()) for v in x)
    return (commonest / len(x)) ** len(x)


def told(alike: Sequence[float]) -> list:
    """Which checks can be judged together, `[bool]`, from how often a draw of each is `_alike`: those that vary most first, for as long as
    all of them together are seldom so."""
    out, total = [False] * len(alike), 0.0
    for i in sorted(range(len(alike)), key=lambda i: (alike[i], i)):
        total += alike[i]
        out[i] = total <= ALIKE
    return out


def intervals(errors: Sequence[Sequence[float]], *, draws: int = DRAWS, seed: int = 0) -> list:
    """`[(low, mean, high)]` for each column of `errors`, one row a seed, all of which hold together."""
    x = np.asarray(errors, dtype=float)
    if x.ndim != 2 or len(x) < SEEDS:
        raise ValueError(f'chance needs at least {SEEDS} seeds to be told, got {len(x)}')
    if not np.isfinite(x).all():
        raise ValueError('an error is not a number')
    if not all(told([_alike(column) for column in x.T])):
        raise ValueError('too few runs differ to say what chance allows')
    n, mean = len(x), x.mean(axis=0)
    se = x.std(axis=0, ddof=1) / n ** 0.5
    rng, far = np.random.default_rng(seed), np.empty(draws)
    for i in range(0, draws, 500):
        got = x[rng.integers(n, size=(min(500, draws - i), n))]
        off, wide = np.abs(got.mean(axis=1) - mean), got.std(axis=1, ddof=1) / n ** 0.5
        far[i:i + len(got)] = (off / np.maximum(wide, 1e-9 * se)).max(axis=1)
    reach = float(np.quantile(far, SURE, method='higher'))
    return [(float(m - reach * s), float(m), float(m + reach * s)) for m, s in zip(mean, se)]


class Row(NamedTuple):
    folder: str
    channel: str
    check: str
    predicted: float | None = None      # means over the seeds
    counted: float | None = None
    low: float | None = None            # of the error, run less formula
    error: float | None = None
    high: float | None = None
    why_not: str = ''                   # why it is not judged

    @property
    def verdict(self) -> str:
        return 'not judged' if self.why_not else 'none found' if self.low <= 0.0 <= self.high else 'measured'


def confirm(experiments: Sequence[tuple], names: Sequence[str] | None = None) -> list:
    """`[Row]` for `[(label, runs)]`, each `runs` the records of one experiment with one strategy (`results.load`)."""
    if len({label for label, _runs in experiments}) != len(experiments):
        raise ValueError('the same experiment is given twice')
    found, seeds = {}, None
    for label, runs in experiments:
        if len({json.dumps(r['strategy'], sort_keys=True) for r in runs}) != 1:
            raise ValueError(f'{label}: holds several strategies, and formulas are checked on an experiment with one')
        mine = [r['settings']['seed'] for r in runs]
        if seeds not in (None, mine):
            raise ValueError(f'{label}: experiments confirmed together need the same seeds in the same order')
        seeds = mine
        for name in names or FORMULAS:
            for channel in ('store', 'fulfillment'):
                got = defaultdict(list)
                try:
                    for r in runs:
                        for check, pair in FORMULAS[name].says(r, channel).items():
                            got[label, channel, check].append(pair)
                except NotCovered as e:
                    got = {(label, channel, name): f'{e} (seed {r["settings"]["seed"]})'}
                found.update(got)
    rows, judged, alike = {}, {}, {}
    for key, pairs in found.items():
        if isinstance(pairs, str):
            rows[key] = Row(*key, why_not=pairs)
            continue
        errors, counted = [c - p for p, c in pairs], [c for _p, c in pairs]
        rows[key] = Row(*key, *np.mean(pairs, axis=0).tolist(), why_not='too few runs differ to say what chance allows')
        judged[key], alike[key] = errors, max(_alike(errors), _alike(counted)) if len(pairs) >= SEEDS else 0.0
    judged = {key: errors for (key, errors), yes in zip(judged.items(), told(list(alike.values()))) if yes}
    if judged:
        for key, (low, error, high) in zip(judged, intervals(list(zip(*judged.values())))):
            rows[key] = rows[key]._replace(low=low, error=error, high=high, why_not='')
    return list(rows.values())


def table(rows: Sequence[Row], seeds: int) -> str:
    """What a reader is shown: every check, and how the intervals are to be read."""
    out, label = [], None
    share = lambda x, r: f'{100 * x / r.counted:+.2f}%'
    number = lambda x: '-' if x is None else f'{x:.4g}'
    for r in rows:
        if r.folder != label:
            label = r.folder
            out += ['', label, f'    {"":44}{"runs":>10}{"formula":>10}   error, run less formula, as part of the runs']
        out.append(f'    {r.channel + " " + r.check:44}{number(r.counted):>10}{number(r.predicted):>10}   ' + (
            f'not judged: {r.why_not}' if r.why_not else
            f'{share(r.error, r):>8}, between {share(r.low, r)} and {share(r.high, r)}: {r.verdict}'))
    judged = sum(not r.why_not for r in rows)
    given = '\n'.join(f'    {name}: {f.given}' for name, f in FORMULAS.items())
    return '\n'.join([*out[1:], '', f'{judged} intervals that all hold together with {100 * SURE:.0f}% confidence, from {seeds} runs of each.  '
                      "`none found` does not mean there is none:", 'one could be as large as the interval allows.  They hold for these settings and goods only.',
                      '', 'taken from the run', given])
