"""Strategies against the first one described (`Optimization/operation/compare.py`): made-up runs with a known difference, and one saved
experiment from end to end."""
from __future__ import annotations

import itertools

import numpy as np
import pytest

from Optimization.operation import __main__ as cli
from Optimization.operation import compare as cmp
from Optimization.operation import results
from Optimization.operation.compare import (BOTH, CHANNELS, FEW, HOURS, JUDGED, MISSED, SAME, Change, Judged, Period, compare, periods, price,
                                            price_text, table, verdict)
from Optimization.operation.confirm import intervals
from Optimization.operation.strategy import Strategy
from Tests.unit.test_operation_experiment import CUT, _experiment

NAIVE, OTHER = ({'trailer': 'first', 'bins': b, 'picks': 'aisles'} for b in ('naive', 'other'))


def _runs(more, seeds=20, days=20, warm=4, seed=0, ordered=50):
    """Pairs of made-up runs.  `more(day, rng)` is what the other strategy adds that day: `(store missed, fulfillment missed, hours)`."""
    rng, out = np.random.default_rng(seed), []
    for s in range(seeds):
        base = [(int(rng.poisson(6)), int(rng.poisson(4)), 5.0 + rng.normal()) for _ in range(days)]
        for how in (NAIVE, OTHER):
            rows = []
            for d, (store, ful, h) in enumerate(base, 1):
                a, b, c = more(d, rng) if how is OTHER else (0, 0, 0.0)
                rows.append({'hours': [['handoffs', 'site', 'handoff', 0.5], ['put-away', 'store', 'walk', h / 2], ['picking', 'fulfillment', 'walk', h / 4], ['picking', 'fulfillment', 'stop', h / 4 + c]],
                             'missed': {'store': store + a, 'fulfillment': ful + b}, 'ordered': {'store': ordered, 'fulfillment': ordered + s},
                             'loads_left': {'store': d * (how is OTHER), 'fulfillment': 1}, 'no_bin': {'store': 0, 'fulfillment': 100 + d}})
            out.append({'id': f'{s}{how["bins"]}', 'experiment': 'x', 'strategy': how, 'settings': {'seed': s, 'warm': warm}, 'code': {}, 'days': rows})
    return out


def _change(low, mean, high):
    return Change(10.0, 10.0 + mean, low, mean, high)


FEWER, MORE, UNCLEAR = _change(-3.0, -2.0, -1.0), _change(1.0, 2.0, 3.0), _change(-1.0, 0.5, 2.0)
TOLD_NOT = Change(1.0, 9.0, mean=8.0, why_not=FEW, differ=4, pairs=40)


# ── the verdict ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('store, ful, both, hours, says', [
    (FEWER, UNCLEAR, FEWER, UNCLEAR, 'win'), (FEWER, FEWER, FEWER, FEWER, 'win'), (UNCLEAR, FEWER, UNCLEAR, FEWER, 'win'),
    (FEWER, MORE, FEWER, FEWER, 'trade-off'), (MORE, FEWER, UNCLEAR, UNCLEAR, 'trade-off'),        # one channel never pays for the other
    (FEWER, UNCLEAR, FEWER, MORE, 'trade-off'),
    (UNCLEAR, UNCLEAR, UNCLEAR, FEWER, 'trade-off'), (MORE, UNCLEAR, MORE, FEWER, 'trade-off'),     # hours alone are not a win
    (UNCLEAR, UNCLEAR, FEWER, UNCLEAR, 'trade-off'),                                                # fewer in all, and no channel to show for it
    (UNCLEAR, UNCLEAR, UNCLEAR, MORE, 'worse'), (UNCLEAR, MORE, UNCLEAR, UNCLEAR, 'worse'), (UNCLEAR, UNCLEAR, MORE, UNCLEAR, 'worse'),
    (UNCLEAR, UNCLEAR, UNCLEAR, UNCLEAR, 'not shown')])
def test_the_verdict_the_user_agreed_to(store, ful, both, hours, says):
    assert verdict(dict(zip((*MISSED, BOTH, HOURS), (store, ful, both, hours)))) == says


def test_what_chance_cannot_tell_is_never_clear():
    assert TOLD_NOT.clearly == 0 and verdict(dict.fromkeys(JUDGED, TOLD_NOT)) == 'not shown'
    assert (_change(-2.0, -1.0, 0.0).clearly, _change(0.0, 1.0, 2.0).clearly) == (0, 0)


def _all(store, ful, both, hours):
    return dict(zip((*MISSED, BOTH, HOURS), (store, ful, both, hours)))


def test_the_price_of_a_saving():
    # At least 1 hour saved, at most 2 units more: half an hour a unit.  On the averages 2 hours over half a unit.
    of = lambda both, hours: price({BOTH: both, HOURS: hours})
    assert of(UNCLEAR, FEWER) == pytest.approx((0.5, 4.0))
    assert of(_change(-3.0, -1.0, 0.0), FEWER) == (None, None)                          # it adds none
    assert of(_change(-3.0, -1.0, 0.5), FEWER) == (2.0, None)
    assert of(TOLD_NOT, FEWER) == (None, 0.25)
    # At most 3 hours spent, at least 1 unit saved; and nothing to price where one of the two is not clear.
    assert of(FEWER, MORE) == (3.0, 1.0) and of(UNCLEAR, MORE) == of(FEWER, UNCLEAR) == (None, None)


def test_a_line_that_cannot_be_told_and_is_higher_stops_a_win():
    """Four pairs of forty in which fulfillment misses far more: too few to judge, and too much to leave unsaid."""
    got = _all(FEWER, TOLD_NOT, UNCLEAR, UNCLEAR)
    assert verdict(got) == 'trade-off' and 'CANNOT BE TOLD: units missed, fulfillment, 8 a day more on average, in 4 of 40 pairs' in price_text(got)
    assert verdict(_all(FEWER, UNCLEAR, FEWER, TOLD_NOT)) == 'trade-off'
    lower = TOLD_NOT._replace(mean=-8.0)
    assert verdict(_all(FEWER, lower, FEWER, UNCLEAR)) == 'win' and verdict(_all(UNCLEAR, TOLD_NOT, UNCLEAR, UNCLEAR)) == 'not shown'


def test_what_is_said_of_a_trade_off_fits_the_numbers_beside_it():
    """Every combination of what the four lines can say."""
    kinds = {'fewer': FEWER, 'unclear': UNCLEAR, 'more': MORE, 'few': TOLD_NOT, 'few, lower': TOLD_NOT._replace(mean=-8.0), 'same': Change(5.0, 5.0, why_not=SAME, pairs=40)}
    seen = 0
    for names in itertools.product(kinds, repeat=4):
        store, ful, both, hours = names
        got = _all(*(kinds[n] for n in names))
        if verdict(got) != 'trade-off' or (store == ful == 'more' and both == 'fewer') or (store == ful == 'fewer' and both != 'fewer'):
            continue                                    # the last two cannot be
        seen, says = seen + 1, price_text(got)
        assert ('It saves 2 hours a day, at least 1.' in says) == (hours == 'fewer'), names
        assert ('It spends 2 hours a day more, at most 3.' in says) == (hours == 'more'), names
        assert ('hours do not differ clearly' in says) == (hours not in ('fewer', 'more') and 'fewer' in names[:2] and 'more' in names[:2]), names
        assert ('CANNOT BE TOLD: hours' in says) == (hours == 'few'), names
        if hours == 'fewer':
            assert ('adds no missed units' in says) == (both in ('fewer', 'same')), names
            assert ('cannot be told, as too few' in says) == (both in ('few', 'few, lower')), names
            assert ('up to 2 units a day more in all' in says) == (both == 'unclear') and ('up to 3 units a day more in all' in says) == (both == 'more'), names
        if hours == 'more':
            assert ('at least 1, so at the most cautious it pays once a missed unit is worth more than 3 hours' in says) == (both == 'fewer'), names
        if hours not in ('fewer', 'more') and not {'fewer'} & set(names[:2]):
            assert 'cannot be told in which channel' in says and both == 'fewer', names
        for c, kind in zip(CHANNELS, names):
            assert (f'CANNOT BE TOLD: units missed, {c}' in says) == (kind == 'few'), names
            if hours == 'fewer':
                assert (f'In {c} alone it may miss up to 3 more: there it stops paying above 0.333 hours a unit' in says) == (kind == 'more'), names
            elif kind == 'more':
                assert f'more units in {c}' in says or f'more in {c}' in says or f'more in store and {c}' in says or 'more units in store and' in says, names
    assert seen > 300


# ── made-up runs ─────────────────────────────────────────────────────────────────────────────

def test_the_periods_cover_every_day_once_and_then_all_of_them():
    assert periods(360, 30) == [Period('start', 1, 30), Period('middle', 31, 195), Period('last', 196, 360), Period('all', 1, 360)]
    assert periods(7, 2)[:3] == [Period('start', 1, 2), Period('middle', 3, 4), Period('last', 5, 7)] and periods(4, 2)[2] == Period('last', 4, 4)
    for start in (0, 6, 7):
        with pytest.raises(ValueError, match='leave two or more'):
            periods(7, start)


def test_an_early_cost_and_a_later_gain_both_show():
    """Three hours a day more in the first four days, then two units fewer in the store."""
    runs = _runs(lambda d, rng: (0, 0, 3.0 + rng.normal() / 9) if d <= 4 else (-2 + int(rng.integers(-1, 2)), int(rng.integers(-1, 2)), rng.normal() / 9))
    rows = compare([('x', runs)])
    assert [(r.period.name, r.verdict) for r in rows] == [('start', 'worse'), ('middle', 'win'), ('last', 'win'), ('all', 'trade-off')]
    start, middle, _last, all_ = rows
    assert start.changes[HOURS].mean == pytest.approx(3.0, abs=0.1) and start.changes[MISSED[0]].why_not == SAME
    c = middle.changes[MISSED[0]]
    assert c.low < -2.0 < c.high < 0.0 and c.this - c.first == pytest.approx(c.mean) and (rows[0].first, rows[0].strategy) == ('naive', 'other')
    # The averages, by hand from the runs.
    hours = lambda how: np.mean([h for r in runs if r['strategy'] is how for d in r['days'] for *_k, h in d['hours'][2:]]) * 2
    assert all_.hours['fulfillment', 'picking'] == pytest.approx((hours(NAIVE), hours(OTHER)))
    assert sum(b for _a, b in all_.hours.values()) == pytest.approx(all_.changes[HOURS].this) and all_.waiting == {'loads': (1.0, 21.0), 'packs with no bin': (120.0, 120.0)} and rows[1].waiting['loads'] == (1.0, 13.0)
    assert 'x: other against naive: start WORSE, middle WIN, last WIN, all TRADE-OFF' in table(rows, 20)
    # Made light, a run says the same.
    assert compare([('x', [cmp.light(r) for r in runs])]) == rows


def test_no_difference_is_seldom_called_one():
    """All of a comparison's intervals hold together, so about one in twenty finds anything where there is nothing."""
    noise = lambda d, rng: (int(rng.integers(-1, 2)), int(rng.integers(-1, 2)), rng.normal())
    found = sum(any(r.verdict != 'not shown' for r in compare([('x', _runs(noise, days=8, warm=2, seed=k))])) for k in range(60))
    assert found <= 8


NOISE = lambda d, rng: (0, 0, rng.normal())


def _spoiled(how):
    runs = _runs(NOISE, seeds=12, days=6, warm=2)
    return how(runs) or runs


@pytest.mark.parametrize('how, why', [
    (lambda rs: rs[1]['days'][2]['ordered'].update(store=51), 'seed 0: the strategies did not get the same orders'),
    (lambda rs: rs[3]['days'][5]['ordered'].update(fulfillment=0), 'seed 1: the strategies did not get'),
    (lambda rs: [rs[1]['days'][0]['ordered'].update(store=49), rs[1]['days'][1]['ordered'].update(store=51)] and None, 'did not get the same orders'),
    (lambda rs: rs[:18], 'at least 10 seeds'), (lambda rs: rs[::2], 'one strategy'), (lambda rs: rs[:-1], 'one run of every seed'),
    (lambda rs: [*rs, rs[-1]], 'one run of every seed'), (lambda rs: rs[5]['settings'].update(warm=1), 'same settings and days'),
    (lambda rs: rs[4]['days'].pop() and None, 'same settings and days')])
def test_what_is_not_a_fair_pair_is_refused(how, why):
    with pytest.raises(ValueError, match=why):
        compare([('x', _spoiled(how))])


def test_a_difference_that_never_varies():
    """None at all, one that is rounding, and one that is the same in every pair."""
    flat = lambda more: compare([('x', _runs(lambda d, rng: more(d, rng), seeds=10, days=6, warm=2))])
    assert {r.changes[BOTH].why_not for r in flat(NOISE)} == {SAME}
    # As many units moved from one channel to the other as you like: the total is the same, to the last digit.
    moved = lambda d, rng: (lambda n: (-n, n, 0.0))(int(rng.integers(0, 3)))
    assert {r.changes[BOTH].why_not for r in flat(moved)} == {SAME} and {r.changes[HOURS].why_not for r in flat(lambda d, rng: (0, 0, 1e-13 * rng.normal()))} == {SAME}
    c = flat(lambda d, rng: (0, 1, rng.normal()))[0].changes[MISSED[1]]
    assert (c.low, c.high, c.clearly, c.differ) == (pytest.approx(1.0), pytest.approx(1.0), 1, 10)
    # Only the hours of each period have an interval.
    assert '\n4 intervals that' in table(flat(lambda d, rng: (0, 1, rng.normal())), 10)


def test_a_few_pairs_with_misses_do_not_hide_what_is_plain():
    """Two experiments of three strategies, five hours saved in every pair, and five pairs of forty that miss more in fulfillment."""
    def runs(k):
        out, rng = _runs(lambda d, rng: (0, 0, -5.0 + rng.normal() / 9), seeds=40, days=8, warm=2, seed=k), np.random.default_rng(k)
        third = [{**r, 'strategy': {**OTHER, 'bins': 'third'}, 'days': [{**d, 'missed': dict(d['missed'])} for d in r['days']]} for r in out[1::2]]
        for group in (out[1::2], third):
            for i in rng.permutation(40)[:5]:
                for d in group[i]['days']:
                    d['missed']['fulfillment'] += int(rng.integers(1, 9))
        return [x for a, b, c in zip(out[::2], out[1::2], third) for x in (a, b, c)]
    rows = compare([('x', runs(1)), ('y', runs(2))])
    assert len(rows) == 16 and all(r.changes[HOURS].clearly == -1 and r.changes[HOURS].high < -4.5 for r in rows)
    assert {r.changes[MISSED[1]].why_not for r in rows} == {FEW, ''} and all(r.changes[MISSED[1]].differ == 5 for r in rows)


def test_three_strategies_in_two_experiments_of_different_length():
    third = {**OTHER, 'trailer': 'fast', 'bins': 'third'}

    def runs(days, warm, seed):
        two = _runs(lambda d, rng: (0, 0, 1.0 + rng.normal() / 99), seeds=12, days=days, warm=warm, seed=seed)
        more = [{**r, 'strategy': third, 'days': [{**d, 'hours': [*d['hours'], ['picking', 'store', 'walk', 2.0 + 0.01 * k]]} for d in r['days']]}
                for k, r in enumerate(two[1::2])]
        return [x for a, b, c in zip(two[::2], two[1::2], more) for x in (a, b, c)]
    a, b = runs(8, 2, 1), runs(12, 4, 2)
    rows = compare([('x', a), ('y', b)])
    # A strategy's periods come one after another.
    assert [(r.label, r.first, r.strategy) for r in rows[::4]] == [(e, 'first, naive', s) for e in 'xy' for s in ('first, other', 'fast, third')]
    assert [tuple(r.period) for r in rows[:4]] == [('start', 1, 2), ('middle', 3, 5), ('last', 6, 8), ('all', 1, 8)] and rows[-1].period == Period('all', 1, 12)
    for r in rows:
        assert r.changes[HOURS].mean == pytest.approx(1.0 if r.strategy == 'first, other' else 3.055, abs=0.02)
        assert (('store', 'picking') in r.hours) == (r.strategy == 'fast, third') and r.hours['site', 'handoffs'] == (0.5, 0.5)
    spoiled = [*a[:2], {**a[2], 'days': [{**d, 'ordered': {'store': 1, 'fulfillment': 1}} for d in a[2]['days']]}, *a[3:]]
    with pytest.raises(ValueError, match='the same orders'):
        compare([('x', spoiled)])
    # All of the intervals are of one family.
    judged = [(r, what) for r in rows for what in JUDGED if not r.changes[what].why_not]
    by = {(e, s): [r for r in rs if r['strategy']['bins'] == s] for e, rs in (('x', a), ('y', b)) for s in ('naive', 'other', 'third')}
    total = lambda run, p: sum(h for d in run['days'][p.first - 1:p.last] for *_k, h in d['hours']) / (p.last - p.first + 1)
    want = intervals([[total(t, r.period) - total(f, r.period) for r, _w in judged for f, t in [(by[r.label, 'naive'][k], by[r.label, r.strategy.split()[-1]][k])]]
                      for k in range(12)])
    assert {w for _r, w in judged} == {HOURS} and [(r.changes[w].low, r.changes[w].high) for r, w in judged] == [pytest.approx((lo, hi)) for lo, _m, hi in want]
    for wrong, why in (([('x', a), ('y', b[3:] + b[:3])], 'same seeds'), ([('x', a), ('y', b[3:])], 'same seeds'), ([('x', a), ('x', a)], 'given twice')):
        with pytest.raises(ValueError, match=why):
            compare(wrong)
    assert compare([('x', a)], 3)[0].period == Period('start', 1, 3)
    with pytest.raises(ValueError, match='x: .*--start'):
        compare([('x', a)], 0)


def test_what_a_reader_is_shown():
    """Every number different, so that one in the wrong place shows."""
    rows = [Judged('trial', 'naive', 'new', Period('last', 5, 8),
                   _all(Change(11.0, 12.0, -0.5, 1.0, 2.5, '', 30, 40), Change(3.0, 3.0, why_not=SAME, pairs=40), Change(14.0, 15.0, -0.4, 1.0, 2.4, '', 30, 40),
                        Change(1640.0, 1600.0, -50.0, -40.0, -30.0, '', 40, 40)), {('store', 'picking'): (1.0, 2.0)}, {'loads': (1.0, 2.0)}),
            Judged('trial', 'naive', 'new', Period('all', 1, 8),
                   _all(Change(21.0, 19.0, -3.0, -2.0, -1.0, '', 40, 40), TOLD_NOT._replace(mean=-8.0, this=2.0, first=10.0), Change(31.0, 21.0, -14.0, -10.0, -6.0, '', 39, 40),
                        Change(50.0, 50.25, -0.5, 0.25, 1.0, '', 40, 40)), {('store', 'picking'): (20.5, 19.0), ('fulfillment', 'packing'): (4.0, 5.5)},
                   {'loads': (7.0, 9.0), 'packs with no bin': (0.0, 3.0)})]
    assert table(rows, 40).split('\n') == EXPECTED.strip('\n').split('\n')
    assert 'No interval could be made.' in table([rows[0]._replace(changes=dict.fromkeys(JUDGED, TOLD_NOT))], 40)


EXPECTED = """
verdicts
    trial: new against naive: last TRADE-OFF, all WIN


trial: new against naive

  last, days 5 to 8: TRADE-OFF
    a day, on average                naive         new   difference, and what chance allows
    units missed, store                 11          12   +1, between -0.5 and +2.5: not clear (30 of 40 pairs differ)
    units missed, fulfillment            3           3   the same in every pair
    units missed, both                  14          15   +1, between -0.4 and +2.4: not clear (30 of 40 pairs differ)
    hours of labour                  1,640       1,600   -40, between -50 and -30: clearly fewer
    It saves 40 hours a day, at least 30.  It may miss up to 2.4 units a day more in all, so at the most cautious the saving stops paying once a missed unit is worth more than 12.5 hours of labour.  On the averages that is 40 hours.

  all, days 1 to 8: WIN
    a day, on average                naive         new   difference, and what chance allows
    units missed, store                 21          19   -2, between -3 and -1: clearly fewer
    units missed, fulfillment           10           2   -8: too few pairs differ to say what chance allows (4 of 40 pairs differ)
    units missed, both                  31          21   -10, between -14 and -6: clearly fewer (39 of 40 pairs differ)
    hours of labour                     50       50.25   +0.25, between -0.5 and +1: not clear

    hours a day by department, averages and not judged
    store picking                     20.5          19   -1.5
    fulfillment packing                  4         5.5   +1.5

    not put away at the end of the last day, averages and not judged
    loads                                7           9   +2
    packs with no bin                    0           3   +3

6 intervals that all hold together with 95% confidence, from 40 pairs: every strategy had the same 40 sets of orders.
A unit is missed when it is not on the shelf on the day it is ordered.  The period `all` holds the other three.
`Not shown` and `not clear` do not mean there is no difference: one could be as large as the interval allows.
Where only a few pairs differ, the true difference may be larger than the interval says.  A price counts a missed unit the same in both channels.
It holds for these settings and goods only, and for task times that are inputs and not measured.
"""


# ── a saved experiment ───────────────────────────────────────────────────────────────────────

def test_a_saved_experiment_is_compared_from_its_files(tmp_path, capsys):
    """That it works, and that what is shown is what was saved.  Which rule is better is not asked here."""
    e = _experiment({'days': 6, 'warm': 2}, seeds=range(1, 11), strategies=(Strategy(), Strategy(bins='share')))
    folder = str(tmp_path / 'r')
    results.run_all(folder, e, CUT, workers=4)
    assert cli.main(['compare', folder]) == 0
    text = capsys.readouterr().out
    assert 'share against naive: start' in text and 'start, days 1 to 2:' in text and 'all, days 1 to 6:' in text and 'from 10 pairs' in text
    whole, small = results.load(folder), results.load(folder, cmp.light)
    assert all('work' in r for r in whole.runs) and not any('work' in r or 'bought' in r['days'][0] for r in small.runs)
    row = compare([('x', small.runs)])[-1]
    assert row.changes[HOURS].first == pytest.approx(np.mean([sum(h for d in r['days'] for *_k, h in d['hours']) / 6 for r in whole.runs[::2]]))
    assert cli.main(['compare', folder, '--start', '3']) == 0 and 'start, days 1 to 3:' in capsys.readouterr().out
    assert cli.main(['compare', folder, '--start', '6']) == 2 and '--start' in capsys.readouterr().err
