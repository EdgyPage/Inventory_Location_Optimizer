"""labour.py -- the hours of every department on every day, from the inputs: the labour equation.

    hours of day t  =  sum over tasks of  (times it is done on day t)  x  (seconds each)

`units` says what is packed, put away and picked on each day, pack by pack; `places` says which bin the strategy's rule gives a pack.  The
seconds are `simconfig.tasks`.  So for a day's stops in one aisle, nearest bay first and each bay from its end nearer to the platform,

    walked, one way   =  the length of the aisle, a pallet put away there too
    walked, two ways  =  to the farthest stop
    lifted            =  from the floor to the first stop, between stops, and down again on a one-way aisle

and, if the walk between aisles is charged (`between_aisles`), from the first aisle of the day to the last.  Carts are changed as `models.pick.CART_CHANGES` says, a pick larger than the cart counting as one that fills it (where most picks are near the
size of the cart the count is too high, up to double), and what is
handed over is charged for each thing passed.  Unloading is not modelled and moves between channels are not covered.  Orders are drawn, the same for
one seed; nothing here is learnt from a run.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Mapping, Sequence

from Optimization.operation import units
from Optimization.operation.small import prepare
from Optimization.operation.strategy import Strategy
from Optimization.simconfig.models.pick import cart_changes, swap_inches
from Optimization.simconfig.models.put import between_events
from Optimization.simconfig.tasks import HANDOFFS, PICK, SWAP, WAY_OUT, Hours, Values


def picking_seconds(values: Values, items: Mapping, stops: Sequence, length: float) -> tuple:
    """`(seconds of picking, seconds of changing carts, aisles opened)` for a day's `(aisle, x, y, item, units)`."""
    seconds = volume = squares = climbs = 0.0
    inch, up = (values.seconds(WAY_OUT, walked=float(w), lifted=float(1 - w)) for w in (1, 0))
    aisles: dict = defaultdict(list)
    for aisle, x, y, sku, n in stops:
        aisles[aisle].append((x, y))
        o, v = items[sku], min(items[sku].volume() * n, values['cart'])
        seconds += values.seconds(PICK, walked=0.0, lifted=0.0, y=y, q=n, w=o.weight, vol=o.volume())
        volume, squares, climbs = volume + v, squares + v * v, climbs + v * y
    for row in aisles.values():
        bays: dict = defaultdict(list)
        for x, y in row:
            bays[x].append(y)
        stands = lifted = 0.0
        for x in sorted(bays):
            low, high = min(bays[x]), max(bays[x])
            up_first = abs(stands - low) <= abs(stands - high)
            lifted += abs(stands - (low if up_first else high)) + high - low
            stands = high if up_first else low
        seconds += (values.lane or max(bays)) * inch + (lifted + (stands if values.lane else 0.0)) * up
    c = cart_changes(volume, squares, climbs, values['cart'])
    return seconds, c['changes'] * values.seconds(SWAP, walked=swap_inches(values, length), lifted=c['lifted']), len(aisles)


def labour(cut: dict, strategy: Strategy, s: dict, values: dict | None = None) -> list:
    """`[{'hours': {(department, channel): hours}, 'aisles': {channel: opened}, 'missed': {channel: units}}]`, a day each."""
    p = prepare(cut, s, values)
    held = units.limits(p, strategy, s)
    site, out = units.Units(p, strategy, s, held), []
    for demand in p.script:
        day = site.run_day(demand)
        hours: dict = defaultdict(float)
        for dept, channel, _action, h in day['hours']:
            hours[dept, channel] += h
        passed, opened = Hours(), {}
        for w in site.put:
            hours['put-away', w.channel] += site.seconds(w) / 3600.0
            passed.charge('handoffs', p.times[w.channel], HANDOFFS['shelved'], times=len(w.units))
        for name, shelf in site.shelves.items():
            stops = [((kind, aisle), *p.plan.aisle(kind)[0][n], sku, units_) for (kind, aisle, n), sku, units_ in shelf.stops]
            length = p.plan.aisle(stops[0][0][0])[1] if stops else 0.0
            pick, swap, opened[name] = picking_seconds(p.times[name], p.items[name], stops, length)
            row = sorted({site.places.number(name, kind, aisle) for (kind, aisle), *_ in stops})
            pick += sum(p.times[name].seconds(task, **event) for task, event in between_events(row, p.times[name]))
            hours['picking', name], hours['cart swaps', name] = pick / 3600.0, swap / 3600.0
            passed.charge('handoffs', p.times[name], HANDOFFS['picked'], times=len(shelf.stops))
        for (dept, name), h in passed.by('dept', 'channel').items():
            if h:
                hours[dept, name] += h
        out.append({'hours': dict(hours), 'aisles': opened, 'missed': day['missed']})
    return out
