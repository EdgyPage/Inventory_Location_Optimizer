# Choose the ratios that define a warehouse

Type: grilling
Status: open
Blocked by: 01

## Question

HITL. Which few ratios define a warehouse here, what range does each take, and which quantities are
derived from them?

**Candidates, starting from what the measured laws depend on** (map Notes; revised 2026-12-22):

- demand per SKU, today the multiple k of the reference;
- lead time and run length, both counted in order lines per SKU, which set the share of picks an
  inbound decision can reach;
- dock load: arrivals over what the doors can pass in a day, where 1 is the gate. It was measured with
  a crew and door teams, so it needs restating for a dock limit without a crew;
- days of stock, or how far above the one-line floor stock sits, which decides whether bins free up;
- demand skew as the sampler delivers it, which differs from the declared one by up to about 2.7 times;
- busiest-aisle load, which must stay under the one-picker ceiling.

The set must let demand scale with warehouse size, stock held and variety without a hand-tuned number.
It must also explain why the gate sits at k = 2.31 for 400,000 SKUs and 29.6 for 40,000: a ratio that
defines a warehouse should put both at the same value.

**The choice to make:** the known demand levels where decisions matter are several times the reference.
Is a warehouse with one line per store SKU every ~408 days still the one to study, or does the
reference itself move?

From [State the local-versus-global hypothesis](04-state-the-hypothesis.md): demand per SKU is the ratio the first half of the claim is swept over, so its realistic range
decides whether the claim can fail. Also set here: ordinary dock load, and the depth, length and
recovery time of the dock spell. Public sources give no typical size for a spell, so say how it is
chosen. Settle what the daily dock limit counts (seconds, packs or trailers), since receiving's best
rule depends on it.
