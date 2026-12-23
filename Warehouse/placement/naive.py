"""naive.py -- the naive put: goods go wherever is easiest for the putter.

The starting point every other assignment function is measured against.  The putter walks into the
nearest aisle with a free bin for the goods and uses the bin that is QUICKEST to put into from where
they stand.  Nothing about sales, or about what picking will cost, is looked at.

This is NOT the `fifo` rule, which draws a free bin at random.  It is nearest to `tmin`, which also
wants the shortest walk and lift; `tmin` judges every bin from the aisle mouth and may use a new aisle
for each pack, where the naive putter stays in the aisle and moves on from the last bin.

A LOAD is one pallet, or one full cart of small goods with the top of the cart first; its bins are
chosen together and held.  Every aisle holds one bin size, so a cart of mixed sizes cannot be emptied
in one aisle, and there are two ways to work it:

    'aisle'   THE NAIVE PUT: everything on the cart that fits ahead in this aisle before leaving.  A pack
              that was not on top had to be found, and is marked `needed` so that digging is charged
              for it.  That costs seconds, where walking another aisle costs minutes.
    'top'     strictly off the top.  Nothing is searched for, and the putter leaves for another aisle
              whenever the next pack needs a different size.  Kept for comparison.

"Nearest" is by aisle number.  A larger bin is used only when every smaller size that fits is full,
which is the warehouse's own rule.  A one-way aisle is not walked
backwards: a bin behind the putter means coming round again.
"""
from __future__ import annotations

from typing import Any, Callable, NamedTuple, Sequence

WAYS = ('aisle', 'top')


class Put(NamedTuple):
    unit: Any
    bin: Any                # None when nothing free fits
    needed: bool = False    # True = dug out from under other goods


#: `reach(unit, bin, x, y)` -> the putter's seconds to go from `(x, y)` inches in the bin's aisle and
#: put the unit there.  Supplied by the caller, because this package may not import the task times.
Reach = Callable[[Any, Any, float, float], float]

#: `free(unit)` -> its free bins, one list for each size that fits, smallest size first.
Free = Callable[[Any], Sequence[Sequence]]


def with_room(sizes: Sequence[Sequence]) -> Sequence:
    """The smallest size that has a free bin, or nothing."""
    return next((bins for bins in sizes if bins), ())


def naive_put(load: Sequence, free: Free, hold: Callable[[Any, Any], None],
              reach: Reach, *, way: str = 'aisle', one_way: bool = False) -> list:
    """The `Put`s of one load, in the order they are made.

    `hold(unit, bin)` takes a bin, after which `free` must no longer offer it.  Units with nowhere to go come last, with no bin.  Equal bins go
    to the nearest bay, then the lowest shelf.
    """
    if way not in WAYS:
        raise ValueError(f'way must be one of {WAYS}, got {way!r}')
    cart, puts, homeless = list(load), [], []
    aisle, x, y = None, 0.0, 0.0

    def quickest(unit, bins, x, y):
        return min(bins, key=lambda b: (reach(unit, b, x, y), b.location), default=None)

    def here(unit):
        return quickest(unit, [b for b in with_room(free(unit)) if b.location[0] == aisle
                               and (not one_way or b.x_phys >= x)], x, y)

    def next_aisle(unit):
        bins = with_room(free(unit))
        nearest = min((b.location[0] for b in bins), default=None)
        return quickest(unit, [b for b in bins if b.location[0] == nearest], 0.0, 0.0)

    while cart:
        at, bin_ = 0, None
        if aisle is not None:
            for at in range(len(cart) if way == 'aisle' else 1):
                bin_ = here(cart[at])
                if bin_ is not None:
                    break
        if bin_ is None:                                    # nothing more to do in this aisle
            at, bin_ = 0, next_aisle(cart[0])
        unit = cart.pop(at)
        if bin_ is None:
            homeless.append(Put(unit, None))
            continue
        hold(unit, bin_)
        puts.append(Put(unit, bin_, needed=at > 0))
        aisle, x, y = bin_.location[0], bin_.x_phys, bin_.y_phys
    return puts + homeless
