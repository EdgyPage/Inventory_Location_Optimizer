"""clock.py -- workers side by side, on the one clock every department shares.

A day runs from 0 to its length in seconds, for everyone.  A job starts when a worker is free AND the
goods are there, whichever is later, so departments overlap: packers open the morning's pallets while
more come off the dock, and a putter leaves with the first cart that is full.

WORKERS SET WHEN, NEVER HOW MUCH.  A job takes the same seconds whoever does it and however many
work beside them; those seconds are its labour.  Waiting for goods is not labour.  (Packers side by side
do change which goods share a cart, and so which trips there are: see `packing`.  And a move between
channels is only begun before the day ends: see `day`.)
"""
from __future__ import annotations

import heapq


class Crew:
    """One department's workers for one day."""

    def __init__(self, workers: int, until: float = float('inf')):
        if workers < 1:
            raise ValueError(f'a crew needs at least one worker, got {workers!r}')
        self._free_at = [0.0] * workers
        self.until = until
        self.finish = 0.0               # when the last job so far ends; it may be after `until`

    def start(self, ready: float) -> float | None:
        """When the worker free soonest could begin a job that is ready at `ready`, or None if that
        is not before the day's end."""
        at = max(self._free_at[0], ready)
        return at if at < self.until else None

    def book(self, start: float, seconds: float) -> float:
        """Give that worker the job; returns when it ends.  A job begun is finished."""
        end = start + seconds
        heapq.heapreplace(self._free_at, end)
        self.finish = max(self.finish, end)
        return end
