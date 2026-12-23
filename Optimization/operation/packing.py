"""packing.py -- one channel's goods made into packs, and packs into loads.

Takes lots off the pallets and returns the `Load`s they complete.  A pallet for the shelves is a load
at once.  Small packs wait on a cart with others of their goods type, and the cart is a load when the
next pack does not fit.  The last pack on is on top.

Packing finishes the day it starts: a packer cannot fall behind yet.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Mapping, Sequence

from Optimization.operation.handoffs import Load
from Optimization.simconfig.tasks import PACK, Hours, Values
from Warehouse.layout.Storage_Primitive import viable_storage_units


class Packing:
    def __init__(self, orders: Mapping, values: Values):
        self.orders, self.values = orders, values
        self.carts: dict = defaultdict(list)            # goods type -> packs, the last one on top

    def pack(self, lots: Sequence, hours: Hours) -> list:
        """`lots`: `(sku, units)`.  Returns the loads now ready, in the order they became so."""
        loads: list = []
        for sku, units in lots:
            o = self.orders[sku]
            hours.charge('packing', self.values, PACK, times=units, a=o.length, b=o.width,
                         c=o.height, w=o.weight)
            loads += self.stage(packs_of(o, units))
        return loads

    def stage(self, packs: Sequence) -> list:
        """Packs onto carts, at no charge.  Returns the loads that completes."""
        loads = []
        for unit in packs:
            if unit.unit_category == 'pallet':
                loads.append(Load((unit,)))
                continue
            shc = unit.order.storage_handle_config
            cart = self.carts[shc.handling, shc.category]
            volume = unit.order.volume() * unit.quantity
            if cart and sum(u.order.volume() * u.quantity for u in cart) + volume > self.values['cart']:
                loads.append(Load(tuple(reversed(cart))))
                cart.clear()
            cart.append(unit)
        return loads

    def send_part_carts(self) -> list:
        """Every cart as it stands, for filling a building before the first day."""
        loads = [Load(tuple(reversed(self.carts[kind]))) for kind in sorted(self.carts) if self.carts[kind]]
        self.carts.clear()
        return loads

    def units(self) -> dict:
        """`{sku: units}` waiting for a full cart."""
        out: dict = defaultdict(int)
        for cart in self.carts.values():
            for u in cart:
                out[u.order.sku] += u.quantity
        return out


def packs_of(order, units: int) -> list:
    packs = viable_storage_units(order, units)
    if sum(u.quantity for u in packs) != units:
        raise ValueError(f'item {order.sku}: {units} units do not all fit in packs')
    return packs
