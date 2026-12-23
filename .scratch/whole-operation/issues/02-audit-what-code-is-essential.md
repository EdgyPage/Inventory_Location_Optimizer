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

Resolved 2026-12-22. Full verdicts, evidence and method:
[Essential-code audit](../assets/essential-code-audit.md).

- **Needed:** `Warehouse/` (except `generation/`) and `Inbound/`, mostly oversized; from
  `Optimization/`, the batch loop, the closed-form hours maths, per-task time and a few parameters.
- **Not needed for this claim:** persistence, the run-tree schema, figures, viewer, diagnostics and
  GPU. The audit says what each serves instead; none is retired by this.
- **The engine is already separate.** `Warehouse/` and `Inbound/` import nothing from
  `Optimization/`. The tangle is `_build_leaf` in `strategy_runner.py`, 1,775 lines.
- **The present model cannot yet test the claim.** The unload rule scores put-away travel plus
  expected picking and has no term for an empty shelf. Unloading has no travel term, so order changes
  its hours only through reorder feedback, and a receiving department has little of its own to save.
- **Size (an estimate, not a measurement):** a new core of about 1,500 executable lines (1,150 to
  1,800), without tests or closed-form predictions, against about 5,500 kept lines plus a driver.
- **Lean:** a small new core, preceded by a thin in-memory driver over the existing engine. No
  in-memory function was found that returns hours for all three departments, so the answer key does not
  exist yet. If that driver takes only a few hundred lines, refactoring wins.

Checked against the code on receipt: the import separation, `_build_leaf`'s extent, the unload
rule's score, the missing unload travel term and the recorded choice to leave availability out. The
line estimates and per-module verdicts were not re-derived. Nothing was run.
