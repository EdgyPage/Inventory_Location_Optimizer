# Design how the formulas are confirmed

Type: grilling
Status: open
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
