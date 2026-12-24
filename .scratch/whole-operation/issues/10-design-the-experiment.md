# Design how the formulas are confirmed

Type: grilling
Status: resolved
Blocked by: 06, 18, 21, 24

## Question

HITL. Which warehouses, policies, run length and repeats does the experiment need, and what result
is declared a win before it runs?

Uses the predicted effect to size each comparison, excludes any the maths says cannot be detected,
and fixes the decision rule, the controls and the disk and wall budget in advance.

From [Define the whole-operation objective](03-define-the-whole-operation-objective.md): the main condition aims at every ordered unit being on the shelf. Fix here the stock level
that stands for it, how much difference in misses disqualifies a policy from winning on hours, and the
lower availability levels for the ablation.

Revised 2026-12-22: start from what is measured. Below the dock gate the order comparison has been run
at full size and is null, so repeating it needs a reason. The aisle-churn sessions registered their
predictions before each run; keep that practice.

From [State the local-versus-global hypothesis](04-state-the-hypothesis.md), to fix before any run: the margin on misses; the two demand levels, either side of the
predicted start; the two-by-two of unloading and placement rules; the demand-peak condition; the ablation
(lower availability, lost orders); and the channel rule that neither gets worse. State that turning
trucks away and extra shifts, which real sites use to relieve a dock, are left out on purpose. Report
hours per unit picked beside the total.

From [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md): three warehouses, 99% planned availability, one spell. **Ablation candidates:** the planned level
(97.5%, 99%, 99.9%; the user named it), lost orders, today's skew, store-first loading, no shared items, and
no later moves. **Control:** an equally good split made when ordering, or the unloading decision takes credit
for better stock splitting. Compare the cost of extra stock with the cost of better decisions.

## The user's direction, 2026-12-23

"I'm kind of at a loss for how to design the experiement that meaningfully tests the constraints of the
system, but a calculator gives us something to test against. maybe the simulationscan be used to test our
mathematical models."

**A frame to put to the user:** the experiment tests the maths. Each run presses one limit, the calculator
writes down its prediction and error band first, and the run can prove it wrong.

| stage | question | what is pressed | predicted first |
|---|---|---|---|
| 1. calm | does it settle where the formulas say? | nothing | stock, misses per channel, dock load |
| 2. one limit at a time | does each limit give way where predicted? | dock load near 1; shelf space at 1, 1.7, 2.4; demand | when it breaks and by how much |
| 3. the spell | does it recover as predicted? | half the dock for 10 days | backlog, recovery, extra misses |
| 4. the claim | does the cross-department rule win? | the policy, under 2 and 3 | its lead in each channel, and hours |

- A later stage runs only if the earlier one agrees within its band. If not, the maths is wrong somewhere and
  finding out where is the result. That keeps a policy win from resting on a model nobody checked.
- Standing rule kept: a run may refute a formula, never tune it. A corrected formula needs a new derivation
  and fresh seeds.
- Settle here: the error bands, repeats per stage, what "agrees" means, and the tie margin per channel.
- Known from [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md): count at least 20 days after the spell; every policy sees the same demand.

From the worker-count amendment to [Define the whole-operation objective](03-define-the-whole-operation-objective.md): every run must show that no count shaped the result, with nothing
left over in put-away and no pick cut by the end of the day. Even a fixed write-back order is one arbitrary
draw, so compare policies over several seeds.

## Reframed 2026-12-23, by the redrawn destination

Stage 4 is no longer a test of the claim. It compares each department solved alone with all solved together,
as a baseline. New to settle, from [the stocktake](../assets/formula-inventory.md):

- **How close counts as confirmed.** A starting suggestion: 2% of each department's hours, 0.1 point of
  misses, 5% of finish time, 10% of recovery days. "No significant difference" is never a pass.
- **Compare on the orders each run drew,** and test the demand formula separately, or a small store needs
  hundreds of runs.
- **Cover 20 to 30 inputs without a grid:** most time inputs only multiply counts, so confirm the counts.
- **Badges on every output:** confirmed, extrapolated, not yet checked, limit crossed, refuted. A total takes
  the worst badge among its parts.
- Only 5 of 44 formulas are confirmed, all on today's rules. "Confirmed" means it matches the simulator, not a
  real warehouse, and the report must say so.

From [Design the seam between departments](19-design-the-seam-between-departments.md): check each department's formula on the lists the run itself produced, then swap lists one at a time
to find which one causes a gap in the total. A total can look right while two departments are wrong.

From [Design the core modelling module](22-design-the-core-modelling-module.md): say for each formula what a run can test. A task time shared by the equation and the simulator is not
tested by a run; counts, order, fill and misses are.

From [Derive the hours for every department](06-derive-the-predicted-effect.md): counts to confirm, in order: packs per lot, bins per line, aisles opened, cart trips, swaps, moves. Bins that tie
on quantity are now broken by location, which opened 6% fewer store aisles than chance in the check.

## Facts gathered 2026-12-24, before the decisions

- **How much runs differ by chance.** Naive put only, usual settings. 500 items, 12 runs of 130 days, first 30 left out: the standard deviation between
  runs is 1.0% for total hours, 0.8 to 1.2% for each fulfillment department, 4.2 to 4.7% for each store department, and 0.17 points for the
  store's missed units (average 0.36%; fulfillment 0.03%, 0.01 points). 40 such runs would give the average to within about 0.3% of total
  hours, 1.5% of a store department and 0.05 points of store misses. A run takes about 20 seconds.
- **Settling.** Hours a day are level from about day 20. The store's opening stock lasts far longer: it still gives 30% of store picks in days 100
  to 130, and almost none of fulfillment's.
- **Formulas.** Of 22, 2 are ready, 13 need redoing for today's rules, 7 are missing, none is confirmed:
  [Which formulas match today's rules](../assets/formulas-under-todays-rules.md). Some counts must be saved with a run first.
- **Inputs.** 110, of which 35 of the 40 task times only reprice work already counted, if the items stocked, the bins and the schedule stay the
  same: [Every input of the operation](../assets/input-table.md).

## Decided by the user, 2026-12-24

- **Closeness is measured with intervals, not fixed percentages.** "use confidence intervals and stats to measure chance without hard coding percent
  difference rules". This also removes the 0.1 points and 1% first offered for a win.
- **Churn is to be modelled, not waited out:** "How do we set what the churn rate is mathematically?" See
  [Churn as a calculation, and confirming with statistics](../assets/churn-and-statistics.md).
- **40 repeats, a fixed number,** on the 500-item site, first 30 days left out.
- **A day-by-day calculation on averages is allowed** where no formula works, tried second and labelled. It was offered as having no random draws.
- **Inputs are varied one at a time,** low, usual and high, starting with least stock, spread of units on a line, transit and dock load. The spread
  of units on a line becomes a setting.
- **Daily order lines vary by pure chance** in both channels as the usual value; then the spread between runs is measured again.
- **The bad dock spell waits** for a second round.
- **A mixed result is a trade-off, not a win:** fewer hours with misses unclear or higher. Show the hours saved, the most extra misses it could cause and
  how many hours a missed unit would have to be worth before it stops paying. The user judges. A plain win needs clearly fewer misses in one
  channel, with neither the other channel's misses nor total hours clearly higher.
- **Strategies are compared over 360 days,** reported by period, so the early cost and the settled result both show. Formulas are checked over 130 days.
- **The item-by-item churn calculation may use random orders,** with fixed draws and its own error range shown.

## Answer

A formula is checked with 40 runs of 130 days and reported as an average error with an interval, never as right or wrong. A strategy is compared with the naive
put over the same 40 sets of orders for 360 days, all intervals made together. Which goods are new is predicted from the inputs, item by item.
Missed units come first, and a saving in hours that may cost misses is shown as a trade-off. The method and its evidence:
[Churn as a calculation, and confirming with statistics](../assets/churn-and-statistics.md). Which formulas to redo, and in what order:
[Which formulas match today's rules](../assets/formulas-under-todays-rules.md). The warehouses and the stock-level ablation stay as set in
[Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md); the values of the inputs are for
[Give every input a value, a spread and a certainty](21-give-every-input-its-variation.md).
