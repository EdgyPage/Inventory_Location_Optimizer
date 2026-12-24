# Design the seam between departments

Type: grilling
Status: resolved
Blocked by: 03, 17

## Question

HITL. What exactly passes between departments, so that each has its own equations and solver, and
interactions can be added later without rewriting them?

Settled with the user, 2026-12-23: "we may wat to design this as a seam between the departments so we can
extend the cosed form matrix and interaction effects between departments and proccesses at a later date, but
not now." In the first version only the physical handoffs cross it:

| from | to | what is handed over |
|---|---|---|
| unloading | put-away | which goods, for which channel, on which day |
| put-away | picking | which shelf each item is on, and how much is there |
| picking | reordering | what was picked, and what was missed |

Without these, solving departments alone or together would give the same answer by construction.

Settle: the exact quantities in each handoff, and whether they are averages, spreads or whole distributions
(misses need more than an average); how the loop closes, since reorders return as unloading; where a later
interaction such as crowded aisles, shared workers or one department waiting for another would attach; and
how a department is swapped for a better formula or for simulated values. Same-day moves and misses belong to
which department? Use `codebase-design`.

**Handoff time, from the user, 2026-12-23:** "as of now, I baked in the handoffs in to the calculation times
for a task. In the furture, we 'll need to abstract this as the equilibrium point between interation effects
and staffing mmatrices, but not now"

- **First version:** the seam passes goods and stock and adds NO time of its own. The time to hand over is
  already inside the task times, so a separate charge would count it twice.
- **Later:** handoff time comes out of the task times and becomes where interaction effects and staffing
  settle against each other. Leave a place for it: record, per task time, that it includes a handoff, so the
  two can be separated without redoing the department's equations.

## Prior work: the user's Staffing_Optimizer

User, 2026-12-23: "You can examine a dead repo of mine for the direction of the seams and interation effects-
Staffing_Optimizer. The code was a project design to ive an interactive view on equilibrium states between
departments at given staffing levels to see if there were misalignments between staffing and steady state
goals. That repo is currenty half developed and abandoned, but the direction is correct in modeling the
interaction effects between departments."

Read at its latest commit (`2ab8c67`, same as GitHub). Its 182 tests pass.

| its idea | what it gives here |
|---|---|
| a table `P` where one cell says how much of one department's output becomes another's work | the seam as a matrix, and the closed-form matrix to extend later |
| work per department = (I - P)^-1 x demand | closes a loop in one step when handoffs are fixed ratios, with no repeated passes |
| one column = everything one unit of demand causes across all departments | what a unit costs the whole operation, which a global solver needs |
| time per unit, minutes per person and headcount kept apart from `P` | hours need no staffing; staffing plugs in later without touching the flows |
| required staffing minus actual staffing | the later point where staffing and steady state are compared |
| slower work as a backlog grows; a full buffer holding back the department before it | two ready-made interaction effects for later |

**What does not carry over as it is**

- **It pushes work in at receiving; this operation is pulled by orders.** Copying its warehouse chain, where
  put-away creates picks, and adding reorders gives a loop that never drains, which its own check rejects (tried: 1.009
  against a limit of 1). Goods reaching a shelf do not create picks; orders do. With demand entering at
  picking and only reorders and second visits as links, it settles (1,000 units ordered give 1,000 unloaded,
  1,000 put away and about 1,027 picks when 2.7% need a second visit).
- **Its ratios are fixed.** Here some links bend: how many units are missed depends on how late goods are and
  how stock is spread, so those need a formula in the cell rather than a number.
- **One kind of work per department.** Here goods differ by channel and size.
- **No variation** is carried, and interaction effects exist only in its step-by-step simulation.

## Answer

Resolved 2026-12-23 with the user, who accepted every recommendation. Design, checks and limits:
[The seam between departments](../assets/seam-design.md). It has been tried only in a throwaway sketch with
invented inputs.

**The seam**

- **Departments pass lists, not averages:** one line per item, channel, pack or bin, with how often it
  happens. A formula or a simulated run can fill the same list, so either can replace the other.
- **All labour time goes through one place.** A department reports a task, how often and how long; the seam
  adds it up. Later effects are added there with no department edited.
- **A fixed daily order runs them:** arrivals, unload and choose channel, put away, same-day moves, pick, record
  misses, reorder, carry over. Departments never call each other or see worker counts.
- **Stock is its own part,** holding shelves, units owed and goods on order. Its only labour is moves.
- **One pass is enough in the first version,** since orders drive both picking and restocking. A dock spell is
  worked day by day.

**Decided**

1. **The user's department table is the overview page:** the work one more unit of demand causes in each
   department. It is worked out from the lists, and interaction effects will show there later.
2. **A restock order returns the item to its planned level, counting units still owed.** Ordering only the
   day's demand never repairs a shortage (60% of plan was still 58% after a year in a rough test). A large gap
   can flood the dock, so big refills may need pacing.
3. **Splitting a pallet does not use the dock's daily seconds,** but its hours are counted. Slightly generous to
   rules that split a lot; revisit if the same people split at the door.
4. **Same-day moves have their own line of hours.**
5. **Goods left in the yard** are charged by the receiving rule being tested, apart from the daily hours.

**Defaults the user did not object to:** owed units are filled before new orders, and a return shares a visit
with a new order for the same item.

**Recorded now for later:** every task time is marked as including a handoff, with the seconds unknown, and
counts keep aisle, channel, day and cause. The later balance between handoffs, interactions and staffing will
make hours depend on worker counts, an exception to today's rule that the design makes explicit.

## Amended 2026-12-23: put-away can fall behind

Unfinished put-away now carries over ([the objective](03-define-the-whole-operation-objective.md)). So put-away gets a carried list
like the yard's, and its wait adds to the dock's before goods reach the shelf. The loop still closes in one pass, but
there is a second limit to test beside the dock: put-away hours a day must stay below putters times the day.

**Amended 2026-12-23: no same-day moves.** User: "In cases where fufillment sells out but inventory is in the store, the pick shoud be directed to the store inventory in
the next batches. i want to be able to utillize the larger store inventory before triggering a fulfillment reorder." The pick goes to the store's shelf instead of the goods going to
fulfillment's, a day later, so moves and their line of hours fall away. As built: [the first piece](08-prototype-the-thin-slice.md). Stock has no labour of its own now.

**Amended again 2026-12-23** (the user agreed to four recommendations): the store fills fulfillment's shortage the same day, and
goods do also move, by the full cart, from what is left after the day's orders, to be picked from the next day. Moves have their
own line of hours. As built: [the first piece](08-prototype-the-thin-slice.md).
