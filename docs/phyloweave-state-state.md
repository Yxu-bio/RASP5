# PhyloWeave State x State

Status: usable descriptive analysis, not a calibrated significance test.

2026-11-09 closeout: this entry remains available without further expansion.
State x Event and conditional-null choices have been removed from the shared
dialog; saved results of all three kinds remain readable. No statistics changed.

## Workflow

Traits > State Coexistence (PhyloWeave).
Choose completed phytools or corHMM trait histories, completed R BioGeoBEARS
or biogeo-rs BSM histories, a pair count and a pairing seed. The existing project
worker supplies progress, cancellation, failure records and result registration.

This implementation is **observed trait state x complete geographic range**.
AB is one geographic state, not two independently counted area-presence states.
Null range is a separate state only if present in the saved model dictionary.
It is not conflated with missing data, and zero-occupancy legal states remain
in the tables. Trait x trait and individual-area-presence contrasts are not
silently substituted for this definition.

corHMM joint states are projected to observed states, with adjacent equal
observed intervals merged. Hidden-only changes contribute no observed-state
transition. The source histories, complete joint dictionary, hidden-category
count, fit settings, backend and version are retained. No refitting occurs.

## Statistics

For each saved-history pair, intersect the two paths on each exact corresponding
branch. Accumulate T_ij, the lineage duration in trait state i and full range j.
With T = sum(T_ij):

```
p_ij = T_ij / T
p_i  = sum_j(p_ij)
p_j  = sum_i(p_ij)
D_ij = p_ij - p_i * p_j
D    = sum_ij(abs(D_ij))
```

Total duration is total branch length, not root age. Endpoint/node events have
zero duration and are not counted as extra occupancy. Basal branches are
included; there is no implicit stem above the saved root. Geological ages or
time units are not inferred from a tree.

Calculate these quantities separately for every pair, then report the mean,
median and 2.5/97.5 percentiles. In particular, mean(D) is not the absolute sum
of the mean D_ij matrix: opposing pair-specific departures can cancel in that
matrix while each pair's D remains positive. Pairs are independently sampled
uniformly with replacement, with the exact IDs and seed retained.

Pairs occupying only one trait or geographic state are marked `no_contrast`;
their descriptive values are retained, not interpreted as evidence for no
association. These are variations across separately reconstructed histories,
not independent biological observations, jointly fitted association posteriors
or confidence intervals. The simple marginal independence baseline is not a
phylogenetic null. No p value, directionality or causality is reported.

The overlap/departure definitions are checked against the installed
`phytools::Map.Overlap` / internal `calcD` implementation underlying
[`Dtest`](https://search.r-project.org/CRAN/refmans/phytools/html/Dtest.html).
This does not adopt Dtest's simulation protocol or its p values.

## Alignment and Limits

The effective rooted trees must match in taxa, complete clades and branch
lengths, at the existing Weave tolerances. Rotated children and different node
numbers are permitted; pruning, rescaling, branch-floor substitution and MRCA
matching are not. Unknown states, incomplete/discontinuous paths and changed
source hashes fail rather than silently reducing the dataset.
Near-zero negative endpoints caused by decimal subtraction are normalized to
zero within the existing absolute time tolerance of 1e-12, on copies of the
intervals. More negative endpoints remain invalid; positive short branches are
not collapsed. A regression uses `((a:0.2,b:0.2):1.0,c:1.2);` and the real BSM
segment adapter, whose terminal subtraction yields approximately -5.55e-17.

Current R BSM reading still requires homogeneous saved inputs. Rust accepts the
existing BSM v3 full/compact/sharded paths. State x State does not use expansion
opportunity weights: a Rust history with unavailable opportunity can still have
valid joint occupancy. Existing source-fit/deep-history inspection is retained.
This is a single-tree, whole-tree analysis. A maximum of 2,000,000 pair-state
cells bounds result size; excessive requests fail with a request to reduce pairs.

The corHMM source remains supported by the internal State x Event service, which still
requires exactly two observed states. The conditional-null research workflow
continues to use ordinary phytools Mk only, and refuses corHMM inputs explicitly.
No changes were made to the ongoing paired-Q campaign's R sampling code or to
`WeaveAnalysisService.compare_readers`, the statistic used in that experiment.

## Saved Results

Project type `weave_state_state_result`, marker `weave-state-state.json`,
format `rasp5_weave_state_state` version 1. Companion files:

- `request.json`: selected project IDs, pair count and seed.
- `states.json`: observed-state dictionary, area dictionary and range bitsets.
- `history-pairs.csv`: actual paired samples, total lineage time, D and status.
- `state-pairs.csv`: each pair/state cell's time, joint/marginal proportions and D_ij.

The marker includes provenance, source hashes, effective tree fingerprint,
per-pair matrices, summaries and companion hashes. Reopening requires no R/Rust
execution. It validates version, dictionaries, seeded pair IDs, duration totals,
recomputed statistics/summaries and CSV consistency. The normal result-table
viewer offers six tables; the existing Export Analysis Package action includes
the saved CSV files and source analyses. All companions participate
in cache invalidation. Failed/cancelled work is not registered as a success.

## Executable Checks

```
<application-python> tools/run_weave_state_state_checks.py \
  --workdir <fresh-directory> --source-project <existing-Weave-test-project>
<application-python> tools/run_weave_checks.py \
  --workdir <fresh-directory> --audit-root <existing-R-Rust-audit>
<application-python> tools/run_weave_state_state_storage_checks.py \
  --workdir <fresh-directory> --source-project <existing-Weave-test-project> \
  --new-project <project-from-state-state-checks>
```

The new suite tests hand-computed cases, complete/null/multistate ranges,
no-contrast results, independent breakpoint integration and native phytools D,
real corHMM hidden-rate/multistate histories against both BSM backends, GUI
selection/progress/cancellation, source failure, final-save rollback, project
reopen, cache invalidation and corrupt-output rejection. The original suite
retains all six models, both null-range policies and both geographic backends.
Test outputs are not installer content.

Local verification, 2026-10-21 (application Python 3.6.13, real Windows Qt):

- `_weave_evidence/state-state-20261021-02`: 9 check groups, exit 0. Includes
  actual binary hidden-rate and three-state corHMM fitting/mapping with two
  workers, all six trait/geographic adapter combinations, 16 real history pairs
  matching native phytools `Map.Overlap/calcD`, GUI and offline persistence.
- `_weave_evidence/state-state-20261021-03-reviewed`: all 9 groups rerun in a
  fresh directory, exit 0, after the independent review correction. The review
  identified strict rejection of valid approximately -5.55e-17 terminal ages;
  the decimal-branch regression now passes without changing source histories,
  while negative ages outside tolerance still fail. All native comparisons and
  GUI lifecycle checks pass again; no unhandled Qt exceptions were reported.
- `_weave_evidence/state-state-storage-20261021-01`: 3 groups, exit 0. All 27
  saved BSM fixture sets pass (six models, include/exclude, R/Rust and
  full/compact/sharded forms); analysis-package export and relocated offline
  reopen pass with unchanged statistics.
- `_weave_evidence/state-event-regression-20261021-01`: all 17 existing State x
  Event groups, exit 0, including all 24 six-model/backend/null-range cases.
- `_weave_evidence/null-ui-regression-20261021-01`: all 10 research-null GUI
  groups, exit 0. Existing conditional acceptance, incomplete-result warnings,
  refits, cancellation, relocation and save-failure rollback remain unchanged.
- Python compilation and scoped whitespace checks pass. Windows screenshots
  show readable controls, complete range labels and the normal result workspace.

The initial `state-state-20261021-01` run is development evidence, not the final
passing suite: a failure-test assertion expected a task record for an object
rejected before task creation. It now uses a valid object of the wrong type to
exercise worker failure, and the complete suite was rerun in a fresh directory.
These checks establish implementation consistency, not calibrated significance.
