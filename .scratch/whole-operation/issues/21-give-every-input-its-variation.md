# Give every input a value, a spread and a certainty

Type: grilling
Status: open
Blocked by: 03, 23

## Question

HITL. For each input: its usual value, how much it naturally varies, how sure we are of it, and where that
comes from?

Settled: natural variation and uncertainty are carried and shown separately; values start from today's settings
and are marked "assumed" until measured. From [the stocktake](../assets/formula-inventory.md):

- No formula carries uncertainty today, and few carry the natural variation of times.
- **Units per line is the largest omission.** The formulas assume a narrow spread. A wider one with the same
  average raised a planned 1% of misses to between 2.5% and 4.8%.
- Speeds are entered as seconds per foot: a 20% spread in speed adds about 4% to average time.
- Dock load is very curved: 0.04 of doubt turns a 10-day recovery into 7 to 15 days.
- Some constants came from runs and must be derived or declared: 8% pack loss, 0.45 spread of door time, the
  1.02 load ratio.
- No source yet: demand skew, how far items are popular in both channels, how often a dock spell happens, put
  speeds, cart swap parts.

Output: one table of inputs, ready for sliders. Any real timings the user has go in here.

From [Model the cart swap](18-model-the-cart-swap.md): drop 30 s (10 to 90), collect 45 s (15 to 120), aisles per swap point 10 (4 to 40), all assumed. The user
accepts assumed distributions as long as every number can be traced to its source; see [Design the core modelling module](22-design-the-core-modelling-module.md).

From [Compose costs from actions](23-compose-costs-from-actions.md): values, spreads and certainty belong to actions, so this waits for the list of them.

From [Compose costs from actions](23-compose-costs-from-actions.md): present task times are "designed" by the user, a source of its own beside assumed and measured. New
starting numbers to review: pallet move 30 s + 1.5 s per ft; packing 5 s an item, doubled when awkward; the limits
24 in, 3 times and 50.
