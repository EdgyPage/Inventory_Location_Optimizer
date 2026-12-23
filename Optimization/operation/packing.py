"""packing.py -- goods made into packs, and packs into loads, by one crew for the whole site.

Takes `Landed` pallets, which hold both channels' goods, and returns the `Load`s they complete.  A
pallet is one packer's job, its lots packed in turn; the packer free soonest takes the next as soon as
it lands.  None is begun after the day's end, and what is not begun waits for tomorrow.

A pallet for the shelves is a load at once.  Small packs wait on a cart with others of their channel
and goods type, in the order they are packed, and the cart is a load when the next pack does not fit.
The last pack on is on top.

PACKERS SIDE BY SIDE FILL THE SAME CARTS, each pack as it is done.  So the number of packers decides
which goods share a cart, and through that the trips: the one place where a worker count moves labour
hours.  Packing itself takes the same hours whoever does it.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, NamedTuple, Sequence

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Landed, Load
from Optimization.simconfig.tasks import PACK, Hours, Values
from Warehouse.layout.Storage_Primitive import viable_storage_units


class Goods(NamedTuple):
    """An item as packing knows it."""
    order: Any
    values: Values          # its channel's


class Packing:
    def __init__(self, goods: Mapping[Any, Goods], packers: int):
        if packers < 1:
            raise ValueError('packing needs at least one packer')
        self.goods, self.packers = goods, packers
        self.waiting: list = []                         # `Landed` pallets not begun
        self.carts: dict = defaultdict(list)            # (channel, goods type) -> packs, the last on top

    def open_day(self) -> None:
        """What yesterday left is ready at once."""
        self.waiting = [p._replace(at=0.0) for p in self.waiting]

    def work(self, landed: Sequence[Landed], day_seconds: float, hours: Hours) -> tuple:
        """One day's packing: `([Load, ...] in the order they became ready, when the last pallet was
        done)`."""
        self.waiting += landed
        crew, packed = Crew(self.packers, day_seconds), []
        while self.waiting:
            start = crew.start(self.waiting[0].at)
            if start is None:
                break
            at = start
            for sku, units in self.waiting.pop(0).lots:
                o, values = self.goods[sku]
                each = hours.charge('packing', values, PACK, times=units, a=o.length, b=o.width,
                                    c=o.height, w=o.weight) / units
                for pack in packs_of(o, units):
                    at += each * pack.quantity
                    packed.append((at, len(packed), pack))
            crew.book(start, at - start)
        loads: list = []
        for at, _n, pack in sorted(packed, key=lambda p: p[:2]):
            loads += self.stage([pack], at)
        return loads, crew.finish

    def stage(self, packs: Sequence, at: float = 0.0) -> list:
        """Packs onto carts at `at`, at no charge.  Returns the loads that completes."""
        loads = []
        for unit in packs:
            values = self.goods[unit.order.sku].values
            if unit.unit_category == 'pallet':
                loads.append(Load(values.name, (unit,), at))
                continue
            shc = unit.order.storage_handle_config
            cart = self.carts[values.name, shc.handling, shc.category]
            volume = unit.order.volume() * unit.quantity
            if cart and sum(u.order.volume() * u.quantity for u in cart) + volume > values['cart']:
                loads.append(Load(values.name, tuple(reversed(cart)), at))
                cart.clear()
            cart.append(unit)
        return loads

    def send_part_carts(self) -> list:
        """Every cart as it stands, for filling a building before the first day."""
        loads = [Load(kind[0], tuple(reversed(self.carts[kind]))) for kind in sorted(self.carts)
                 if self.carts[kind]]
        self.carts.clear()
        return loads

    def units(self) -> dict:
        """`{sku: units}` not yet packed, or waiting for a full cart."""
        out: dict = defaultdict(int)
        for pallet in self.waiting:
            for sku, units in pallet.lots:
                out[sku] += units
        for cart in self.carts.values():
            for u in cart:
                out[u.order.sku] += u.quantity
        return out


def packs_of(order, units: int) -> list:
    packs = viable_storage_units(order, units)
    if sum(u.quantity for u in packs) != units:
        raise ValueError(f'item {order.sku}: {units} units do not all fit in packs')
    return packs
