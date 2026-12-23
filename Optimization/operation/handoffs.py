"""handoffs.py -- what departments pass to one another, and what passing it costs.

Departments never call each other.  Each takes a list from the one before and returns a list for the
one after; `day.Site` carries them across, always in the same order:

    receiving  --landed-->   packing      `Landed`: a pallet off a trailer
    packing    --ready-->    put-away     `Load`: a pallet, or a full cart
    put-away   --shelved-->  stock        `Shelved`: a pack in its bin
    stock      --picked-->   picking      `Take`: units to take from one bin
    stock      --restock-->  receiving    `Restock`: units to buy (an order, not goods: no cost)

EACH HANDOFF CAN COST LABOUR, `<name>_s` seconds for each thing passed (`tasks.HANDOFFS`), charged as
its own line.  All are 0 for now, and a handoff that costs nothing leaves no line.  This is also where
a later effect between two departments attaches, without either of them changing.
"""
from __future__ import annotations

from typing import Any, NamedTuple, Sequence

from Optimization.simconfig.tasks import HANDOFFS, Hours, Values


class Landed(NamedTuple):
    lots: tuple             # ((sku, units), ...) in the order they are taken off


class Load(NamedTuple):
    units: tuple            # packs, the top of the cart first; one pallet by itself


class Shelved(NamedTuple):
    unit: Any
    bin: Any


class Take(NamedTuple):
    order: Any
    bin: Any
    units: int


class Restock(NamedTuple):
    sku: Any
    units: int
    volume: int             # one unit, cu in


def hand_over(name: str, rows: Sequence, values: Values, hours: Hours) -> list:
    """Pass `rows` on, charging the handoff for each."""
    rows = list(rows)
    if rows and values[f'{name}_s'] * values['pace_handoff']:
        hours.charge('handoffs', values, HANDOFFS[name], times=len(rows))
    return rows
