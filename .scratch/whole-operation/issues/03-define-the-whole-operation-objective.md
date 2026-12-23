# Define the whole-operation objective

Type: grilling
Status: open

## Question

HITL. How do pick availability, picking time and whole-operation labour hours combine into one
objective for choosing what to unload?

This reopens a decision on purpose. On 2026-08-29
[Define the inbound objective](../../inbound-optimization/issues/10-define-the-inbound-objective.md)
made the objective expected future put + pick hours, and made on-shelf availability a reported
number, "never a target or selection metric", because demand already released is past work. The
claim of 2026-12-22 puts availability back in. Settle:

1. Is availability a constraint (fewest hours at a promised first-time completion), a price (a
   missed pick costs the hours of its re-offer), or a second axis shown beside hours?
2. That ticket dropped unload hours because ORDER does not change them. Does that still hold when
   the claim is about the whole operation and crews can shift between departments?
3. Is the number total worked hours, paid hours (idle included), or both?

From [Audit what code is essential](02-audit-what-code-is-essential.md): today's unload rule has no
term for an empty shelf, and a missed pick is carried to the next day, so a stock-out costs labour
only as an extra visit, if that. If availability is to matter, this ticket has to say what a miss costs.
