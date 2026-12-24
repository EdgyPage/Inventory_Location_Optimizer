# Design principles

One page to work from. The tickets hold the detail and the reasons. Agreed with the user 2026-12-23.

## The problem

When goods arrive, a putter can put them wherever is easiest, or take longer to put them where picking will be
faster. When is the extra put-away time worth it, for which goods, and by how much across the whole operation?

## The principles

1. Keep goods on the shelf first, then use the fewest total labour hours.
2. Measure hours of work, not staffing. A worker count says how much happens in parallel, never what it costs.
3. Build every task time from small designed actions, each written once as an equation. The simulator charges from it.
4. Compare everything with the naive putter: nearest aisle, the quickest free bin there, each aisle finished
   before leaving it.
5. Assignment functions choose bins, weighing the putter's time against the picker's.
6. Departments connect only through handoffs. Each handoff can carry a cost, 0 until it is wanted.
7. Every reported number traces to its equation and inputs. The same inputs always give the same number.
8. Old results do not need to match.

## The optimization

User: "there is some optimization equation here taking shape bewteen item availability, abor hours across departments,
and aligning those hours to an organized unloading, putting, and picking stratefy."

**Choose** a strategy with three parts: which trailer to unload, which bin each load gets, and how picks are worked.
Each part is a function named in `Optimization/operation/strategy.py`. A trailer once begun is emptied before the next.
Each aisle is walked once a day, and the strategy orders the aisles and the picks within one.

**Minimize, in this order:**

    1.  missed units  =  sum over items of  expected units ordered while the shelf cannot supply them
    2.  labour hours  =  sum over departments, over tasks of  (times the task is done) x (seconds each)

**Parallel work links the two.** Worker counts are not in the hours. They decide when each piece of work finishes:

    on the shelf  =  arrival + dock wait + unload + pack + wait for a full cart + move (0 for now) + put-away wait + put
    a department's finish  >=  the larger of  (its hours / its workers)  and  (its longest single piece of work)

A picker's longest piece is the busiest aisle, because one aisle has one picker. Goods on the shelf later can be missed,
so a strategy can cost availability without costing an hour.

**Departments work at the same time, on one clock.** A worker starts a job when they are free and the goods are ready.
Pallets come off the dock evenly through the day (assumed). A bin emptied by today's picks can be used from tomorrow.
Packers side by side fill the same carts, so their number decides which goods share a trip: the one place where a
worker count moves hours, and only a little.

**What a day carries over:** packing not begun today waits for tomorrow, like put-away. Goods can be picked only once they are on the shelf. Put-away not finished today carries into
tomorrow, so the number of putters can change what is missed. Goods shelved today are picked from tomorrow's round.
Picking has no cutoff: the day's picks are all done and the finish time is reported. Every comparison uses the same
worker counts, and the report states them.

**Limits:** the dock's pallets a day; one item to a bin, and only free bins; one picker to an aisle; units in = units
out, per item; neither channel worse than under the best department rule.
