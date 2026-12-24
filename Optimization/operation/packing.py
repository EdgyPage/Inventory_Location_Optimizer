"""packing.py -- goods made into packs, and packs into loads, by one crew for the whole site.

Takes `Landed` pallets, which hold both channels' goods, and returns the `Load`s they complete.  A
pallet is one packer's job, its lots packed in turn; the packer free soonest takes the next as soon as
it lands.  None is begun after the day's end, and what is not begun waits for tomorrow.

A pallet for the shelves is a load at once.  Small packs wait on a cart with others of their channel
and goods type, in the order they are packed, and the cart is a load when the next pack does not fit.
The last pack on is on top.

GOODS BOTH CHANNELS SELL GET THEIR CHANNEL HERE, when a packer begins their pallet: `share`, handed in, says
how many units of each lot go to each, and each part is packed as that channel packs it, the part named
first first.  A pallet not begun has no channel.

PACKERS SIDE BY SIDE FILL THE SAME CARTS, each pack as it is done.  So the number of packers decides
which goods share a cart, and through that the trips.  (The other place where a worker count moves labour
hours is a move between channels, which must begin before the day ends: `day`.)  Packing itself takes the same hours whoever does it.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable, Mapping, NamedTuple, Sequence

from Optimization.operation.clock import Crew
from Optimization.operation.handoffs import Landed, Load
from Optimization.simconfig.tasks import PACK, Hours, Values
from Warehouse.layout.Storage_Primitive import viable_storage_units


class Goods(NamedTuple):
    """An item as one channel packs it."""
    order: Any
    values: Values          # the channel's


class Packing:
    """`goods[sku]` is `{channel: Goods}`, and `share(sku, units)` is `{channel: units}`, asked once for
    every lot when its pallet is begun."""

    def __init__(self, goods: Mapping[Any, Mapping[str, Goods]], packers: int, share: Callable):
        if packers < 1:
            raise ValueError('packing needs at least one packer')
        self.goods, self.packers, self.share = goods, packers, share
        self.waiting: list = []                         # `Landed` pallets not begun
        self.carts: dict = defaultdict(list)            # (channel, goods type) -> packs, the last on top
        self.given: list = []                           # [item, channel, units] packed since the day opened

    def open_day(self) -> None:
        """What yesterday left is ready at once."""
        self.given = []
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
                for channel, n in self._share(sku, units):
                    self.given.append([sku, channel, n])
                    o, values = self.goods[sku][channel]
                    each = hours.charge('packing', values, PACK, times=n, a=o.length, b=o.width,
                                        c=o.height, w=o.weight) / n
                    for pack in packs_of(o, n):
                        at += each * pack.quantity
                        packed.append((at, len(packed), pack, values))
            crew.book(start, at - start)
        loads: list = []
        for at, _n, pack, values in sorted(packed, key=lambda p: p[:2]):
            loads += self.stage([pack], values, at)
        return loads, crew.finish

    def _share(self, sku, units: int) -> list:
        parts = self.share(sku, units)
        if sum(parts.values()) != units or min(parts.values()) < 0 or not set(parts) <= set(self.goods[sku]):
            raise ValueError(f'item {sku}: {units} units cannot be shared out as {parts}')
        return [(channel, n) for channel, n in parts.items() if n]

    def stage(self, packs: Sequence, values: Values, at: float = 0.0) -> list:
        """One channel's packs onto carts at `at`, at no charge.  Returns the loads that completes."""
        return fill_carts(self.carts, packs, values, at)

    def send_part_carts(self) -> list:
        """Every cart as it stands, for filling a building before the first day."""
        loads = [Load(kind[0], tuple(reversed(self.carts[kind]))) for kind in sorted(self.carts)
                 if self.carts[kind]]
        self.carts.clear()
        return loads

    def unpacked(self) -> dict:
        """`{sku: units}` landed and not begun, so in no channel yet."""
        out: dict = defaultdict(int)
        for pallet in self.waiting:
            for sku, units in pallet.lots:
                out[sku] += units
        return out

    def on_carts(self, channel: str) -> dict:
        """`{sku: units}` of one channel packed and waiting for a full cart."""
        out: dict = defaultdict(int)
        for kind, cart in self.carts.items():
            if kind[0] == channel:
                for u in cart:
                    out[u.order.sku] += u.quantity
        return out


def fill_carts(carts: dict, packs: Sequence, values: Values, at: float = 0.0) -> list:
    """`packs` onto `carts`, `{(channel, goods type): packs}`; returns the loads that completes.  A cart is
    full when the next pack does not fit."""
    loads = []
    for unit in packs:
        if unit.unit_category == 'pallet':
            loads.append(Load(values.name, (unit,), at))
            continue
        shc = unit.order.storage_handle_config
        cart = carts[values.name, shc.handling, shc.category]
        volume = unit.order.volume() * unit.quantity
        if cart and sum(u.order.volume() * u.quantity for u in cart) + volume > values['cart']:
            loads.append(Load(values.name, tuple(reversed(cart)), at))
            cart.clear()
        cart.append(unit)
    return loads


def packs_of(order, units: int) -> list:
    packs = viable_storage_units(order, units)
    if sum(u.quantity for u in packs) != units:
        raise ValueError(f'item {order.sku}: {units} units do not all fit in packs')
    return packs
