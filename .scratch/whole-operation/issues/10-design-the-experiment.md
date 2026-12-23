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
