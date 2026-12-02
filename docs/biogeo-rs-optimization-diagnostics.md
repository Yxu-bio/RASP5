# Rust optimization diagnostics

RASP5's current Rust services use `0.1.3-dev.20260929` from
`engines/biogeo-rs/dev-optimization-20260929`.
The verified executable SHA256 is
`7760410f5c9209abab0f0e17322740abdfbf81813c188827dbdb94c7db4414db`.

This applies to six-model comparison, single-model fitting, saved-fit posterior
evaluation, tree-set fitting, BSM and conditional source assignment. The R
backend remains available. Older reviewed executables and saved artifacts are
retained; the frozen release can still be explicitly supplied to a service.

## Results

The existing Results table selector offers two additional tables when the
source fit has diagnostics:

- **Optimization starts**: one row per `(stage, start)`, with the selected start,
  stopping reason, lnL, iterations, evaluations and rejected evaluations.
- **Optimization parameters**: initial and final parameter values for each
  start, in model units, with the engine's near-boundary flag.

Auxiliary `j=0` fits are labelled separately. Repeated parameter rows do not
inflate start counts. Only the selected target start determines the fitted
result's convergence status; other starts may reach their iteration limit.
Boundary flags are not confidence intervals, and convergence is not proof of
a global maximum.

## Persistence and validation

`biogeo-optimization-starts-v1` is read from `optimization-starts.tsv` and
validated against its schema and metadata fingerprint. Grouped records are
stored in comparison snapshots and single/tree-set result statistics, so the
tables survive reopening and moving a project. Saved-fit posterior evaluations
retain the source fit's diagnostics without optimizing again.

Old results without diagnostics remain readable and have no diagnostic tables.
Unknown formats, damaged files, inconsistent repeated rows or selected-start
metadata mismatches are rejected. Six-model import accepts validated analysis
result v2 and v3 artifacts, with the corresponding inspection formats.

## Verification

`tools/run_biogeo_rs_optimization_checks.py` runs actual six-model workflows for
include/exclude, checks direct CLI agreement, grouped diagnostics, snapshot
reopening, project relocation and malformed diagnostics. Its data is on D:.

Six existing integration suites also passed, covering the frozen release's
results, single-model/posterior workflows, tree sets, geographic modifiers, BSM,
source assignment, cancellation and network export. These Qt checks run
offscreen and are not a manual visual audit.

Evidence: `D:/RASP5_Optimization_Integration_20260929`.
This update changes the local development integration; no installer was rebuilt.
