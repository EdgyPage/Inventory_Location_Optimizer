# Hours model: how to repeat it

Prototype behind [the hours calculator](../hours-calculator.html); evidence in [the write-up](../hours-equations.md).

- `equations.txt`, `equations_site.txt`: the equations, read by `Optimization/simconfig/equation_text.py`.
- `model.py`, `wh.py`: turn a catalogue into the lists those equations read, by replaying each item.
- `explicit_site.py`, `ext.py`: the independent small warehouse that charges every action one by one.
- `cartcheck.py`: put-away carts drawn trip by trip against the equations.
- `final.py`: the tables; it also reads saved replay files that `wh.py` writes. `results.json`, `slider_grid.json`: what it wrote.
- `genhours.py`, then `buildhours.py`: write the page, its code generated from `equations.txt`. These two need only
  the files here.

The others read `inventory.db`, a 40,000-item catalogue that is not in git. Build it with:

`py -3.11 -m Warehouse.generation.generate_mixed_profile --name p40 --num-skus 40000 --lead-times 0 --freq-profile bell --fulfillment-fraction 0.4 --out-dir <folder>`

Then run from this folder with `inventory.db` beside the scripts and `PYTHONPATH` set to the repo root.
