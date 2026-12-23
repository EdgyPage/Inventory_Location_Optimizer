"""equation_text.py — equations written as TEXT, read into the kernel's own expression trees.

`Warehouse/kernel/closed_form.py` states an equation once, as a tree built with Python operators.
This module adds a second way to WRITE one and no second way to HOLD one:  `parse_expr` returns
the same `Add` / `Mul` / `Piecewise` nodes the operators build, and `to_text` prints any such tree
back.  Everything downstream -- the number, the LaTeX, the mirror test -- is untouched, so there
is still exactly one form of each equation.

    swaps  [swaps/day] = A / (full - gap) - 1/2          # one cart, starting the day empty
    gap    [cart]      = m * (1 + c^2) / 2
    M                  = cases(1 if y < 96, 1.2 if y < 240, else 1.4)
    hours  [h/day]     = sum(per_day * seconds for per_day, seconds in tasks) / 3600

THE LANGUAGE
  * `+ - * /` and `^` (or `**`), with Python's precedence:  `-a^2` is `-(a^2)`, `a^b^c` is
    `a^(b^c)`, and `a / b * c` is `(a / b) * c`.  Multiplication is always written: `2 * x`.
  * Functions: exp, ln, sqrt, ceil, floor, round, abs, max, min.
  * `cases(value if condition, ..., else value)` -- the FIRST condition that holds wins.
  * `sum(body for a, b in rows)` -- `rows` is a sequence of dicts; `a` and `b` are the per-row
    symbols.  `sum(body for _ in rows)` when the body reads nothing from the row.
  * `name(key=value, ...)` -- an opaque Python function, which the CALLER supplies by name.
  * `inf` and `nan` are numbers.  `#` starts a comment; on an equation it becomes its `doc`.
  * An equation runs on over several lines while a parenthesis is open.
  * Brackets are kept: `a + (b - c)` is evaluated in that order.

TEXT CANNOT RUN CODE.  This is a hand-written parser, not `eval`: the only functions reachable
are the nine above and the ones passed in `functions`.  Nothing is guessed either -- an unknown
function, a missing `*` or a number too large to hold is an `EquationSyntaxError` that names the
line and column.

WHAT ROUND-TRIPS.  `parse_expr(to_text(e))` rebuilds `e` node for node, with numbers exact, for
any tree up to `MAX_DEPTH` deep (a deeper one is refused by both), so it
evaluates to the same float.  Text does not carry LaTeX names (pass `tex=`), a `Sum`'s index
letter, a `Mirror`, or the spacing inside a `doc`: those say how an equation is displayed and
tested, not what it states.

It lives here and not beside the trees because a kernel module may import nothing in the repo,
its own siblings included (`context/architecture.yml`).
"""
from __future__ import annotations

import math
import re
from typing import Callable, Mapping, NamedTuple

from Warehouse.kernel.closed_form import (Add, Call, Cmp, Const, Div, Equation, Expr, Fn, Model,
                                          Mul, Neg, Piecewise, Pow, Sum, Sym, _children)

#: Elementary function -> (fewest, most) arguments; None is "no upper limit".
_ARITY: dict = {'exp': (1, 1), 'ln': (1, 1), 'sqrt': (1, 1), 'ceil': (1, 1), 'floor': (1, 1),
                'round': (1, 1), 'abs': (1, 1), 'max': (2, None), 'min': (2, None)}
#: Words of the language, which therefore cannot name a quantity.  `floor` and `max` are not here:
#: a function is always followed by `(`, so a quantity may share its name (`levels` has a `floor`).
RESERVED = frozenset({'if', 'else', 'for', 'in', 'cases', 'sum', 'inf', 'nan'})

#: Deepest tree read or written.  Real equations are under 15; this refuses politely well before
#: Python's own recursion limit would stop an evaluation.
MAX_DEPTH = 60

#: Characters that arrive when a formula is pasted from a document, one for one so that every
#: position still points into the text as written: signs, a no-break space, a byte-order mark.
_PASTED_CHARS = str.maketrans({'−': '-', '×': '*', '·': '*', '÷': '/',
                               '\u00a0': ' ', '\ufeff': ' '})
#: Line ends other than \n and \r\n.  Invisible, so refused rather than guessed at.
_ODD_LINE_END = re.compile('\r(?!\n)|[\v\f\x85\u2028\u2029]')
_PASTED = {'≤': '<=', '≥': '>='}

_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
_TOKEN = re.compile(r"""
    (?P<space>[ \t\r]+)
  | (?P<newline>\n)
  | (?P<comment>\#[^\n]*)
  | (?P<number>(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][+-]?[0-9]+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>\*\*|<=|>=|==|!=|[-+*/^()<>=,≤≥])
""", re.VERBOSE)
_HEAD = re.compile(r'[ \t]*(?P<name>[^\s\[=#]+)[ \t]*(?:\[(?P<unit>[^\]\n]*)\][ \t]*)?=(?!=)')


class EquationSyntaxError(ValueError):
    """Text that is not an equation, and where it stopped being one."""

    def __init__(self, message: str, text: str, pos: int):
        self.message = message
        self.line = text.count('\n', 0, pos) + 1
        start = text.rfind('\n', 0, pos) + 1
        self.column = pos - start + 1
        end = text.find('\n', pos)
        shown = text[start:end if end >= 0 else len(text)]
        super().__init__(f'line {self.line}, column {self.column}: {message}\n'
                         f'    {shown}\n    {" " * (self.column - 1)}^')


class _Tok(NamedTuple):
    kind: str           # 'number' | 'name' | 'op' | 'end'
    text: str
    pos: int


# ── reading ──────────────────────────────────────────────────────────────────────────────────

def _plain(text: str) -> str:
    """`text` with pasted characters in their plain form, the same length."""
    odd = _ODD_LINE_END.search(text)
    if odd:
        raise EquationSyntaxError(f'line ends with {odd.group()!r}; use an ordinary line break',
                                  text, odd.start())
    return text.translate(_PASTED_CHARS)


def _depth(expr: Expr) -> int:
    """Nodes on the longest path down, without recursion: the thing being guarded against."""
    deepest, stack = 0, [(expr, 1)]
    while stack:
        e, d = stack.pop()
        deepest = max(deepest, d)
        stack.extend((child, d + 1) for child in _children(e))
    return deepest


def _tokens(text: str, plain: str, start: int, stop: int) -> tuple:
    """`(tokens, comments)` of `text[start:stop]`; positions stay those of the whole text."""
    out, comments, pos = [], [], start
    while pos < stop:
        m = _TOKEN.match(plain, pos, stop)
        if m is None:
            raise EquationSyntaxError(f'unexpected character {text[pos]!r}', text, pos)
        if m.lastgroup == 'comment':
            comments.append(text[pos + 1:m.end()].strip())     # the author's own characters
        elif m.lastgroup not in ('space', 'newline'):
            out.append(_Tok(m.lastgroup, _PASTED.get(m.group(), m.group()), pos))
        pos = m.end()
    out.append(_Tok('end', '', stop))
    return out, comments


class _Parser:
    """Recursive descent, one method per level of precedence, loosest first.  Nodes are built
    with the `Expr` operators, so a parsed tree IS the tree the same Python would build."""

    def __init__(self, text: str, toks: list, functions: Mapping[str, Callable],
                 tex: Mapping[str, str]):
        self.text, self.toks, self.i, self.depth = text, toks, 0, 0
        self.functions, self.tex = functions, tex

    # -- the token stream ------------------------------------------------------------------
    @property
    def tok(self) -> _Tok:
        return self.toks[self.i]

    def fail(self, message: str, tok: _Tok | None = None):
        raise EquationSyntaxError(message, self.text, (tok or self.tok).pos)

    def at(self, *texts: str) -> bool:
        return self.tok.kind in ('op', 'name') and self.tok.text in texts

    def take(self, *texts: str) -> bool:
        if self.at(*texts):
            self.i += 1
            return True
        return False

    def need(self, text: str, where: str):
        if not self.take(text):
            if text == ')' and self.at('<', '<=', '>', '>='):
                self.fail('a comparison is written without parentheses, right after `if`')
            self.fail(f'expected {text!r} {where}, found {self.shown()}')

    def shown(self) -> str:
        return 'the end' if self.tok.kind == 'end' else repr(self.tok.text)

    # -- the grammar -----------------------------------------------------------------------
    def whole(self) -> Expr:
        first = self.tok
        e = self.sum_()
        t = self.tok
        if t.kind == 'end':
            if _depth(e) > MAX_DEPTH:
                self.too_deep(first)
            return e
        if self.at('=', '==', '!='):
            self.fail(f'{t.text!r} cannot appear inside an expression')
        if self.at('<', '<=', '>', '>='):
            self.fail('a comparison belongs in a condition: cases(value if a < b, else value)')
        if t.text not in RESERVED and (t.kind in ('name', 'number') or t.text == '('):
            self.fail(f'nothing joins this to {t.text!r}; write multiplication as *')
        self.fail(f'unexpected {t.text!r}')

    def too_deep(self, tok: _Tok | None = None):
        self.fail(f'nested more than {MAX_DEPTH} deep; give a part its own equation', tok)

    # `a + b + c` and `a * b * c` are built in one go: one operator at a time would copy the
    # growing node at every step.
    def sum_(self) -> Expr:
        terms = [self.product()]
        while self.at('+', '-'):
            minus = self.take('-') or not self.take('+')
            right = self.product()
            terms.append(-right if minus else right)
        return Add(*terms) if len(terms) > 1 else terms[0]

    def product(self) -> Expr:
        factors = [self.unary()]
        while self.at('*', '/'):
            if self.take('*'):
                factors.append(self.unary())
            else:
                self.i += 1
                over = Mul(*factors) if len(factors) > 1 else factors[0]
                factors = [over / self.unary()]
        return Mul(*factors) if len(factors) > 1 else factors[0]

    def unary(self) -> Expr:
        self.depth += 1                      # every nesting passes through here
        if self.depth > MAX_DEPTH + 1:
            self.too_deep()
        try:
            if not self.take('-'):
                return self.power()
            literal = self.tok.kind == 'number' or self.at('inf', 'nan')
            nxt = self.toks[self.i + 1] if literal else None
            if literal and nxt.text not in ('^', '**'):
                return Const(-self.atom().value)               # -2 is a number, not a negation
            return -self.unary()
        finally:
            self.depth -= 1

    def power(self) -> Expr:
        base = self.atom()
        return base ** self.unary() if self.take('^', '**') else base

    def atom(self) -> Expr:
        t = self.tok
        if t.kind == 'number':
            self.i += 1
            return Const(self.number(t))
        if self.take('('):
            e = self.sum_()
            self.need(')', 'to close the parenthesis')
            return e
        if t.kind != 'name':
            self.fail(f'expected a value, found {self.shown()}')
        self.i += 1
        if t.text in ('inf', 'nan'):
            return Const(float(t.text))
        if self.take('('):
            return self.call(t)
        if t.text in RESERVED:
            self.fail(f'{t.text!r} is a word of the language and cannot name a quantity', t)
        return Sym(t.text, self.tex.get(t.text))

    def number(self, t: _Tok):
        if len(t.text) > 1 and t.text.isdigit() and t.text[0] == '0':
            self.fail('a whole number does not start with 0, and is written without commas', t)
        try:
            value = int(t.text) if t.text.isdigit() else float(t.text)
        except ValueError:
            self.fail('this number has too many digits', t)
        if isinstance(value, float) and math.isinf(value):
            self.fail('this number is too large to hold; write inf if that is meant', t)
        if value == 0 and re.search('[1-9]', re.split('[eE]', t.text)[0]):
            self.fail('this number is too small to hold; write 0 if that is meant', t)
        return value

    # -- everything written name( ... ) ----------------------------------------------------
    def call(self, t: _Tok) -> Expr:
        if t.text == 'cases':
            return self.cases()
        if t.text == 'sum':
            return self.sum_over()
        if t.text in _ARITY:
            args = [self.sum_()]
            while self.take(','):
                args.append(self.sum_())
            self.need(')', f'after the arguments of {t.text}')
            lo, hi = _ARITY[t.text]
            if len(args) < lo or (hi is not None and len(args) > hi):
                want = f'exactly {lo}' if hi == lo else f'at least {lo}'
                self.fail(f'{t.text} takes {want}, not {len(args)}', t)
            return Fn(t.text, *args)
        if t.text in RESERVED:
            self.fail(f'{t.text!r} is a word of the language, not a function', t)
        if t.text not in self.functions:
            known = ', '.join(sorted([*_ARITY, *self.functions]))
            self.fail(f'unknown function {t.text!r}; known here: {known}', t)
        args = {}
        while not self.at(')'):
            key = self.tok
            if key.kind != 'name' or self.toks[self.i + 1].text != '=':
                self.fail(f'arguments of {t.text} are written name=value')
            if key.text in args:
                self.fail(f'{key.text!r} is given twice', key)
            self.i += 2
            args[key.text] = self.sum_()
            if not self.take(','):
                break
        self.need(')', f'after the arguments of {t.text}')
        return Call(t.text, self.functions[t.text], args, self.tex.get(t.text))

    def cases(self) -> Expr:
        rows, first = [], self.tok
        while not self.take('else'):
            value = self.sum_()
            self.need('if', 'before the condition of this case')
            rows.append((value, self.condition()))
            self.need(',', 'between cases; the last one is `else value`')
        if not rows:
            self.fail('cases needs a `value if condition` before its else', first)
        otherwise = self.sum_()
        self.need(')', 'after the else case')
        return Piecewise(tuple(rows), otherwise)

    def condition(self) -> Expr:
        left = self.sum_()
        op = self.tok.text
        if not self.take('<', '<=', '>', '>='):
            self.fail(f'expected <, <=, > or >= in the condition, found {self.shown()}')
        right = self.sum_()
        if self.at('<', '<=', '>', '>='):
            self.fail('compare two things at a time; a < b < c is not read')
        return Cmp(op, left, right)

    def sum_over(self) -> Expr:
        body = self.sum_()
        self.need('for', 'after what is summed')
        binds = []
        while not binds or self.take(','):
            t = self.tok
            name = self.plain_name('a per-row name')
            if name in binds:
                self.fail('a per-row name is given twice', t)
            binds.append(name)
            if '_' in binds and len(binds) > 1:
                self.fail('_ stands for "no names" and is written alone', t)
        self.need('in', 'before the rows')
        over = self.plain_name('the name of the rows')
        self.need(')', 'after the rows')
        if binds == ['_']:
            binds = []
        return Sum(body, over, tuple(binds), over_tex=self.tex.get(over))

    def plain_name(self, what: str) -> str:
        t = self.tok
        if t.kind != 'name' or t.text in RESERVED:
            self.fail(f'expected {what}, found {self.shown()}')
        self.i += 1
        return t.text


def _check_functions(functions: Mapping[str, Callable] | None) -> Mapping[str, Callable]:
    for name in functions or {}:
        if not _NAME.fullmatch(name) or name in RESERVED or name in _ARITY:
            raise ValueError(f'{name!r} cannot name a function in equation text')
    return functions or {}


def parse_expr(text: str, *, functions: Mapping[str, Callable] | None = None,
               tex: Mapping[str, str] | None = None) -> Expr:
    """The tree `text` states.  `functions` are the opaque callables it may name; `tex` gives
    symbols their LaTeX."""
    toks, _ = _tokens(text, _plain(text), 0, len(text))
    return _Parser(text, toks, _check_functions(functions), tex or {}).whole()


def parse_equations(text: str, *, functions: Mapping[str, Callable] | None = None,
                    tex: Mapping[str, str] | None = None) -> tuple:
    """Every `name [unit] = expression  # doc` in `text`, in the order written."""
    functions, tex, plain = _check_functions(functions), tex or {}, _plain(text)
    out, pos, seen = [], 0, set()
    while pos < len(text):
        head = _HEAD.match(plain, pos)
        # counting starts after the `=`, so nothing in a unit can open a parenthesis or a comment
        stop = _statement_end(plain, head.end() if head else pos)
        body = plain[pos:stop].lstrip()
        if not body or body.startswith('#'):                  # a blank or comment-only line
            pos = stop + 1
            continue
        first = stop - len(body)
        if head is None:
            raise EquationSyntaxError('expected `name = expression` or `name [unit] = expression`',
                                      text, first)
        name = head['name']
        if not _NAME.fullmatch(name) or name in RESERVED:
            raise EquationSyntaxError(f'{name!r} cannot name an equation', text, first)
        if name in seen:
            raise EquationSyntaxError(f'{name!r} is defined twice', text, first)
        seen.add(name)
        toks, comments = _tokens(text, plain, head.end(), stop)
        expr = _Parser(text, toks, functions, tex).whole()
        unit = text[slice(*head.span('unit'))].strip() if head['unit'] else ''
        out.append(Equation(name, tex.get(name, name), expr, unit=unit,
                            doc=' '.join(c for c in comments if c)))
        pos = stop + 1
    return tuple(out)


def _statement_end(text: str, pos: int) -> int:
    """Where the statement starting at `pos` ends: the first newline outside a parenthesis and
    outside a comment, or the end of the text."""
    depth, comment = 0, False
    for i in range(pos, len(text)):
        ch = text[i]
        if ch == '\n':
            if depth <= 0:
                return i
            comment = False
        elif ch == '#':
            comment = True
        elif not comment:
            depth += (ch == '(') - (ch == ')')
    return len(text)


def parse_equation(text: str, *, functions: Mapping[str, Callable] | None = None,
                   tex: Mapping[str, str] | None = None) -> Equation:
    """The one equation in `text`; several, or none, is refused."""
    eqs = parse_equations(text, functions=functions, tex=tex)
    if len(eqs) != 1:
        raise ValueError(f'expected one equation, found {len(eqs)}')
    return eqs[0]


def parse_model(name: str, text: str, *, doc: str = '',
                functions: Mapping[str, Callable] | None = None,
                tex: Mapping[str, str] | None = None) -> Model:
    """`parse_equations` composed into a `Model`, which refuses a cycle."""
    return Model(name, parse_equations(text, functions=functions, tex=tex), doc=doc)


# ── writing ──────────────────────────────────────────────────────────────────────────────────

# How tightly each printed form binds.  A negative number prints like a negation.
_SUM, _PRODUCT, _UNARY, _POWER, _WHOLE = 1, 2, 3, 4, 5


def to_text(expr: Expr) -> str:
    """`expr` in the language above, such that `parse_expr` rebuilds it node for node.  A tree
    the language cannot say (a comparison outside `cases`, a quantity named `else`) is refused."""
    if _depth(expr) > MAX_DEPTH:
        raise ValueError(f'nested more than {MAX_DEPTH} deep; give a part its own equation')
    return _write(expr)[0]


def _in(expr: Expr, least: int) -> str:
    s, binds = _write(expr)
    return s if binds >= least else f'({s})'


def _word(name: str) -> str:
    if not _NAME.fullmatch(name) or name in RESERVED:
        raise ValueError(f'{name!r} cannot be written as a name in equation text')
    return name


def _write(e: Expr) -> tuple:
    """`(text, how tightly it binds)`."""
    if isinstance(e, Const):
        if isinstance(e.value, bool) or not isinstance(e.value, (int, float)):
            raise ValueError(f'{e.value!r} is not a number equation text can hold')
        # the base type's repr: a numpy float is a float whose own repr is `np.float64(2.5)`
        s = (float if isinstance(e.value, float) else int).__repr__(e.value)
        return s, _UNARY if s.startswith('-') else _WHOLE
    if isinstance(e, Sym):
        return _word(e.name), _WHOLE
    if isinstance(e, (Add, Mul)) and len(e.terms if isinstance(e, Add) else e.factors) < 2:
        raise ValueError(f'a {type(e).__name__} of fewer than two parts has no written form')
    if isinstance(e, Add):
        out = _in(e.terms[0], _PRODUCT)
        for t in e.terms[1:]:
            out += f' - {_in(t.x, _PRODUCT)}' if isinstance(t, Neg) else f' + {_in(t, _PRODUCT)}'
        return out, _SUM
    if isinstance(e, Mul):
        first, *rest = e.factors
        return ' * '.join([_in(first, _PRODUCT), *(_in(f, _UNARY) for f in rest)]), _PRODUCT
    if isinstance(e, Div):
        return f'{_in(e.num, _PRODUCT)} / {_in(e.den, _UNARY)}', _PRODUCT
    if isinstance(e, Neg):
        # `-2` would read back as the number, so a negated literal keeps its parenthesis
        inner = f'({_write(e.x)[0]})' if isinstance(e.x, Const) else _in(e.x, _UNARY)
        return f'-{inner}', _UNARY
    if isinstance(e, Pow):
        return f'{_in(e.base, _WHOLE)} ^ {_in(e.exp, _UNARY)}', _POWER
    if isinstance(e, Fn):
        lo, hi = _ARITY[e.name]
        if len(e.args) < lo or (hi is not None and len(e.args) > hi):
            raise ValueError(f'{e.name} of {len(e.args)} arguments has no written form')
        return f'{e.name}({", ".join(to_text(a) for a in e.args)})', _WHOLE
    if isinstance(e, Piecewise):
        if not e.cases:
            raise ValueError('a Piecewise with no case has no written form')
        rows = [f'{to_text(v)} if {_condition(c)}' for v, c in e.cases]
        return f'cases({", ".join([*rows, f"else {to_text(e.otherwise)}"])})', _WHOLE
    if isinstance(e, Sum):
        if '_' in e.binds or len(set(e.binds)) != len(e.binds):
            raise ValueError(f'the per-row names {e.binds} cannot be written')
        binds = ', '.join(_word(b) for b in e.binds) or '_'
        return f'sum({to_text(e.body)} for {binds} in {_word(e.over)})', _WHOLE
    if isinstance(e, Call):
        if e.name in _ARITY or not all(_NAME.fullmatch(k) for k in e.args):
            raise ValueError(f'the call {e.name}({", ".join(e.args)}) cannot be written')
        args = ', '.join(f'{k}={to_text(a)}' for k, a in e.args.items())
        return f'{_word(e.name)}({args})', _WHOLE
    raise ValueError(f'equation text cannot hold a {type(e).__name__} here')


def _condition(c: Expr) -> str:
    if not isinstance(c, Cmp) or c.op not in ('<', '<=', '>', '>='):
        raise ValueError('a condition must be one of <, <=, >, >=')
    return f'{to_text(c.a)} {c.op} {to_text(c.b)}'


def equation_text(eq: Equation) -> str:
    """`name [unit] = expression  # doc`, on one line."""
    unit = f' [{eq.unit}]' if eq.unit else ''
    if set('[]\r\n') & set(eq.unit):
        raise ValueError(f'{eq.name}: the unit {eq.unit!r} cannot be written between brackets')
    doc = f'  # {" ".join(eq.doc.split())}' if eq.doc.strip() else ''
    return f'{_word(eq.name)}{unit} = {to_text(eq.expr)}{doc}'


def model_text(model: Model) -> str:
    """Every equation of `model`, in the order it declares them."""
    return '\n'.join(equation_text(e) for e in model.equations) + '\n'
