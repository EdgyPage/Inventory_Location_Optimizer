# operation: the whole warehouse, day by day

One site, both channels, every labour second charged from `Optimization/simconfig/tasks.py`. The rules it
follows are [the design principles](../../.scratch/whole-operation/design-principles.md).

| Module | Owns |
|---|---|
| `shelves.py` | bins, what is in them, which are free |
| `day.py` | the order of a day, and what carries into the next |
| `small.py` | a small warehouse cut from a generated catalogue, and the command that compares assignment functions |

What belongs here: the flow of goods and work through a day. What does not: a task's seconds
(`simconfig/tasks.py`), which bin to use (`Warehouse/placement/`), or anything about a sweep, a database or a figure.
