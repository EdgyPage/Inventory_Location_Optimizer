"""equation_python.py -- a kernel `Model` turned once into plain Python, for callers in a hot loop.

`Model.evaluate` walks the expression tree on every call.  `compile_model` writes the same equations
as one Python function and gives the SAME floats, bit for bit: every node becomes the expression its
own `evaluate` performs, in the same order.  The equation stays the only statement of the arithmetic;
this is generated from it and never edited.

Only the source this module writes is ever compiled.  Quantities become `v_<name>`, checked to be
plain names; numbers are written by `repr`; nothing else from a model reaches the text.  A `Sum` over
rows and an opaque `Call` are refused: neither is needed per event.
"""
from __future__ import annotations

import math
import re
from typing import Callable

from Warehouse.kernel.closed_form import (_FNS, Add, Cmp, Const, Div, Expr, Fn, Model, Mul, Neg,
                                          Piecewise, Pow, Sym)

_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')


def _name(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise ValueError(f'{name!r} is not a plain name')
    return f'v_{name}'


def _py(e: Expr) -> str:
    if isinstance(e, Const):
        if isinstance(e.value, bool) or not isinstance(e.value, (int, float)):
            raise ValueError(f'{e.value!r} is not a number')
        if isinstance(e.value, int):
            return f'({int(e.value)!r})'
        return f'({float(e.value)!r})' if math.isfinite(e.value) else f"float('{float(e.value)!r}')"
    if isinstance(e, Sym):
        return _name(e.name)
    if isinstance(e, Add):
        return f'({" + ".join(map(_py, e.terms))})'
    if isinstance(e, Mul):
        return f'({" * ".join(map(_py, e.factors))})'
    if isinstance(e, Div):
        return f'({_py(e.num)} / {_py(e.den)})'
    if isinstance(e, Pow):
        return f'({_py(e.base)} ** {_py(e.exp)})'
    if isinstance(e, Neg):
        return f'(-{_py(e.x)})'
    if isinstance(e, Cmp) and e.op in ('<', '<=', '>', '>='):
        return f'({_py(e.a)} {e.op} {_py(e.b)})'
    if isinstance(e, Fn) and e.name in _FNS:
        return f'f_{e.name}({", ".join(map(_py, e.args))})'
    if isinstance(e, Piecewise):
        out = _py(e.otherwise)
        for value, cond in reversed(e.cases):
            out = f'({_py(value)} if {_py(cond)} else {out})'
        return out
    raise ValueError(f'a {type(e).__name__} cannot be compiled; use Model.evaluate')


def python_source(model: Model) -> str:
    """The function `compile_model` compiles, to read or to compare."""
    lines = ['def run(env):']
    lines += [f'    {_name(n)} = env[{n!r}]' for n in sorted(model.inputs)]
    lines += [f'    {_name(n)} = {_py(model.equation(n).expr)}' for n in model._order]
    lines.append(f'    return {{**env, {", ".join(f"{n!r}: {_name(n)}" for n in model._order)}}}')
    return '\n'.join(lines) + '\n'


def compile_model(model: Model) -> Callable[[dict], dict]:
    """`run(inputs)` -> the inputs and every equation's value, as `Model.evaluate(inputs).values`."""
    scope = {'__builtins__': {'float': float}, **{f'f_{n}': fn for n, (fn, _tex) in _FNS.items()}}
    exec(compile(python_source(model), f'<equations of {model.name}>', 'exec'), scope)
    return scope['run']
