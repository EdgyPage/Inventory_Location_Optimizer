"""day.py -- one site run day by day.

THE ORDER OF A DAY, fixed, each step seeing only what the ones before it left:

    1  yesterday's put-aways become pickable; trailers due today join the yard
    2  unload: first trailer in first, each emptied last in first out, up to the dock's pallets a day
    3  pack each pallet's goods.  A pallet for the shelves is a load at once; small goods wait until a
       cart of their type is full
    4  a load that is ready has its bins chosen and held (the assignment function), then joins the
       put-away queue in that order
    5  put away: the putter free soonest takes the next load; none is started after the day's end, and
       what is not started waits for tomorrow
    6  pick the day's orders and what is owed, from what was on the shelf when the day began; what is
       short is owed
    7  reorder every item whose stock, orders and debts together have fallen to its reorder point

Every second is charged to one `tasks.Hours` when the work is done.  Nothing here is a cost: the
number of putters says only what gets done today.  Unloading is not modelled and has no hours.

NOT HERE YET: items both channels sell (each item belongs to one channel), so no channel choice at
packing and no moves between channels; a packer who can fall behind; a picker's finish time beyond
the busiest aisle.
"""
from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Sequence

from Inbound.trailer import Trailer, Trailer53
from Optimization.operation.shelves import Shelves
from Optimization.simconfig.models.load import Prices
from Optimization.simconfig.models.put import stops_of, trip_events
from Optimization.simconfig.tasks import PACK, PICK, PUT_PALLET, SWAP, WAY_OUT, Hours
from Warehouse.kernel.cost_model import cart_step
from Warehouse.layout.Storage_Primitive import viable_storage_units
from Warehouse.picking.Workload_Builder import _plan_aisle_path

#: Aisles that share one cart exchange point, and the feet between neighbouring aisles.  Assumed, as
#: settled in the cart-swap ticket.
SWAP_GROUP = 10
AISLE_SPACING_FT = {'store': 15.0, 'fulfillment': 8.0}


@dataclass
class Channel:
    """One channel's goods and work.  `choose(load, channel)` returns the load's `Put`s."""
    name: str
    orders: dict                    # sku -> Order
    levels: dict                    # sku -> (reorder at, order up to), units
    shelves: Shelves
    prices: Prices
    choose: Callable
    putters: int

    def __post_init__(self):
        if self.putters < 1:
            raise ValueError(f'{self.name}: needs at least one putter')
        self.values = self.prices.values
        self.carts: dict = defaultdict(list)    # goods type -> packs waiting for a full cart
        self.no_bin: list = []                  # loads (or parts of one) with no bin to go to
        self.queue: list = []                   # loads whose bins are held: lists of `Put`s
        self.owed: dict = defaultdict(int)
        self.opening: set = set()               # bins still holding what `stock_up` put there
        spacing, lane = AISLE_SPACING_FT[self.name], self.values.lane / 12.0
        point = SWAP_GROUP * spacing / 2.0
        length = self.shelves.aisles[0].aisle_width / 12.0 if self.shelves.aisles else 0.0
        #: Inches walked to change a cart: nobody turns back in a one-way aisle.
        self.swap_inches = 12.0 * (2 * lane + point + spacing ** 2 / point if lane else length + point)
        self._cart_left = self.values['cart']

    def waiting(self) -> dict:
        """`{sku: units}` packed but with no bin held."""
        out: dict = defaultdict(int)
        for load in (*self.carts.values(), *self.no_bin):
            for u in load:
                out[u.order.sku] += u.quantity
        return out


@dataclass
class Day:
    """What one day came to.  Counts are units unless they say otherwise."""
    ordered: dict = field(default_factory=lambda: defaultdict(int))
    missed: dict = field(default_factory=lambda: defaultdict(int))      # short on the day first ordered
    picked: dict = field(default_factory=lambda: defaultdict(int))
    picked_from_opening: dict = field(default_factory=lambda: defaultdict(int))
    loads_put: dict = field(default_factory=lambda: defaultdict(int))
    loads_left: dict = field(default_factory=dict)
    aisles_picked: dict = field(default_factory=lambda: defaultdict(int))
    busiest_aisle_s: dict = field(default_factory=lambda: defaultdict(float))
    free_share: dict = field(default_factory=dict)
    pallets_unloaded: int = 0
    pallets_in_yard: int = 0
    no_bin: dict = field(default_factory=dict)          # packs
    hours: Hours = field(default_factory=Hours)


class Site:
    """`lead_days(n)` is the transit of the n-th trailer sent, at least one day."""

    def __init__(self, channels: Sequence[Channel], *, dock_pallets: float, day_seconds: float,
                 lead_days: Callable[[int], int]):
        self.channels = list(channels)
        self.by_sku = {sku: c for c in self.channels for sku in c.orders}
        if len(self.by_sku) < sum(len(c.orders) for c in self.channels):
            raise ValueError('an item belongs to one channel')
        self.dock_pallets, self.day_seconds, self.lead_days = dock_pallets, day_seconds, lead_days
        self.road: list = []                            # (day due, number, trailer)
        self.yard: list = []
        self.on_order: dict = defaultdict(int)          # units ordered and not yet packed
        self.day = 0
        self._sent = 0
        self._dock_left = 0.0
        self.bought: dict = defaultdict(int)            # every unit ever, for the balance
        self.sold: dict = defaultdict(int)

    # ── the start ────────────────────────────────────────────────────────────────────────────

    def stock_up(self, rng, choose: Callable | None = None) -> None:
        """Fill the shelves to every item's level, in a random order and at no charge, through
        `choose` (by default each channel's own assignment function)."""
        for c in self.channels:
            daily, c.choose = c.choose, choose or c.choose
            packs = [u for sku, (_at, up_to) in sorted(c.levels.items())
                     for u in viable_storage_units(c.orders[sku], up_to)]
            rng.shuffle(packs)
            for u in packs:
                self.bought[u.order.sku] += u.quantity
                self._ready(c, u)
            for kind in sorted(c.carts):
                self._choose(c, c.carts.pop(kind)[::-1])
            for puts in c.queue:
                for p in puts:
                    c.shelves.put_away(p.unit, p.bin)
                    c.opening.add(p.bin.location)
            c.queue, c.choose = [], daily
            if c.no_bin:
                raise ValueError(f'{c.name}: the warehouse cannot hold its own opening stock')

    # ── the day ──────────────────────────────────────────────────────────────────────────────

    def run_day(self, demand: dict) -> Day:
        """`demand[channel name] = {sku: units}`, the day's order lines."""
        self.day += 1
        out = Day()
        for c in self.channels:
            c.shelves.open_day()
            self._retry(c)                          # goods still without a bin come before new ones
        self._unload(out)
        for c in self.channels:
            self._put_away(c, out)
        for c in self.channels:
            self._pick(c, demand.get(c.name, {}), out)
            out.free_share[c.name] = c.shelves.n_free / c.shelves.n_bins
            out.no_bin[c.name] = sum(len(load) for load in c.no_bin)
        self._reorder()
        self._check_balance()
        return out

    def _unload(self, out: Day) -> None:
        due = sorted((t for t in self.road if t[0] <= self.day), key=lambda t: t[:2])
        self.road = [t for t in self.road if t[0] > self.day]
        self.yard += [t[2] for t in due]
        # Part of a pallet's time carries into the next day; whole pallets nobody needed are lost.
        self._dock_left = (self._dock_left if self._dock_left < 1.0 else 0.0) + self.dock_pallets
        while self.yard and self._dock_left >= 1.0:
            trailer = self.yard[0]
            pallet = trailer.pallets.pop()                                  # last in, first out
            if not trailer.pallets:
                self.yard.pop(0)
            self._dock_left -= 1.0
            out.pallets_unloaded += 1
            for sku, units, _volume in pallet.lots:
                self._pack(self.by_sku[sku], sku, units, out)
        out.pallets_in_yard = sum(len(t.pallets) for t in self.yard)

    def _pack(self, c: Channel, sku, units: int, out: Day) -> None:
        o = c.orders[sku]
        out.hours.charge('packing', c.values, PACK, times=units, a=o.length, b=o.width, c=o.height,
                         w=o.weight)
        self.on_order[sku] -= units
        packs = viable_storage_units(o, units)
        if sum(u.quantity for u in packs) != units:
            raise ValueError(f'item {sku}: {units} units do not all fit in packs')
        for u in packs:
            self._ready(c, u)

    def _ready(self, c: Channel, unit) -> None:
        """A pallet is a load at once; a small pack may complete the cart of its type."""
        if unit.unit_category == 'pallet':
            self._choose(c, [unit])
            return
        shc = unit.order.storage_handle_config
        cart = c.carts[shc.handling, shc.category]
        volume = unit.order.volume() * unit.quantity
        if cart and sum(u.order.volume() * u.quantity for u in cart) + volume > c.values['cart']:
            self._choose(c, cart[::-1])                                     # last on, on top
            cart.clear()
        cart.append(unit)

    def _choose(self, c: Channel, load: list) -> None:
        puts = c.choose(load, c)
        placed = [p for p in puts if p.bin is not None]
        if placed:
            c.queue.append(placed)
        left = [p.unit for p in puts if p.bin is None]
        if left:
            c.no_bin.append(left)

    def _retry(self, c: Channel) -> None:
        loads, c.no_bin = c.no_bin, []
        for load in loads:
            self._choose(c, load)

    def _put_away(self, c: Channel, out: Day) -> None:
        free_at = [0.0] * c.putters
        while c.queue and free_at[0] < self.day_seconds:
            puts = c.queue.pop(0)
            seconds = 0.0
            if puts[0].unit.unit_category == 'pallet':
                b = puts[0].bin
                events = [(PUT_PALLET, dict(walked=b.x_phys, lifted=b.y_phys, y=b.y_phys))]
            else:
                events = trip_events(stops_of(puts), c.values)
            for task, event in events:
                seconds += out.hours.charge('put-away', c.values, task, **event)
            heapq.heapreplace(free_at, free_at[0] + seconds)
            for p in puts:
                c.shelves.put_away(p.unit, p.bin)
            out.loads_put[c.name] += 1
        out.loads_left[c.name] = len(c.queue)

    def _pick(self, c: Channel, lines: dict, out: Day) -> None:
        by_aisle: dict = defaultdict(dict)
        for sku in sorted({*lines, *(s for s, n in c.owed.items() if n)}):
            new = lines.get(sku, 0)
            asked = new + c.owed[sku]
            taken, short = c.shelves.take(sku, asked)
            out.ordered[c.name] += new
            out.missed[c.name] += min(new, short)                           # debts are filled first
            c.owed[sku] = short
            self.sold[sku] += asked - short
            for b, n in taken:
                by_aisle[b.location[0]][b.location] = b, n
        charge, lane = out.hours.charge, c.values.lane
        for aisle in sorted(by_aisle):
            rows, x, y, spent = by_aisle[aisle], 0.0, 0.0, 0.0
            for b in _plan_aisle_path([b for b, _n in rows.values()]):
                n, o = rows[b.location][1], b.storage.order
                spent += charge('picking', c.values, PICK, walked=abs(b.x_phys - x),
                                lifted=abs(b.y_phys - y), y=b.y_phys, q=n, w=o.weight, vol=o.volume())
                x, y = b.x_phys, b.y_phys
                swapped, c._cart_left = cart_step(o.volume() * n, c._cart_left, c.values['cart'])
                if swapped:
                    spent += charge('cart swaps', c.values, SWAP, walked=c.swap_inches, lifted=2.0 * y)
                c.shelves.pick(b, n)
                if b.location in c.opening:
                    out.picked_from_opening[c.name] += n
                    if b.storage is None:
                        c.opening.discard(b.location)
                out.picked[c.name] += n
            if lane:
                spent += charge('picking', c.values, WAY_OUT, walked=lane - x, lifted=y)
            out.aisles_picked[c.name] += 1
            out.busiest_aisle_s[c.name] = max(out.busiest_aisle_s[c.name], spent)

    def _reorder(self) -> None:
        trailer = None
        for c in self.channels:
            here, waiting = c.shelves.units(), c.waiting()
            for sku, (at, up_to) in sorted(c.levels.items()):
                position = here[sku] + waiting[sku] + self.on_order[sku] - c.owed[sku]
                if position > at:
                    continue
                units = left = up_to - position
                self.on_order[sku] += units
                self.bought[sku] += units
                while left:
                    if trailer is None:
                        trailer = self._send()
                    loaded = trailer.load(sku, left, c.orders[sku].volume())
                    left -= loaded
                    if left:
                        trailer = None

    def _send(self) -> Trailer:
        trailer = Trailer(Trailer53, self._sent)
        lead = self.lead_days(self._sent)
        if lead < 1:
            raise ValueError(f'a trailer needs at least a day, got {lead!r}')
        self.road.append((self.day + lead, self._sent, trailer))
        self._sent += 1
        return trailer

    def _check_balance(self) -> None:
        """Every unit ever bought is on the way, waiting, on a shelf or sold."""
        for c in self.channels:
            here, waiting = c.shelves.units(), c.waiting()
            for sku in c.orders:
                held = here[sku] + waiting[sku] + self.on_order[sku] + self.sold[sku]
                if held != self.bought[sku]:
                    raise AssertionError(f'day {self.day}, item {sku}: {self.bought[sku]} units bought, '
                                         f'{held} accounted for')

