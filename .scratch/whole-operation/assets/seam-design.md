# The seam between departments: recommended design

For [Design the seam between departments](../issues/19-design-the-seam-between-departments.md). Proposed
2026-12-23 and accepted by the user the same day, with every recommended option in section 8: four designs, three judges, one combination, tried in a throwaway sketch with
invented inputs. "Exact interface" below is a proposal for the spec, not code in the repo.

## 0. How it fits the user's Staffing_Optimizer

The combination was written before that repo was read; this section reconciles them.

- **The same shape at two levels of detail.** Its table of ratios is the summary; the lists below are what the
  summary is added up from. Lists are needed underneath because misses, trips and cart swaps come out wrong
  from averages.
- **Keep the table as a view.** For any setting, the report can show how much work one more unit of demand
  causes in each department, by re-evaluating with one unit more. That is its "one column of the matrix",
  true near that setting where links bend.
- **Its loop closes in one matrix step; here one pass in order is enough,** because orders drive both picking and
  restocking, so nothing feeds back until interactions are added.
- **Its interaction effects become terms:** slower work as a backlog grows adds seconds; a full area holding
  back the one before it adds delay.
- **Its staffing gap is the later balance point:** needed staff from the hours here, against actual staff.

**Labels:** [code] read in the repo, [recorded] in a ticket or asset, [calc] calculated in throwaway models, [inferred]. All [calc] figures use invented inputs. They show how the seam behaves, not how your warehouse behaves. No simulator run, test suite or repo edit was made.

## 1. The recommended seam

### In plain language

- **Departments hand each other lists, not averages.** A line reads "item 41, fulfillment, 3 packs of 4 units, 0.2 times a day". A formula or a simulated run can fill the same list, so either can replace the other.
- **All labour time goes through one till.** A department says "this task, this many times, this many seconds each". The seam adds it up, so a later effect such as crowding is added there without touching the department.
- **A fixed daily order runs the departments.** They never call each other.
- **Departments never see worker counts.** Finish time is worked out afterwards from the task list.
- **Stock is its own part.** It holds the shelves, the units owed and the goods on order. Its only labour is same-day moves.

**Where each part comes from**

| part | from design |
|---|---|
| lists, and checking a formula against a run | "Easiest to confirm" |
| the single till and the "already includes" mark | "interaction-ready" |
| yesterday's values and item balance checks | "Smallest interface" |
| the alone/together table | "Solver-first" |

The judges split between the first two. I built the two together in about 110 lines, and they fit.

### Exact interface

```python
# ---- WHAT THE REPORT CALLS
evaluate(site, inputs, plan, use={}, terms=(), days=None) -> Report
    # days=None: steady state.  days=[...]: day by day, carrying yesterday's state
confirm(site, inputs, plan, run, bands) -> Confirmation
    # 1. each formula fed the RUN's own upstream lists
    # 2. lists swapped formula -> run one at a time, to trace the total gap

Report: verdict, hours(dept, channel, task), split(), missed(channel),
        day_spread(), interaction_hours(), finish(lanes), source_of[list], limits

# ---- WHAT CROSSES
Rows(name, columns, weight)     # weight = times per day, or a probability

# ---- WHAT A DEPARTMENT WRITES (one or more steps; stock has three)
class Step:
    name; dept; reads; writes
    mode: {'steady', 'day'}             # which kinds of calculation it is valid for
    def run(desk) -> None

desk.inputs, desk.plan
desk.read('landed')                     # today
desk.read('yard@prev')                  # yesterday
desk.publish('landed', weight, **columns)
desk.charge(task, channel, count, seconds, variance, cause,
            aisle=None, covers={'handoff'}) -> adjusted seconds

# ---- INPUTS
Input(value, varies, unsure, source='assumed',
      covers={'handoff'}, handoff_seconds='unknown')

# ---- LATER: INTERACTIONS (none in version one)
class Term:
    name; reads_lanes: bool
    def effects(lists, work, inputs) -> [AddSeconds | AddDelay]
AddSeconds(tasks='picking.visit*', add=number or per aisle/channel, removes=0)
AddDelay(list='landed', add=days)
```

**Rules every caller can rely on**
1. Each list has one writer.
2. Units balance per item: ordered + yard before = landed + yard after; asked = taken + short.
3. Hours are always count x seconds.
4. A cost is averaged over real packs and lines, never worked out for an "average lot".
5. Task counts keep channel, aisle, day and cause, even if nothing reads them yet.
6. All departments share one draw of demand.
7. Natural variation and input uncertainty are reported apart.

**It refuses, rather than guesses, when:**
- a list was not recorded by the run
- a run was made under other rules or inputs
- an effect names a task that does not exist
- time is charged twice, or a task time goes negative
- a term reads worker counts without permission

**Fit with the code:** each department stays an ordinary `Model` or numeric function. The seam sits above them, because `Model` refuses a cycle and joins equations only by name [code: `Warehouse/kernel/closed_form.py:530-583`].

## 2. Every handoff

Your three handoffs are in bold. The others are needed to close the loop or carry state.

| list | from -> to | columns | least form that works |
|---|---|---|---|
| `demand` | order book -> stock, picking | item, channel, units | rate per item; full spread of units per line; day-to-day swing of the total |
| `orders` | stock -> unloading | item, units, day; **no channel** | rate and lot-size spread per item |
| **`landed`** | unloading -> put-away, stock | item, channel, units, packs, days from order, cause | whole lots, kept joint |
| `wait` | unloading -> stock | extra days at the dock, shared by all goods | full spread; day by day in a spell |
| `yard` | unloading -> itself, stock, closing charge | item, units, day ordered; **no channel** | per item, carried daily |
| **`placed`** | put-away -> stock | item, channel, aisle, bay, level, units | joint item and bin |
| `stock` | stock -> picking | item, channel, bin, units available | spread of available units, plus which bins hold them |
| **`served`** | picking -> stock | item, channel, new units asked, owed units asked, taken of each, newly short | joint per line |
| `owed` | stock -> tomorrow's picking | item, channel, units, original day | per item, carried daily |
| `moves` | stock -> picking, hours | item, units per move | number and size of moves |
| `work.*` | each department -> report | task, channel, count, seconds, variance, cause, aisle | one row per whole task |

**Three disputes I checked**

- **Does the delay need its full spread? Yes** [calc]. With the same 1.75-day average, spreading arrivals over 1 to 4 days doubled misses (0.12% to 0.22% store). A dock wait hits all goods at once, so it matters more: half the time 0 and half the time 4 days gave 9.0% missed, against 2.9% at a steady 2 days.
- **One "return visit" flag, or two columns? Two columns.** Today's code merges owed units into the next day's demand [code: `Optimization/simdriver/strategy_runner.py:3024-3035`], so one visit can serve both.
- **Linked or separate task parts? Linked by cause** [calc]. At 0.60 and 0.75 dock load the toy's daily spread was 0.60 and 0.59 h. Linked rows gave 0.61 and unlinked parts 0.56. At 0.90 load the linked figure ran 25% high, because a full dock smooths the work.

**Define "delay" exactly:** the number of picking rounds missed before the goods are on the shelf. My formula and toy first disagreed badly, and most of that was a one-day difference in this definition.

**Item classes:** about 10 x 8 classes held for misses in an earlier check [calc]. They are untested for hours and placement.

## 3. How the loop closes, and when it fails

**Order of one day:** arrivals -> unload and choose channel -> put away -> same-day moves -> pick -> record misses -> reorder -> carry over.

**It is one-way in version one.** Demand sets orders, orders set dock load, dock load sets the wait, and the wait sets misses. One pass is enough. This needs all of:
- restocking that follows demand
- one unload time per item
- no end-of-day cutoff except the dock
- enough shelf space
- no same-day repacks using dock time

**Today's code breaks the first condition.** It checks for a reorder after a pick, and its count ignores units owed [code: `Warehouse/inventory/inventory_reorder.py:246-274`].

**A correction to one of the supplied facts:** "an item with no planned stock builds endless debt" is true only if reorders ignore units owed. If they count them, the debt stays finite, although every such order is late [inferred from the balance]. Receiving must then send owed goods to that channel.

**Verdicts the report must keep apart**

| verdict | hours shown? |
|---|---|
| settled | yes |
| settled, but some items never catch up | yes, with the items listed |
| no steady state: names the crossed limit, such as dock load of 1 or more | no; use the day-by-day view |
| more than one balance point | show each |
| search failed | no; says nothing about the warehouse |

The last two matter only once interactions exist. In my test, a wait growing with the square of workers balanced at 33 s and at 75 s. Low starts found 33 s and high starts "ran away". Scanning the range found both. **Later loops need a scan, not one starting guess.**

**In a dock spell, work day by day.** The goods' wait is backlog divided by normal daily arrivals, not by the reduced dock limit.

| missed units, store / fulfillment [calc] | formula | toy |
|---|---|---|
| ordinary days | 0.12 / 0.11% | 0.12 / 0.12% |
| during the 10-day spell | 4.1 / 5.6% | 3.7 / 4.8% |
| 10 days after | 2.9 / 3.9% | 2.8 / 3.5% |

Dividing by the reduced limit instead gave 7.4 / 10.5% during the spell.

**Near the dock limit,** an uncertainty band may include cases with no steady state. The report should say "x% of the range is over the limit", not fail or hide it.

## 4. Where the awkward pieces belong

| piece | who decides | where the hours go | rule |
|---|---|---|---|
| Same-day moves | stock, the only part that sees both channels' shelves | decision C | pass number and size of moves, not just units |
| Misses | picking finds them, stock carries them | none on the day | counted once, on the original day |
| Second visits | stock carries the debt | picking, on the day of the visit | tagged; no extra visit if a new order for the item is picked too |
| Repacks (no bin fits) | put-away finds the need | unloading, as today [code: `Warehouse/inventory/Inventory_Management.py:1252-1277`] | zero while shelves are assumed ample, stated openly |
| Splitting a pallet between channels | unloading | unloading, on its own line | separate from repacks |
| Goods in the yard | unloading holds them; stock counts them as on order | a closing charge, outside daily hours | needs decision B |

Unloading hours are charged after the channel is chosen, so store plus fulfillment adds up to the total. Anything without a channel shows as "not yet assigned".

## 5. How greedy and global use it

Both use the same `evaluate`. One table is the only difference: whose hours does each department count?

| mode | each department counts |
|---|---|
| Alone, pure | its own hours |
| Alone, fair baseline | its own hours plus misses, using the real department rules |
| Together | everyone's hours plus misses |

- **Prices:** nudge one handoff by a pack, re-evaluate, and read the change in later hours and misses. No department has to supply prices.
- **Safeguards:** start "together" from the "alone" plan, accept a change only after recalculating the total, try changes of several packs at once, and use several starts. In a judge's stress case, single-pack steps stopped about 80% worse than the best plan while reporting success.
- **Do not call it "the global best"** without a bound or a full check of a small case.
- **Always show two results per slider:** same plan recalculated, and plan solved again.
- **Closer than the formulas' error means a tie.**
- **No known closed form:** channel choice for shared items, and ranked placement. These enter as day-by-day calculations or limits, labelled as such.

I did not rebuild the solvers on the combined seam. Their evidence comes from the separate sketches. Ticket 20 settles the rest.

## 6. How later effects attach

**Crowded aisles**
1. Picking already reports visits per aisle.
2. A new term reads them and returns extra seconds per aisle for `picking.visit*`, which includes return visits.
3. The till adds the seconds and shows them on their own line.

In my test the added hours matched hand arithmetic, with no department edited.

**Handoff time against staffing**
1. Someone states how many seconds of each task are handoff.
2. A term removes those seconds and adds a wait that depends on staffing.
3. The solver scans for the wait that reproduces itself.

- Taking 40 s out of two tasks and putting it back changed total hours by exactly 0.0 [calc].
- **This will need your approval at that time.** Hours would then depend on worker counts, which your rule forbids today. A realistic crowding rule probably would too.

**What is recorded now to make this possible**
- a "covers handoff" mark on every task time, with the seconds shown as "unknown"
- counts by aisle, channel, day and cause
- an empty slot for added seconds at the till
- each simulated run marked with the effects already inside its times. A replayed crowded run then refused a second crowding charge.

**Limit:** effects can change times and delays. They cannot give a department a new choice, such as spreading fast items out; that needs an edit.

## 7. Left out of version one

- every interaction, and the search for balance points
- separated handoff time
- the solvers (ticket 20); only the interface leaves room for them
- repacks caused by full shelves
- ranked placement as a steady state
- more than one picker in an aisle
- shared workers
- hand-written prices in each department

**Kept in:** the day-by-day mode, because the dock spell needs it, and `confirm`, because the goal is a verified report.

## 8. Decisions for you

**A. Does splitting or repacking a pallet use up the dock's daily time?**

| option | what it means |
|---|---|
| 1. No: count the hours, but not against the daily limit (recommended) | Channel choice cannot slow the dock, and the loop stays one-way. Slightly generous to rules that split a lot. |
| 2. Yes, the same day | Most realistic if the same people do both at the door. Splitting then delays other goods, and full-shelf repacks create a same-day loop. |
| 3. Yes, against the next day's limit | A middle course. The cost is felt, one day late. |

**B. Goods still in the yard at the end have no channel. Whose work are they?**

| option | what it means |
|---|---|
| 1. Use the receiving rule being tested (recommended) | Consistent with that rule. The charge differs between rules, so show it separately. |
| 2. One fixed split for every rule | Easy to compare, but may not match what the rule would do. |
| 3. Price both extremes and show the range | Most honest and least tidy. |

**C. Where do the hours for same-day store-to-fulfillment moves appear?**

| option | what it means |
|---|---|
| 1. Their own line (recommended) | You see what using the store as storage costs. The split has four lines, not three. |
| 2. Inside put-away | Three departments, but put-away looks worse because of a stock decision. |
| 3. Inside picking | Same problem, for picking. |

**D. "Restocking follows demand": what exactly is ordered?**

| option | what it means |
|---|---|
| 1. Enough to return to the planned level, counting units still owed (recommended) | Shortages repair themselves. A large gap can flood the dock, so big refills may need pacing. |
| 2. Exactly what was ordered that day | Simple, but a shortage never heals. In an earlier toy, stock starting at 60% of plan was still at 58% a year later. |
| 3. Today's rule, after picks | Matches existing runs. The one-pass formulas would not apply. |

**Defaults unless you object**
- Owed units are filled before new orders.
- A return shares a visit with a new order for the same item, as today.
- Stock is a separate part with no labour of its own except moves.

## 9. What remains uncertain

- **Nothing here has met a real run.** My "recorded run" replayed the sketch's own output, and the toy simulator has no bins, shared items or cart swaps.
- **Today's runs cannot confirm everything.** One design's author reports, from reading the table definitions, that runs lack a first-or-return tag, a row for each reorder as it fires, and pick time split into parts. I confirmed only that owed units are merged before picking. A small recording addition is likely.
- **The simulator's rules must change first:** reorders on demand, a dock limit in seconds, shared items, and one fixed picking order.
- **Formula gaps in my own test:** misses in the spell ran 11 to 16% high, and returns 8% low at ordinary load. At 0.90 dock load, misses read 0.17 / 0.18% against 0.12 / 0.15%.
- **Speed at 400,000 items** is untested, and one row per bin is the largest list.
- **Crowding cannot be confirmed** while the simulator allows one picker per aisle.
- **Nobody knows how many seconds of each task are handoff.**
- **Adding effects together may be wrong.** If crowding and waiting multiply, they need one joint term.

**Amended 2026-12-23:** the day's order is now pick, then moves by the full cart, then reorder; the store fills fulfillment's shortage
directly. See [the seam's ticket](../issues/19-design-the-seam-between-departments.md). The sections above are as first written.
