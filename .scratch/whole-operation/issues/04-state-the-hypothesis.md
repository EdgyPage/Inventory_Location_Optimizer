# State the local-versus-global hypothesis

Type: grilling
Status: open
Blocked by: 01, 03

## Question

HITL. What exactly is compared, and what result would prove the claim wrong?

Settle: what "locally optimal" means for each department (receiving, put-away, picking), written as
a rule each could really follow; what the globally aware policy knows that they do not; which levers
move and which are held; the direction and mechanism expected; and the result that would refute it.
Prior framing: decision 14 of
[Design the standing-dock mechanics](../../inbound-optimization/issues/01-design-the-standing-dock-mechanics.md),
"two departments greedily optimizing vs a globally cost-aware policy".

From [Survey models of integrated warehouse labour](01-survey-integrated-labour-models.md): also name
the scarce resource the departments compete for, and what is expected when it does not bind.

From [Audit what code is essential](02-audit-what-code-is-essential.md): unloading has no travel term
and put-away never overlaps picking, so receiving has almost nothing to optimize locally today. Say
which costs the model must gain for the comparison to be fair, and why each is real, not added to
produce the effect.

From [Define the whole-operation objective](03-define-the-whole-operation-objective.md): no crew is declared, so crew time cannot be the scarce resource. The candidates left are the
daily dock limit and near locations. Also settle whether a missed unit is re-offered next day, as the
simulator does now, or lost: the user speaks of a "rejected order", and the two cost labour differently.
