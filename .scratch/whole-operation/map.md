# Whole-operation labour

Label: wayfinder:map

## Destination

A decision-ready spec for the redesigned project: the question it answers, the maths that predicts
the answer before any run, the experiment that can detect it, and the architecture that carries it.
The rebuild and the campaign each get their own map afterwards.

**The claim it is built to test** (user, 2026-12-22): choosing what to unload so as to optimize pick
availability and picking time together lowers the whole operation's labour hours, and departments
that each make their locally optimal decision do not necessarily reduce labour globally.

## Notes

- **Charter, settled while charting (2026-12-22), binding on every ticket:**
  - **Whole-operation hours lead.** The central claim is the one above. The earlier recommendation
    that a staffing split lead was replaced by it; the split stays in play as a consequence.
  - **Nothing is retired yet** (user). The inbound campaign, both channels and every policy family
    stay live as candidates. No ticket here closes, deletes or supersedes one of them except by
    putting it to the user. inbound-optimization 20, 24 and 29 keep their state.
  - **The warehouse is declared by ratios** -- turnover, order lines per SKU per day, days of stock,
    dock limit -- and SKU count and demand follow from them.
  - **No experiment runs unless the maths predicts an effect large enough to detect.**
  - **Rebuild or refactor is decided by a thin slice**, not argued. The lean is a small new core in
    THIS repo with the existing simulator kept as the answer key until the two agree.
  - **Tooling is split.** Now: a pinned environment, tests chosen from the import graph, basic CI,
    the slow end-of-turn hook out. After the redesign: shards, nightly runs, phased builds.
- **Execution override: ON for the four tooling tasks only** (12 to 15). Everything else decides.
- **Standing rules that bind the maths:** staffing constants are closed-form expectations, never
  measured by a calibration run; a finished run is only a one-time check of a formula's residual
  (memory `no-calibration-simulations`). Size every crew on demanded units (memory
  `nothing-is-lost-under-the-era`); that rule holds for the calibrated era, as this map declares no
  crew.
- **Starting facts, measured or read 2026-12-22:**
  - Unit tier: 2,362 passed, 0 failed on Python 3.11 at `c1683caa`, in 4 processes, under 2 min.
    No other tier was run; memory `arch-tier-is-red-on-head` lists the architecture tier's reds.
  - The default `python` is now 3.13 with no scipy, pandas, matplotlib or pytest; 3.11 has them all.
  - The architecture stop hook takes 53 s when run alone.
  - 38,800 executable lines outside `Tests/`, `context/` and `docs/`; about 10,000 are `Warehouse/`
    and `Inbound/`, about 22,000 are `Optimization/`.
  - Agent files name model aliases, not dated model ids, so none is pinned to an old model.
  - The run-data drive was not attached.
- **Why no effect could show (an ESTIMATE, to be redone properly by
  [Derive the predicted effect of a policy](issues/06-derive-the-predicted-effect.md)).** From the
  recorded reference pair, assuming every SKU in a section sells at one rate:

  | | store | fulfillment |
  |---|---|---|
  | order lines a day / SKUs | 588.7 / 239,938 | 2,903.2 / 160,062 |
  | mean days between lines for one SKU | 408 | 55 |
  | stock turned over in 40 days | 8% | 42% |
  | day 20-39 lines on a SKU already restocked in the run | ~7% | ~41% |

  A restock policy only acts on goods it placed. Real rates are skewed, so these shares are a
  first reading, not a result. Units and stock levels come from records on either side of the v3
  sampler change.
- **Practices borrowed from EDA_Helper and SQL-Composer** (`origin/dev` of each, 2026-12-21): test
  levels `near` / `standard` / `full` with `near` read off the import graph; one test registry;
  shards balanced by measured file seconds; a nightly for what a push leaves out, and a test that
  push plus nightly cover everything; expensive fixtures cached under a fingerprint of their
  sources; a green suite's fingerprint skipping an unchanged scope; tickets with `## Files` and
  `## Comments`, built one fresh agent per phase; one drift review per push, not per turn; one hook
  dispatcher; models named by alias.
- Skills: `grilling` + `domain-modeling` on every grilling ticket; `codebase-design` on 08 and 09;
  `prototype` on 06 and 08.
- Prior maps: [inbound-optimization](../inbound-optimization/map.md),
  [department-calibration](../department-calibration/map.md), [site-dock](../site-dock/map.md).
- Glossary: root `CONTEXT.md`. Tracker conventions: `docs/agents/issue-tracker.md`.
- Research findings are written to this map's `assets/`, as the prior maps do, rather than to a
  pushed `research/` branch: this repo does not push unless asked.

## Decisions so far

<!-- one line per closed ticket: gist + link -->

- [Survey models of integrated warehouse labour](issues/01-survey-integrated-labour-models.md): no
  published test of the claim; gains appear only where departments compete for a scarce resource, the
  store's rate is not a plausible site average, and placement alone caps near 0.5% (store) and 3%
  (fulfillment) of cost over 40 days at equal SKU rates.
- [Audit what code is essential](issues/02-audit-what-code-is-essential.md): the engine is already
  separate from the harness, but its unload rule ignores availability and unloading has no travel to
  save; about 1,500 new lines (estimate) against about 5,500 kept, to be settled by first driving the
  existing engine in memory.
- [Define the whole-operation objective](issues/03-define-the-whole-operation-objective.md): keep
  goods on the shelf first, then the fewest necessary hours across unloading, put-away and picking; no
  crew is declared, the dock limits unloading, and unfinished work is charged.

## Not yet specified

- **The staffing split as an output** -- whether the best split of pickers, put-away and receiving is
  turned into a recommendation. No crew is declared now; hours per department are the raw split. Hangs
  on 04 and 10.
- **What the store channel is for** once demand follows from ratios: a second regime, a control, or
  something else. Hangs on 05 and 06.
- **The rebuild's order and its answer-key protocol** -- hangs on 09.
- **Later tooling** -- shards, nightly, fingerprinted fixtures, phased builds. Hangs on 09, since
  the suite it would shard may not survive.
- **Who the evidence is for**, and what they must see to believe it: the site, the reader personas
  and the narrative. Hangs on 04 and 10.
- **The published archive** -- which existing results still stand beside a redesigned model.

## Out of scope

- **Building the redesigned core, and running the campaign** -- each is its own map after this one.
