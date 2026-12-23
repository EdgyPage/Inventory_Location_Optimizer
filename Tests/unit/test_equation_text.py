"""test_equation_text.py -- equations written as text are the kernel's own trees.

`Optimization/simconfig/equation_text.py` reads text into `Warehouse.kernel.closed_form` nodes and
prints nodes back.  What this file pins:

  1. TEXT MEANS WHAT PYTHON MEANS.  Random arithmetic is evaluated twice, by the parsed tree and
     by Python itself, and the two floats are EQUAL -- same precedence, same association.  Python
     is the oracle because it is not this parser.
  2. ROUND TRIP.  Every equation the repo ships, and random trees of every node kind, survive
     tree -> text -> tree node for node.
  3. REFUSALS name the place.  Nothing is guessed: an unknown function, an implied `*`, a
     chained comparison and an unclosed parenthesis are errors with a line and a column.
  4. TEXT CANNOT RUN CODE.  Only the functions the caller passes in are reachable.

Run:  python -m pytest Tests/unit/test_equation_text.py -q
"""
from __future__ import annotations

import importlib
import math
import pkgutil
import random

import pytest

from Optimization.simconfig import equation_text as et
from Optimization.simconfig import models
from Warehouse.kernel import closed_form as cf
from Warehouse.kernel.closed_form import (Add, Call, Cmp, Const, Div, Equation, Fn, Model, Mul,
                                          Neg, Piecewise, Pow, Sum, Sym, fmax, ln)

a, b, c = Sym('a'), Sym('b'), Sym('c')


def shape(e):
    """A tree as nested tuples -- everything it STATES, nothing about how it is displayed."""
    if isinstance(e, Const):
        return ('const', type(e.value).__name__, repr(e.value))
    if isinstance(e, Sym):
        return ('sym', e.name)
    if isinstance(e, Add):
        return ('add', *map(shape, e.terms))
    if isinstance(e, Mul):
        return ('mul', *map(shape, e.factors))
    if isinstance(e, Div):
        return ('div', shape(e.num), shape(e.den))
    if isinstance(e, Pow):
        return ('pow', shape(e.base), shape(e.exp))
    if isinstance(e, Neg):
        return ('neg', shape(e.x))
    if isinstance(e, Cmp):
        return ('cmp', e.op, shape(e.a), shape(e.b))
    if isinstance(e, Fn):
        return ('fn', e.name, *map(shape, e.args))
    if isinstance(e, Piecewise):
        return ('cases', *((shape(v), shape(k)) for v, k in e.cases), shape(e.otherwise))
    if isinstance(e, Sum):
        return ('sum', shape(e.body), e.over, tuple(e.binds))
    if isinstance(e, Call):
        return ('call', e.name, e.fn, tuple((k, shape(v)) for k, v in e.args.items()))
    raise AssertionError(type(e))


def calls_in(e) -> dict:
    """`{name: fn}` of every opaque function a tree names."""
    out = {e.name: e.fn} if isinstance(e, Call) else {}
    for child in cf._children(e):
        out.update(calls_in(child))
    return out


# ── 1. text means what Python means ──────────────────────────────────────────────────────────

@pytest.mark.parametrize('text, tree', [
    ('a + b * c', a + b * c),
    ('(a + b) * c', (a + b) * c),
    ('a - b - c', a - b - c),
    ('a - (b + c)', a - (b + c)),
    ('a / b * c', a / b * c),
    ('a / (b * c)', a / (b * c)),
    ('-a ^ 2', -(a ** 2)),
    ('(-a) ^ 2', (-a) ** 2),
    ('a ^ b ^ c', a ** (b ** c)),
    ('a ** -2', a ** -2),
    ('-2 * a', -2 * a),
    ('-2 ^ a', -(Const(2) ** a)),
    ('a * -b', a * -b),
    ('1.5e-3 + .5', Const(1.5e-3) + 0.5),
    ('ln(max(a, 1.0)) / 3', ln(fmax(a, 1.0)) / 3),
    ('a − b × c ÷ 2 · c', a - b * c / 2 * c),
    ('a + (b - c)', Add(a, b - c)),
    ('a * (b * c)', Mul(a, b * c)),
    ('(a + b) + c', a + b + c),
    ('\ufeffa\u00a0+ b', a + b),
])
def test_text_builds_the_tree_the_same_python_builds(text, tree):
    assert shape(et.parse_expr(text)) == shape(tree)


def _random_text(rng, depth):
    """Arithmetic that is valid both here and in Python, with parentheses only sometimes."""
    if depth == 0 or rng.random() < 0.2:
        return rng.choice(['a', 'b', 'c', str(rng.randint(1, 9)), f'{rng.uniform(0.1, 9):.3f}'])
    kind = rng.random()
    left, right = _random_text(rng, depth - 1), _random_text(rng, depth - 1)
    if kind < 0.70:
        s = f'{left} {rng.choice("+-*/")} {right}'
    elif kind < 0.80:
        s = f'-{left}'
    elif kind < 0.90:
        s = f'max({left}, {right})'
    else:
        s = f'abs({left}) ** {rng.choice(["2", "0.5", "-1"])}'
    return f'({s})' if rng.random() < 0.4 else s


def test_random_arithmetic_equals_python_to_the_last_bit():
    rng, exact = random.Random(20261223), 0
    for _ in range(4000):
        text = _random_text(rng, 4)
        env = {n: rng.uniform(0.1, 9.0) for n in 'abc'}
        try:
            want = eval(text, {'__builtins__': {}, 'max': max, 'abs': abs}, env)
        except (ZeroDivisionError, OverflowError):
            continue
        assert et.parse_expr(text).evaluate(env) == want, text    # equality IS the claim here
        exact += 1
    assert exact > 3500                                       # few were skipped above


def test_brackets_decide_the_order_even_when_it_matters_most():
    big = {'a': 1.0, 'b': 1e20, 'c': 1e20}
    assert et.parse_expr('a + (b - c)').evaluate(big) == 1.0
    assert et.parse_expr('a + b - c').evaluate(big) == 0.0
    assert et.parse_expr('b * (1e300 * 1e-300)').evaluate(big) == 1e20
    assert r'a + \left(b - c\right)' == et.parse_expr('a + (b - c)').latex()


# ── 2. round trip ────────────────────────────────────────────────────────────────────────────

def _shipped_equations():
    """Every equation the repo states: the kernel's laws and each model module's."""
    found = {}
    mods = [cf] + [importlib.import_module(f'{models.__name__}.{m.name}')
                   for m in pkgutil.iter_modules(models.__path__)]
    for mod in mods:
        for name, v in vars(mod).items():
            if isinstance(v, Equation):
                found[f'{mod.__name__}.{name}'] = v
            elif isinstance(v, Model):
                found.update({f'{mod.__name__}.{name}.{e.name}': e for e in v.equations})
    for model in (cf.pick_event_model(weight_fn='pow:1.5', volume_fn='log:2'),
                  cf.put_event_model(), cf.unload_event_model()):
        found.update({f'{model.name}.{e.name}': e for e in model.equations})
    return found


def test_every_equation_the_repo_states_survives_the_round_trip():
    shipped = _shipped_equations()
    assert len(shipped) > 40
    for where, eq in shipped.items():
        line = et.equation_text(eq)
        back = et.parse_equation(line, functions=calls_in(eq.expr))
        assert shape(back.expr) == shape(eq.expr), f'{where}: {line}'
        assert (back.name, back.unit, back.doc) == (eq.name, eq.unit, ' '.join(eq.doc.split()))


def _opaque(**kw):
    return sum(kw.values())


def _random_tree(rng, depth):
    if depth == 0 or rng.random() < 0.15:
        return rng.choice([a, b, c, Const(rng.randint(-9, 9)), Const(rng.uniform(-9, 9)),
                           Const(float('inf')), Const(-1e-300), Const(1e22)])
    sub = lambda: _random_tree(rng, depth - 1)                                      # noqa: E731
    return rng.choice([
        lambda: sub() + sub(), lambda: sub() - sub(), lambda: sub() * sub(), lambda: sub() / sub(),
        lambda: Add(sub(), sub(), Neg(sub())), lambda: Mul(sub(), Neg(sub()), sub()),
        lambda: Pow(sub(), sub()), lambda: Neg(sub()), lambda: Neg(Neg(sub())),
        lambda: Fn(rng.choice(['exp', 'round', 'floor']), sub()), lambda: Fn('min', sub(), sub(), sub()),
        lambda: Piecewise(((sub(), Cmp(rng.choice(['<', '<=', '>', '>=']), sub(), sub())),
                           (sub(), Cmp('<', sub(), sub()))), sub()),
        lambda: Sum(sub(), 'rows', rng.choice([(), ('a',), ('a', 'b')])),
        lambda: Call('opaque', _opaque, {'u': sub(), 'v': sub()}),
    ])()


def test_random_trees_of_every_kind_survive_the_round_trip():
    rng = random.Random(7)
    kinds = set()
    for _ in range(4000):
        tree = _random_tree(rng, 4)
        text = et.to_text(tree)
        back = et.parse_expr(text, functions={'opaque': _opaque})
        assert shape(back) == shape(tree), text
        assert et.to_text(back) == text
        kinds.add(type(tree))
    assert kinds >= {Add, Mul, Div, Pow, Neg, Fn, Piecewise, Sum, Call, Const, Sym}


def test_a_quantity_may_share_a_functions_name():
    e = et.parse_expr('floor(floor / 2) + max', functions={})
    assert e.symbols() == {'floor', 'max'}
    assert e.evaluate({'floor': 7, 'max': 1}) == 4
    assert et.to_text(e) == 'floor(floor / 2) + max'


# ── the forms arithmetic does not cover ──────────────────────────────────────────────────────

def test_cases_take_the_first_that_holds():
    m = et.parse_expr('cases(1 if y < 96, 1.2 if y < 240, else 1.4)')
    assert [m.evaluate({'y': y}) for y in (0, 95.9, 96, 239, 240, 900)] == [1, 1, 1.2, 1.2, 1.4, 1.4]


def test_pasted_comparison_signs_keep_their_meaning():
    m = et.parse_expr('cases(1 if a ≤ 2, 2 if a ≥ 5, else 3)')
    assert [m.evaluate({'a': v}) for v in (2, 3, 5)] == [1, 3, 2]


def test_a_sum_reads_only_the_columns_it_names():
    s = et.parse_expr('sum(q * rate for q in rows)')
    assert s.evaluate({'rate': 10, 'rows': [{'q': 1, 'rate': 99}]}) == 10
    with pytest.raises(KeyError, match="item 1 of 'rows' has no 'q'"):
        s.evaluate({'rate': 10, 'q': 5, 'rows': [{'q': 1}, {'z': 1}]})


def test_a_unit_and_a_comment_may_hold_any_bracket():
    eqs = et.parse_equations('d [m(] = 1\ne [#/(h·day)] = (2  # not closed )\n + 3)\r\nf = 4')
    assert [(e.name, e.unit, e.evaluate({})) for e in eqs] == [
        ('d', 'm(', 1), ('e', '#/(h·day)', 5), ('f', '', 4)]
    for e in eqs:
        assert et.parse_equation(et.equation_text(e)).unit == e.unit


def test_a_sum_runs_over_rows_and_reads_the_rest():
    s = et.parse_expr('sum(per_day * seconds + base for per_day, seconds in tasks) / 3600')
    rows = [{'per_day': 10, 'seconds': 30}, {'per_day': 2, 'seconds': 600}]
    assert s.symbols() == {'base', 'tasks'}
    assert s.evaluate({'tasks': rows, 'base': 5}) == (305 + 1205) / 3600
    assert et.parse_expr('sum(1 for _ in tasks)').evaluate({'tasks': rows}) == 2


def test_a_model_reads_like_a_page_of_working():
    m = et.parse_model('cart swap', '''
        # one continuous cart, starting each day empty
        gap   [cart]      = m * (1 + c^2) / 2          # space left when the next pick does not fit
        swaps [swaps/day] = A / (full - gap) - 1/2
        hours [h/day]     = (swaps
                             * seconds) / 3600         # count times time
    ''', tex={'gap': 'r', 'seconds': 'T'})
    assert m.inputs == {'m', 'c', 'A', 'full', 'seconds'}
    assert [(e.name, e.unit) for e in m.equations] == [('gap', 'cart'), ('swaps', 'swaps/day'),
                                                       ('hours', 'h/day')]
    assert m.equation('gap').doc == 'space left when the next pick does not fit'
    assert m.equation('hours').doc == 'count times time'
    # the fulfillment row of .scratch/whole-operation/assets/cart-swap-equations.md
    r = m.evaluate({'m': 0.054, 'c': 0.52, 'A': 848.4, 'full': 1.0, 'seconds': 297.3})
    assert round(r['swaps']) == 878 and round(r['hours'], 1) == 72.5
    assert r'\frac' in m.equation('swaps').latex() and 'r' in m.equation('swaps').latex()
    again = et.parse_model('cart swap', et.model_text(m))
    assert [shape(e.expr) for e in again.equations] == [shape(e.expr) for e in m.equations]


def test_a_cycle_is_refused_by_the_model():
    with pytest.raises(ValueError, match='cycle'):
        et.parse_model('loop', 'a = b + 1\nb = a + 1')


# ── 3. refusals name the place ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize('text, says, column', [
    ('2x', 'write multiplication as \\*', 2),
    ('a (b)', 'unknown function', 1),
    ('a b', 'nothing joins', 3),
    ('(a + b', "expected '\\)'", 7),
    ('a + ', 'expected a value, found the end', 5),
    ('a + * b', "found '\\*'", 5),
    ('a < b', 'belongs in a condition', 3),
    ('a = b', 'cannot appear inside', 3),
    ('cases(1 if a < b < c, else 2)', 'two things at a time', 18),
    ('cases(else 2)', 'needs a `value if condition`', 7),
    ('cases(1 if (a < b), else 2)', 'without parentheses', 15),
    ('a if b', "unexpected 'if'", 3),
    ('1e-999', 'too small to hold', 1),
    ('max(1,000, 2)', 'without commas', 7),
    ('9' * 5000, 'too many digits', 1),
    ('sum(a for _, a in rows)', 'written alone', 14),
    ('a\r+ b', 'ordinary line break', 2),
    ('cases(1 if a, else 2)', 'in the condition', 13),
    ('max(a)', 'takes at least 2, not 1', 1),
    ('exp(a, b)', 'takes exactly 1, not 2', 1),
    ('else + 1', 'cannot name a quantity', 1),
    ('1e999', 'too large to hold', 1),
    ('sum(a for a, a in rows)', 'given twice', 14),
    ('a $ b', "unexpected character '\\$'", 3),
    ('', 'found the end', 1),
])
def test_bad_text_is_refused_with_its_place(text, says, column):
    with pytest.raises(et.EquationSyntaxError, match=says) as err:
        et.parse_expr(text)
    assert (err.value.line, err.value.column) == (1, column), str(err.value)


def test_a_number_that_subclasses_float_is_written_plainly():
    class Loud(float):
        __repr__ = lambda self: f'np.float64({float(self)})'                        # noqa: E731
    assert et.to_text(a * Const(Loud(-2.5))) == 'a * -2.5'


def test_one_equation_means_one():
    with pytest.raises(ValueError, match='found 2'):
        et.parse_equation('a = 1\nb = 2')
    with pytest.raises(et.EquationSyntaxError, match='cannot name an equation'):
        et.parse_equations('if = 2')


def test_an_error_in_a_model_names_its_own_line():
    with pytest.raises(et.EquationSyntaxError, match='defined twice') as err:
        et.parse_equations('a = 1\n\n# note\n  a = 2')
    assert (err.value.line, err.value.column) == (4, 3)
    with pytest.raises(et.EquationSyntaxError) as err:
        et.parse_equations('a = 1\nb = (2 +\n 3 *) + 1')
    assert (err.value.line, err.value.column) == (3, 5)


def test_deep_nesting_is_refused_before_python_gives_up():
    assert et.parse_expr('(' * 50 + 'a' + ')' * 50).name == 'a'
    for bad in ('(' * 5000 + 'a' + ')' * 5000, '-' * 5000 + 'a', '^'.join('a' * 5000),
                '/'.join('a' * 5000)):
        with pytest.raises(et.EquationSyntaxError, match='deep'):
            et.parse_expr(bad)


def test_what_is_written_is_never_too_deep_to_read():
    tree, written = a, 0
    for _ in range(et.MAX_DEPTH):
        tree = 1 / (1 + tree)
        try:
            text = et.to_text(tree)
        except ValueError as err:
            assert 'deep' in str(err)
            break
        assert shape(et.parse_expr(text)) == shape(tree)
        written += 1
    assert 20 < written < et.MAX_DEPTH


def test_a_long_sum_is_not_a_deep_one():
    assert et.parse_expr(' + '.join(['a'] * 20000)).evaluate({'a': 1}) == 20000


@pytest.mark.parametrize('tree', [a < b, Sym('else'), Sym('two words'), Const(True), Add(a), Mul(a),
                                  Fn('round', a, 2), Fn('max', a), Piecewise((), a),
                                  Sum(a, 'rows', ('a', 'a')), Sum(a, 'rows', ('_',)),
                                  Call('max', max, {'u': a}), Call('f', max, {'two words': a})])
def test_a_tree_the_language_cannot_say_is_refused(tree):
    with pytest.raises(ValueError):
        et.to_text(tree)


# ── 4. text cannot run code ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('text', [
    '__import__("os")', "open('x')", 'a.__class__', 'a[0]', 'lambda: 1', 'eval(x=1)',
    'opaque.fn(x=1)', '(x := 1)', 'a; b', '`a`',
])
def test_nothing_outside_the_language_is_reachable(text):
    with pytest.raises(et.EquationSyntaxError):
        et.parse_expr(text)


def test_only_the_functions_passed_in_can_be_named():
    e = et.parse_expr('fill(level=a, rate=b * 2)', functions={'fill': _opaque})
    assert e.evaluate({'a': 1, 'b': 3}) == 7
    with pytest.raises(et.EquationSyntaxError, match='given twice'):
        et.parse_expr('fill(x=1, x=2)', functions={'fill': _opaque})
    assert r'\phi' in et.parse_expr('fill(x=a)', functions={'fill': _opaque},
                                   tex={'fill': r'\phi'}).latex()
    with pytest.raises(et.EquationSyntaxError, match='name=value'):
        et.parse_expr('fill(a, b)', functions={'fill': _opaque})
    with pytest.raises(ValueError, match='cannot name a function'):
        et.parse_expr('a', functions={'max': _opaque})
