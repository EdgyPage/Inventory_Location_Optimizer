# Costs composed from actions: proposal and evidence

For [Compose costs from actions](../issues/23-compose-costs-from-actions.md). Proposed 2026-12-23, accepted in part the same day: the actions, combination rules and data
model hold; the evidence values do not lead, and unloading, pallets, packing and trailer order were decided
differently in the ticket. Made from
three fact finders each checked by a second, three designs, one combination.

**Rechecked separately**

- Over the 23,880 store items of a rebuilt 40,000-item catalogue, weighted by sales, today's store hand time
  averages 71.0 s an item and the straight line from outside evidence 10.0 s: a ratio of 0.14.
- **Two settings were tuned to make placement matter,** by the commits' own words. `a1987d0e` (2026-06-19)
  recalibrated towards about 85/15 labour to travel and steepened the height factors "so the height term is a real
  placement lever". `36d951bf` (2026-06-20) extended the height factor to the whole pick because "the placement
  lever was ~0", after which placement "separates strongly". The height factors were later softened to 1.0, 1.2
  and 1.4, but still scale the whole pick.
- The store's 1.5 power for weight is present from 2026-06-29 ("Safety commit of params"), with no reason given.

**How strong is the outside evidence?** The direction is well supported: warehouse standards of about 17 to 23 s for
a whole case of about 27 lb, against about 91 s of handling alone here. The exact size is not. The two large field
studies timed whole stops, not items; one volume effect changes sign between models; and nothing found covers
hand lifts above about 50 lb.

Sources named by the readers, not all reopened: a 1983 NIOSH contract report on warehouse order pickers (Garg,
Hagglund and Mericle); Loske and others 2023 and 2024 on grocery picking; Batt and Gallino on fashion picking;
Hanson and others 2016 on reach into containers; a 2023 motion-capture study in Computers & Industrial
Engineering; MTM-2 values from a search extract only. Standard-motion tables are owned by their associations: cite
single values, do not copy a table.

**In short**
- **Use eight actions:** walk, lift, stop, move by hand, label, equipment move, drop cart, collect cart. Seven of them rebuild today's pick, put-away and unload times. They also give the cart swap already accepted. The eighth, equipment move, has no time yet.
- **Naming the parts does not make them right.** One unsourced formula, the store's weight-and-volume time per item, is about 43% of all hours. Outside evidence puts it at roughly a seventh of today's level.
- **Combine the three designs:**
  - *Measurable:* its actions, each with a visible start and stop.
  - *Shared:* its records of what is shared and what triggers each action.
  - *Smallest change:* its build order, with today's numbers first.

**Labels:** [code] read in the repo. [supplied] from the earlier checked facts, which I did not re-read. [calc] calculated by me. [assumed] no source.

**Limits:** no simulator run was made and no repo file was changed. Hour effects use recorded totals from different runs (874 h a day), so use them for relative size only.

## How the designs were judged

| Judge | Measurable | Shared | Smallest change |
|---|---|---|---|
| **Floor supervisor** | Best. Every action can be timed with a stopwatch. | "Mark" and "cart change" are less natural | Clear, but "lift" means both hands and machine |
| **Numerical modeller** | Good on "per what", but changes many numbers at once | Best. One value has one id, ratios carry their own doubt, and double charges are blocked. | Good, but its level slider cannot fix the shape |
| **Owner, medium effort** | Too much new at once | Medium | Best first step. No seconds change until an input does. |

**Disagreements I settled [calc]**
1. **A level slider on today's store formula is not enough.** Cut to 14%, it gives 1.9 s at 5 lb and 39 s at 60 lb. A straight-line formula gives 3.7 and 22 s. The level and the shape are both wrong.
2. **Today's store level is even higher than "Smallest change" assumed.** Its lowest setting was 0.2 of today. Over a generated catalogue the evidence comes to about 0.14, with a range of 0.03 to 0.39.
3. **A whole-pack hand lift need not break the code's "constant + quantity x value" shape.** With a straight-line formula it fits exactly. Only two things break it: today's 1.5 power, and the switch to equipment.
4. **Placing in the cart belongs to "move by hand" only.** Today's 0.5 s is documented as placing plus labelling, so a replacement hand time could double count up to 0.5 s an item.

## 1. The actions

| Action | What it covers | Formula | Driven by; one more per | Value now: store / fulfillment | Natural variation (sd / mean) | Source | Handoff inside? | Who can test it |
|---|---|---|---|---|---|---|---|---|
| **Walk** | moving off, until stopped at the bin | `ft * walk_pace` | distance; each leg | 1/3, 1/2 s per ft | 0.10 per leg, assumed | setting. Studies give up to 4.8 ft/s with a light cart [supplied] | no | run: feet. Timings: pace |
| **Lift** | platform or forks up and down | `lift_ft * lift_pace` | height; each leg | 1/2, 1/4 s per ft | 0.10 per leg, assumed | setting. Truck makers list 0.6 to 2 s per ft at best [supplied], so both look too fast for a machine | no | same |
| **Stop** | arrive, find the bin, position, confirm, until hands touch the goods | `stop_s` | nothing; each bin visit or pack | 15, 10 s | 0.50 per stop, assumed. Searching alone gave 1.0 [supplied] | assumed | **possible, seconds unknown** | run: visits. Timings: seconds |
| **Move by hand** | grasp, carry, set down | today, store: `k * (0.58*w^1.5 + 0.7*log2(vol))`<br>today, fulfillment: `k * (0.7*ln(w) + 0.09*ln(vol))`<br>straight line: `base + per_lb*w + per_cuin*vol` | weight, volume; each item lifted | `k` = 1. At 5 lb, 1,000 cu in: 13.5, 1.7 s | 0.30 per item. A timing study implies 0.10 to 0.33 [supplied] | today: assumed. Straight line: part sourced, see below | unlikely | run: items and weights. Timings: seconds |
| **Label** | label or scan one item or pack | `label_s` | nothing; each label | 0.5, 0.5 s | 0.30 per label, assumed | assumed; no scan time found | unlikely | run: count. Timings: seconds |
| **Equipment move** | forks in, forks out, one pallet or heavy pack | `load_s` | pack type; each load | **not set** | not set | no source found. The 60 s in one design is a guess | possible | timings |
| **Drop cart** | full cart released | `drop_s` | nothing; each full cart | 30, 30 s | 30 s for drop and collect together, assumed | assumed (10 to 90) | possible | run: swaps. Timings: seconds |
| **Collect cart** | empty cart in hand | `collect_s` | same | 45, 45 s | included above | assumed (15 to 120) | possible | same |

**Not actions**
- **Weight and volume** are inputs to moving by hand.
- **The height factor** (1, 1.2, 1.4) is a multiplier on stop, label and hands. It was partly set to make placement matter more [supplied], and the report should say so.

**The straight-line values**

| Part | Likely | Range | Basis |
|---|---|---|---|
| Base | 1.8 s | 1.2 to 4.6 | lab and timing studies |
| Weight | 0.15 s per lb | 0 to 0.5 | one trade article, plus field studies |
| Volume | 0.00115 s per cubic inch | 0 to 0.003 | field studies |

- **The field studies timed whole stops, not items.** Using their rates per item is an assumption, and probably too high.
- **Nothing I have covers hand lifts above about 50 lb.** In the generated catalogue those are about 11% of store units but 45% of today's store hand time [calc].

## 2. The tasks

`M` = height factor, `q` = items.

```
pick   = walk + lift + M * (stop_s + q * label_s + q * hands)
put    = walk + lift + M * (r_stop * stop_s + q * r_label * label_s + q * hands)
unload = r_dock * r_stop * stop_s + r_label * label_s + q * hands      # per pack
repack = unload, once per pack made                                    # planned count 0
swap   = walk + lift + drop_s + collect_s                              # replaces 300 / 240 s
move   = one store pick + the walk across + one fulfillment put-away   # its own line
exit   = walk + lift, once per one-way aisle visited
```

- `r_stop` 0.5, `r_label` 0.2 and `r_dock` 1.0 are assumptions with their own ranges.
- **Whole task marked "includes a handoff, seconds unknown".** No source says which action holds it. A move joins two tasks, so it may count a handoff twice.

**Check [calc].** The four task texts (pick, put, unload, swap) went through the repo's parser. Pick matched the kernel's at-bin cost in 8,000 random cases, to the last digit or two. One put-away (262.08 s) and one unload (186.26 s) matched exactly.

**Example: 2 items [calc].** Store items are 20 lb and 2,000 cubic inches at `M` = 1.2; fulfillment items are 5 lb and 1,000. The straight line replaces the hand time only.

| Seconds | walk | lift | stop | label | hands: today / straight line | Total today (sd) | Total straight line (sd) |
|---|---|---|---|---|---|---|---|
| Store pick | 10.0 | 2.5 | 18.0 | 1.2 | 142.9 / 17.0 | **174.6** (32) | **48.7** (10) |
| Store put-away | 33.3 | 5.0 | 9.0 | 0.2 | 142.9 / 17.0 | **190.5** (31) | **64.6** (7) |
| Fulfillment pick | 5.0 | 0.5 | 10.0 | 1.0 | 3.5 / 7.4 | **20.0** (5) | **23.9** (5) |
| Fulfillment put-away | 50.0 | 0.8 | 5.0 | 0.2 | 3.5 / 7.4 | **59.4** (6) | **63.3** (6) |

## 3. How actions combine

| Rule | Cost of getting it wrong |
|---|---|
| **Hours = count x average seconds, each action with its own count** (feet, visits, items, packs, aisles, full carts). | Walking does not grow in step with order lines. |
| **Average the task over real rows, never use an "average item".** | Store at-bin time 16% too low with today's formula; about 0% with a straight line [calc]. |
| **Apply the height factor visit by visit.** | It jumps at 8 and 20 ft, so an average height can land on the wrong step. |
| **Within one task, add each action's own variance.** Draws made per item shrink with quantity; draws made per stop do not. | A 30% spread drawn once per visit instead of once per unit gave 518 s, not 139 s, in the store [supplied]. |
| **Keep weight, volume, quantity and height on the same row,** because one heavy item slows several actions. | Small in the store; larger in fulfillment. |
| **For a day, group visits by order line, then add the daily swing in lines.** | Treating visits as independent gave about half the store spread and 40% of fulfillment's [calc]. The daily swing then dominates. |
| **Draw an unsure value once and reuse it in every task that reads it.** | With 30% doubt on store hand time: 113 h of spread drawn once, 65 h if drawn per department [calc]. |
| **Compare two plans on the same draws and the same orders.** | Real differences disappear in noise. |
| **Overlapping work:** replace a sum by the longer of the two only when one person truly does both at once. | The simulator adds walk and lift, so a run cannot test overlap. Assume none. |
| **Keep natural variation and input uncertainty apart.** | One averages out over time; the other never does. |

If walking gets its own spread, the accepted fulfillment swap spread of 32 s becomes about 35 to 38 s [calc]. The average stays 297 s.

## 4. Throughput

```
rate per lane = 3600 * average units / average task seconds
rate          = lanes * rate per lane
slowest step  = min(rate_1 * lanes_1, rate_2 * lanes_2)     # same units
```

- **Never average the separate rates.** That overstated the store by 81% with today's formula, 15% with a straight line, and fulfillment by about 10% [calc].
- **For the store pick above,** one lane gives 41 items an hour today, or 148 with the straight line. Two lanes double the speed and leave the hours unchanged.
- **Hours ÷ lanes is the earliest possible finish.** The simulator hands out whole aisles in advance, so replay that rule. A simple formula was 22% too early in one test [supplied].
- **Steps in series:** the slowest sets the pace. With uneven work and no waiting space, the formula finished up to 18% too early [supplied]. Hours are unaffected as long as waiting is not charged.

## 5. The data model

```python
Input(id='store.hands.per_lb', value=0.15, unit='s/lb', basis='item',
      unsure=(0, 0.5), source='assumed', ref='...', read_from=(), value_set='evidence')
      # basis: foot | stop | item | pack | load | cart | ratio

Action(name='hands', starts='hand touches goods', stops='goods released',
       text='hands = base + per_lb*w + per_cuin*vol',
       cv='store.hands.cv', one_draw='item', tested_by='timings', holds=(...))

Part(action='hands', count='q', bind={...}, scale=(), height=True)
Task(name='pick.store', per='visit', parts=(...), covers={'handoff'},
     handoff_seconds='unknown', replaces=(), status='charged')   # or 'not modelled'
```

**Lists**
- **Line:** day, channel, item, units, cause.
- **Visit:** line, aisle, bin, units, height.
- **Leg:** aisle, feet, kind (to bin, exit, swap).
- **Pack:** item, units, type, bin.
- **Swap:** after which visit, and where.
- **Item:** weight, volume.

**Trace of one number:** the settled record, plus seconds per action, natural spread, uncertainty band, value set and handoff mark.

**Refused**
- a per-stop figure used per item, unless entered as "assumed"
- the same time charged twice
- a hidden mix of value sets
- a total containing a task with no time set
- a value outside its stated range

**How it fits:** a task builds a `Model` and `desk.charge` receives its total. This adds to the accepted module and replaces nothing.

**How it grows later, without changing a task**
1. A `Timing` list, one row per stopwatch reading, is what turns "assumed" into "measured".
2. Split "stop" into find, position and scan once someone times them.
3. Add reach depth by bin type. One study found 1.7 s from the front of a pallet and 4.6 s from the back [supplied].
4. Then equipment moves, overlap, worker pace and handoff seconds.

## 6. Why the channels differ

**The gap looks more like two generations of one guess than two measured jobs [supplied, partly inferred].** Fulfillment's numbers nearly equal the store's of 20 June 2026. The store moved to the 1.5 power on 29 June, with no reason recorded. Light items differ through the volume number, heavy ones through the weight power.

**"Each channel's own", action by action**

| Action | Same action? | Own value? |
|---|---|---|
| Walk, lift | yes | yes: different equipment. Oddly, the fulfillment walker lifts faster than the store machine |
| Stop | yes | yes: 15 and 10 s, contents unknown |
| Move by hand | yes | yes, and it may have its own formula |
| Label, drop, collect | yes | own entry, same number today |
| Equipment move | store only | not set |
| Unload | one value for a shared item | **must be chosen** (decision 3) |

Own values do not require keeping today's store formula. The two questions are separate.

## 7. Left out at first

- Overlap, worker pace, fatigue, crowding, reach depth, rest allowance, handoff seconds, and links between unsure inputs.
- **Packing: name it, but give it no time yet.**
  - The report prints "not modelled", never 0 h.
  - Unloading already charges hand time for every item. Charging packing too would take three 20 lb items from 186 to 372 s [calc].
  - To add it properly, unloading must first become one lift per pack. Packing then takes over the per-item work.
  - Repacking stays in, at the unload price.

## 8. What a run must record

| Needed | Today [code: `Optimization/persistence/Picking_Data.py`] | Add |
|---|---|---|
| Pick: item, units, aisle, bay, level | present in `picker_events` | order-line id and visit id |
| Walk and lift | seconds, with the exit walk mixed into the entry walk [supplied] | feet, and the kind of leg |
| Put-away and unload | item, units, aisle, one duration in `work_events` | bay, level, pack id, pack type |
| Cause of the work | put-away origin only | first visit, return, move or repack |
| Swaps | event and time | cart volume at the swap |
| Action values | five pick values and two speeds. Per-item time, formula names and height factors are missing from the run table | every action's text, inputs and ranges, once per run |

**Do not store seconds per action.** They follow from the counts and values, so storing them would look like evidence. A run confirms counts, distances and arithmetic, never the seconds.

## 9. Decisions for the user

**1. How long does it take to move one store item by hand?**

| Option | A 20 lb item | Total hours a day | Split: pick / put-away / unload |
|---|---|---|---|
| **A. Keep today's,** shown with a wide, one-sided range | 60 s | 874 | 38 / 45 / 17% |
| **B. Straight line from outside evidence** | 7 s | about 550 (510 to 645) | 40 / 51 / 9% |
| **C. Show both,** and choose which leads | both | both | both |

- B changes the settled rule that values start from today's settings.
- B also shrinks the gain from keeping heavy goods low: top shelf to bottom saves about 4 s of hand time per item, not 28 s [calc].
- Fulfillment can keep its own times either way. Moving it to the straight line too would add about 45 h.
- *My lean: C, led by B. The evidence is strong on direction and weak on exact size.*

**2. Is a full pack or pallet moved item by item, or in one go?**
- **Item by item, as today:** simple, but ten 20 lb items take 603 s to unload, or about 79 s with 1B.
- **One hand lift for light packs:** needs 1B. Small effect: two 5 lb items go from 12.5 to 10.7 s.
- **One equipment move for heavy packs:** needs a time from you. If every store pack took 20, 60 or 180 s, that is 11, 32 or 97 h of unloading, against about 110 h of hand time today and about 15 h under 1B.
- *My lean: item by item until you can give a pallet time.*

**3. Which unloading time applies to goods both channels sell?** They have no channel yet at the dock. For a 5 lb, 1,000 cubic inch item:
- the store's: 13.5 s
- fulfillment's: 1.7 s
- one dock time from the evidence: 3.7 s
- *My lean: one dock time.*

**4. Should high shelves slow the work at the bin as well as cost lift time?**
- **Keep the 1.2 and 1.4 factors:** as today, with no source.
- **Drop them:** about 57 h less under 1A, or 11 h less under 1B. This assumes store work is spread evenly over shelf heights [calc].
- *My lean: keep them in today's set, drop them in the evidence set, and check the lift speeds at the same time.*

**5. Packing: named but without a time, or charged now?** Charging now needs decision 2 first. *My lean: named only.*

**The most useful thing you could supply** is stopwatch times. A simulated study suggested about 200 visits, with stop and hand time clocked separately, over at least ten workers [supplied]. Start with:
- **Store:** hand time and stops.
- **Fulfillment:** stops and walking.

## 10. What stays uncertain

- **Real seconds for every action.** None has been measured here.
- **Handoff seconds,** and which action holds them.
- **What the store's 15 s covers.** Doubling both channels' stop times would add roughly 50 h of picking a day [calc].
- **The weight unit.** Pounds appear only in one help text. If weights are kilograms, the evidence level is 0.19 of today's, not 0.14 [calc].
- **Heavy items,** and how many store packs need equipment. The average store pack is about 68 lb, combining a recorded pack size with a generated weight.
- **Whether the put-away ratio of 0.5 is right.** At 1.0 it adds about 19 h in fulfillment and 5 h in the store [calc].
- **The catalogue.** Weights and volumes are generated, so sourced rates are only as good as those.
- **Code size.** "About 20 files" is an estimate, not a count.
- **Not tested by me:** the full record, the refusals, a whole day with swaps, and any stored run.
