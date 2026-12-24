# Confirm one chain of formulas with a thin slice

Type: prototype
Status: claimed
Blocked by: 02, 18, 19, 22, 23

## Question

HITL. Can the existing in-memory driver be extended to answer the claim on one small declared
warehouse, in a few hundred lines, and are its hours right?

Throwaway code, revised 2026-12-22 after [the second audit](02-audit-what-code-is-essential.md). Start
from `run_meso` in `Tests/calltree/calltree_scenarios.py`, which already has the yard, doors, unload
rules and the production sampler. Add only what one policy pair needs: hours per department, unmet
demand carried and each miss counted once, a daily dock limit without a crew, and a charge for
unfinished work.

- Use a warehouse small enough to check by hand, and check the hours by hand: the driver cannot catch
  the engine's own mistakes.
- Report how much was added, what fought back (byte-identity, the mandatory crew object), and whether
  the dock limit separates the two policies at all.
- If it does not come out small and trustworthy, that is the evidence for a new core.

From [State the local-versus-global hypothesis](04-state-the-hypothesis.md): the policy pair is one department combination against one cross-department policy, through a
dock spell with recovery. New pieces to expect: a per-day dock limit, a rule for the order inside a
trailer (the slot exists, only arrival order is built), put-away in arrival order, and shelf stock in the
unloading rule.

From [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md): the slice must hold one shared item, one store-only item, two channels and one mixed trailer, or it
does not test what now separates the two routes. Check by hand that no goods vanish or count twice: removing
today's ownership checks alone makes the store under-order with no error. The new work falls on receiving,
reordering and goods in transit, which weakens the lean to extend the driver without reversing it.

From [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md): **the calculator is the slice's independent check.** The driver cannot catch the engine's own
mistakes; formulas derived without it can. Run one small case and compare stock, misses and backlog recovery
with the calculator before trusting any policy comparison.

From the worker-count amendment to [Define the whole-operation objective](03-define-the-whole-operation-objective.md): the slice needs two small picking changes before any policy
comparison, which are one fixed write-back order for picks and reorders, and a cart rule that does not
depend on the picker. Also: declare the dock as unloading seconds per day, since the calculator's
doors x 10 x day hides a team size; the existing daily setting is one value for the whole run, so the spell
needs an addition; do not use the `merged` crew allocation with a door cap, whose cutoff checks the whole
crew. Goods put away today can be picked today in the code, but the settled rule is the next day.

## Reframed 2026-12-23, by the redrawn destination

The slice confirms formulas; it does not compare policies. Take one small warehouse through all three
handoffs, predict hours and misses first, then run. It passes when each department agrees within its band on
the orders the run actually drew. It still tells ticket 09 whether the present engine can be made to follow
the settled rules cheaply.

From [Design the seam between departments](19-design-the-seam-between-departments.md): the slice is the first real test of the seam. The run must record what the lists need, and probably
does not yet: first picks apart from returns, one row per reorder as it fires, and pick time in its parts.
Reorders must follow demand and count units owed; the code now checks after a pick and ignores them.

From [Model the cart swap](18-model-the-cart-swap.md) and [Design the core modelling module](22-design-the-core-modelling-module.md): the slice starts with the cart swap, since its count is what a run can really test, and it
must show the full trace of one number from report to source.

From [Design the core modelling module](22-design-the-core-modelling-module.md): first change the simulator to one continuous cart in a fixed order and to charge from the equations, then
check the number of swaps against the formula, band set beforehand. Show the full trace of that number.

From [Compose costs from actions](23-compose-costs-from-actions.md): the simulator also needs trailers emptied last in, first out, pallets put away in one move, and a dock limit in
pallets.

From [Derive the hours for every department](06-derive-the-predicted-effect.md): the simulator charges each put-away as its own walk from the aisle mouth. It needs carts, sorted by type only,
for fulfillment items and store singletons. Check aisle trips per cart, since that count drives the largest cost.

## Reframed 2026-12-23: the first piece of the build

No longer throwaway. One working path in this repo: goods packed, bins chosen, put away, picked, hours added up, with
the naive put and one assignment function. It follows [the design principles](../design-principles.md), and must keep
worker counts out of the hours while letting them set when work finishes. Which assignment function goes first comes from
[Write the assignment functions as equations](24-write-the-assignment-functions-as-equations.md).

**Carry-over, 2026-12-23:** put-away not finished today carries into tomorrow; goods shelved today are picked from
tomorrow's round; picking has no cutoff. The slice declares the number of putters and the length of their day. Still
to settle in the build: whether packing can fall behind the same way. Until then it finishes the day it starts.

## Progress

**2026-12-23: the first working path runs,** `Optimization/operation/`. A small site day by day: trailers, unloading (last in,
first out, pallets a day), packing, bins chosen for each full cart or pallet, put-away that can carry over, picking,
reorders that count debts. It uses the engine's catalogue, order sampler, packer, trailers and bins, and charges every
second from the task module. Every unit is accounted for every day. An independent reviewer recounted the hours from
raw events and matched them.

**First comparison** (300 items a channel, 120 days with the last 40 counted, every function starting from the same
naive layout):

| orders | naive put | lowest total | saving |
|---|---|---|---|
| history 1 | 4.73 h/day | 4.66 h/day | 1.45% |
| history 2 | 5.08 h/day | 5.02 h/day | 1.23% |

- **Missed units are identical.** The saving is about 5% of fulfillment put-away and 2% of store picking.
- **An earlier figure of 2 to 3% was wrong as a claim about put-away.** Each function had filled the building its own
  way first, for free, and most of the gain came from that.
- **It says nothing about grouping.** This building has one to three aisles for each bin size and nearly all are opened
  every day, so there is no aisle to leave closed. Pricing an aisle by the pack that would be alone in it, or by an even
  share for every line, gave the same hours here.
- **It is a roomy building** (43 to 51% of fulfillment bins free, over 60% in the store), because aisles come whole.
  Asking for a tighter one changed only one aisle, and not the hours.
- **About a third of store picks still came from the opening stock,** so the store part may still grow.

**Not in it yet:** items both channels sell, a packer who can fall behind, and the check of formulas against the run
that this ticket asks for.

**2026-12-23: no more comparisons until the architecture can run them.** User: "why are we testing this now if the entire
point of the work in the future is to build the architeture to test exactly that?" The comparison above stays as proof
that the path runs, not as a finding. Whether grouping pays is an experiment for step 3 of the map.

**2026-12-23: the day is split into departments.** Receiving, packing, put-away, stock and picking each take a list and
return one; `day.py` only carries them across in order. No department imports another, and a test keeps it so. Each of
the four handoffs of goods has its own labour cost, 0 for now, charged as its own line when it is set. Every hour,
unit and count came out exactly as before the split, on six runs that include a site with backlogs.

**What the architecture still needs before experiments,** in order: strategies as plug-ins for the trailer and for how
picks are worked, as bins already are; one description of an experiment that always gives the same run; saved results
with their inputs and equations; reports read only from those.

**2026-12-23: one clock for every department** (user: "Add the shared clock"). `clock.py` gives each department workers side by
side; each row handed over says when it is ready. Packers can now fall behind, which settles the question left open
above. Handoffs can take time as well as labour, both 0 for now. Pallets land evenly through the day, assumed because
unloading time is not modelled. One reviewer rebuilt about 27,700 times and counts from scratch and matched them all;
their findings at the edges (an idle dock saving up time, a cart leaving only when its whole lot was packed) are fixed.

**2026-12-23: the strategy's three choices are plug-ins,** `strategy.py`. Which trailer to empty next and how picks are worked
now have a slot each, beside the bins. A strategy is three names, and the defaults are the naive operation. The
departments refuse a choice that loses goods or a pick, holds a bin it does not give, uses a bin that does not suit, splits
an aisle, turns back in a one-way aisle, or names a trailer that is not there. Put-away works out the digging itself, so a
bin choice cannot understate its own work. Six runs, three of them with goods backing up, came out exactly as before. Assumed: a trailer once begun is
emptied before the next, because swapping one half full has no cost to charge. No new strategy was written or compared.
Goods with no free bin stay behind when their cart leaves, so nothing is dug out from under them. A pick plan that wants to
know how long an aisle takes will need the pick trip as a list of events, as put-away has; add that with the first one.

**2026-12-23: items both channels sell.** Size decides: every item that fits a fulfillment bin has an order in both channels, each
with its own packing, bins, times and levels. The site buys it, a pallet's lot tops off fulfillment first, and the store takes the
rest. With no shared items, six runs came out exactly as before. The rules changed twice while this was being built:

- User: "In cases where fufillment sells out but inventory is in the store, the pick shoud be directed to the store inventory in the
  next batches. i want to be able to utillize the larger store inventory before triggering a fulfillment reorder."
- Waiting for the next batch turned out to be most of what fulfillment missed: 454 of 462 missed units in three runs of 40 days
  were on the store's shelves that day. The user then agreed that the store fills a shortage **the same day**, after its own orders.
  Three runs of 60 days missed 13.
- User: "Can we implement a same day move that doesn't conflict with its availability to be picked somewhere?" and "no cart to be
  loaded in to". Built: a store picker loads an empty put-away cart once the day's orders are done, from what nobody ordered,
  and only if it fills; fulfillment's putters put it away; it is picked from the next day. Hours are on the line `moves`.

**What the store keeps decides whether anything moves.** The agreed rule moves only what the store has above its own level. That never
happens (0 of 96,120 item-days), because a lot fills fulfillment first. The other setting, `store_keeps='point'`, moves what is above the
store's reorder point, and defeats its purpose on a small site: for 242 of 267 shared items the level is one unit above the point,
so every move (two runs of 60 days, 89 item moves) made the site buy that same night. The default stays `level`. It is an
input to vary where the store holds many units between point and level.

**Found in review and fixed:** a lot covered fulfillment's debt and the store's shelf then paid the same debt, so fulfillment stood above its
level while the store ran dry and nothing was bought. The site now buys what the store itself is short of. A moved cart queued behind loads that
were not ready yet while a putter stood idle; the day's loads are now put away in the order they are ready.

**Assumed:** an item's demand in its second channel, since the catalogue gives it one (ranks go together at 0.7, as in the earlier
models); fulfillment is topped off to its whole level, goods on the way included; one picker loads one cart after another;
an aisle is entered again for a move. Because no cart is begun after the day's end, worker counts can change what moves.

**To redo before checking a run against the formulas:** misses, stock and moves, which were written for the earlier rules.

**2026-12-23: one description of an experiment,** `experiment.py`. A JSON file holds everything that decides a run except the code: a
fingerprint of the goods, every setting, every task time of each channel with its unit and source, the strategies by name and
the seeds. Writing one puts every value in it; reading refuses anything missing, unknown, repeated or of the wrong kind, so a usual
value that changes later cannot change an old experiment. Every strategy with one seed meets the same orders, trailers and opening stock.
One id is never two different runs, and one run in two experiments has one id. It is now the only way to run the small warehouse.

- **Inputs that were fixed in the code are in it:** transit days, days of history, aisle length and heights, aisles to a swap point,
  feet between aisles, the day from landing to shelf in the stock levels, what an item never seen counts as, the half pallet
  added to the dock, and which random draw gives shared items their second demand. What stays in the code is the size of bins,
  pallets and trailers, and how far a rule looks.
- **Found in review and fixed:** the order sampler remembered links by memory address, so about 1 run in 500 could draw its orders
  with another run's links. Fixed in `Warehouse/picking/Workload_Builder.py`; read, not run: the older simulator loads its links
  once in each worker, so it should not have been touched by this.
- **To know:** the usual inputs give 2.33 days from order to shelf (1.33 on the road and 1), not the 1.77 settled in
  [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md). A note in the code said otherwise.

**It leaves out on purpose** what [Design how the formulas are confirmed](10-design-the-experiment.md) has still to settle with the user: how many
repeats, how close counts as confirmed, and what counts as a win.

**2026-12-23: saved results,** `results.py` and `__main__.py`. Each run is one file with its description, the commit and a hash of every
source file a run can reach, the inputs with unit and source, the equations as text, and every different task event of every
day with how often it happened. A report, a trace and a check read only those files.

- **Every hour is rebuilt from its file before it is saved,** with the equations and inputs in the file and not the task module, so
  it can be rebuilt after the code changes. Counts such as units missed cannot: only the same code gives them again.
- **The same run from one commit is the same file,** byte for byte on one computer. A stopped experiment goes on where it was. Results of
  different code never share a folder.
- **Size:** about 0.13 MB a run for 40 days of 300 store and 300 fulfillment items. At 400,000 items the events may need grouping; decide then.
- **Left out:** how sure an input is, natural variation, and error ranges, which wait for
  [Give every input a value, a spread and a certainty](21-give-every-input-its-variation.md).

**2026-12-23: items sold in both channels come from the generator,** and orders are drawn one by one:
[Generate items sold in both channels](25-generate-items-sold-in-both-channels.md). The older simulator is dead code, kept by the git tag
`pre-refactor-simulator`.

**2026-12-23: fulfillment stocks only what is worth it there,** `stocking.py`:
[Choose which items fulfillment stocks](26-choose-which-items-fulfillment-stocks.md).

**2026-12-24: what the experiments need,** after [Design how the formulas are confirmed](10-design-the-experiment.md).

- **Order lines a day are pure chance** (a Poisson draw, which can be none). `day_swing` adds busy and quiet days; it replaces `lines_cv`, which gave
  the store 6 lines give or take 0.6. How often linked items share a day was worked out again for it.
- **`units_spread` widens the units on a line** at the same average. The same items are ordered on the same days at any spread. Stock is planned on averages, so it is a surprise to the plan, on purpose.
- **Saved with every run now:** each item's reorder point and level; every purchase; every part of a lot and the channel it went to; order lines and items
  ordered a day; units that can be picked as the day's picking begins; units waiting on part-filled carts. Older files are refused.
- **Runs differ about as much as before.** 40 naive runs of 130 days, first 30 left out: total hours 1.2%, fulfillment departments 0.6 to 1.0%, store departments
  4.6 to 5.7%, the store's misses 0.15 points on 0.37%. So 40 runs give total hours to 0.4%, store departments to 1.6% (cart changes 1.8%)
  and store misses to 0.05 points.

**Next:** redo the formulas in the order of [Which formulas match today's rules](../assets/formulas-under-todays-rules.md), and with the user
[Give every input a value, a spread and a certainty](21-give-every-input-its-variation.md).
