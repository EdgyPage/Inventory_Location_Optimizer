# Design the seam between departments

Type: grilling
Status: open
Blocked by: 03, 17

## Question

HITL. What exactly passes between departments, so that each has its own equations and solver, and
interactions can be added later without rewriting them?

Settled with the user, 2026-12-23: "we may wat to design this as a seam between the departments so we can
extend the cosed form matrix and interaction effects between departments and proccesses at a later date, but
not now." In the first version only the physical handoffs cross it:

| from | to | what is handed over |
|---|---|---|
| unloading | put-away | which goods, for which channel, on which day |
| put-away | picking | which shelf each item is on, and how much is there |
| picking | reordering | what was picked, and what was missed |

Without these, solving departments alone or together would give the same answer by construction.

Settle: the exact quantities in each handoff, and whether they are averages, spreads or whole distributions
(misses need more than an average); how the loop closes, since reorders return as unloading; where a later
interaction such as crowded aisles, shared workers or one department waiting for another would attach; and
how a department is swapped for a better formula or for simulated values. Same-day moves and misses belong to
which department? Use `codebase-design`.

**Handoff time, from the user, 2026-12-23:** "as of now, I baked in the handoffs in to the calculation times
for a task. In the furture, we 'll need to abstract this as the equilibrium point between interation effects
and staffing mmatrices, but not now"

- **First version:** the seam passes goods and stock and adds NO time of its own. The time to hand over is
  already inside the task times, so a separate charge would count it twice.
- **Later:** handoff time comes out of the task times and becomes where interaction effects and staffing
  settle against each other. Leave a place for it: record, per task time, that it includes a handoff, so the
  two can be separated without redoing the department's equations.
