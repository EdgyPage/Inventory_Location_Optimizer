# Compose costs from actions

Type: grilling
Status: resolved
Blocked by: 18, 19, 22

## Question

HITL. What are the small actions every task is built from, how do they combine into a task's time and throughput,
and what must the data model hold to track them?

User, 2026-12-23: "As we're going through this, we may want to rethink and generalize the costs as composed
actions of formulas. For example, a pick task is composed of subelements and packing is composed of those
subelements and there's some way to model the throughput of composed actions or speeds. I feel like the data
modelling portion of this is going to (rightfully) become a larger part of this project than first intended and
that better aligns with where we need to go in terms of composability and tracking."

**Why now:** the hours equations should be written as combinations of actions, not as whole-task formulas to be
taken apart later.

**What exists**

- The cart swap is already built this way: walk, climb, drop, collect, each with its own spread
  ([Model the cart swap](18-model-the-cart-swap.md)).
- A pick is one fixed time per visit, a time per item, and a weight and volume term, scaled by height. Which
  physical actions the fixed time covers is not written down anywhere, and handoffs are inside it.
- The two channels charge very different handling for the same small item. Checked in the code's settings:

  | weight, volume | store, seconds each | fulfillment, seconds each |
  |---|---|---|
  | 2.5, 500 | 8.6 | 1.2 |
  | 5, 1,000 | 13.5 | 1.7 |
  | 20, 2,000 | 59.6 | 2.8 |

  The user chose each channel's own times. Actions would show what makes them differ.

**Settle**

1. **The list of actions,** such as walk, reach, climb, grab, place, scan, drop, collect, and how small to go. Too
  fine and no value can be sourced; too coarse and nothing is shared.
2. **What an action holds:** its formula, natural variation, uncertainty, source, what it depends on (item, bin,
  channel, cart), and whether it includes a handoff.
3. **How actions combine.** One after another: times add. So do their variances, but only when the actions are
  independent; one heavy item slows several of them together. Repeated: by a count that itself varies. Some may
  overlap.
4. **Throughput:** what a task's time gives for units an hour, and what several lanes or a slowest step do to it.
  Worker counts set speed of finishing, never cost.
5. **Each channel's own values:** the same action with different numbers, or a different action?
6. **Packing.** The user names it as a task, but no packing department is modelled; today only repacking at
  receiving exists. In or out of the first version?
7. **The data model:** actions, tasks, inputs, sources, lists and traces, and what a simulation run must record to
  be compared action by action.
8. **Size.** The user expects the data model to grow, and also asked for a medium effort with light models. Say
  what the first version leaves out.

**A lead worth checking:** time-study methods used in industry build task times from standard small motions, so
they may supply sourced values for grab, reach and walk, where today everything is assumed.

## Answer

Resolved 2026-12-23 with the user. Proposal, combination rules, data model and evidence:
[Costs composed from actions](../assets/cost-actions.md). Where they differ, this Answer holds.

**Times are DESIGNED, not measured.** User: "I don't care too much about the findings so ong as our times are
internally consistent. I would have to make decisions or infer from yet undefined params eg slow picker, fast
picker on where to pull the levers on each component of a pick time. I designed the times to be legible as seconds
and to have a certain 'obvious' quality t optimize against ie weight and height. Real times would have to be
inferred from data I do not yet want to simulate or look up." The source word is "designed", the present values
stay, and the test is that they agree with each other. The outside evidence is kept in the asset, not used.

**Actions:** walk, lift, stop, move by hand, label, equipment move, drop cart, collect cart. Each has its own time,
spread and source, and a pace that is 1 for now, so slow and fast workers can be added later.

| task | made of |
|---|---|
| pick | walk + lift + height factor x (stop + items x (label + move by hand)) |
| put away, not a pallet | the same, one item at a time |
| put away a pallet | walk + lift + one equipment move |
| pack at the dock | items x packing time |
| cart swap | as [settled](18-model-the-cart-swap.md) |
| unload | not modelled |

**Decided**

1. **High shelves slow work at the bin** as well as costing lift time: factors 1, 1.2, 1.4 stay. The lift of a
   fulfillment worker is a reach up a 6 ft shelf, so its faster speed is not an error. The 0.5 s per item is
   labelling only, since moving by hand includes placing.
2. **A pallet moves as a group; anything else moves one item at a time.** Weight does not matter to a pallet move,
   height does: "It takes longer to set up moving a palet 40 feet than 4.can be linear relationship for simplicity
   but this is a seam to make." Start: 30 s + 1.5 s per ft, so 36 s at 4 ft and 90 s at 40 ft. The height factor is
   not applied on top. Behind a seam, so another formula can replace it.
3. **Unloading is not modelled:** "It's effectivy a constant that can't be optimized against." It shows as "not
   modelled", never 0 h. The dock's daily limit counts pallets.
4. **A trailer empties last in, first out.** User: "unload trailers should be unoaded in lifo order as the orders
   are backfilled in to the trailers. Firs tthing that needs to be restocked is the farthest in the traier. We
   can't pick what to unload first and the unload trailer class wil need to have an internal counter to show which
   items to unload and pack first." `Inbound/trailer.py` already keeps such a counter (`pending`, `taken`) but
   takes first what was loaded first.
5. **Packing depends on the item** by a yes/no test for "arge and awkwardy shaped objects that takes in to account
   the weight of the item or how 'boxy' a package is. long rectangles face a penaty over a certain threshold and
   ratio between the sides." In the repo's equation text, which runs:

```
longest  [in] = max(a, b, c)
shortest [in] = min(a, b, c)
long          = cases(cases(1 if longest / shortest >= max_ratio, else 0) if longest >= max_side, else 0)
heavy         = cases(1 if weight >= max_weight, else 0)
awkward       = max(long, heavy)
pack     [s]  = per_item * (1 + penalty * awkward)
```

   Starting numbers, for the user to change: 5 s an item, doubled when awkward; long is 24 in or more AND at least
   3 times its shortest side; heavy is 50 or more. On a rebuilt catalogue that marks 42% of store items (20% long,
   22% heavy) and no fulfillment item. Limits of 30 in and 4 times mark 32%.

**What this changes elsewhere**

- **The unloading choice is now only which trailer,** then which channel gets a shared item at packing. Choosing
  pallets inside a trailer is gone, and with it the rule about taking needed pallets first.
- **The most urgent goods come off last.** On a day when the dock runs out, a part-emptied trailer still holds what
  was ordered first. Loading in reverse would fix that, but it is the supplier's choice, so it is a later lever.
- **Rough policy comparisons made so far are void:** they charged store freight 14 to 17 times the dock time of
  fulfillment freight and let a crew choose pallets. "The channel choice does nearly all the work" must be tested again.

**Added 2026-12-23:** the "stop" action includes walking from the dock to an aisle and between aisles, by the user.
