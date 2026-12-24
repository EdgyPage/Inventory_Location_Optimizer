# operation: the whole warehouse, day by day

One site, both channels, every labour second charged from `Optimization/simconfig/tasks.py`. The rules it
follows are [the design principles](../../.scratch/whole-operation/design-principles.md).

```
receiving --landed--> packing --ready--> put-away --shelved--> stock --picked--> picking
    ^                                                            |
    +--------------------------- restock ------------------------+
```

| Module | Owns |
|---|---|
| `day.py` | the order of a day: it carries each list to the next department, and checks that no unit is lost |
| `clock.py` | workers side by side: a job starts when a worker is free and the goods are ready |
| `handoffs.py` | the lists themselves, the time each row is ready, and what passing one costs in labour and in time (0 for now) |
| `strategy.py` | the three choices: which trailer, which bins, how picks are worked, and every named way of making each |
| `receiving.py` | trailers on the road, the yard, the dock's limit |
| `packing.py` | lots into packs, packs into pallets and full carts |
| `putaway.py` | bins chosen for each load, and the putters' day |
| `stock.py` | what is on the shelves, owed, and to be bought |
| `picking.py` | the pickers' aisles and cart |
| `shelves.py` | bins: free, held, or full; used by stock |
| `small.py` | a small warehouse cut from a generated catalogue, and the command that runs it |

**The departments work at the same time.** They are worked out one after another only because goods move one way
within a day. Worker counts say when work is done, not what it costs.

**To try a new strategy,** write one function and name it in its table in `strategy.py`. No department changes. The
defaults are the naive operation: the first trailer to arrive, the naive put, and aisle by aisle.

**A department never calls or imports another.** To add an effect between two of them, change the handoff.

What belongs here: the flow of goods and work through a day. What does not: a task's seconds
(`simconfig/tasks.py`), which bin to use (`Warehouse/placement/`), or anything about a sweep, a database or a figure.
