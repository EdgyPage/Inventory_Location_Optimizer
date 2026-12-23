"""Equations as generated Python (`Optimization/simconfig/equation_python.py`): the same floats as
walking the tree, exactly, and nothing compiled that a model should not hold."""
from __future__ import annotations

import pickle
import random

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.simconfig import tasks
from Optimization.simconfig.configs.store import store
from Optimization.simconfig.equation_python import compile_model, python_source
from Optimization.simconfig.equation_text import parse_model
from Warehouse.kernel.closed_form import Call, Equation, Model, Sym
from Warehouse.picking.Pick import PickConfig

CHANNELS = (tasks.channel_values(fulfillment_pick_config(), 'fulfillment', lane=2400.0),
            tasks.channel_values(PickConfig(**{k: v for k, v in store().items() if k != 'name'}), 'store'))


@pytest.mark.parametrize('values', CHANNELS, ids=lambda v: v.name)
@pytest.mark.parametrize('task', [t for t in tasks.TASKS if t.parts], ids=lambda t: t.name)
def test_every_task_gives_the_same_floats(values, task):
    model, rng = task.model(values.hands, values.height), random.Random(3)
    run = compile_model(model)
    for _ in range(300):
        env = {n: rng.choice((rng.uniform(0.01, 3), rng.uniform(1, 500), rng.randint(1, 9)))
               for n in model.inputs}
        assert run(env) == model.evaluate(env).values


def test_every_kind_of_expression_gives_the_same_floats():
    model = parse_model('all', '''
        a = x - (y - z) / 3 * -x + 1e20 - (1e20 - 1)
        b = max(x, y, 2) + min(x, y) + abs(-x) + sqrt(y) + exp(-z) + ln(y) + ceil(x) + floor(y) + round(z)
        c = cases(1 if x < y, 2 if x <= y, 3 if x > inf, 4 if x >= z, else a)
        d = -x^2 + (x^y)^0.5 + 2^-z
    ''')
    run, rng = compile_model(model), random.Random(4)
    for _ in range(500):
        env = {n: rng.choice((1, 2.0, rng.uniform(0.01, 6))) for n in 'xyz'}
        assert run(env) == model.evaluate(env).values


def test_a_quantity_may_have_any_name_and_reach_nothing():
    model = parse_model('names', 'lambda = env + float + run + f_max\nimport = lambda * 2')
    env = dict(env=1.0, float=2.0, run=3.0, f_max=4.0)
    assert compile_model(model)(env)['import'] == 20.0


def test_what_cannot_be_compiled_is_refused():
    for model in (parse_model('rows', 'a = sum(x for x in rows)'),
                  Model('call', (Equation('a', 'a', Call('f', lambda x: x, {'x': Sym('x')})),)),
                  Model('name', (Equation('a', 'a', Sym('x); import os #') + 1),))):
        with pytest.raises(ValueError):
            python_source(model)


def test_values_still_travel_to_a_worker():
    values = CHANNELS[0]
    event = dict(walked=240.0, lifted=12.0)
    before = values.seconds(tasks.WAY_OUT, **event)
    assert pickle.loads(pickle.dumps(values)).seconds(tasks.WAY_OUT, **event) == before
