# Limits and steady states: equations and evidence

For [Model the system's limits and steady states](../issues/17-model-the-limits-and-steady-states.md).
Derived 2026-12-23 at `2447ea56` in four parts, each checked by a second reader that re-derived it, then
combined. To see it move, open [the calculator](limits-calculator.html).

Labels: [V] read in code, [R] recorded, [C] calculated, [T] seeded throwaway model, not the simulator,
[P1] to [P4] a checked part, [A] assumed. "Points" are percent of units demanded. Triples are today, slow
commercial, parts site. Nothing here is fitted to a run. **Labour hours were not computed.**

**Rechecked separately:** the calculator is a second implementation of E2 to E8, E10 and E11 and agrees with
the first to about 1% on stock, shelves, misses and recovery, and to 3% on dock load. The slow-commercial
comparison in section 4 was rerun with 6 new seeds: with equal lines the joint rule removes 0.42 / 0.17
points (store / fulfillment) against the proportional split and 0.73 / 0.10 against levelling the gaps; with
stock placed by sales rate it is 0.09 and 0.05 points WORSE on the store and 0.38 / 0.19 better in
fulfillment. The top-off rule was the weakest department rule on the store both times.

## 1. One equation set

### Symbols
| symbol | meaning, unit | today, slow, parts |
|---|---|---|
| N; σ | items; share of items sellable in both channels | 400,000; 0.57 |
| k_S, k_F | demand multiple per channel | 1,1; 4,3.3; 8,7 |
| Λ_S, Λ_F | order lines/day = 588.65·k_S, 2,903.19·k_F [R] | |
| r_S, r_F | lines/item/day for one item; means Λ_S/N, Λ_F/(σN); capped at 0.9 with the total kept | 0.0015, 0.0127 at k=1 |
| q; e | units on a line, max(1, Poisson(λ)); its mean λ+exp(-λ). λ uniform on 1-20 in the calculator | mean 10.5 |
| U_S, U_F | units/day | 5,833 and 30,579; 23,330 and 100,888; 46,652 and 214,033 [C] |
| K; ℓ | order-to-shelf delay, whole days; its mean | 1.766 |
| Q; P; T | shelf level; transit allowance; T = Q+P, units | |
| f; C_d | stock in average lines; coverage, days | C_d = 10 [V] |
| m_c(A) | first-time missed share in channel c when goods arrive A days late | |
| ρ; c; L_s | ordinary dock load; share of dock capacity lost; spell length, days | 0.75; 0.5; 10 |
| D; S; W | doors; 28,800 s/day; unload work, s/day | |
| κ | overlap constant, days² | 2.513 |
| φ | how much a receiving rule lends from store to fulfillment | see E6 |
| w | store protection weight in the split | |
| u_i; h | fulfillment units/day of item i that is held; stocked share of store items | |

### Equations and test values

**E1. Site balance.** For each shared item, y_S + y_F = O + u.
- y = shortfall below the planned level; O = goods on order; u = shortfall not yet ordered.
- The channel choice does not appear, so it cannot change reorders or dock load.
- This needs reorders to follow demand, not picks, and one unload time per item. Today's code reorders after picks [V, `inventory_reorder.py:246-274`, by P2's checker], which breaks it.
- Exact when every unit taken is reordered.

**E2. Misses.** m(A) = Σ r·E[(q − (T − D_A))⁺] / Σ r·e
- D_A is the units on N earlier lines still open. N = Σ over u≥1 of independent Bernoulli(r·P(K+A ≥ u)).
- This is `coverage._served_under_lead` with two corrections: at most one line per item per day, and each earlier line on its own trailer. The repo version gives all earlier lines one shared delay and so overstates misses on fast items.
- Toy, planned 1.00%: store 0.99-1.02%, fulfillment 0.97-1.02% [T, orders kept separate].

**E3. Stock for the planned level.** Two rules:
- *Equal lines* (repo): Q = max(⌈f·e⌉, round(C_d·r·e)), P = round(r·e·ℓ), with f solved so that m(0) = 1 − plan.
- *By sales rate*: add units in order of r·P(q > n − D) until m(0) = 1 − plan.

| 99% planned [C] | today | slow | parts |
|---|---|---|---|
| f store, fulfillment | 1.64, 2.00 | 1.88, 2.05 | 2.00, 2.00 |
| equal lines, M units store + fulfillment | 7.1 + 4.9 | 8.1 + 5.2 | 8.5 + 5.5 |
| by sales rate, M units | 5.2 + 3.3 | 5.5 + 3.7 | 5.8 + 4.2 |
| items left unstocked by sales rate, store, fulfillment | 9%, 7% | 9%, 5% | 6%, 4% |

- On the generated catalogue, store units are about 5% lower, because furniture lines are small.
- Totals at 97.5% are 9.9 | 10.8 | 11.4 M. At 99.9% they are 17.3 | 19.4 | 20.5 M (equal lines).

**E4. Dock.** W = 12.1·U_shared + 112.5·U_large; ρ_dock = W/(D·10·S); D = W/(0.75·10·S)
- The coefficients are averages over the generated catalogue at the repo's prices, not fitted to a run.

| | today | slow | parts |
|---|---|---|---|
| load on 4 doors, exact sum | 0.58 | 2.20 | 4.37 |
| doors for 0.75 | 3.1 | 11.7 | 23.3 |
| trailers/day | 19 | 68 | 139 |

- E4 is within 4% of the exact sum. P2's version of that sum missed recorded runs by −5% to +16%.
- If shared goods use fulfillment's unload price, load is 0.35 | 1.44 | 2.72. With the store's price it is 0.78 | 2.90 | 5.81.

**E5. Doors held.** Longest average door time = o/ρ, where o ≈ 1.0 h is the unloading time per trailer.
- That is 1.33 h in all three warehouses. Plan on about 1.2 h, because the queue is already near-unstable at the limit.
- Doors sized to load hold o/(ρ·8 h) = 0.17 days of arrivals, against a 3.3-day backlog. Choosing pallets inside docked trailers therefore adds almost nothing.

**E6. Steady-state misses by receiving rule.** Extra store delay for a shared item: A = φ·κ·(1 + 0.47·r_F)·r_F·E[min(q,q′)]/e days. Put it into E2.
- κ = E[K(K+1)]/2 − E[(K−K′)⁺].
- φ = 1 for top-off, 0 for a proportional split, about 0-0.4 for levelling the two gaps, about 0.3-0.6 for filling the bigger gap first.

| whole-store misses, % | today | slow | parts |
|---|---|---|---|
| top-off, formula | 1.06 | 1.37 | 1.72 |
| top-off, my toy | not run for separate stock | 1.31 | 1.63 |
| top-off, P1's longer toy | 1.09 | 1.54 | 2.28 |
| levelling the gaps, my toy | 1.02 | 0.95 | 0.99 |
| bigger gap first, my toy | 1.07 | 1.07 | 1.20 |
| proportional, my toy | 1.00 | 0.90 | 0.90 |

- Fulfillment stays at 0.96-1.02% under every rule.
- Error: 5% high to 25% low. It holds up to a popularity correlation of about 0.7. Above that it overstates.

**E7. Shelves.** bins_F = Σ⌈Q/m⌉ with m = 1, 2, 3, 4, 6 units per bin at 18.7%, 42.2%, 26.6%, 11.4%, 1.1% of items. bins_S = 0.30·N·h + 0.245·(store units).
- Divide by today's 1.182 M and 1.079 M bins (P2's calculated present need, not a count).

| ratio | today | slow | parts |
|---|---|---|---|
| fulfillment, equal lines | 2.2 | 2.3 | 2.5 |
| fulfillment, by sales rate | 1.5 | 1.7 | 1.9 |
| store, equal lines | 1.6 | 1.9 | 1.9 |
| store, by sales rate | 1.25 | 1.3 | 1.4 |

- The fulfillment form matches the catalogue count exactly. The store form is within 2%.
- The store ratio assumes the store holds 99% of every item by itself, so it is an upper case.

**E8. Fulfillment kept at today's size, no later moves:** misses [C]
- by sales rate: 4.4% | 6.0% | 7.8%, with 25-30% of shareable items unstocked
- equal lines cut evenly: 18% | 17% | 17%

**E9. Busiest aisle, share of one picker's day** [P2]. Store ≈ 0.06·k_S^0.74 (upper side): 0.06 | 0.17 | 0.28. Fulfillment ≈ 0.012·k_F^0.70: 0.01 | 0.03 | 0.05.
- These curves summarise P2's calculation with random placement. The one recorded aisle was 25-35% higher.

**E10. Spell.**
- Backlog B = L_s(ρ − 1 + c) days of capacity.
- Longest wait = L_s(1 − (1−c)/ρ).
- Mean recovery = B/(1−ρ).
- Recovery quantile = x² − L_s, with x = [zs + √(z²s² + 4(1−ρ)cL_s)] / (2(1−ρ)), s = 0.24ρ, z = the normal quantile.
- Values for all three warehouses: 2.5 days, 3.33 days, 10 days, 14.6 (90th percentile), 19 (99th).
- Toy: backlog 2.3-2.7 days, recovery 9.0-11.2 days. Formula means run about a day low. Valid only when 1−c < ρ < 1.

**E11. Extra misses in the spell under arrival order.** X = average over spell plus recovery of m(A(t)) − m(0), with A(t) from E10.

| points, store / fulfillment | today | slow | parts |
|---|---|---|---|
| equal lines | 0.71 / 1.78 | 1.35 / 2.33 | 1.74 / 2.43 |
| by sales rate | 0.16 / 0.84 | 0.44 / 2.47 | 0.79 / 4.71 |

- Toy, slow: 1.11 / 2.14 and 0.32 / 2.17. The formula runs 8-22% high with equal lines and 14-38% high by sales rate.

**E12. Bound on the prize over arrival order.** Bound = X (all demand) + gain from one pooled shelf where owed units do not use up stock.
- 99%: 2.5 | 3.0 | 3.2 points. P3's toy gave 2.2 | 2.7 | 3.3.
- 97.5%: 4.8 | 5.4 | 5.6. 99.9%: 0.6 | 0.8 | 0.9.
- It is loose: it covers the site total, ignores the no-harm rule, and is measured against arrival order, not the best department pair.

**E13. Same-day moves, store to fulfillment.** Units moved ≈ the fulfillment misses of its own shelf, from E2 or E8. Extra work ≈ 67 s per unit moved [P4].
- Slow commercial toy: 1.7-1.9% of fulfillment units moved during the spell, about 34 hours a day. Fulfillment misses fall to 0.08%.

**E14. Cross-department rule.** Rank goods by expected misses avoided per dock second. Give each shared unit to the channel with the larger value, counting the store's side w times.
- Value = expected misses over the next H days, with **H = the order-to-shelf delay (2 days)**.

### Which limit breaks first
| | today | slow | parts |
|---|---|---|---|
| building unchanged | fulfillment shelves 2.2, store shelves 1.6; dock 0.58 is fine | fulfillment shelves 2.3, dock 2.2, store shelves 1.9 | **dock 4.4**, fulfillment shelves 2.5, store shelves 1.9 |
| shelves and dock resized | dock, at 1.33× design demand (1.23× with the recorded 8% pack loss) | same | same |

- The resized order follows from choosing 0.75 dock load against 5% spare shelves. Part-packs also use that 5%, so shelves could still bind first. That was not computed.
- The aisle limit never binds.

## 2. Contradictions between parts
| question | right answer | how I know |
|---|---|---|
| Stock for 99% (P4: 13.8 / 18.1 / 21.4 M, P2 lower) | About 12.0 / 13.3 / 14.1 M. P4 dropped the 10-day coverage rule; both used the shared-delay law | Corrected law gives 1.0% in my toy |
| Pallet order or channel split (P4: order; P3: split) | **Split**, against the best department pair | Need-first order with the same split adds 0.00-0.04 points [T]. Order matters only against arrival order |
| Does the joint rule win? (P3: small win; P4's checker: a tie by sales rate) | Both were seeing a weak rule. With a 5-day look-ahead it **loses** by sales rate; with the 2-day delay it does much better | Section 4 |
| "Emptier shelf costs the store nothing" (P1) | True for a proportional split and nearly true for levelling. Filling the bigger gap first costs 0.1-0.3 points | E6 table |
| Loan constant, 3.0 or 2.5 | 2.51, growing with fulfillment sales rate | Recomputed; toy fits |
| Four doors at every demand (P3) or doors sized to load (P2) | Sized to load. P3's conclusion survives: 0.17 days held against 3.3 | E5; my toy used 2, 6-7 and 13 doors |
| Overnight refill saves stock (P4) | No. It misses 3-10% and moves 80-92% of fulfillment units | P4's checker; not rerun |
| "Fulfillment shelves first in all three" (P2) | Not for an unchanged parts site: the dock is further over | E4 against E7 |

## 3. Starting values in ticket 05
| value | verdict |
|---|---|
| dock load 0.75 | **Workable.** At 0.85 the 90th percentile of recovery is about 35 days. Three doors give about 0.78 today, so declare the limit in seconds, not doors |
| half capacity, 10 days | **Workable**, not unique. Count at least 20 days after the spell |
| 75/20 skew | **Incomplete.** Two popularity curves both fit it, yet P1's extra store stock to repair top-off at the parts site is 25% under one and 4% under the other. A second point is needed, such as the share of lines on the top 1% |
| 99% planned | **Reachable**, but not on today's shelves |
| delay 1.77 days | **Confirmed**: 1.766 |
| 57% shareable | **Confirmed** by redraw [P4] |
| "today's dock load is about 0.50" | With shared items and four doors it becomes 0.58, or 0.35-0.78 depending on the unload price |

## 4. Can the first half of the hypothesis hold?

**On misses, yes with the repo's stock rule.** Fresh seeds, 2-day look-ahead, w = 3, doors held until empty. Department pairs use most units per dock second. Change in points, store / fulfillment (spread between seeds in brackets):

| equal-lines stock | against proportional split | against levelling the gaps |
|---|---|---|
| today | −0.16 (0.08) / −0.12 (0.03) | −0.26 / −0.09 |
| slow | −0.37 (0.10) / −0.18 (0.04) | −0.65 / −0.12 |
| parts | −0.54 (0.16) / −0.22 (0.04) | −1.21 / −0.14 |
| slow, unrelated popularity | −0.27 / −0.06 | −0.26 / −0.05 |
| slow, the other skew curve | −0.02 (0.04) / −0.26 | −0.13 / −0.19 |

**By-sales-rate stock makes it fragile:**

| by-sales-rate stock | against proportional split | against levelling the gaps |
|---|---|---|
| today, w = 5 | 0.00 / −0.10 | 0.00 / −0.07 |
| slow, w = 3 | **+0.09** / −0.33 | +0.05 / −0.17 |
| slow, w = 5 | 0.00 / −0.25 | −0.04 / −0.08 |
| parts, w = 3 | **+0.23** / −0.86 | +0.07 / −0.32 |
| parts, w = 5 | +0.01 / −0.62 | −0.15 / −0.08 |

**What this means**
- The channel split does most of the work. With receiving's own pallet order and only the split changed, slow commercial still gains −0.27 / −0.15.
- With equal lines the lead appears at today's demand, so the "level where it starts to hold" may be at or below 1×. Ticket 04 needs that level predicted first. Lower demand was not tested.
- The usable range of w is narrow. With equal lines, w = 5 already gives up the fulfillment gain and w = 8 harms fulfillment. No formula for w exists.
- With same-day moves fulfillment is nearly perfect either way. The lead is then on the store only: −0.34 at slow commercial.
- In the toy, 3-5 paired repeats would detect the equal-lines leads. The real simulator will be noisier.
- **What could still refute it:** hours. Splitting lots adds 3-6% more put-away trips, about 0.2-0.4% of put and pick hours [P4's checker, for the emptier-shelf split]. If the joint rule splits as much, it could fail "no more hours" as written.
- The second half of the hypothesis was not examined.

## 6. Still unknown
- **Hours** for every policy: extra put-away trips, moves, longer walks from more stock, and the charge for yard goods with no channel yet.
- **How far the same items are popular in both channels.** No source. I used 0.7 and checked 0; identical popularity was not rerun with the improved rule.
- **The shape of the skew** beyond 75/20.
- **A formula for the store weight w**, and a prize bound that respects the no-harm rule.
- **Bins in the spell.** The toy has no bins, aisles, put-away order or pack splitting, and it ran unlimited shelves only.
- **Toy cost data.** Its unload seconds come from an earlier sketch and give about 45% less work at slow commercial than E4. The dock is scaled to 0.75 either way, but the mix of large and small goods differs.
- **Part-pack bins at 99%**, not run through `fragmentation.py`.
- **Items selling more than 0.9 lines a day** are capped. This matters most at the parts site.
