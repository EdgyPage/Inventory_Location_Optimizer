"""handoffs.py -- what departments pass to one another, and what passing it costs.

Departments never call each other, except through a choice handed to
them (which bin, which channel).  Each takes a list from the one before and returns a list for the
one after; `day.Site` carries them across, always in the same order:

    receiving  --landed-->   packing      `Landed`: a pallet off a trailer
    packing    --ready-->    put-away     `Load`: a pallet, or a full cart
    picking    --ready-->    put-away     `Load`: a cart the store's picker filled for fulfillment
    put-away   --shelved-->  stock        `Shelved`: a pack in its bin
    stock      --picked-->   picking      `Take`: units to take from one bin
    stock      --restock-->  receiving    `Restock`: units to buy (an order, not goods: no cost)

EACH HANDOFF CAN COST LABOUR, `<name>_s` seconds for each thing passed (`tasks.HANDOFFS`), charged as
its own line.  All are 0 for now, and a handoff that costs nothing leaves no line.  This is also where
a later effect between two departments attaches, without either of them changing.

EACH ROW OF GOODS CARRIES A TIME, `at`: the second of the day (`clock`) it can be worked on.  Goods left
from yesterday are ready at 0.  Every handoff can also take time to pass, `<name>_delay_s`, 0 for now: a
wait for the goods, not work for anyone.  It never outlasts the night.  `Shelved.at` is only recorded,
since goods shelved today are picked from tomorrow whenever they got there.
"""
from __future__ import annotations

import math
from typing import Any, NamedTuple, Sequence

from Optimization.simconfig.tasks import HANDOFFS, Hours, Values


class Landed(NamedTuple):
    lots: tuple             # ((sku, units), ...) in the order they are taken off
    at: float = 0.0


class Load(NamedTuple):
    channel: str
    units: tuple            # packs, the top of the cart first; one pallet by itself
    at: float = 0.0


class Shelved(NamedTuple):
    unit: Any
    bin: Any
    at: float = 0.0         # when the trip that carried it was over


class Take(NamedTuple):
    order: Any
    bin: Any
    units: int
    at: float = 0.0


class Restock(NamedTuple):
    sku: Any
    units: int
    volume: int             # one unit, cu in


def hand_over(name: str, rows: Sequence, values: Values, hours: Hours) -> list:
    """Pass `rows` on, charging the handoff for each and adding its delay."""
    rows = list(rows)
    if rows and values[f'{name}_s'] * values['pace_handoff']:
        hours.charge('handoffs', values, HANDOFFS[name], times=len(rows))
    delay = values[f'{name}_delay_s']
    if not 0.0 <= delay < math.inf:
        raise ValueError(f'{name}: goods cannot arrive before they are sent, or never ({delay!r} s)')
    return [r._replace(at=r.at + delay) for r in rows] if delay else rows
