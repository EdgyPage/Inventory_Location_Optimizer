# Audit what code is essential

Type: research
Status: resolved

## Question

If the project had to answer only the claim in the map's Destination, which existing modules would
it need, which are support that could be far smaller, and which serve something else?

Wanted: a verdict per package and per large module (needed / needed but oversized / not needed for
this claim) with its evidence, the assumptions built into the architecture that shape everything
downstream, where the domain engine is entangled with the harness, and what could serve as an answer
key for a new core. A verdict is input to
[Decide rebuild or refactor](09-decide-rebuild-or-refactor.md); nothing is retired by it.

Findings: `assets/essential-code-audit.md`.

## Answer

Resolved 2026-12-22, second version, at `9c0bb4f8`. The first read code 361 commits old and leaned the
other way. Full verdicts and evidence: [Essential-code audit](../assets/essential-code-audit.md).

- **Needed:** `Warehouse/` (except `generation/`) and `Inbound/`, mostly oversized; from
  `Optimization/`, the batch loop, the closed forms and a sum of hours by department.
- **Not needed for this claim:** persistence, run-tree schema, figures, viewer, diagnostics, GPU. The
  audit says what each serves; none is retired by this.
- **Lean, now reversed:** extend the existing in-memory driver, `run_meso` in
  `Tests/calltree/calltree_scenarios.py`, and write a new core only if that fails. The driver has since
  gained the yard, doors, unload rules and the production sampler.
- **Size (estimates):** 200 to 320 new executable lines on about 6,500 kept, against about 1,400 (1,100
  to 1,750) for a new core, which would need the driver as its answer key anyway.
- **Missing for the settled objective:** availability in the unload rule; a dock limit in packs or
  trailers; running with no crew object; any charge for goods left in the yard. A stand-in for the
  middle two is one receiver with a daily limit in seconds.
- **The closed forms** price all three departments without a crew, but only for a given placement.
  Nothing yet maps an unload policy to a placement.
- **Strongest argument against the lean:** 6,500 lines are hard to hold in one head, and a driver built
  on the engine cannot catch the engine's own mistakes.

Checked on receipt: the driver's yard, door, policy and sampler settings; the daily limit in seconds;
the ranking tool's reason for dropping total labour. The driver's test tier passes (65 tests, two
parts, 19 s). Line estimates and per-module verdicts were not re-derived. That crew size leaves total
seconds unchanged is inferred, not shown.
