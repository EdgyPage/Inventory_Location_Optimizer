# The core modelling module: proposed design

For [Design the core modelling module](../issues/22-design-the-core-modelling-module.md). Proposed 2026-12-23,
accepted the same day with changes: three designs, three judges, one combination, tried in a throwaway sketch.
**What was decided differs from the leans below:** the simulator charges from the equations, a parser is built
now, and the first run check uses one continuous cart. The ticket's Answer is what holds.

**Written before the user dropped backwards compatibility.** Its lean in decision 1, to keep two copies held exactly
equal, rested on protecting old results. Read decision 1 and steps 6 and 8 with that in mind.

**Rechecked separately:** `kernel.per_pick`, turned into plain Python by a different small script, equalled the
simulator's function in all 100,000 random cases, at the same speed (178 against 180 ns).

**Labels:** [code] read in the repo. [measured] run by me in scratch code. [supplied] measured by an earlier agent, not repeated. [inferred] my judgement.

I built the recommended combination as a 204-line throwaway sketch and tested it. No simulator run or digest (the byte-identity check) was made, and no repo file was edited. `Tests/unit/test_closed_form.py`: 24 passed.

**In one paragraph.** Deepen the equation file you already have, and add one file above it that records where every number came from. This is the "smallest step" design, with a record that stands alone, taken from "trace first". The equations become the official statement of every task time. The simulator keeps its own functions for now, held exactly equal by a test. Having it charge from the equations is a later choice for you (decision 1).

---

## 1. The module

### In plain language

- **An equation is written once.** The number, the printed formula, the fast Python version and the slider page's JavaScript all come from it.
- **Every reported number carries a record.** It holds the equations, the inputs, each input's source, and the result. The number can be rebuilt from the record alone, even after the code changes. Two exceptions need more than the record: long lists and numerical procedures (section 4).
- **Each equation says who can test it:** a simulated run, real timings, or nobody because it is only arithmetic.
- **Each equation says where it holds.** Outside that range the report shows no number. In the judges' tests, two sketches gave 0 hours for an impossible cart setting and the third gave negative hours. A search for the best setting would have picked those.
- **A check against a run is kept separately.** It never changes the number or an input.

### Exact interface

**Added to `Warehouse/kernel/closed_form.py`** (standard library only)

```python
Equation(name, symbol, expr, unit, doc, mirrors,      # as today
         tested_by=None,      # 'run' | 'timings' | 'arithmetic' | None
         holds=())            # ((condition, 'plain reason'), ...)

SumOver(law_model, output, over, weight='per_day', shared=())   # count x seconds over a list
encode(expr) -> list          # the stored tree
decode(list) -> expr
compile_law(model, event, output, bound) -> function            # plain Python
to_js(model) -> str
to_text(expr) -> str          # what a reader sees
```

**New file `Optimization/simconfig/traced.py`**

```python
Input(value, unit, source, ref, unsure=None, read_from=None)
    # source: assumed | declared | seed | measured | derived   (the repo's existing five words)
    # unsure: (low, high) for the TRUE average
    # read_from: ('run-40k:cart_swaps',) = run AND quantity;  () = no run was used
Rows(name, key, rows, source, ref, read_from=())

trace(model, output, inputs, *, scope, natural=None, replace={},
      draws=2000, seed) -> record                    # plain JSON, sealed
replayer(record, rows={}) -> function(changes)       # sliders, solvers, bands
verify(record, rows={})                              # rebuild everything, or raise
confirm(record, step, run, quantity, observed, band, registered, run_scope) -> check
explain(record, checks=()) -> str
```

**Rules for callers**
1. A reported number comes from `trace`. `Model.evaluate` keeps today's behaviour for existing callers.
2. These are refused:
   - a bare number
   - an unknown name
   - a value for something the model computes
   - a setting outside `holds`
3. To put a run's value in place of an equation, name it in `replace`. The record shows it.
4. "Measured" must name a run and quantity. "Derived" must name one or say `()`. A blank is refused.
5. A missing range prints as "not stated".
6. Each equation has two identities: its own, and one that includes everything upstream. A check is tied to the second one plus the scope (channel, size, rules). If either changes, the check lapses.
7. Exact digits are promised only for one recorded set of Python and library versions.

**What each design supplied**

| Source | Parts used |
|---|---|
| Smallest step | shape, order of work, reader text |
| Trace first | stored trees, seal, circular check by run and quantity, one replay for everything |
| One source of truth | generated Python and JavaScript, frozen reference for exact tests |
| The judges | range of validity, "derived" must say what it came from |

**Left out on purpose:** the ban on arithmetic, the ban on constants inside equations, and a new package. The constants ban would force every height factor out of its equation.

---

## 2. Who states each task time, and what a run can confirm

**The equation is the official statement. The simulator's function is a copy, held exactly equal by a test.**

| Task time | Official statement | Simulator today |
|---|---|---|
| pick, put-away, unload | equation exists | `_pick_time`, `put_cost`, `unload_cost` |
| walk between bins, one-way exit, when a cart is swapped | **no equation yet** | in the pick loops and `cost_model.py` |
| seconds per cart swap | new equation, 297 s | a fixed setting, 240 s fulfillment [code: `configs/ful_calibrated.py`] |

### Speed [measured, 40,000 picks]

| Method | Time per pick |
|---|---|
| today's function | 722 ns |
| walking the equation tree | 13,214 ns |
| Python generated from the equation | 394 ns |

Speed is not a reason either way. The whole pick step is about 0.1% to 1.4% of a recorded run [supplied].

### Exact digits [measured: 40,000 events for each of 4 function pairs]

| Task | Events that differ, equation as written today | After restating |
|---|---|---|
| pick | 0 | not needed |
| put-away | 50 to 6,079 | 0 |
| unload | 19,313 to 22,704 | 0 |

- The differences are in the last digit only [supplied]. They matter because one such change can flip a tie and move goods.
- **Put-away fix:** write travel as `x * (1/(12*v))`.
- **Unload fix:** write it as `I + q*v + p`. **This settles a disagreement:** the equation language itself does not need changing.
- Walking and handling must stay separate steps on the clock. Merging them changed the final time in 64% of simulated tasks [supplied].

### What a run can confirm

| Part | What can test it |
|---|---|
| how many tasks, how full carts get, misses, waits, how days link | a simulated run |
| seconds per pick, put, unload or swap | **only real timings** |
| hours = count x seconds | arithmetic; test the count |

The report says "same formula as the simulator; a run cannot confirm it" for task times, whichever option you choose in decision 1. A run check comes in two kinds, always labelled:
- **Forecast from inputs alone.**
- **Given the run's own lists.** The accepted seam needs this one, and two of the three designs wrongly refused it.

---

## 3. One real number, as a reader would see it

Printed by the sketch [measured]. I aligned columns, shortened the "Applies to" line and wrapped the last line.

```
hours = 72.51 h/day     record 952a04fd60b1
Applies to: fulfillment, 400,000 items, one-way lanes (follow the direction),
  swap when the next pick does not fit, one continuous cart

HOW, last step first
  hours = (swaps x swap_s) / 3600
      = 72.51 h/day     [89a4a85678d2]  arithmetic, nothing to test
  swap_s = (2 x L) / v + (reach + (p^2) / reach) / v + (2 x y) / vy + drop + collect
      = 297.3 s/swap    [7a145e974c0d]  only real timings can test this; none exist
  reach = (G x p) / 2
      = 40 ft           [39455330ec20]  arithmetic, nothing to test
  swaps = A / (f - gap) - 0.5
      = 878 swaps/day   [1faeddc4e4d6]  refused: circular, an input was read
                                        from run-40k:cart_swaps
      holds only while gap <= 0.1
      holds only while A >= f
  gap = (m x (1 + c^2)) / 2
      = 0.0343 cart     [e74c45ff9881]  a simulated run can test this; none has yet

INPUTS, largest effect of a 10% cut first
  f        1 cart           +11.6%  declared  range not stated        simulator fills to 100%
  A        848.4 loads/day  -10.0%  measured  range not stated        worked back from recorded swaps x 10
  v        2 ft/s            +8.3%  declared  true average 2 to 3.9   ful_calibrated x_speed
  L        200 ft            -6.7%  declared  range not stated        settings.py:89
  collect  45 s              -1.5%  assumed   true average 15 to 120  no published time
  drop     30 s              -1.0%  assumed   true average 10 to 90   no published time
  p        8 ft              -0.7%  assumed   range not stated        no floor plan
  G        10 aisles         -0.6%  assumed   true average 4 to 40    cart-swap-equations.md
  m        0.054 cart        -0.4%  derived   range not stated        generated catalogue, not the reference one
  c        0.52 ratio        -0.1%  derived   range not stated        same catalogue
  vy       4 ft/s            +0.1%  declared  range not stated        ful_calibrated y_speed
  y        3 ft              -0.1%  assumed   range not stated        cart-swap-equations.md

NATURAL VARIATION, normal days: one standard deviation 18.18 h/day
INPUT UNCERTAINTY: middle 90% 53.4 to 88.16 h/day
  (2000 draws, seed 20261223, 0 outside the formula's range)
  held fixed because no range is stated: A, L, c, f, m, p, vy, y
```

"Declared" would read as "setting" on the page. The hours, count, seconds and spread match the accepted cart-swap table.

**What the record shows.** The 848.4 cart loads were worked back from recorded swaps, so that run cannot confirm the 878. Cart loads must be added up from orders instead.

**What the sketch showed [measured]**
- **Same every time:** same number and record id on Python 3.11 and 3.13, with two hash seeds each, on this machine.
- **Self-contained:** `verify` rebuilt every value from the saved 6 KB record alone.
- **Tamper check:** editing a source, an equation or its test label was caught. The seal catches mistakes, not someone who deliberately re-seals the file.
- **Lapsing:** changing the gap equation changed the upstream identity of `swaps`, so old checks would drop.

---

## 4. Lists, spreads, procedures and the slider page

**Lists**
- A formula or a run can fill the same list. Rows are sorted by a key and stamped. The full row equation, height factors included, is in the record.
- A total over 40,000 put-away rows equalled a loop over `put_cost` exactly [measured].
- One evaluation takes 0.036 s for 40,000 rows and 0.38 s for 400,000 [measured]. So 2,000 draws would take about 72 s and 13 minutes. For big lists, use item classes or fewer draws.
- **Keep the list, or the recipe that rebuilds it.** A stamp alone cannot prove a total later.

**Spreads**
- Natural variation is an ordinary equation (`hours_sd`), with its own inputs and sources. The seam's `varies` becomes those inputs.
- Input uncertainty is drawn from the stated ranges, with one fixed seed per input. The two are never merged.
- Ranges are drawn independently, so linked inputs are not handled yet.

**Numerical procedures** (stock solver, cart replay, queue wait)
- Each is one named step, with its file, a hash of its source and its hidden defaults. For example, `yard_wait` quietly assumes 1.0 and 0.45, and the record now shows both [measured].
- Its hash misses edits in functions it calls. So also record the commit and keep one fixed test case.
- The record cannot rebuild a procedure after its code changes. It refuses instead.

**Slider page**
- The JavaScript is generated from the same equations.
- Over 20,000 random settings, Python and JavaScript agreed on every "does not hold here" case. The worst difference was 2e-16 [measured, in Node only].
- Lists and procedures need a small tested twin or a table.
- A moved slider should show as "setting, from slider", not keep its old source. The sketch does not do this yet.

---

## 5. Where it lives

| Place | Holds | May import |
|---|---|---|
| `Warehouse/kernel/closed_form.py` | equations and everything made from them | standard library only |
| `Optimization/simconfig/models/` | the laws, including a new `swaps.py` | the kernel, `simconfig` |
| `Optimization/simconfig/traced.py` (new) | inputs, lists, records, checks | the kernel, `simconfig` |
| `Optimization/Performance_Evaluations/closed_form/` | reading a run into lists; the report page | all of the above |

- **Why two files:** the kernel may import nothing in the repo, so it cannot use the existing source words in `simconfig/constants.py`. Evidence belongs above it.
- **Who may depend on what:** warehouse code sees only the kernel file. `traced.py` must not import CONFIG, the simulation driver, storage or plotting.
- **No new layer is needed yet.** Existing rules already stop picking, inventory and placement from importing this part of `Optimization/` [code: `context/architecture.yml`].
- **Department steps and the daily order** from the accepted seam come later and may justify their own package.

---

## 6. Migration steps

Steps 1 to 7 do not touch what the simulator charges.

| # | Step | Check |
|---|---|---|
| 1 | Add stored trees, identities, `tested_by` and `holds` | existing equations rebuild to the same value; changing 1.2 to 1.25 changes the identity |
| 2 | Add `traced.py` | one test per refusal; an edited record is caught; same record under two hash seeds |
| 3 | Add `models/swaps.py`; leave `expected_swaps` alone, because pallets use it too | matching rows of the cart-swap test table. **First traced number** |
| 4 | Generate the slider page | Node against Python, then one real browser |
| 5 | Fill `picks` from orders and from a run; set the band before looking | the 848.4 case is refused; one deliberately wrong formula fails. **Stop and review** |
| 6 | Restate the put-away and unload equations | exact equality with today's functions for every config; regenerate the docs page |
| 7 | Add `SumOver`; move hours over one department at a time; state the missing rules | each total equals a plain loop |
| 8 | **Only if you choose it:** the simulator charges from equations, one crew at a time | frozen copy of today's functions, exact; then the digest |

**A stored run holds enough for step 5 [code].** The `picker_events` table keeps each pick in picker and time order, with item and quantity, plus every swap. Item volume comes from the catalogue. I did not open a stored run; the usual output folder was not available.

**The two sides use different cart rules.** The formula uses your settled rule of one continuous cart. Today's simulator gives each picker a fresh cart each batch [code: `fast_pick.py:91`]. In a toy with 16,000 invented picks [measured]:

| Pickers | Swaps in the replay | One-cart formula | With half a swap less per picker |
|---|---|---|---|
| 1 | 907 | 906.1 | 906.1 |
| 20 | 898 | 906.1 | 896.6 |
| 60 | 873 | 906.1 | 876.6 |
| 120 | 843 | 906.1 | 846.6 |

The gap grows to 7%, but the correction follows from the same formula, with nothing fitted. It does not explain the 12% gap in recorded fulfillment swaps. It slightly widens it, because the formula was already too low.

---

## 7. Left out at first

- simulator changes of any kind
- placement scores, picker balancing and the inbound price, which stay as untied copies
- the department steps and day-by-day calculation
- interactions between departments
- automatic averages from an event equation
- unit checking: units are labels, so adding seconds to hours would pass
- linked input ranges

---

## 8. Decisions for you

**1. Should the simulator charge its task times from the equations?**

| Option | Effect |
|---|---|
| **A. Not yet; keep both and test them exactly equal** (my lean) | No risk to current results. The cost is written twice, and a test catches any difference. |
| B. Yes, after step 5 | One statement, closest to your wording. Touches sensitive code and loses an independent copy. |
| C. Never | Least work. The duplicate stays for good. |

**2. What happens when an input has no stated range?**

| Option | Effect |
|---|---|
| **A. Show the number and list those inputs** (my lean) | You see results now. The band is too narrow, and says so. |
| B. Refuse the number | Stricter. Today 8 of the 12 inputs above would block it. |

**3. What should the first check against a run test?**

| Option | Effect |
|---|---|
| **A. Today's rule, a fresh cart per picker** (my lean) | Can use a stored run. Tests the formula's logic, but not your settled rule. |
| B. Your rule, one continuous cart | Tests what the report uses. Needs a planned simulator change, off by default, and a new run. |
| C. A, then B | Both, with more work. |

**Later, at step 5:** how close is close enough? The band must be written down before the run is read.

---

## 9. What remains uncertain

- **No formula here has been confirmed by a real run.** My checks used invented lists.
- **Whole-run byte-identity is untested.** I compared single functions, not a digest. This matters only for step 8.
- **A person can still state a false source.** The code can demand an answer, not a true one.
- **A tidy record can hold a wrong equation.** "None has yet" and "none exist" must stay prominent.
- **The swap formula is narrow.** It holds for small, smooth picks. The 0.10 limit comes from the cart-swap work and is a rule of thumb. Beyond it, replay the cart rule.
- **Other machines and browsers are untested,** as are the numerical solvers' exact digits.
- **The sketch is not finished code.** It does not yet record the commit or library versions, and its circular check depends on `read_from` being filled in honestly.

## 10. What the present data-to-figure mapping adds

The user asked for inspiration from how the repo maps raw data to figures by version. Studied 2026-12-23.

| today | for equations | verdict |
|---|---|---|
| shape id from content | equation id from its tree, keeping term order, leaving out prose | take it |
| named query | named equation | take it |
| `Requires` | an equation's inputs, plus source, unit and spread | take it |
| mandatory caveat on an approximation | input source and confirmation status, always shown | take it |
| quantity registry (label, unit, direction) | report line, which must also PRODUCE the number | take it, changed |
| run-tree contract and resolver | one declared report file | reuse as it is |
| per-version override | none: an old shape means the same thing, a changed equation is a different claim | do not copy; new id |
| access tally | the trace; the tally counts grants, not values | do not copy |
| derived views, a second store | - | too much for a medium effort |

**The main lesson:** a figure's declaration does not drive its drawing, so the two can disagree. A report line must
hold a trace and nothing else, and a page must print only report lines.

**Gaps in the present closed-form report to avoid:** a missing setting silently becomes a default; one pair can
borrow another's settings; the printed working is a worked example, not the reported number's own; one reported
number bypasses the equations.

**An equations parser is not worth having now.** Python already reads like the maths and one tree gives the number
and the printed formula. The useful direction is equation to text. Reconsider if people who do not write Python
need to write equations, and then accept a small safe subset that builds the same trees.

**Confirmation statuses, kept apart:** assumed only; matches the simulator's code; agrees with run X within band Y;
disagrees; a run cannot test it.
