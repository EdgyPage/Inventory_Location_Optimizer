"""operation -- the whole warehouse run day by day, every second charged from `simconfig.tasks`.

  shelves   the bins, what is in them, and which are free
  day       one site's days: arrivals, unloading, packing, choosing bins, put-away, picking, reorders
  small     a small warehouse to run it on, and the comparison of assignment functions (a CLI)

This is the first working path of `.scratch/whole-operation/`.  It uses the engine's own catalogue,
order sampler, packing rules, trailers and bins, and none of its clocks, crews or cost functions.
"""
