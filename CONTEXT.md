# Inventory Location Optimizer

A warehouse-placement simulator: one modeled **site** where inbound freight is received and a
warehouse puts, stores and picks it, compared across competing placement and scheduling policies.
This glossary is the canonical vocabulary; `context/` (anchors, flows, INDEX.md) is a different,
verifier-backed system and shares nothing with this file but the name.

## Language

### The site

**Site**:
The whole modeled facility — inbound plus warehouse — on one absolute clock.
_Avoid_: facility, building

**Inbound**:
The receiving side of the site: trailers, the dock, unloading and packing. Holds reorders in
transit but does not decide reordering.
_Avoid_: receiving (as a domain name; the crew keeps the name)

**Warehouse**:
The storage-and-fulfillment side of the site: putting, storing, picking. Narrower than the
`Warehouse/` package, whose name is historical.

**Channel**:
One of the site's two demand streams, store or fulfillment, each with its own orders, its own
section of the warehouse and its own picking crew. A channel is a stream, never a building: the
site's dock, yard and receiving crew serve both, and so does its put-away pool.
_Avoid_: operation, stream, leg

**Site crew**:
A crew the whole site shares rather than one a channel owns. Receiving and put-away are site
crews; picking is not. A site crew's worker is one person doing one site's work, whichever
channel's merchandise is in front of them.
_Avoid_: shared crew, pooled crew

**Ordering site**:
The unmodeled origin that loads and dispatches trailers. A reorder is a notification sent to it
automatically; optimizing its behaviour is out of scope.
_Avoid_: supplier, vendor, DC

**Inventory manager**:
The site's broker. Tracks stock position, sends orders toward the ordering site, receives packs
from inbound, and feeds putting — coordinating the parts without belonging to any of them.

### Inbound

**Trailer**:
The vehicle that carries loose items from the ordering site to the dock. Capacity is physical —
items ride as if stacked on maximum-sized pallets. Replaces what the lead queue abstracted as a
floating quantity.

**Load**:
A trailer's contents: loose items, never packs.
_Avoid_: load plan (for packing — see Pack plan), shipment, delivery (for trailer contents)

**Dispatch**:
A trailer leaving the ordering site. v1 dispatches in strict FIFO reorder priority; when an item
does not fit the open trailer, a new trailer is started (next-fit) so FIFO order is preserved.

**Lead**:
The delay, possibly zero, between a trailer's dispatch and its arrival in the yard. The
transport stage only: what a SKU waits at its supplier is its supplier lead, and the two add.
_Avoid_: lead time (for anything but this), transit time, supplier lead (that is the SKU's)

**Lead distribution**:
The seeded per-trailer draw every lead comes from: lognormal, authored as a median with a
dimensionless spread. Zero spread is the constant-lead degenerate case; same seeds, same
lead schedule. Heterogeneous leads are what make arrival order differ from dispatch order.

**Supplier lead**:
A SKU's own delay from a reorder firing to its goods being ready to load at the ordering site --
a fact of the SKU, carried on the catalogue, zero on the reference pair. Served before the
trailer's lead, never instead of it.
_Avoid_: lead (that is the trailer's), lead time

**Yard**:
Where arrived trailers stand waiting for a dock door. Unbounded in capacity; standing too long
is what the fee proxy measures.
_Avoid_: parking lot, staging area (that is the doors)

**Dock door**:
One of finitely many staging slots at the dock. A trailer must hold a door to be unloaded.

**Standing yard**:
The mode where doors bind: a trailer holds its door across drains until fully unloaded, the
yard genuinely stands, and the yard and dock priorities decide who advances. Off, every
arrival drains whole the batch it lands.

**Arrival**:
A trailer reaching the site. Age is stamped at arrival, never at unload.

**Yard wait**:
The span from a trailer's arrival to its staging at a door.

**Door span**:
The span a trailer holds a dock door, staging to emptied.

**Detention span**:
The whole span a trailer is held on site — arrival to emptied, yard wait plus door span. What
the fee proxy accrues over: a policy cannot shed it by staging early and unloading slowly. A
trailer still standing when the run ends has a censored detention, counted to the run-end
clock and reported as such.
_Avoid_: yard days (that is detention denominated in days, not a separate quantity)

**Overage**:
The days a trailer's detention runs past the fee threshold: max(0, detention days − threshold).
Span-derived and reported, never converted to dollars, never mixed into labor hours; summed
over trailers it is the fee axis.

**Binding cut**:
A drain ending with inbound work still standing — unserved trailers in the yard, or staged
trailers with a remainder. Evidence the regime binds; across policy arms, fewer is better.

**Yard contention**:
A drain starting with trailers standing and no free door, so a trailer waits for a door that
is still held from the last drain. Whether doors were the scarce resource. A deep yard that
still drains whole is not contention: it changes only the order trailers are worked in, never
the set.
_Avoid_: more trailers than free doors (the loose reading; satisfied by any deep yard)

**Door utilization**:
The share of available door-time occupied — summed door spans against doors times the run's
span. An inspection read-out with no better direction: high can mean smooth flow or a choked
yard.

**Dock**:
The receiving area — its doors and the crew working them. Its depth is the report; it refuses
nothing.

**Site dock**:
The one dock both channels' trailers arrive at. A trailer carries store and fulfillment lots
together, and one yard, one door set and one receiving crew serve both; contention is a fact of
the site, never of a channel. A channel run modelling its own inbound alone sees an artefact.
_Avoid_: channel dock, per-leaf dock

**Unloading**:
Taking loose items off an arrived trailer. Receiving-crew work; costs time.

**Packing**:
Converting a trailer's unloaded items into packs. Receiving-crew work at the dock; costs time.
The pack plan is fixed by the trailer's full contents — interruption pauses packing, never
changes it.
Packing partitions by channel first: a load is mixed, a pack never is.
_Avoid_: cartize, palletize (as verbs for this stage)

**Pack**:
One storage unit a person lifts — pallet, carton or singleton. What packing produces and
putting consumes.
_Avoid_: load pallet (that is the transport grouping, not a pack)

**Load pallet**:
The transport grouping loose items ride on inside a trailer. May mix SKUs that fit; what the
receiving crew pulls when unloading. Not a pack — packing has not happened yet.

**Pack plan**:
The packs a trailer's contents become, determined per trailer at arrival.
_Avoid_: load plan

**Receiving crew**:
The inbound workforce. One crew does both unloading and packing, on its own hours.

**Crew allocation**:
How the receiving crew spreads across staged trailers: split (door teams) or merged (one gang
working one trailer at a time in dock-priority order). Changes labor stamps and makespans,
never placement.

**Door team**:
The sub-crew dealt to one staged trailer for a drain, in dock-priority order; a freed team
reassigns to unmanned staged trailers first. What makes several trailers unload at once.
Capped: at most a declared number of receivers can support one trailer's unload and pack at
once (ten on the campaign), every one additive; the rest work other doors or idle. The steps
inside an unload are not modelled. The deal is EVEN and then cut to the cap, so the cap binds
only when an even split would exceed it.

**Dock ceiling**:
The share of the derived receiving crew the dock can seat at once — the door-team cap times
the doors, over the crew. A reported configuration fact with no direction and no band: below
100% the dock is the narrower resource, so a receiving utilization under its band is physics
rather than a staffing error. Uncapped there is no ceiling.
_Avoid_: door utilization (that is occupied door-time, a different question)

**Receiver busy share**:
Receiver-seconds charged over crew-days — how much of the receiving crew's granted time was
worked. Read beside door utilization, never instead of it: a capped dock can saturate its
doors while the crew idles, and saturate the crew with doors to spare.

### Priorities

**Yard priority**:
The order in which standing trailers take a freed dock door. A freed door is always filled —
the dock cannot see beyond the yard, so holding a door open is never rational. v1: FIFO by
arrival.
_Avoid_: global priority (the retired single ranking over both dock moments)

**Dock priority**:
The order in which staged trailers are unloaded by the crew. The crew never idles while staged
work stands. v1: FIFO by arrival.

**Local priority**:
The order in which one trailer's items are unloaded and packed. v1: FIFO.

**Future work**:
The expected put and pick hours a drain's placements will generate — what inbound ordering
minimizes. Unload hours are order-invariant and excluded.

**Handoff**:
What one department passes to the next: goods for a channel on a day, stock on a shelf, units picked or
missed. In the first what-if report it is the only way departments affect each other, and the time it
takes is part of the task times.
_Avoid_: interaction (an effect beyond the handoff, added later), interface

**Department table**:
How much work one more unit of demand causes in each department, at the current settings.
_Avoid_: routing matrix, staffing plan

**Units owed**:
Demanded units not yet handed over. They are filled before new orders and counted when restocking.
_Avoid_: backlog (goods not yet unloaded), carryover

**Natural variation**:
How much a quantity differs from one task or day to the next. More data does not shrink it.
_Avoid_: noise, error

**Trace**:
The record of where a number came from: its equation, the inputs used, each input's source, and whether a
run has confirmed it.
_Avoid_: log, citation

**Action**:
A small piece of work with its own time and spread, such as walking, grabbing or dropping a cart. Different
tasks share the same actions.
_Avoid_: step (a stage of the day), motion, element

**Task**:
Work done as one unit, such as picking a line or swapping a cart, whose time comes from its actions.
_Avoid_: job, activity

**Report line**:
One named number in a report, with its unit and its trace. A page shows nothing else.
_Avoid_: metric, KPI

**Designed**:
Said of a task time the user chose to be readable and to give a clear lever, such as weight or height. It is
judged by whether it agrees with the other times, not by a measurement.
_Avoid_: assumed (no thought behind it), calibrated

**Naive put**:
Putting goods wherever is easiest for the putter, pallets included, to save putting time: nearest aisle, quickest
free bin there, each aisle finished before leaving it. The starting point that a
chosen location is measured against.
_Avoid_: random placement, blind placement

**Digging**:
The extra time to find a particular item on a crowded cart. It falls to nothing as the cart empties. A
naive put digs only for what fits the aisle the putter is already in.
_Avoid_: searching (finding the bin), sorting

**Awkward item**:
An item that takes longer to pack because it is heavy, or long and thin past set limits. Yes or no.
_Avoid_: non-conveyable, fragile

**Assumed**:
Said of an input whose value has no measurement or source. It may be used as long as the trace shows it.
_Avoid_: default, placeholder

**Input uncertainty**:
How unsure we are of an input's true average. It gives a result its error range, and measuring shrinks it.
_Avoid_: variance, spread

**Necessary hours**:
The labour a set of policies needs to do a stated amount of work: unloading, put-away and picking
added together, plus the calculated hours for anything left unfinished. Time on tasks only, with no
crew assumed, so it holds no idle time.
_Avoid_: paid hours, staffed hours, future work (put and pick only, for one drain)

**On-shelf availability**:
The share of ordered units that are on the shelf the day they are ordered. Supply alone: it says
nothing about whether anyone had time to pick them.
_Avoid_: first-time completion (that also needs the crew to reach the pick), service level

**Dock spell**:
A run of days on which the dock passes less than arrives, followed by enough slack to clear the
backlog. Overload that never clears is not a spell.
_Avoid_: peak, surge (those raise demand), binding cut (one drain)

**Department rule**:
The rule a department would follow to do best by its own measure, using only what it can see.
_Avoid_: local priority (the order inside one trailer), baseline

**Cross-department policy**:
A combination of unloading and placement choices judged by on-shelf availability first and necessary
hours second, using only what the warehouse can lawfully know.
_Avoid_: global policy (the registry name for a dock ranking), optimal policy

**Shared item**:
An item small enough to be shelved in either channel, so that both may sell it. Items too large for
fulfillment shelves are store-only.
_Avoid_: common item, dual-channel SKU

**Planned availability**:
The share of demanded units that stock is sized to fill the first time, before any policy is applied.
_Avoid_: on-shelf availability (what a policy achieves), service level

**Top-off rule**:
The department rule that fills fulfillment to its planned availability and sends the rest of a shared
item to the store.
_Avoid_: fair share, fixed split

**Shelf gap**:
How far a channel's shelf stock of an item is below its planned level. The emptier-shelf rules divide
goods by it, either in proportion to the two gaps or so as to even them out.
_Avoid_: shortage, missed units (demand not met)

**Overflow**:
Goods of a shared item held on store shelves because fulfillment has no room or no need for them yet.
_Avoid_: excess freight, backlog (goods not yet unloaded)

**Unload plan**:
The ordered list a yard or dock policy emits for one drain: a priority over which standing
loads meet this drain's bin pool. The clocks cut it into the served set; within the served
set the arm's own placement machinery assigns bins. A pure key is the degenerate plan.
_Avoid_: unload sequence (seats are not the plan's to give)

**Urgent set**:
The standing trailers close enough to crossing the fee threshold that a gated policy
serves them first, in arrival order, ahead of its plan. How close is the policy's one
dial (a horizon in days). The only lawful meeting point of fee pressure and future work:
scores never blend hours with days — a policy weighs both by gating, not by mixing.
_Avoid_: hybrid score (the rejected blended-scalar shape)

**Futuresight window**:
A declared-unlawful forecast: a policy arm reading w future batches of the precomputed
demand script, as a clairvoyance reference only. w=∞ is the oracle. No real WMS has this,
so no recommendable policy may.
What it bounds is PRICING ACCURACY, not achievable gain: the window replaces the demand
rate inside an unchanged greedy, so w=∞ prices each unit's future picks exactly while the
ordering stays a heuristic. A reference arm may therefore finish BEHIND a lawful one, and
"the lawful arm is at the ceiling" is not a reading this term supports.
_Avoid_: upper bound (the outcome claim the greedy does not support)

### Space

**Space timeline**:
The dock's continuously maintained view of storage space: bins empty now, with the stamps
they emptied at, plus the bins standing demand will clear. Read only through frozen views.

**Space view**:
The per-drain frozen snapshot of the space timeline that yard and dock priorities read. At a site
dock it is composed from one timeline per channel, and its bins are partitioned by regime — never
a whole-geometry count of both.

**Standing demand**:
Released-but-unpicked pick demand — the batch just released plus any carry. The demand slice
of standing work, and the only lawful forecast source; never the future demand script.

**Predicted clear**:
A bin standing demand will empty, identified by the same rule the pick sim plans with. A
fact about which bins, never about when.

### Warehouse

**Putting**:
Moving packed freight from the inbound handoff into bins via the put queues and placement pools.

**Cart**:
The volume-bounded vehicle a putter or picker pushes; a channel's putter and picker push the
same cart.

**Picking**:
Retrieving units from bins to fill demand batches.

**Per-item charge**:
The fixed labour to label one handled unit — an item at pick, a pack at receiving. Charged per
unit handled and scaled by the height bracket like the rest of at-location work; smaller for
putting than for picking.
_Avoid_: sticker cost, per-item intercept

### Measurement

**Stamp**:
A point on a clock. Never a length of time.

**Span**:
Elapsed time between two stamps.

**Level**:
A standing quantity, re-measured each snapshot. Never summed across snapshots.

**Flow**:
An increment belonging to one row's grain; additive. A count is a flow of discrete things.

**Rate**:
A flow divided by a span; its denominator is part of its meaning.

**Score**:
A policy-relative ordering value, comparable only within its policy.

**Share**:
A proportion of a stated whole.

**Line share**:
A SKU's base weight in the demand sampler: its relative frequency over the whole its section
draws from. A weight the sampler draws in proportion to, and never the probability that it does
-- affinity lift and drawing a batch of distinct SKUs without replacement both stand between the
two, and each is a different function of the share rather than a scaling of it.
_Avoid_: draw probability (the outcome, below), pick probability, inclusion probability

**Draw probability**:
The probability that one batch includes a given SKU -- an outcome of the sampler, read off the
generator, never an input to it. The batches a SKU appears in are Binomial in it, never Poisson
in a rate: it approaches one for the busiest SKUs, which is exactly where a rate breaks.
_Avoid_: line share (the weight, above), draw rate, appearance frequency

**Grain**:
The per-what of one row: per batch, per arm, per picker, session-cumulative.

**Scope**:
What a recorded value is a property of: the whole site, or one channel. Orthogonal to grain — a
yard drain is per batch and the site's, a dock queue depth is per batch and a channel's. A site
value divided by a channel's share is not that channel's number, and a channel value summed
across channels is the site's only when nothing is counted twice.
_Avoid_: level (that is a kind), scale

**Clock**:
Which axis a time value lives on — sim-modeled, wall-compute, or batch-denominated. Two values
on different clocks never form a ratio. Two values on the same axis but different origins do not
compare either: a receiving or put-away stamp is taken from the site's clock, a pick stamp from
its own channel's.

**Unit of account**:
What a count counts — packs or merchandise pieces. Never added across accounts.

**Provenance**:
Where a recorded value came from, one of five: assumed (a default nobody chose), declared (set
for the run), seed (an analytic starting guess), measured (read off a reference run), derived
(computed from other recorded values). A value keeps its provenance when it is copied.
_Avoid_: source, origin (the day origin is a different thing)

**Travel share**:
The ratio of a department's measured seconds per unit to the seconds the demand script alone
predicts — the part of the price a run had to be taken to learn.
_Avoid_: travel fraction, overhead ratio

**Utilization**:
The share of a crew's granted production time it spends working, read over a window of days as
a ratio of sums. For put-away and receiving its declared target is the input the crew is sized
from; for picking it is derived from the first-time confidence and stamped. The band around its
expected value is what a run is verified against, never the declared target itself.
_Avoid_: duty cycle (that is the grant, not the work), load factor, occupancy

**Headroom**:
The distance between a crew's expected utilization and saturation. It is chosen, never left
over, so that a placement decision has room to move the site's operations: declared as a
utilization target for put-away and receiving, and for picking as the consequence of the
first-time confidence, which fixes how much of a day's overflow the crew may leave. On the
shelf the same word is the free share of a bin bucket at setup: under the era it is DERIVED per
bucket from the stationary fragmentation (the bucket is sized to hold its declaration plus the
extra bins churn creates) and never less than a declared minimum; flag-off it is the typed fill.
_Avoid_: safety margin, slack, buffer

### Day-over-day

**Working day**:
The calendar boundary for every crew — one day for the whole site, a calendar day with a
declared stretch of production time inside it. Site state — a half-unloaded trailer, dock
depth, queued packs — is preserved across the boundary, never reset or re-derived.

**Shift**:
One working stretch of the site's crews on the shared clock. It ends when no standing work
remains and none is still scheduled to release, or at a global cap, whichever comes first;
days stay origin-aligned — the shift timers happen at the same time every day.
_Avoid_: shift (for the reporting frame that merely labels hours)

**Standing work**:
The labor a shift can end on: demand the cut left unpicked, queued puts and held items, and
the dock floor. Merchandise in transit is calendar, not standing work; demand the shelf could
not serve (unstocked or unavailable stock) is missed share, not standing work — a day drains
on its labor alone, and no finite stock level is asked to drain it. Labor that finished after
the whistle (start-gate overtime) is labor that did not fit the day: a day whose last task
finished past its cap is capped, not drained.

**Duty cycle**:
The share of the site's production time a crew is actually granted to work. Denominated
against the working day, never against a batch — a budget granted per batch scales with batch
cadence rather than with time, so it drifts silently whenever a batch outlives a day. A
department's capacity is denominated in the same unit as the work that arrives at it.

**Equilibrium**:
A window of working days over which the cut share of picks sits at its expected value and does
not trend, the standing labour carry stays under a day's capacity, no release is late, every
crew's utilization is inside its band, and the supply share holds its expected level rather than
trending. Both shares are flows over fresh demand, a stockout counted on its first attempt (the
staffing record's fill rate is a first-pass promise) and the cut on every attempt. Not "every day
drains": a day's demand is drawn with a declared spread, so some days exceed a full shift at any
headroom, and what equilibrium means for that queue is that its overflow is absorbed within the
window, never that it is absent. A report for every run; the site never judges itself.
_Avoid_: steady state (that names the replenishment scalars, not the day), stable, every day
drained

**Era**:
A declared regime of the site — its working day, its labour model, its demand script — under
which results are comparable. A change of era ends comparability with every earlier result;
nothing is read across one.
_Avoid_: regime (for the comparability boundary), version

**Expected travel**:
The labour a day of picking or put-away costs, as a closed-form expectation over the
catalogue's demand distribution, the warehouse geometry the run built, and a placement
distribution — computed at setup, never measured by a run. Two placement distributions
exist: the class-uniform one a pair's demand derives from (arm-independent, and the
long-run state of a FIFO restock), and an arm's own initial placement, which its report is
judged against.
_Avoid_: calibration, reference run, travel share, measured constant (there are no
calibration simulations; a formula error shows in the equilibrium report)

**Stock coverage**:
How long a SKU's order-up-to quantity lasts, in days of its OWN expected demand — never in
generation batches, which are not a unit of time. It is a declared input of every run
(`coverage_days`, with `safety_days` for the reorder point) and every SKU's levels are
derived from it at setup, the warehouse sized from them through a pair-level fixed point.
The catalogue carries no stock levels: a level is a run's declaration, never a SKU's fact.
It means "hold this many days of demand, never less than one pick's worth": a SKU whose
coverage is shorter than the interval between its lines sits on the line floor and runs
base stock, and the record states how much of a section, and of its demand, does. The reorder
point, the stamped pipeline and the first-pass fill are all priced at each SKU's expected
order-to-shelf lead, never at zero.

**Order-to-shelf lead**:
The days a reorder takes from firing to being on a shelf, as the site observes it: the supplier
lead plus the trailer's lead rounded up to the next day's drain, with nothing added for loading,
the door, unloading or put-away while the yard is slack. The record stamps its expectation over
the declared lead law; the realized value is read by Little's law and reported beside it, and
the excess when doors bind is a campaign effect, never a model error.
_Avoid_: replenishment lead, transit, lead (that is the trailer's stage alone)
_Avoid_: coverage batches, equilibrium coverage, authored levels, initial stock, unit floor

**Stock declaration**:
What a run decides to hold of a SKU, and the only place a stock level ever comes from: the
order-up-to quantity, the reorder point, the packing that quantity implies, and
the stamped lead pipeline — four values written together, at setup, by one method. The packing
is not a choice the planner makes: it is the one the warehouse was sized from, recorded so every
reorder rebuilds the same tier mix, and a run whose warehouse cannot hold it refuses. A catalogue
has none; a run's own planned inventory records one per SKU it fielded, and its workers reload
it. Asking a SKU for a level nobody declared is an error, not a default: the warehouse's bin
count is derived from the levels, so a fabricated one silently builds the wrong warehouse.
A rebuild of a finished run re-declares from that run's record rather than deriving afresh.
_Avoid_: authored level, catalogue stock, the SKU's quantity, default stock

**Line distribution**:
The law one line of a SKU's demand is drawn from — the quantity a single pick asks for. A
first-class fact stamped on the SKU (its family and parameters), read by the sampler and by
every expectation alike, so the units a pick takes and the units a formula expects are one law
by construction. Never re-derived by a consumer from a rate. Lives on the SKU as `Demand.line`
(`Warehouse/catalog/Demand.py:LineDistribution`) and in the inventory file as `line_family` +
`line_params`; a pre-stamp catalogue reconstructs Poisson(rate) at load, provenance `assumed`.
_Avoid_: quantity rate (the parameter, not the law), Poisson (one family, not the concept)

**Line floor**:
The least stock a SKU ever holds: one line's expected quantity, rounded up, read off its line
distribution — a pick's worth of itself. Applied to both the order-up-to quantity and the
reorder point. A declared number of lines (`floor_lines`, one by default) scales it.
The floor is a promise, not a request: the warehouse is sized to hold it, a planned level
is never below it, and a run that cannot field it refuses rather than fielding less.
_Avoid_: unit floor, minimum stock, Q = 1, the floor yields to capacity

**Base stock**:
The replenishment regime of a SKU on the line floor: every pick reorders exactly what it took,
so the shelf returns to one line's worth after each line. Replenishment is then a trickle in
lockstep with picks — there is no reorder wave — and a line larger than the shelf is served in
part now and in part after the restock, a reported shortfall, never a capped day. The top-up
lands in an empty bin the arm chooses; only when no empty bin fits does it consolidate into a
bin already holding the SKU.
_Avoid_: reorder wave, min-max, one-unit shelf, home bin

**Top-up**:
The unit a base-stock reorder arrives as — exactly what the picks since the last one took. Put
first to an empty bin, and to the SKU's own bin only when none fits; a pick drains the SKU's
smallest bin first so remnants clear and bins return to the free index.
_Avoid_: restock (the act, not the unit), replenishment lot

**Repack**:
Receiving work done when a unit fits no empty bin and no bin of its own: the unit is packed
again into smaller units that fit. Priced to the receiving crew per resulting pack and recorded;
expected to happen never, so a recorded repack is a finding about the warehouse's sizing.
_Avoid_: rescue, split

**Bucket**:
The class a bin and a unit are matched in: handling, category, size tier and unit family. A
warehouse is sized bucket by bucket from the declared levels, and a free bin is only free for the
units of its bucket.
_Avoid_: size class alone, tier alone, BinKey (the code's name for it)

**Free index**:
The empty bins of a section, counted per bucket, that a top-up or a first placement can land in.
It is the setup headroom above the declared levels, and under base stock it drains toward a
steady level as picked SKUs come to hold a remnant and a top-up in two bins. A whole-geometry
count that includes another channel's section is not a section's free index.
_Avoid_: slack bins, spare capacity, empty bins in total

**Aisle ledger**:
What each aisle currently holds: its SKUs, and the levels that membership prices -- the demand,
the pick load and the cart volume its contents represent. Re-measured as units are placed and
dropped, never accumulated across snapshots. The complement of the free index, which counts what a
section has left empty; a placement policy ranks aisles by reading the ledger.
_Avoid_: aisle state, aisle index, aisle metrics (that is the recorded snapshot of it)

**Tier spill**:
A put that finds no empty bin in the unit's own tier and takes one from a larger tier of the same
handling and category, ahead of consolidating into the SKU's own bin. The earliest sign that a
bucket ran dry, and the first departure from the price a put was expected to cost; expected to
happen never.
_Avoid_: upgrade, overflow

**First-time completion**:
A pick that is reached on the day it was released and filled from the shelf it was sent to.
Its two failures are separate flows -- the day cut it (labour) or the shelf was empty (supply)
-- and under the era neither loses the unit: it is re-offered the next day. The joint
confidence that a pick completes the first time is the one declared scalar the picking crew and
the line floor are derived from, per pick as an expected share of units, never per day; the two
sides multiply and are split equally between shelf and crew.
_Avoid_: service level, fill rate (that is the shelf side alone), drained day (that is a day,
not a pick), first-pass (the shelf side alone)

**Staffing record**:
A run's declaration of who worked it: the declared inputs (demand per channel in the sampler's
own unit, the first-time confidence, the put-away and receiving utilization and replenishment
scalars, the put crew's mode, the stock coverage in days), the day law the demand is drawn
under, the line floor and pickers per channel derived from them,
the expected labour constants it ran under with their provenance and the expected day they were
read off, the crews and expected throughput derived from them, and the expected first-pass fill
rate the coverage rescaling stamped at the planned levels. Recorded with the run and
authoritative on resume; never edited by hand.
_Avoid_: crew config, headcount

**Fill trial**:
A run that starts with an empty warehouse, receives its whole stock declaration through the yard
under an unloading policy, and then picks against the placement it produced. It asks which policy
places stock best when everything must land; an era run asks how a policy sustains placement under
replenishment, and the two answers are not read across each other.
_Avoid_: cold start (a placement tie-break), initial fill (a recorded defect), empty-warehouse run,
stocking run

**Rider**:
The pre-committed restocking pair (fifo/fifo) every phase-2 cell carries beside the winner pair. It is a
control, not a replication: under FIFO restock a gain policy degenerates to arrival order, so the rider
answers only whether an unloading policy does anything at all, and its ranking never vetoes the winner
pair's.
_Avoid_: replication, second pair, control pair

**Pilot gate**:
One inbound-on cell, run before a campaign launches, that verifies the derived receiving crew lands
the yard in band under arrivals — read through the equilibrium report, never published. It checks a
derivation; it does not search for a regime. (The earlier sense — a search for a receiving crew
and day that make the yard bind without starving the warehouse — is retired: under an era the crew
is derived, so there is nothing to search for.)
_Avoid_: pilot run, smoke test, calibration cell
