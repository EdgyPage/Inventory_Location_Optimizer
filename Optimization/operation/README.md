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
| `orders.py` | what customers order each day, order by order, and what buying together comes to over a day |
| `receiving.py` | trailers on the road, the yard, the dock's limit |
| `packing.py` | lots given a channel and made into packs, packs into pallets and full carts |
| `putaway.py` | bins chosen for each load, and the putters' day |
| `stock.py` | what is on the shelves and owed; for the site, what to buy, who gets it, and whose shelf fills an order |
| `stocking.py` | which of the items both channels sell fulfillment keeps on its shelves, from estimated times |
| `picking.py` | the pickers' aisles and cart |
| `shelves.py` | bins: free, held, or full; used by stock |
| `small.py` | a small warehouse cut from a generated catalogue, built from a description's inputs |
| `units.py` | the same site without its bins, for what is bought, delivered, packed and missed, and packing's hours |
| `places.py` | which bin a rule gives a pack and how long a load takes, for the labour equation: the naive put, or any rule by asking it |
| `labour.py` | the labour equation: every department's hours on every day, from the inputs, without running the full site |
| `experiment.py` | one complete description of an experiment as a file, and its runs |
| `results.py` | the saved results: a file for each run with its inputs, equations, events and code version; what a report reads |
| `confirm.py` | the formulas against saved runs: the error of each, with intervals that all hold together |
| `compare.py` | strategies against the first one described, on the same orders and period by period: units missed first, then hours, and the price where it is not a plain win |
| `__main__.py` | the commands: `write`, `check` and `run` an experiment; `report`, `trace`, `verify`, `confirm` and `compare` its results |

**The departments work at the same time.** They are worked out one after another only because goods move one way
within a day. Worker counts say when work is done, not what it costs.

**To try a new strategy,** write one function and name it in its table in `strategy.py`. No department changes. The
defaults are the naive operation: the first trailer to arrive, the naive put, and aisle by aisle.

**An item both channels sell** has an order in each. It is bought for the site, gets its channel when it is packed
(fulfillment first), and what fulfillment's shelf cannot fill is picked from the store's the same day, after the store's
own orders. When fulfillment falls to its reorder point, what the store can spare also moves there, a full cart at a time. **Fulfillment stocks only what is worth it there**
(`stocking.py`; settings `stocks` and `ful_space`). It is never given the rest: the store holds the stock of both and fills
all of the orders.

**An experiment is a file.** `python -m Optimization.operation write` puts every input in it, with its unit and
where it came from; the same file, goods and code always give the same runs. `--set name=value` changes an input as the file is
written and marks it declared. A file can also be edited by hand, all but `items` and `shared`, which mean other goods.

**A report reads only saved results.** `run` saves every run before anything is printed. `trace <folder> store picking` shows how a
number came about: the equations, how often each task happened, and every input with its source. Hours can be rebuilt from the
file alone; counts, such as units missed, only by running it again. Keep results folders out of the repo.

**A department never imports another or knows who is next.** Packing asks which channel gets a lot through a
function it is handed, as put-away asks for its bins. To add an effect between two of them, change the handoff.

What belongs here: the flow of goods and work through a day. What does not: a task's seconds
(`simconfig/tasks.py`), which bin to use (`Warehouse/placement/`), or anything about a sweep, a database or a figure.
