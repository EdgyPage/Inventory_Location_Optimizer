"""compare.py -- strategies against the first one described, on the same orders, period by period.

A PAIR is two runs of one seed: the same orders on the same days, so what differs is the strategy.  One pair is one
observation.  What is judged, in units and hours a day, strategy less first:

    units missed        in the store, in fulfillment, and in both
    hours of labour     all departments and both channels

over each PERIOD: the start, two halves of the rest, and all of the days, so that what a strategy costs early and what it comes to later
both show.  Periods overlap and are not independent; the intervals allow for that.  All of them hold together (`confirm.intervals`), over
every strategy, period and experiment given.

THE VERDICT, for one period.  Units missed come first and hours second, and neither channel may pay for the other:

    win           clearly fewer units missed in a channel, with neither the other channel's nor the hours clearly higher
    trade-off     something clearly better, and not a win: the reader judges, from its price
    worse         something clearly worse, and nothing clearly better
    not shown     nothing clear either way, which does not say there is no difference

`Clearly` is an interval with zero outside, or the same difference in every pair.  Where too few pairs differ to tell chance, nothing is clear;
but a line that is higher on average and cannot be told stops a win, as it might be the price of it.

THE PRICE OF A TRADE-OFF.  Fewer hours, with units missed that are not clearly fewer: a saving pays while a missed unit is worth less than the
hours saved for each unit it adds.  Taken CAUTIOUSLY, the least hours saved over the most units added that the intervals allow, and also on the
averages.  More hours for clearly fewer units missed is the other way about: it pays once a missed unit is worth more than the most hours spent
over the fewest units saved.  A missed unit counts the same in both channels, so a channel that is clearly worse is also priced by itself.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Mapping, NamedTuple, Sequence

from Optimization.operation.confirm import SEEDS, SURE, _alike, intervals, told

CHANNELS = ('store', 'fulfillment')
MISSED = tuple(f'units missed, {c}' for c in CHANNELS)
BOTH, HOURS = 'units missed, both', 'hours of labour'
JUDGED = (*MISSED, BOTH, HOURS)
#: What a day keeps of all that was saved.
_KEEP = ('hours', 'missed', 'ordered', 'loads_left', 'no_bin')
#: A difference this small beside the numbers it is between is rounding.
_ROUNDING = 1e-9


def light(record: dict) -> dict:
    """A saved run without its events: enough to compare it, and small enough to hold many."""
    return {**{k: record[k] for k in ('id', 'experiment', 'strategy', 'settings', 'code')},
            'days': [{k: day[k] for k in _KEEP} for day in record['days']]}


class Period(NamedTuple):
    name: str
    first: int                          # days, counted from 1
    last: int


def periods(days: int, start: int) -> list:
    """The first `start` days, two halves of the rest, and all of them."""
    if not 0 < start <= days - 2:
        raise ValueError(f'the first period must have a day or more and leave two or more of {days}, got {start}; give it with --start')
    middle = start + (days - start) // 2
    return [Period('start', 1, start), Period('middle', start + 1, middle), Period('last', middle + 1, days), Period('all', 1, days)]


class Change(NamedTuple):
    """What the two strategies come to and how they differ, a day."""
    first: float
    this: float
    low: float | None = None            # of the difference
    mean: float = 0.0
    high: float | None = None
    why_not: str = ''                   # why chance cannot be told
    differ: int = 0                     # pairs that differ, of
    pairs: int = 0

    @property
    def clearly(self) -> int:
        """-1 fewer, 1 more, 0 not clear."""
        return 0 if self.why_not else -1 if self.high < 0.0 else 1 if self.low > 0.0 else 0

    @property
    def suspect(self) -> bool:
        """Higher on average, and chance cannot be told."""
        return bool(self.why_not) and self.mean > 0.0


SAME, FEW = 'the same in every pair', 'too few pairs differ to say what chance allows'


def verdict(changes: Mapping[str, Change]) -> str:
    """Of one period, from `JUDGED`."""
    clearly = [changes[what].clearly for what in JUDGED]
    better, worse = min(clearly) < 0, max(clearly) > 0
    if min(changes[m].clearly for m in MISSED) < 0 and not worse and not any(changes[what].suspect for what in (*MISSED, HOURS)):
        return 'win'
    return 'trade-off' if better else 'worse' if worse else 'not shown'


def price(changes: Mapping[str, Change], missed: str = BOTH) -> tuple:
    """`(cautious, on the averages)`: hours of labour for each missed unit, where one is saved at the cost of the other.  None for what is not
    clear or where nothing is paid."""
    h, m = changes[HOURS], changes[missed]
    if h.clearly < 0:                                   # stops paying above this
        return (-h.high / m.high if not m.why_not and m.high > 0.0 else None, -h.mean / m.mean if m.mean > 0.0 else None)
    if h.clearly > 0 and m.clearly < 0:                 # pays above this
        return h.high / -m.high, h.mean / -m.mean
    return None, None


class Judged(NamedTuple):
    label: str                          # the experiment
    first: str
    strategy: str
    period: Period
    changes: dict                       # {one of `JUDGED`: Change}
    hours: dict                         # {(channel, department): (first, this)}, averages and not judged
    waiting: dict                       # {what: (first, this)} not put away at the end of the period

    @property
    def verdict(self) -> str:
        return verdict(self.changes)


def _name(strategy: dict, others: Sequence[dict]) -> str:
    """The choices in which the strategies differ."""
    differ = [k for k in strategy if len({o[k] for o in others}) > 1]
    return ', '.join(str(strategy[k]) for k in differ)


def _sums(run: dict, p: Period) -> tuple:
    days = run['days'][p.first - 1:p.last]
    units = [sum(d['missed'].get(c, 0) for d in days) for c in CHANNELS]
    hours: dict = defaultdict(float)
    for d in days:
        for dept, channel, _action, h in d['hours']:
            hours[channel, dept] += h / len(days)
    return ({**{m: n / len(days) for m, n in zip(MISSED, units)}, BOTH: sum(units) / len(days), HOURS: sum(hours.values())}, hours,
            {'loads': sum(days[-1]['loads_left'].values()), 'packs with no bin': sum(days[-1]['no_bin'].values())})


def _paired(label: str, runs: Sequence[dict]) -> tuple:
    """`(strategies, seeds, {(strategy, seed): run})`, the first strategy first; refused if they are not fair pairs."""
    key = lambda r: tuple(sorted(r['strategy'].items()))
    strategies = list({key(r): r['strategy'] for r in runs}.values())
    if len(strategies) < 2:
        raise ValueError(f'{label}: holds one strategy, and there is nothing to compare it with')
    by = {(strategies.index(r['strategy']), r['settings']['seed']): r for r in runs}
    seeds = [r['settings']['seed'] for r in runs if r['strategy'] == strategies[0]]
    if len(seeds) < SEEDS:
        raise ValueError(f'{label}: chance needs at least {SEEDS} seeds to be told, got {len(seeds)}')
    if len(by) != len(runs) or len(runs) != len(strategies) * len(seeds) or any((i, s) not in by for i in range(len(strategies)) for s in seeds):
        raise ValueError(f'{label}: every strategy needs one run of every seed')
    apart = lambda r: {k: v for k, v in r['settings'].items() if k != 'seed'}
    if any(apart(r) != apart(runs[0]) or len(r['days']) != len(runs[0]['days']) for r in runs):
        raise ValueError(f'{label}: its runs do not all have the same settings and days')
    for (i, seed), r in by.items():
        if [d['ordered'] for d in r['days']] != [d['ordered'] for d in by[0, seed]['days']]:
            raise ValueError(f'{label}, seed {seed}: the strategies did not get the same orders')
    return strategies, seeds, by


def compare(experiments: Sequence[tuple], start: int | None = None) -> list:
    """`[Judged]` for `[(label, runs)]`, each `runs` those of one experiment with two strategies or more (`results.load`): a strategy's periods
    one after another.  `start`: days in the first period, or as many as the experiment leaves out of its summary."""
    if len({label for label, _runs in experiments}) != len(experiments):
        raise ValueError('the same experiment is given twice')
    found, both = [], None
    mean = lambda xs: sum(xs) / len(xs)
    for label, runs in experiments:
        strategies, seeds, by = _paired(label, runs)
        if both not in (None, seeds):
            raise ValueError(f'{label}: experiments compared together need the same seeds in the same order')
        both = seeds
        try:
            spans = periods(len(runs[0]['days']), runs[0]['settings']['warm'] if start is None else start)
        except ValueError as e:
            raise ValueError(f'{label}: {e}') from e
        sums = {(i, p): [_sums(by[i, seed], p) for seed in seeds] for i in range(len(strategies)) for p in spans}
        names = [_name(s, strategies) for s in strategies]
        for i in range(1, len(strategies)):
            for p in spans:
                a, b = sums[0, p], sums[i, p]
                average = lambda at, k: tuple(mean([s[at].get(k, 0.0) for s in side]) for side in (a, b))
                found.append((label, names[0], names[i], p, {what: [(x[0][what], y[0][what]) for x, y in zip(a, b)] for what in JUDGED},
                              {k: average(1, k) for k in sorted({k for s in (*a, *b) for k in s[1]})}, {k: average(2, k) for k in a[0][2]}))
    changes: dict = {}
    for at, (*_who, pairs, _hours, _waiting) in enumerate(found):
        for what in JUDGED:
            changes[at, what] = [y - x if abs(y - x) > _ROUNDING * max(abs(x), abs(y)) else 0.0 for x, y in pairs[what]]
    alike = {k: _alike(d) for k, d in changes.items()}
    apart = {k: d for k, d in changes.items() if alike[k] < 1.0}        # not one value in every pair
    judged = [k for k, yes in zip(apart, told([alike[k] for k in apart])) if yes]
    held = dict(zip(judged, intervals(list(zip(*(changes[k] for k in judged)))))) if judged else {}
    out = []
    for at, (*who, pairs, hours, waiting) in enumerate(found):
        rows = {}
        for what in JUDGED:
            d = changes[at, what]
            (first, this), middle = (mean([x[j] for x in pairs[what]]) for j in (0, 1)), mean(d)
            count = dict(differ=sum(x != 0.0 for x in d), pairs=len(d))
            if (at, what) in held:
                rows[what] = Change(first, this, *held[at, what], **count)
            elif (at, what) not in apart and count['differ']:           # the same difference in every pair
                rows[what] = Change(first, this, middle, middle, middle, **count)
            else:
                rows[what] = Change(first, this, mean=middle, why_not=FEW if count['differ'] else SAME, **count)
        out.append(Judged(*who, rows, hours, waiting))
    return out


# ── what a reader is shown ───────────────────────────────────────────────────────────────────

_WORDS = {-1: 'clearly fewer', 0: 'not clear', 1: 'clearly more'}


def _number(x: float, sign: str = '') -> str:
    size = abs(x)
    return f'{x:{sign},.0f}' if size >= 1000 else f'{x:{sign}.4g}' if size >= 10 else f'{x:{sign}.3g}'


def _and(names: Sequence[str]) -> str:
    return ' and '.join(names)


def price_text(changes: Mapping[str, Change]) -> str:
    """A trade-off in words: what is gained, what it costs, and what a missed unit must be worth."""
    h, both, n = changes[HOURS], changes[BOTH], _number
    by = {c: changes[m] for c, m in zip(CHANNELS, MISSED)}
    fewer, more = [c for c in by if by[c].clearly < 0], [c for c in by if by[c].clearly > 0]
    cautious, average = price(changes)
    out = []
    if h.clearly < 0:
        out.append(f'It saves {n(-h.mean)} hours a day, at least {n(-h.high)}.')
        if both.why_not == FEW:
            out.append('How many units it may miss more in all cannot be told, as too few pairs differ.')
        elif cautious is None:
            out.append('It adds no missed units in all.')
        else:
            out.append(f'It may miss up to {n(both.high)} units a day more in all, so at the most cautious the saving stops paying once a missed unit is worth more '
                       f'than {n(cautious)} hours of labour.')
        if average is not None:
            out.append(f'On the averages that is {n(average)} hours.')
        for c, m in zip(CHANNELS, MISSED):
            if c in more:
                out.append(f'In {c} alone it may miss up to {n(by[c].high)} more: there it stops paying above {n(price(changes, m)[0])} hours a unit.')
    elif h.clearly > 0:
        out.append(f'It spends {n(h.mean)} hours a day more, at most {n(h.high)}.')
        if cautious is not None:
            out.append(f'It misses {n(-both.mean)} units a day fewer in all, at least {n(-both.high)}, so at the most cautious it pays once a missed unit is worth '
                       f'more than {n(cautious)} hours of labour.  On the averages that is {n(average)} hours.')
        else:
            out.append(f'It clearly misses fewer units in {_and(fewer)}, but not clearly fewer in all, so no cautious price can be given.')
        if more:
            out.append(f'It clearly misses more units in {_and(more)}.')
    elif fewer and more:
        out.append(f'It misses fewer units in {_and(fewer)} and more in {_and(more)}, and the hours do not differ clearly.')
    elif fewer:
        out.append(f'It misses fewer units in {_and(fewer)}, and is no win because of what cannot be told.')
    else:
        out.append('It misses fewer units in all, but it cannot be told in which channel.')
        if more:
            out.append(f'It clearly misses more in {_and(more)}.')
    for what in (*MISSED, HOURS):
        if changes[what].suspect:
            c = changes[what]
            out.append(f'CANNOT BE TOLD: {what}, {n(c.mean)} a day more on average, in {c.differ} of {c.pairs} pairs.')
    return '  '.join(out)


def _line(what: str, c: Change, wide: int) -> str:
    out = f'    {what:26}{_number(c.first):>{wide}}{_number(c.this):>{wide}}   '
    if c.why_not == SAME:
        return out + SAME
    out += _number(c.mean, '+') + (f': {c.why_not}' if c.why_not else f', between {_number(c.low, "+")} and {_number(c.high, "+")}: {_WORDS[c.clearly]}')
    return out + (f' ({c.differ} of {c.pairs} pairs differ)' if c.differ < c.pairs else '')


def table(rows: Sequence[Judged], seeds: int) -> str:
    """What a reader is shown.  The verdicts first, then each strategy period by period."""
    out, head = ['verdicts'], None
    for who in dict.fromkeys(r[:3] for r in rows):
        out.append(f'    {who[0]}: {who[2]} against {who[1]}: ' + ', '.join(f'{r.period.name} {r.verdict.upper()}' for r in rows if r[:3] == who))
    for r in rows:
        wide = max(12, len(r.first) + 2, len(r.strategy) + 2)
        if r[:3] != head:
            head = r[:3]
            out += ['', '', f'{r.label}: {r.strategy} against {r.first}']
        out += ['', f'  {r.period.name}, days {r.period.first} to {r.period.last}: {r.verdict.upper()}',
                f'    {"a day, on average":26}{r.first:>{wide}}{r.strategy:>{wide}}   difference, and what chance allows', *(_line(what, r.changes[what], wide) for what in JUDGED)]
        if r.verdict == 'trade-off':
            out.append(f'    {price_text(r.changes)}')
        if r.period.name == 'all':
            out += ['', '    hours a day by department, averages and not judged']
            out += [f'    {" ".join(k):26}{_number(a):>{wide}}{_number(b):>{wide}}   {_number(b - a, "+")}' for k, (a, b) in r.hours.items()]
            out += ['', '    not put away at the end of the last day, averages and not judged']
            out += [f'    {k:26}{_number(a):>{wide}}{_number(b):>{wide}}   {_number(b - a, "+")}' for k, (a, b) in r.waiting.items()]
    judged = sum(c.low is not None and c.low < c.high for r in rows for c in r.changes.values())
    return '\n'.join([*out, '', f'{judged} intervals that all hold together with {100 * SURE:.0f}% confidence, from {seeds} pairs: every strategy had the same {seeds} sets of orders.'
                      if judged else 'No interval could be made.',
                      'A unit is missed when it is not on the shelf on the day it is ordered.  The period `all` holds the other three.',
                      '`Not shown` and `not clear` do not mean there is no difference: one could be as large as the interval allows.',
                      'Where only a few pairs differ, the true difference may be larger than the interval says.  A price counts a missed unit the same in both channels.',
                      'It holds for these settings and goods only, and for task times that are inputs and not measured.'])
