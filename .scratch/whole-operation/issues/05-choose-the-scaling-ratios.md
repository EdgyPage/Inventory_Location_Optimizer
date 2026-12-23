# Choose the ratios that define a warehouse

Type: grilling
Status: open
Blocked by: 01

## Question

HITL. Which few ratios define a warehouse here, what range does each take, and which quantities are
derived from them?

Candidates: stock turnover per day, order lines per SKU per day, demand skew across SKUs, days of
stock, share of bins in use, each crew's load, trailers per door per day. The set must let demand
scale with warehouse size, stock held and variety without a hand-tuned number, and must say which
ratio the recorded reference pair violates (one line per store SKU every ~408 days).

From [Define the whole-operation objective](03-define-the-whole-operation-objective.md): crew load is no longer a ratio, because no crew is declared. The daily dock limit relative to
arrivals takes its place, and its range is set here.
