# State the local-versus-global hypothesis

Type: grilling
Status: open
Blocked by: 01, 03

## Question

HITL. What exactly is compared, and what result would prove the claim wrong?

**What is already known** (map Notes; revised 2026-12-22 after the merge). Under staffed crews, the
order trailers are unloaded in changes labour only when the dock is overloaded. That sharpens the
claim and also threatens it: an overloaded dock leaves goods standing, and the objective puts goods on
the shelf first.

Settle:

1. **When is the dock overloaded?** Always (then misses grow without end), or in spells such as a peak
   week, with slack enough over the run to catch up. Only the second lets both the claim and the
   availability aim hold.
2. **What is chosen?** Whole trailers, or also the order within one. Below the gate only the second was
   predicted to win anything.
3. **What does "locally optimal" mean** for receiving, put-away and picking, as a rule each could
   really follow? Unloading has no travel cost in the model, so receiving has little to optimize in
   hours; its natural local goal may be trailer waiting.
4. **What does the globally aware policy know** that they do not, and which levers are held still?
5. **Is a missed unit re-offered or lost?** The simulator re-offers it; the user speaks of a "rejected
   order". The two cost labour differently.
6. **Which result refutes the claim?** Earlier results already refute it at reference demand.

Any cost added to the model must be real, not added to produce the effect.

Inputs: [Define the whole-operation objective](03-define-the-whole-operation-objective.md) (no crew is
declared, so the scarce things are the dock limit and near locations);
[Survey models of integrated warehouse labour](01-survey-integrated-labour-models.md). Prior framing:
decision 14 of
[Design the standing-dock mechanics](../../inbound-optimization/issues/01-design-the-standing-dock-mechanics.md).
