"""operation -- the whole warehouse run day by day, every second charged from `simconfig.tasks`.

  day       the order of a day: carries each department's list to the next
  handoffs  those lists, each row with the time it is ready, and what passing one costs
  clock     workers side by side on the one clock every department shares
  receiving, packing, putaway, stock, picking    the departments, none of which knows another
  strategy  the three choices a strategy makes, and every named way of making each
  shelves   the bins, what is in them, and which are free
  orders    what customers order, day by day
  stocking  which items fulfillment keeps on its shelves
  small     a small warehouse to run it on
  experiment  one complete description of an experiment, which always gives the same runs
  results   the saved runs, each with its inputs, equations and code version: all a report may read
  __main__  the commands: write, check, run, report, trace, verify

This is the first working path of `.scratch/whole-operation/`.  It uses the engine's own catalogue,
order sampler, packing rules, trailers and bins, and none of its clocks, crews or cost functions.
"""
