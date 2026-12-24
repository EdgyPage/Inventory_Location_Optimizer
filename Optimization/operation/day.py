"""day.py -- the order of a day, and nothing else.

`Site` carries each department's list to the next, always in this order:

    1  yesterday's put-aways become pickable; goods still without a bin are tried again
    2  receiving   trailers due today arrive; pallets are unloaded up to the dock's limit
    3  packing     each pallet's goods given a channel and packed; pallets and full carts become loads
    4  put-away    each load's bins chosen and held
    5  stock       the day's orders and debts met from what was on the shelf when the day began;
                   what fulfillment's shelf cannot fill comes from the store's
    6  picking     what stock gave them, aisle by aisle
    7  moves       full carts of what the store can spare, off its shelves and on to fulfillment's put-away
    8  put-away    loads put away in the order they are ready, until the day ends
    9  stock       what to buy; receiving sends it

THE DEPARTMENTS WORK AT THE SAME TIME, on one clock (`clock`).  The order above is only the order this
code works them out in, which is possible because no department's day depends on one worked out after it:
each row handed over says when it is ready, and the next department starts on it then or when a worker is free.
Nothing a picker does today waits on today's goods, since those are picked from tomorrow; and no
putter waits for a bin that a picker empties today, since that too can be used from tomorrow.

A department sees only what it is handed.  Every second of work goes to one `tasks.Hours`; the number
of workers says when it is done, and so what is done today, never what it costs.  The day ends by
counting every item's units across the departments against what was ever bought.

THREE CHOICES ARE THE STRATEGY'S (`strategy`): which trailer, which bins, how picks are worked.  Each is
a function handed in here.

AN ITEM BOTH CHANNELS SELL is one item with an order in each channel, which says how that channel packs,
stores and picks it.  It is bought for the site and gets its channel when it is packed (`stock`).

A MOVE IS A CART.  When the store's pickers have done the day's orders, one of them loads an empty put-away
cart, of fulfillment's size, with what fulfillment is to get, and hands it over as packing does: its bins
are chosen, and fulfillment's putters take it in its turn.  What they shelve today is picked from tomorrow;
a cart they do not reach before the day's end waits like any other load, and its goods with it.  Only a
full cart is loaded, so goods still short of one stay on the store's shelf, where they can be picked; so do
goods there is no bin for, and then the cart leaves with less.  No cart is begun after the day's end, so
here worker counts can change what is moved.  ASSUMED: one picker loads one cart after another; the cart is
packed in the order goods are wanted; its bins are chosen after those of all the day's packed loads; and
carrying it over is the `ready` handoff, which costs nothing yet.  Both halves are on the line `moves`, each
in its own channel.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Sequence

from Optimization.operation.handoffs import Shelved, hand_over
from Optimization.operation.packing import Goods, Packing, fill_carts, packs_of
from Optimization.operation.picking import Picking
from Optimization.operation.putaway import PutAway, Queued
from Optimization.operation.receiving import Receiving
from Optimization.operation.shelves import Shelves
from Optimization.operation.stock import FIRST, SiteStock, Stock
from Optimization.operation.strategy import aisle_by_aisle, first_to_arrive
from Optimization.simconfig.models.load import Prices
from Optimization.simconfig.tasks import Hours


class Channel:
    """One channel's own departments: put-away, stock and picking.  `choose(units, channel)` is its
    assignment function, `plan(takes, values)` how its picks are worked."""

    def __init__(self, name: str, orders: dict, levels: dict, shelves: Shelves, prices: Prices,
                 choose: Callable, putters: int, pickers: int, plan: Callable = aisle_by_aisle):
        self.name, self.orders, self.shelves, self.prices = name, orders, shelves, prices
        self.values = prices.values
        self.put_away = PutAway(lambda units: choose(units, self), shelves.held, self.values, putters)
        self.stock = Stock(orders, levels, shelves)
        self.picking = Picking(plan, self.values, float(shelves.aisles[0].aisle_width) if shelves.aisles else 0.0, pickers)

    def units(self) -> dict:
        """`{sku: units}` past packing: with no bin yet, on their way to one, or in one."""
        out: dict = defaultdict(int)
        for part in (self.put_away.units(), self.shelves.units()):
            for sku, n in part.items():
                out[sku] += n
        return out


@dataclass
class Day:
    """What one day came to.  Counts are units unless they say otherwise."""
    ordered: dict = field(default_factory=dict)
    missed: dict = field(default_factory=dict)              # short on the day first ordered
    picked: dict = field(default_factory=dict)              # by the channel whose shelf it came from
    #: Units of fulfillment's orders picked from the store's shelves; counted in the store's `picked`.
    from_store: int = 0
    moved: int = 0                                          # units carried from the store's shelves to fulfillment's
    picked_from_opening: dict = field(default_factory=dict)
    can_pick: dict = field(default_factory=dict)            # on the shelves when the day's picking begins
    on_carts: dict = field(default_factory=dict)            # packed, and waiting for a full cart when the day ends
    bought: list = field(default_factory=list)              # [item, units]
    given: list = field(default_factory=list)               # [item, channel, units], a part of a lot as it is packed
    loads_put: dict = field(default_factory=dict)
    loads_left: dict = field(default_factory=dict)
    aisles_picked: dict = field(default_factory=dict)
    busiest_aisle_s: dict = field(default_factory=dict)
    free_share: dict = field(default_factory=dict)
    no_bin: dict = field(default_factory=dict)              # packs
    #: When each department's last job of the day was done, seconds from its start.
    finish_s: dict = field(default_factory=dict)
    pallets_unloaded: int = 0
    pallets_in_yard: int = 0
    pallets_unpacked: int = 0                               # landed, and not begun today
    hours: Hours = field(default_factory=Hours)


class Site:
    """Receiving and packing serve the whole site; the other departments belong to a channel.
    `next_trailer(yard, landed, site)` is which trailer to empty next."""

    def __init__(self, channels: Sequence[Channel], receiving: Receiving, *, packers: int,
                 day_seconds: float, next_trailer: Callable = first_to_arrive, store_keeps: str = 'level'):
        self.channels, self.receiving, self.day_seconds = list(channels), receiving, day_seconds
        self.next_trailer = next_trailer
        if len({c.name for c in self.channels}) < len(self.channels):
            raise ValueError('every channel needs its own name')
        self.stock = SiteStock({c.name: c.stock for c in self.channels}, store_keeps)
        goods: dict = defaultdict(dict)
        for c in self.channels:
            for sku, o in c.orders.items():
                goods[sku][c.name] = Goods(o, c.values)
        self.packing = Packing(goods, packers, self.stock.share)
        #: What a pallet costs to pass on belongs to no channel, so both must say the same.
        for name in ('landed_s', 'landed_delay_s'):
            if len({c.values[name] for c in self.channels}) > 1:
                raise ValueError(f'{name} is for the whole site: give every channel the same')
        self.values = replace(self.channels[0].values, name='site')
        self.day = 0

    def stock_up(self, rng, choose: Callable | None = None) -> None:
        """Fill the shelves to every item's level, in a random order and at no charge, through
        `choose` (by default each channel's own assignment function)."""
        for c in self.channels:
            daily = c.put_away.choose
            if choose is not None:
                c.put_away.choose = lambda units, c=c: choose(units, c)
            packs = [u for sku, (_at, up_to) in sorted(c.stock.levels.items())
                     for u in packs_of(c.orders[sku], up_to)]
            rng.shuffle(packs)
            for u in packs:
                self.stock.open_with(c.name, u.order.sku, u.quantity)
                c.put_away.assign(self.packing.stage([u], c.values))
            c.put_away.assign(self.packing.send_part_carts())
            if c.put_away.no_bin:
                raise ValueError(f'{c.name}: the warehouse cannot hold its own opening stock')
            c.stock.receive([Shelved(p.unit, p.bin) for q in c.put_away.queue for p in q.puts],
                            opening=True)
            c.put_away.queue, c.put_away.choose = [], daily

    def run_day(self, demand: dict) -> Day:
        """`demand[channel name] = {sku: units}`, the day's order lines."""
        self.day += 1
        out = Day()
        hours, until = out.hours, self.day_seconds
        self.packing.open_day()
        for c in self.channels:
            c.stock.open_day()
            c.put_away.open_day()
            out.can_pick[c.name] = c.shelves.can_pick()

        landed = self.receiving.unload(self.day, until, lambda yard, off: self.next_trailer(yard, off, self))
        landed = hand_over('landed', landed, self.values, hours)
        out.pallets_unloaded, out.pallets_in_yard = len(landed), self.receiving.pallets_in_yard

        loads, out.finish_s['packing'] = self.packing.work(landed, until, hours)
        out.pallets_unpacked = len(self.packing.waiting)

        for c in self.channels:
            c.put_away.assign(hand_over('ready', [x for x in loads if x.channel == c.name], c.values, hours))

        serving, out.from_store = self.stock.serve(demand)
        for c in self.channels:
            served = serving[c.name]
            picked = c.picking.work(hand_over('picked', served.takes, c.values, hours), hours)
            out.ordered[c.name], out.missed[c.name] = served.ordered, served.missed
            out.picked[c.name] = sum(t.units for t in served.takes)
            out.picked_from_opening[c.name] = served.from_opening
            (out.aisles_picked[c.name], out.busiest_aisle_s[c.name],
             out.finish_s[f'{c.name} picking']) = picked

        self._move(out)
        for c in self.channels:
            shelved, out.loads_put[c.name], out.finish_s[f'{c.name} put-away'] = c.put_away.work(until, hours)
            c.stock.receive(hand_over('shelved', shelved, c.values, hours))
            out.loads_left[c.name] = len(c.put_away.queue)
            out.free_share[c.name] = c.shelves.n_free / c.shelves.n_bins if c.shelves.n_bins else 0.0
            out.no_bin[c.name] = sum(len(load.units) for load in c.put_away.no_bin)

            out.on_carts[c.name] = sum(self.packing.on_carts(c.name).values())
        out.given = self.packing.given

        bought = self.stock.reorder()
        out.bought = [[row.sku, row.units] for row in bought]
        self.receiving.send(bought, self.day)
        self._check_balance()
        return out

    def _move(self, out: Day) -> None:
        """Carts from the store's shelves to fulfillment's, begun once the store's orders are picked."""
        wanted = self.stock.to_move()
        if not wanted:
            return
        channel = {c.name: c for c in self.channels}
        to = channel[FIRST]
        (store,) = {self.stock.sellers[sku][1] for sku, _n in wanted}
        at = out.finish_s[f'{store} picking']
        packs = [p for sku, n in wanted for p in packs_of(to.orders[sku], n)]
        for load in fill_carts(defaultdict(list), packs, to.values):
            if at >= self.day_seconds:
                break
            puts, _no_bin = to.put_away.place(load)
            if not puts:
                continue
            units: Counter = Counter()
            for p in puts:
                units[p.unit.order.sku] += p.unit.quantity
            at = out.finish_s['moves'] = channel[store].picking.load(self.stock.move(units), at, out.hours)
            (ready,) = hand_over('ready', [load._replace(at=at)], to.values, out.hours)
            to.put_away.queue.append(Queued(ready.at, puts, 'moves'))
            out.moved += sum(units.values())

    def _check_balance(self) -> None:
        """Every unit ever bought is on a trailer, unpacked, in a channel's hands, or sold; and every unit
        given to a channel is on its carts, in its hands, or sold."""
        unpacked, landed = self.receiving.units(), self.packing.unpacked()
        for c in self.channels:
            here, carts = c.units(), self.packing.on_carts(c.name)
            for sku in c.orders:
                held, given = carts.get(sku, 0) + here.get(sku, 0) + c.stock.sold[sku], c.stock.given[sku]
                if held != given:
                    raise AssertionError(f'day {self.day}, {c.name} item {sku}: given {given} units, '
                                         f'{held} accounted for')
        for sku in self.stock.sellers:
            held = unpacked.get(sku, 0) + landed.get(sku, 0)
            if held != self.stock.coming(sku):
                raise AssertionError(f'day {self.day}, item {sku}: {self.stock.coming(sku)} units bought and not '
                                     f'packed, {held} accounted for')
