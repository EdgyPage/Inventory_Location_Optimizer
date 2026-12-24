"""models -- the composed closed-form models, one module per question.

Each module builds `Warehouse.kernel.closed_form.Model`s out of the kernel's expression tree and
the existing closed forms beside it (`coverage`, `staffing`, `expected_travel`, `fragmentation`),
which enter through `Call` nodes rather than being re-implemented.  Every equation that models a
simulator or record function is registered with a `Mirror` and held equal to it by
`Tests/unit/test_closed_form.py`.

  levels     where a SKU's equilibrium units come from (the declaration)
  reorders   when a reorder fires, how often, and what lands
  churn      how much picking an inbound decision reaches, how long a ranked rule
             keeps finding good bins, and what any unloading order could move
  inbound    shipped items to pallets and trailers (next fit), and loads to crews
  pick       a day's picking under either drain order; the aisles a day opens; what
             one location is worth (the Palm form, where affinity enters)
  shelf      one bin, one shelf and several, day by day from what is sold: when each
             empties, and the stops, walking and hours of picking from it
  stock      one item's stock day by day as chances: bought, there for new orders, missed
  put        one cart of small goods put away stop by stop, with digging for a particular
             item (the seconds are `simconfig.tasks`)
  dock       the two throughput gates: doors held for whole trailers (rho_door) and the
             one-picker-per-aisle ceiling on picking (k*)
"""
