"""Formulas against saved runs (`Optimization/operation/confirm.py`), and the rule for cart changes it checks."""
from __future__ import annotations

import copy
import math
import random

import numpy as np
import pytest

from Optimization.operation import __main__ as cli
from Optimization.operation import confirm, results
from Optimization.simconfig.models.pick import cart_changes
from Tests.unit.test_operation_experiment import CUT, _experiment
from Warehouse.kernel.cost_model import cart_step


# ── how often a cart is changed ──────────────────────────────────────────────────────────────

def test_a_change_by_hand():
    # Picks of 2 and 4, as many of each: E[v^2] / 2 E[v] = 10 / 6 is empty, and the picker stands at the 4 twice as often.
    says = cart_changes(volume=600.0, squares=2000.0, climbs=200 * 10.0 + 400 * 40.0, cart=100.0)
    assert says['gap'] == pytest.approx(5 / 3) and says['changes'] == pytest.approx(600 / (100 - 5 / 3))
    assert says['lifted'] == pytest.approx(2 * 30.0)                # up and down again
    assert set(cart_changes(0.0, 0.0, 0.0, 100.0).values()) == {0.0}
    # The guard is on the average pick, weighted by volume: one of the cart's own size is the most.
    assert cart_changes(100.0, 9990.0, 0.0, 100.0)['gap'] == pytest.approx(49.95)
    with pytest.raises(ValueError, match='larger than the cart'):
        cart_changes(100.0, 10010.0, 0.0, 100.0)


def test_it_is_what_the_cart_rule_comes_to():
    """Against `cart_step`, which the pickers use, for picks of several shapes; the heights go with the sizes."""
    for draw, near in ((lambda r: r.uniform(0, 8), 0.004), (lambda r: r.expovariate(1 / 4), 0.006), (lambda r: r.choice((0.3, 9.0)), 0.03),
                       (lambda r: r.uniform(0, 50), 0.02)):
        rng, left, n, high, sums = random.Random(4), 100.0, 0, 0.0, [0.0, 0.0, 0.0]
        for _ in range(200000):
            v = min(100.0, draw(rng))
            y = 10.0 * v + rng.uniform(0, 5)
            changed, left = cart_step(v, left, 100.0)
            n, high = n + changed, high + changed * y
            sums = [s + x for s, x in zip(sums, (v, v * v, v * y))]
        says = cart_changes(*sums, 100.0)
        assert says['changes'] == pytest.approx(n, rel=near) and says['lifted'] == pytest.approx(2 * high / n, rel=3 * near)


# ── what chance allows ───────────────────────────────────────────────────────────────────────

def test_the_intervals_hold_together():
    """Twelve checks that go together, and six of rare counts: about one set in twenty has any that misses."""
    g = np.random.default_rng(3)
    both = lambda: 0.6 * g.normal(size=(40, 1)) + 0.8 * g.normal(size=(40, 12)) + 3.0
    for draw, true in ((both, 3.0), (lambda: g.poisson(2.0, size=(40, 6)), 2.0)):
        missed = sum(any(not lo <= true <= hi for lo, _m, hi in confirm.intervals(draw(), draws=1000, seed=k)) for k in range(300))
        assert 0.02 < missed / 300 < 0.09
    # Alone, it is as wide as a t interval; beside others it is wider.
    x = g.normal(size=(40, 12))
    (lo, m, hi), *_ = confirm.intervals(x[:, :1])
    assert m == pytest.approx(x[:, 0].mean()) and (hi - lo) / 2 == pytest.approx(2.023 * x[:, 0].std(ddof=1) / 40 ** 0.5, rel=0.06)
    wide = confirm.intervals(x)[0]
    assert (wide[2] - wide[0]) > 1.3 * (hi - lo) and confirm.intervals(x) == confirm.intervals(x)


def test_the_interval_of_a_small_sample_worked_out_apart():
    x = [0.3, -1.2, 0.8, 2.5, -0.4, 0.1, 1.7, -0.9, 0.6, 1.1, -2.0, 0.2]
    rng, n = random.Random(7), len(x)
    mean = lambda v: sum(v) / len(v)
    se = lambda v: math.sqrt(sum((a - mean(v)) ** 2 for a in v) / (len(v) - 1) / len(v))
    far = sorted(abs(mean(d) - mean(x)) / se(d) for d in ([rng.choice(x) for _ in range(n)] for _ in range(40000)))
    ((low, mid, high),) = confirm.intervals([[a] for a in x])
    assert mid == pytest.approx(mean(x)) and (high - mid, mid - low) == pytest.approx((far[38000] * se(x),) * 2, rel=0.03)
    assert confirm.DRAWS == 20000 and confirm.SURE == 0.95


def test_what_chance_cannot_be_told_from_is_refused():
    g = np.random.default_rng(1)
    for k, ok in ((0, False), (1, False), (4, False), (5, True), (40, True)):       # of 40 that differ
        x = np.zeros((40, 1))
        x[:k, 0] = g.normal(size=k)
        assert (confirm._alike(x[:, 0]) <= confirm.ALIKE) == ok, k
        if not ok:
            with pytest.raises(ValueError, match='too few runs differ'):
                confirm.intervals(np.hstack([g.normal(size=(40, 1)), x]))
    assert confirm._alike([0.1 + 0.2, 0.3] * 20) == 1.0                   # differs by rounding alone
    with pytest.raises(ValueError, match='at least 10 seeds to be told, got 9'):
        confirm.intervals(g.normal(size=(9, 1)))
    with pytest.raises(ValueError, match='not a number'):
        confirm.intervals([[1.0]] * 9 + [[float('nan')]])


# ── from saved runs ──────────────────────────────────────────────────────────────────────────

SEEDS = (3, 1, 2, 5, 8, 13, 21, 34, 55, 89)


@pytest.fixture(scope='module')
def folders(tmp_path_factory):
    at = tmp_path_factory.mktemp('confirm')
    out = []
    for name, cart in (('usual', 7000), ('small', 5000)):
        # The store's items are large, so its cart is too: a pick has to fit.
        e = _experiment({'days': 14, 'warm': 4, 'coverage_days': 3.0, 'store_lines': 4.0, 'ful_lines': 0.9,
                         'store.drop_s': 12.0, 'fulfillment.collect_s': 20.0, 'store.cart': 500000, 'fulfillment.cart': cart}, seeds=SEEDS)
        out.append(str(at / name))
        results.run_all(out[-1], e, CUT, workers=4)
    return out


def test_the_formula_and_the_run_are_added_up_over_the_same_days(folders):
    """Counted again from the days: every change, every hour, and every pick put on a cart by hand."""
    for folder in folders:
        for r in results.load(folder).runs:
            for channel in ('store', 'fulfillment'):
                got = confirm.FORMULAS['cart changes'].says(r, channel)
                (says, n), (says_h, h) = got['cart changes a day'], got['hours of cart changes a day']
                warm, days = r['settings']['warm'], len(r['days'])
                cart, picks, swaps = r['times'][channel]['inputs']['cart']['value'], [], []
                for work in r['work'][warm:]:
                    for g in work:
                        at = {c: i for i, c in enumerate(g['columns'])}
                        for row in g['rows']:
                            if (g['channel'], g['dept'], g['task']) == (channel, 'picking', 'pick'):
                                picks += [(row[at['q']] * row[at['vol']], row[at['y']])] * int(row[0])
                            if (g['channel'], g['dept']) == (channel, 'cart swaps'):
                                swaps += [(row[at['walked']], row[at['lifted']])] * int(row[0])
                V, S = sum(v for v, _y in picks), sum(v * v for v, _y in picks)
                assert n == len(swaps) / (days - warm) and says == pytest.approx(V / (cart - S / V / 2) / (days - warm))
                assert h == pytest.approx(sum(x for d in r['days'][warm:] for dept, c, _a, x in d['hours']
                                              if (dept, c) == ('cart swaps', channel)) / (days - warm))
                # The formula walks as far as the run did, without having been told.
                inputs = {k: i['value'] for k, i in r['times'][channel]['inputs'].items()}
                (walked,) = {w for w, _l in swaps}
                lifted = 2 * sum(v * y for v, y in picks) / V
                each = walked / 12 / inputs['vx'] + lifted / 12 / inputs['vy'] + inputs['drop_s'] + inputs['collect_s']
                assert says_h == pytest.approx(says * each / 3600)


def test_the_error_is_the_run_less_the_formula_and_the_table_says_what_it_rests_on(folders, monkeypatch):
    loaded = [(f, results.load(f).runs) for f in folders]
    rows = confirm.confirm(loaded)
    assert len(rows) == 8 and [r.folder for r in rows] == [folders[0]] * 4 + [folders[1]] * 4
    for r in rows:
        assert r.error == pytest.approx(r.counted - r.predicted) and r.low <= r.error <= r.high
        assert r.verdict == ('none found' if r.low <= 0 <= r.high else 'measured')
    text = confirm.table(rows, len(SEEDS))
    assert '8 intervals that all hold together with 95% confidence, from 10 runs of each' in text and 'does not mean there is none' in text
    assert 'every pick the run made' in text and 'confirmed' not in text
    # A formula that is wrong by a known amount is found to be, and by how much.
    true = confirm._cart_changes
    off = {'cart changes': confirm.Formula(lambda r, c: {k: (counted * 1.25, counted) for k, (_says, counted) in true(r, c).items()}, 'x')}
    monkeypatch.setattr(confirm, 'FORMULAS', off)
    for r in confirm.confirm(loaded):
        assert r.verdict == 'measured' and r.error == pytest.approx(-0.25 * r.counted) and r.high < 0
    assert ': measured' in confirm.table(confirm.confirm(loaded), 10)


def _made(channel_swaps=(3, 4), q=2.0, dept='picking'):
    """A saved run's parts, by hand: a day left out and one counted, ten picks of `q` units of 100."""
    record = copy.deepcopy(_made.like)
    record['settings']['warm'] = 1
    day = lambda n: [{'dept': 'cart swaps', 'channel': 'store', 'task': 'swap', 'columns': ['times', 'lifted', 'walked'], 'rows': [[n, 0.0, 0.0]]}] if n else []
    pick = lambda dept, q: {'dept': dept, 'channel': 'store', 'task': 'pick', 'columns': ['times', 'q', 'vol', 'y'], 'rows': [[10, q, 100.0, 24.0]]}
    record['work'] = [day(channel_swaps[0]), [*day(channel_swaps[1]), pick('picking', q), pick('moves', 50.0)]]
    record['days'] = [{'hours': []}, {'hours': [['cart swaps', 'store', 'drop', 0.5], ['moves', 'store', 'drop', 9.0]]}]
    return record


def test_moves_are_not_picks_and_what_the_formula_does_not_cover_is_said(folders):
    _made.like = results.load(folders[0]).runs[0]
    cart = 500000.0
    got = confirm._cart_changes(_made(), 'store')
    assert got['cart changes a day'] == (pytest.approx(2000 / (cart - 100)), 4) and got['hours of cart changes a day'][1] == 0.5
    with pytest.raises(confirm.NotCovered, match='not yet changed'):
        confirm._cart_changes(_made((0, 4)), 'store')
    record = _made()                                                # one large pick among small ones
    record['work'][1][1]['rows'].append([1, 5001.0, 100.0, 24.0])
    with pytest.raises(confirm.NotCovered, match='a pick is larger'):
        confirm._cart_changes(record, 'store')
    # The seconds are those saved in the run, whatever today's equations say.
    record = _made()
    text = record['times']['store']['tasks']['swap']['equations']
    before = confirm._cart_changes(record, 'store')['hours of cart changes a day'][0]
    record['times']['store']['inputs']['drop_s']['value'] += 3600.0
    after = confirm._cart_changes(record, 'store')['hours of cart changes a day'][0]
    assert text and after - before == pytest.approx(2000 / (cart - 100))


def test_a_check_that_cannot_be_judged_leaves_the_others_alone(folders, monkeypatch):
    runs = results.load(folders[0]).runs
    noise = {r['settings']['seed']: x for r, x in zip(runs, np.random.default_rng(2).normal(size=len(runs)))}

    def says(record, channel):
        s = record['settings']['seed']
        if channel == 'store':
            raise confirm.NotCovered('no reason')
        return {'good': (5.0, 5.0 + noise[s]), 'never': (0.001 * noise[s], 0.0), 'same': (1.0, 1.0),
                'always one off': (noise[s], noise[s] + 1.0)}
    monkeypatch.setattr(confirm, 'FORMULAS', {'made up': confirm.Formula(says, 'nothing'), 'other': confirm.Formula(lambda r, c: 1 / 0, 'x')})
    store, good, never, same, off = confirm.confirm([('a', runs)], ['made up'])
    assert (store.check, store.verdict, store.why_not) == ('made up', 'not judged', 'no reason (seed 3)')
    assert good[5:8] == pytest.approx(confirm.intervals([[noise[s]] for s in SEEDS])[0]) and good.verdict == 'none found'
    assert never.verdict == same.verdict == off.verdict == 'not judged' and (never.counted, same.error) == (0.0, None)
    text = confirm.table([store, good, never, same, off], 10)
    assert text.count('not judged: ') == 4 and '1 intervals' in text


def test_the_table_and_its_words():
    row = lambda *x: confirm.Row('a', 'store', 'changes', *x)
    assert [r.verdict for r in (row(9.0, 10.0, 0.5, 1.0, 1.5), row(11.0, 10.0, -1.5, -1.0, -0.5), row(10.0, 10.0, -0.5, 0.0, 0.5),
                                row(9.0, 10.0, 0.0, 1.0, 2.0))] == ['measured', 'measured', 'none found', 'none found']
    lines = confirm.table([row(8.0, 10.0, 1.5, 2.0, 2.5)], 40).splitlines()
    assert lines[0] == 'a' and lines[1].split()[:2] == ['runs', 'formula']
    assert ' '.join(lines[2].split()) == 'store changes 10 8 +20.00%, between +15.00% and +25.00%: measured'


def test_what_cannot_be_compared_is_refused(folders):
    runs = [results.load(f).runs for f in folders]
    with pytest.raises(ValueError, match='same seeds'):
        confirm.confirm([('a', runs[0]), ('b', runs[1][::-1])])
    with pytest.raises(ValueError, match='given twice'):
        confirm.confirm([('a', runs[0]), ('a', runs[0])])
    other = copy.deepcopy(runs[0][0])
    other['strategy']['picks'] = 'another'
    with pytest.raises(ValueError, match='several strategies'):
        confirm.confirm([('a', [*runs[0], other])])


def test_the_command_prints_it(folders, capsys):
    assert cli.main(['confirm', *folders]) == 0
    out = capsys.readouterr().out
    assert out.count('experiment ') == 2 and 'fulfillment hours of cart changes a day' in out and 'made by commit' in out and 'from 10 runs of each' in out
    assert cli.main(['confirm', folders[0], folders[0]]) == 2 and 'given twice' in capsys.readouterr().err


def test_few_runs_that_differ_are_not_left_to_each_check_by_itself():
    """Five of forty hold one value only in 1 draw of 200.  Alone that is seldom; in a dozen checks it would make every interval endless."""
    rare = confirm._alike([1.0] * 5 + [0.0] * 35)
    assert rare == pytest.approx((35 / 40) ** 40) and confirm.told([rare]) == [True]
    assert confirm.told([rare, 0.0, rare, rare]) == [True, True, True, False] and confirm.told([0.5, 0.0]) == [False, True] and confirm.told([]) == []
    g = np.random.default_rng(1)
    few = [np.where(g.permutation(40) < 5, g.uniform(1, 2, 40), 0.0) for _ in range(12)]
    with pytest.raises(ValueError, match='too few runs differ'):
        confirm.intervals(list(zip(g.normal(size=40), *few)))
