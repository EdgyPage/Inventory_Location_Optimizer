# Derive the predicted effect of a policy

Type: prototype
Status: open
Blocked by: 03, 05

## Question

HITL. Given the ratios, how large should the labour difference between two policies be, and over how
many days does it become visible?

Build a rough calculator to react to: the share of picks served from goods a policy placed, as a
function of time and demand skew; the largest saving available per such pick; their product as the
predicted effect; and the run length needed to detect it given batch-to-batch noise. Check it once
against an archived run if the data drive is attached. It replaces the map's one-rate estimate.

From [Define the whole-operation objective](03-define-the-whole-operation-objective.md): predict necessary hours per department for the same total work, including the calculated
hours for work left at the end, together with the expected misses.
