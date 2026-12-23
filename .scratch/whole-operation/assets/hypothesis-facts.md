# Facts behind the local-versus-global hypothesis

For [State the local-versus-global hypothesis](../issues/04-state-the-hypothesis.md). Gathered
2026-12-22 at `2b2f5f46` by five readers, each checked by a second that tried to refute it, then
cross-checked. **[R]** recorded result, **[C]** read in code, **[M]** rough throwaway model, not the
simulator, **[S]** public source. The run databases were not reachable.

## The dock

- **[C]** Demand has one constant mean per channel with independent daily noise (spread a third of the
  mean on the store, a quarter on fulfillment). There is no peak, season or weekday feature.
- **[R]** Short overloads that clear within days already happen at reference demand: Experiment 9's yard
  swings between about 10 and 26 trailers, and 15 to 17 of 40 days end with work left. Picking hours
  still differed by only 0.15% across ten rules. A long spell that later clears is untested.
- **[R]** Past the gate (load 1.07, 400,000 SKUs) waits climb and do not recover. The saving there, 0.4% to
  0.9%, is picking hours only, on 3 of 6 independent arms (two of the eight are duplicates).
- **[S]** Overload for hours is ordinary; for days it is an event. Sites often turn trucks away or add
  shifts. No source gives a frequency or size.

## What each department can choose

- **Receiving:** which trailer. The order inside a trailer has a slot in the code but only one rule,
  arrival order. Unloading a pack costs the same in any order, so its own goal is waiting time or units
  cleared per dock hour.
- **Put-away:** which bin. Nearest and lowest.
- **Picking:** only which picker takes which aisle, which leaves hours almost unchanged.
- **[R]** Put-away and picking mostly want the same bins. In fulfillment the picker walks the whole
  one-way lane anyway, so depth costs picking nothing and costs put-away on every trip.
- **[R]** Judged on picking alone, the `rank_minlabor` placement rule looks worthless in fulfillment
  (0.07%, interval -0.06 to 0.20). It cuts put-away 13.5% (3.8 to 23.5) and the three-department daily
  median 6.2% (0.3 to 13.3). Random start, Experiment 9. This shows a one-department MEASURE misleading,
  not two departments in conflict: put-away's own best choice finds the same rule.

## What a miss does

- **[R]** With the dock keeping up, 2.7% to 2.9% of ordered units are missed on both channels, against
  about 2.5% planned (department-calibration 46).
- **[C]** Re-offered misses are picked later. Lost misses are never reordered, so a policy that misses
  more looks cheaper in all three departments. The switch exists (`ROLL_OVER_UNPICKED`), off by default
  and on in the calibrated era.
- **[M]** First-time availability of 99% needs about 19% more stock than today's 97.5%; 99.9% about 67%.

## The rough size of the prize [M]

Both channels on one dock, reference demand, today's stock, dock limit halved for 10 days, normal load
0.80, 3 seeds. Availability only: no bins, no put-away or walking.

| rule | units missed first time |
|---|---|
| no dock limit | 2.59% |
| arrival order | 3.92% |
| whole trailers: cheapest / fastest-selling / neediest first | 3.38 / 3.41 / 3.35% |
| arrival order, neediest pack first inside each trailer | 3.89% |
| any pack in the yard: cheapest / fastest-selling / neediest first | 2.65 / 2.61 / 2.70% |

- Need-first beats arrival order clearly. **It ties simple one-number local rules** at this demand,
  probably because nearly every inbound pack refills a SKU that has just sold. A better joint rule might
  not tie; both models used simple ones.
- Fewer return visits save roughly 0.06% to 0.12% of hours. Unloading choice alone cannot carry an hours
  claim at this demand.
- Nearly all of the effect is in fulfillment. The gain falls to 0.7 points at 99% stock and 0.15 at 99.9%,
  and grows to 2.4 at 2.2 times the demand.
- Halving the dock for some days is cleaner than raising demand, which also adds misses no unloading rule
  can prevent.
- A denser model (55 times the recorded fulfillment demand) showed need-first beating fastest-first by 3
  to 6 points. Do not quote it for this warehouse.
