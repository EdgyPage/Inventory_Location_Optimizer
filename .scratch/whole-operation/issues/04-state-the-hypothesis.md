# State the local-versus-global hypothesis

Type: grilling
Status: resolved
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

## Answer

Resolved 2026-12-22 in two rounds with the user, who accepted every recommendation. Evidence:
[Facts behind the local-versus-global hypothesis](../assets/hypothesis-facts.md).

**The hypothesis, in two halves:**

- **A. Goods on the shelf.** Choosing across departments keeps more goods on the shelf than the best
  combination of department rules, without using more necessary hours.
- **B. Misleading measures.** Judging a policy by one department's hours picks a different winner than
  judging it by the whole operation, and the wrong one.

This restates the user's first wording, which led with lower hours. Unloading choice alone was found to
move hours by about 0.1%, so a claim that it lowers them would probably fail. Hours are still measured.

**What is compared**

1. **Levers:** the unloading rule and the placement rule, varied separately and together.
2. **The dock:** one planned spell at reduced capacity, then time to recover. A demand peak is a second
   condition, because it also causes misses no unloading rule can prevent.
3. **The unloading choice:** which trailer, and the order of goods inside it. Not any pallet in the yard.
4. **Department rules:** receiving has two, first come first served and most units per dock hour;
   put-away takes the nearest, lowest bin; picking has no real choice, and the write-up says so.
5. **Put-away works in the order goods come off the trailers**, give or take a few, for every policy. Any
   benefit from ordering belongs to the unloading rule.
6. **The cross-department policy may know** each trailer's contents, shelf stock, free bins, usual sales
   rates and yesterday's misses. A version that sees future orders is a ceiling only, never recommended.
7. **A missed unit is retried the next day.** Each first-time miss counts once, and its delay is reported.
   Lost orders are part of the ablation.
8. **The channels are judged separately and neither may get worse.**

**What proves it wrong**

- **A** is wrong if the cross-department policy does not beat the BEST department combination on misses by
  a margin set before the run, or needs more hours to do it. A tie counts as wrong.
- **B** is wrong if every single department's hours pick the same winner as the whole operation. A tie
  counts as wrong.
- **A need not hold at today's demand.** The formulas must predict beforehand the demand level where it
  starts to hold; one level below and one above are then tested. If that level lies nowhere in a
  realistic range, A is wrong.

**Known risks.** In a rough model, need-first tied simple rules at today's demand, so A may fail there.
Its lead over them at higher demand is untested at this warehouse's stock. B already has support from one
fulfillment placement rule (0.07% on picking, 6.2% in total with a range of 0.3% to 13.3%), but put-away's
own hours find that rule too, so B is about measuring by one department, not proof of a conflict.

## Amended 2026-12-23

By [Choose the ratios that define a warehouse](05-choose-the-scaling-ratios.md), with the user. Both halves and what refutes them stand.

- **A third lever:** which channel gets a shared item, varied separately from the unloading order.
- **Receiving's rules for a shared item:** top off fulfillment and send the rest to the store (the user's own
  rule), or send it to the emptier shelf. The best department combination is chosen from these as well as
  first come first served and most units per dock hour.
- **The unloading choice** includes taking the needed pallets and leaving the rest, at the cost of the door.
- **Moving overflow** from store to fulfillment is a fourth kind of necessary hours.
- **Evidence:** the channel choice is the first lever with a clear lead in a rough model, mostly in
  fulfillment against the emptier-shelf rule. Some versions took goods from the store, which the rule that
  neither channel may get worse forbids.

**Amended again 2026-12-23** by [Model the system's limits and steady states](17-model-the-limits-and-steady-states.md): the shared-item department rules are the proportional split and evening
out the gaps, with the top-off rule reported. In each channel the comparison is with the best of them there.
First-half evidence now exists on misses in a rough model, and none on hours.

## Superseded in purpose, 2026-12-23

User: "I would like a cosed form optimization solvers for this. whtehter or not that backs up my suspiciion of
greedy vs global optimization is a motivation for this effort, not a hypothesis I'm explicitly testing. Though
it would be a good baseline. we may wat to design this as a seam between the departments so we can extend the
cosed form matrix and interaction effects between departments and proccesses at a later date, but not now."

- **No longer a test.** Nothing here has to be proved or refuted, and no margin or tie rule decides the project.
- **Still used:** the department rules, what each may know, the dock spell and the rule that neither channel
  may get worse. They define the baseline comparison: each department solved alone, against all solved together.

**Amended 2026-12-23** by [Compose costs from actions](23-compose-costs-from-actions.md): point 3 no longer holds. A trailer empties last in, first out, so the unloading choice is
which trailer only. "Most units per dock hour" becomes most units per pallet.
