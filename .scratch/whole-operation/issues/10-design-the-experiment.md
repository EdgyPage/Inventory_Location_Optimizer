# Design the experiment

Type: grilling
Status: open
Blocked by: 04, 06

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
