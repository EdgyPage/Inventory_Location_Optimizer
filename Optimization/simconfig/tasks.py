"""tasks.py -- every warehouse task, composed from a few shared actions.

An ACTION is one thing a worker does, with one equation for its seconds.  A TASK says which actions
it takes and how many times.  Nothing else states a time, so changing how long a walk takes changes it
in every task that walks:

    pick a line      walk + lift + M (stop + q label + q hands)
    put a pack       the same, with a shorter stop and label, and digging for a buried item
    put a pallet     walk + lift + one equipment move
    way out          walk + lift, once per one-way aisle
    between aisles   walk, none for now: the stop holds it
    pack an item     its own time, longer for awkward goods
    swap a cart      walk + lift + drop + collect
    hand over        its own seconds, 0 for now, for each thing one department passes to the next
    unload           NOT MODELLED: asking for its time is refused, so it can never read as 0

`M` is the height factor at the bin.  Actions and tasks are written in the equation text of
`equation_text.py`; `Task.model` composes them into one of the kernel's `Model`s.

VALUES are one channel's numbers.  Each `Input` carries its unit and where it came from.  Nothing is
filled in quietly: a missing input, an unknown one, and a time that is negative or not finite are all
refused.  `channel_values` takes the numbers from the channel's `PickConfig`, so a pick time is not
typed twice; the values only this module needs are declared once in `SHARED`.

TRACE.  `Values.record` is one charge as plain data: the equations, every input with its source, the
event, and the seconds by action.  `replay` recomputes it from that data alone.

`Hours` is the one place labour is added up: seconds a time, times how often, by department.  Worker
counts do not appear in it.

NOT YET WIRED: the simulator still charges from its own cost functions.  The tests hold the pick and
the put-away here equal to those.  The times are DESIGNED, not measured, except where marked assumed.
"""
from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Mapping, NamedTuple

from Optimization.simconfig.constants import PROVENANCE
from Optimization.simconfig.equation_python import compile_model
from Optimization.simconfig.equation_text import parse_model, to_text
from Warehouse.kernel.closed_form import (Model, Result, handle_var_equation,
                                          height_multiplier_equation)
from Warehouse.operations.putaway import DEFAULT_PUT_INTERCEPT_SCALE, DEFAULT_PUT_ITEM_RATIO

#: `constants.PROVENANCE` plus the word for a time chosen to be legible, not to match a stopwatch.
SOURCES = PROVENANCE + ('designed',)


# ── actions and tasks ────────────────────────────────────────────────────────────────────────

#: name -> seconds for doing it once.  `walked` and `lifted` are inches, `vx` and `vy` ft/s.
#: `hands` is the channel's own equation (`Values.hands`), so it is not written here.
ACTIONS: dict = {
    'walk':      'walked / (12 * vx)',
    'lift':      'lifted / (12 * vy)',
    'stop':      'stop_s',
    'digging':   'stop_s',            # searching the cart, measured in stops
    'label':     'label_s',
    'hands':     None,
    'equipment': 'load_s + load_s_per_ft * y / 12',
    'drop':      'drop_s',
    'collect':   'collect_s',
    'pack':      'pack_s',
    'handoff':   '1',                 # a second; the count is the handoff's own seconds
}


class Part(NamedTuple):
    """One action of a task: how many times, and whether the height factor scales it."""
    action: str
    times: str = '1'
    height: bool = False


@dataclass(frozen=True)
class Task:
    """`parts` in order, plus any equations their counts need (`where`)."""
    name: str
    doc: str
    parts: tuple
    where: str = ''

    def text(self, hands: str, height: str) -> str:
        """The task's equations: one per action, then `seconds`, their sum."""
        used = [p.action for p in self.parts]
        if len(set(used)) != len(used):
            raise ValueError(f'{self.name}: an action appears twice; put its count in one part')
        lines = [f'M = {height}'] if any(p.height for p in self.parts) else []
        lines += [ln.strip() for ln in self.where.strip().splitlines()]
        for p in self.parts:
            once = hands if p.action == 'hands' else ACTIONS[p.action]
            factors = [*(['M'] if p.height else []), f'pace_{p.action}',
                       *([] if p.times == '1' else [p.times]), once]
            lines.append(f'{p.action} [s] = ' + ' * '.join(
                f'({f})' if ' ' in f else f for f in factors))
        lines.append(f'seconds [s] = {" + ".join(used)}')
        return '\n'.join(lines) + '\n'

    def model(self, hands: str, height: str) -> Model:
        return _model(self, hands, height)


@lru_cache(maxsize=None)
def _model(task: Task, hands: str, height: str) -> Model:
    return parse_model(task.name, task.text(hands, height), doc=task.doc)


@lru_cache(maxsize=None)
def _compiled(task: Task, hands: str, height: str):
    return compile_model(_model(task, hands, height))


PICK = Task('pick', "What is picked of an item at one bin for the day's order lines.", (
    Part('walk'), Part('lift'), Part('stop', height=True), Part('label', 'q', height=True),
    Part('hands', 'q', height=True)))

PUT = Task('put', 'One pack put away off a cart.', (
    Part('walk'), Part('lift'), Part('stop', 'put_stop', height=True),
    Part('digging', 'put_stop * dug', height=True), Part('label', 'put_label * q', height=True), Part('hands', 'q', height=True)),
    where='dug = cases(dig * others / cart if needed > 0, else 0)'
          '   # others: cu in of other goods still on the cart')

PUT_PALLET = Task('put pallet', 'One pallet put away in a single move, whatever it weighs.', (
    Part('walk'), Part('lift'), Part('equipment')))

WAY_OUT = Task('way out', 'Leaving a one-way aisle by its far end.', (Part('walk'), Part('lift')))

BETWEEN = Task('between aisles', 'Walking from one aisle to the next.', (Part('walk'),))

PACK = Task('pack', 'One item packed at the dock.', (Part('pack', '1 + awkward_extra * awkward'),),
            where='''
long = cases(cases(1 if max(a, b, c) / min(a, b, c) >= long_ratio, else 0) if max(a, b, c) >= long_side, else 0)
heavy = cases(1 if w >= heavy_weight, else 0)
awkward = max(long, heavy)''')

SWAP = Task('swap', 'A full cart exchanged for an empty one.', (
    Part('walk'), Part('lift'), Part('drop'), Part('collect')))

UNLOAD = Task('unload', 'NOT MODELLED: a constant no choice can change.', ())

#: Passing goods from one department to the next, priced for each thing passed.  Every one is 0 for now:
#: moving a pallet or a full cart to the aisles takes real time that is not yet modelled.
HANDOFFS: dict = {name: Task(f'hand over {name}', doc, (Part('handoff', f'{name}_s'),)) for name, doc in (
    ('landed', 'A pallet off a trailer, from receiving to packing.'),
    ('ready', 'A pallet or a full cart, from packing to put-away.'),
    ('shelved', 'A pack in its bin, from put-away to stock.'),
    ('picked', 'What a picker took from a bin, from stock to picking.'))}

TASKS = (PICK, PUT, PUT_PALLET, WAY_OUT, BETWEEN, PACK, SWAP, UNLOAD, *HANDOFFS.values())


# ── values ───────────────────────────────────────────────────────────────────────────────────

class Input(NamedTuple):
    value: float
    unit: str
    source: str
    note: str = ''

    def changed(self, value, source: str = 'declared') -> 'Input':
        """With another value.  Its note was about the old one, so it says so."""
        was = self.note if self.note.startswith('changed from ') else f'changed from {self.value} {self.source}: {self.note}'
        return self._replace(value=value, source=source, note=was.rstrip(': '))


def _designed(value, unit, note=''):
    return Input(value, unit, 'designed', note)


#: What both channels share and no pick config holds.
SHARED: dict = {
    'put_stop':      _designed(DEFAULT_PUT_INTERCEPT_SCALE, 'x', 'put-away stop, as a share of a pick stop'),
    'put_label':     _designed(DEFAULT_PUT_ITEM_RATIO, 'x', 'put-away label, as a share of a pick label'),
    'dig':           _designed(1.0, 'x', 'digging in a full cart, in put-away stops'),
    'load_s':        _designed(30.0, 's', 'setting a pallet at floor level'),
    'load_s_per_ft': _designed(1.5, 's/ft', 'each foot of height a pallet is raised to'),
    'pack_s':        _designed(5.0, 's', 'packing one ordinary item'),
    'awkward_extra': _designed(1.0, 'x', 'extra time for an awkward item'),
    'long_side':     _designed(24.0, 'in', 'long: longest side at least this, and ...'),
    'long_ratio':    _designed(3.0, 'x', '... this many times its shortest side'),
    'heavy_weight':  _designed(50.0, 'weight', 'heavy: at least this'),
    'drop_s':        Input(30.0, 's', 'assumed', 'no published time found'),
    'collect_s':     Input(45.0, 's', 'assumed', 'no published time found'),
    'swap_group':    Input(10.0, 'aisles', 'assumed', 'aisles that share one cart exchange point'),
    'between_aisles': _designed(0.0, 'x', 'of the distance between aisles charged on top of the stop, which holds some of that walk already; 0 is none'),
    **{f'{h}_s': _designed(0.0, 's', 'handoff, not modelled yet') for h in HANDOFFS},
    **{f'{h}_delay_s': _designed(0.0, 's', 'time the goods take to pass, not modelled yet') for h in HANDOFFS},
    **{f'pace_{a}': _designed(1.0, 'x', 'worker pace; above 1 is slower') for a in ACTIONS},
}


@dataclass(frozen=True)
class Values:
    """One channel's inputs, and its two equations that are a choice of shape."""
    name: str
    inputs: Mapping[str, Input]     # change with `but`, never in place
    hands: str                      # seconds to move one item by hand, from `w` and `vol`
    height: str                     # the height factor, from `y`
    lane: float = 0.0               # length of a one-way aisle in inches; 0 = two-way

    def __post_init__(self):
        for name, i in self.inputs.items():
            if not isinstance(i, Input) or i.source not in SOURCES:
                raise ValueError(f'{self.name}: {name} needs an Input with a source in {SOURCES}')
        object.__setattr__(self, 'inputs', dict(self.inputs))      # the caller's dict may change
        object.__setattr__(self, '_ready', {})      # task -> what `result` needs; not a field

    def __getstate__(self):                         # compiled functions do not travel to a worker
        return {**self.__dict__, '_ready': {}}

    def __getitem__(self, name: str) -> float:
        return self.inputs[name].value

    def but(self, source: str = 'declared', **values: float) -> 'Values':
        """These values with some changed; the unit is kept, the new source recorded, and the note says what
        the value was."""
        unknown = set(values) - set(self.inputs)
        if unknown:
            raise ValueError(f'{self.name} has no input {sorted(unknown)}')
        new = {n: self.inputs[n].changed(v, source) for n, v in values.items()}
        return replace(self, inputs={**self.inputs, **new})

    def _prepare(self, task: Task) -> tuple:
        if not task.parts:
            raise ValueError(f'{task.name} is not modelled, so it has no time')
        model = task.model(self.hands, self.height)
        fixed = {n: self.inputs[n].value for n in model.inputs & set(self.inputs)}
        return _compiled(task, self.hands, self.height), fixed, model.inputs - set(fixed), model._order

    def _refuse(self, task: Task, event, wanted):
        clash = set(event) & set(self.inputs)
        raise ValueError(f'{self.name} {task.name}: ' + '; '.join(
            f'{what} {sorted(names)}' for what, names in (
                ('missing', wanted - set(event)),
                ('not used by this task', set(event) - wanted - clash),
                ('an input of the channel, change it with but()', clash)) if names))

    def result(self, task: Task, **event: float) -> Result:
        """Every equation of `task` for one event: `['seconds']`, and each action by name."""
        ready = self._ready.get(task.name)
        if ready is None or ready[0] is not task:
            ready = self._ready[task.name] = (task, *self._prepare(task))
        _, run, fixed, wanted, order = ready
        if event.keys() != wanted:
            self._refuse(task, event, wanted)
        r = Result(run({**fixed, **event}), order)
        for p in task.parts:
            if not math.isfinite(r[p.action]) or r[p.action] < 0:
                raise ValueError(f'{self.name} {task.name}: {p.action} came to {r[p.action]!r} s')
        return r

    def seconds(self, task: Task, **event: float) -> float:
        return self.result(task, **event)['seconds']

    def record(self, task: Task, **event: float) -> dict:
        """One charge as plain data, enough to recompute it without this module's tasks."""
        r = self.result(task, **event)
        text = task.text(self.hands, self.height)
        used = task.model(self.hands, self.height).inputs & set(self.inputs)
        return {'task': task.name, 'channel': self.name, 'equations': text, 'id': _id(text),
                'inputs': {n: self.inputs[n]._asdict() for n in sorted(used)},
                'event': dict(event), 'seconds': r['seconds'],
                'by_action': {p.action: r[p.action] for p in task.parts}}


    def plain(self) -> dict:
        """These values and every task's equations as plain data, to price `Hours.work` without this module."""
        return {'inputs': {n: i._asdict() for n, i in sorted(self.inputs.items())},
                'tasks': {t.name: {'equations': t.text(self.hands, self.height), 'actions': [p.action for p in t.parts]}
                          for t in TASKS if t.parts}}


def _id(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def replay(record: dict) -> float:
    """Recompute a `Values.record` from its own equations and inputs, or refuse it."""
    if _id(record['equations']) != record['id']:
        raise ValueError(f'{record["task"]}: the equations are not the ones this record was made from')
    got = parse_model(record['task'], record['equations']).evaluate(
        {**{n: i['value'] for n, i in record['inputs'].items()}, **record['event']})
    for name, was in {**record['by_action'], 'seconds': record['seconds']}.items():
        if not math.isclose(got[name], was, rel_tol=1e-12, abs_tol=1e-12):
            raise ValueError(f'{record["task"]}: {name} replays to {got[name]!r}, recorded {was!r}')
    return got['seconds']


#: Feet between neighbouring aisles, for the walk to the cart exchange point and, if charged, from aisle to aisle.  Assumed.
AISLE_SPACING_FT = {'store': 15.0, 'fulfillment': 8.0}


def channel_values(cfg, name: str, *, lane: float = 0.0) -> Values:
    """A channel's values from its `PickConfig` (anything with the same attributes).

    `lane` is the length of its aisles in inches and is needed exactly when they are one-way."""
    if bool(cfg.one_way) != (lane > 0):
        raise ValueError(f'{name}: give a lane length for one-way aisles, and only for them')
    here = f'pick config {name}'
    own = {
        'vx': _designed(cfg.x_speed, 'ft/s', here), 'vy': _designed(cfg.y_speed, 'ft/s', here),
        'stop_s': _designed(cfg.pick_intercept, 's', here),
        'label_s': _designed(cfg.pick_per_item, 's', here),
        'cw': _designed(cfg.pick_weight_coef, 's', here),
        'cv': _designed(cfg.pick_volume_coef, 's', here),
        'cart': _designed(float(cfg.cart.capacity()), 'cu in', here),
        'spacing_ft': Input(AISLE_SPACING_FT[name], 'ft', 'assumed', 'between neighbouring aisles'),
    }
    return Values(name, {**SHARED, **own},
                  hands=to_text(handle_var_equation(cfg.pick_weight_fn, cfg.pick_volume_fn).expr),
                  height=to_text(height_multiplier_equation(tuple(cfg.height_brackets)).expr),
                  lane=lane)


# ── adding it up ─────────────────────────────────────────────────────────────────────────────

class Hours:
    """Labour, added in one place: `charge` each task, then read hours by any of `KEYS`.

    `work` is the same labour before it is priced: every different event and how often it happened.  With
    the equations and inputs of `Values.plain` it gives every hour back (`operation.results.replay`)."""
    KEYS = ('dept', 'channel', 'task', 'action')

    def __init__(self):
        self._seconds: dict = defaultdict(float)
        self._events: dict = defaultdict(lambda: defaultdict(float))
        self._names: dict = {}

    def charge(self, dept: str, values: Values, task: Task, times: float = 1.0,
               **event: float) -> float:
        """Add `times` of one event and return the seconds added."""
        if not math.isfinite(times) or times < 0:
            raise ValueError(f'{dept} {task.name}: cannot happen {times!r} times')
        r = values.result(task, **event)
        self._events[dept, values.name, task.name][tuple(event[n] for n in sorted(event))] += times
        self._names[task.name] = sorted(event)
        for p in task.parts:
            self._seconds[dept, values.name, task.name, p.action] += times * r[p.action]
        return times * r['seconds']

    def by(self, *keys: str) -> dict:
        """`{key values: hours}`; one key gives plain names, none gives the total under `()`."""
        at = [self.KEYS.index(k) for k in keys]
        out: dict = defaultdict(float)
        for row, s in self._seconds.items():
            out[row[at[0]] if len(at) == 1 else tuple(row[i] for i in at)] += s / 3600.0
        return dict(out)

    def work(self) -> list:
        """`[{'dept', 'channel', 'task', 'columns', 'rows'}]`: a row for every different event, how many times it
        happened first and then what it was."""
        return [{'dept': dept, 'channel': channel, 'task': task, 'columns': ['times', *self._names[task]],
                 'rows': [[n, *event] for event, n in sorted(rows.items())]}
                for (dept, channel, task), rows in sorted(self._events.items())]

    @property
    def total(self) -> float:
        return sum(self._seconds.values()) / 3600.0
