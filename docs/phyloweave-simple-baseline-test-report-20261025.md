# Simple baseline implementation and smoke report, 2026-10-25

## Delivered

The [prespecified protocol](phyloweave-simple-baseline-protocol-20261025.md)
separates model-matched zero-effect calibration from power under deliberate
trait-dependent geographic generation. No large calibration campaign has run.

- Developer fixed-Q trait reconstruction uses the existing native phytools
  sampler, with explicit state order, equal root prior and known-Q provenance.
- Fixed geographic parameters use the existing Rust `evaluate` request and
  replay validation; an explicit developer BSM opt-in admits these results
  without falsely claiming optimization convergence. Ordinary GUI BSM still
  requires a converged fit.
- Four-route experiments accept a prespecified upper/lower tail. Default legacy
  epoch runs remain upper-tail/refitted; the simple-baseline contract restricts
  period, root, model, matrix, parameter mode and tail settings before execution.
- Complete native inputs, requests, results, failure records and logs remain on
  D:. The suite uses existing project, task, cancellation and result readers.
  No installer, engine binary or likelihood/sampling algorithm was changed.

## Real six-cell smoke

Evidence directory:
`D:/RASP5-Weave-Evidence/matched-baseline-20261025/six-cells01/`.

Each cell has one outer dataset, B=19 accepted inner datasets, K=8 histories and
four inner workers. Known/refit cells share their generating dataset within each
multiplier: there are THREE unique forward datasets and SIX pipeline runs, not
six independent outer observations. All six completed with no geographic fit,
trait reconstruction or incomplete-test failures. There were 114 completed inner
reconstructions: 57 fixed-Q and 57 empirical-Q fits. All six geographic runs
produced BSM; three were fixed evaluations and three converged optimizations.

| Cell | Tail | Observed S (mean U) | Rank score | Inner attempts / rejected |
| --- | --- | ---: | ---: | ---: |
| known, m=1 | upper | 0.02212150 | 0.50 | 21 / 2 |
| known, m=3 | upper | 0.04025619 | 0.55 | 21 / 2 |
| known, m=0.3 | lower | 0.00033961 | 0.55 | 21 / 2 |
| refit, m=1 | upper | -0.44835390 | 0.95 | 25 / 6 |
| refit, m=3 | upper | 0.00651997 | 0.50 | 25 / 6 |
| refit, m=0.3 | lower | -0.64707051 | 0.05 | 20 / 1 |

These are execution evidence, NOT false-positive or power estimates. One score
at 0.05 does not establish suppression power; the m=3 scores do not establish
failure to detect promotion. No RR=m recovery criterion was applied. Each
route's inner scores use that route's matching reconstruction/summary pipeline.

The saved results reopened successfully. The offline checker independently
replayed generation attempts and recalculated S, inclusive-tail ranks, threshold
decisions and completion counts. It also read native trait manifests and actual
Rust requests, confirming fixed rates, no optimization in the known arm, equal
roots, unchanged branch handling and identical paired forward data.

## Checks

- `run_weave_baseline_checks.py`: four focused protocol/rank groups plus native
  saved-result verification; final evidence in `verify-six03/report.json`.
- `run_weave_epoch_checks.py`: 12 groups passed, including existing forward
  transition checks, rejection limits, receipts, failed fits and actual native
  process cancellation. Evidence: `epoch-regression01/report.json`.
- `run_weave_epoch_campaign_checks.py`: 11 groups passed, including prospective
  IDs, immutable resume bindings, denominators, nonconvergence classification and
  process cancellation. Evidence: `campaign-regression01/report.json`.
- `run_weave_fixed_parameter_checks.py`: four groups passed. Seventeen native
  fixed-Q histories were identical with one/two workers across multiple shards;
  fixed provenance could not be relabelled as empirical; cancellation published
  no success; ordinary BSM rejected evaluate-only artifacts and developer opt-in
  did not admit a nonconverged optimize result. Evidence:
  `fixed-native-regression01/report.json`.
- A complete additional known-parameter lower-tail run at a Chinese/space path
  passed (B=3, K=4, execution only), including offline validation:
  `verify-chinese01/report.json`.
- Final fixed/refit m=1 native rechecks passed (B=3, K=4), followed by offline
  validation in `verify-final01/report.json`. All 3,305 recorded implementation
  fingerprints matched after the run, and both saved geographic parameter
  presets reloaded through the standard config parser. These repeat the fixture
  for regression testing, not additional independent scientific observations.
- A fresh independent read-only review of the scoped source changes against
  pre-change snapshots found no actionable issues. It did not replace executable
  checks. Python syntax checks passed for all 12 changed/new Python files.

Paths in this section are relative to
`D:/RASP5-Weave-Evidence/matched-baseline-20261025/`.

## Development failures retained

`smoke01` failed because the single-model adapter always requested optimization,
which is invalid with no free parameters. `smoke02` then reached fixed evaluation
but the BSM adapter required an optimization-converged marker. These interface
gaps were fixed explicitly; results were not relabelled as converged. `smoke03`
passed. These are development trials of the same fixture, not extra scientific
replicates. `verify-six01` initially lacked the application vendor-path bootstrap;
later verifier runs added it and passed without changing native evidence.

The six-cell run preceded the addition of suite-wide implementation fingerprint
checks and explicit D: temporary-directory settings. It already retained native
requests/scripts and receipts. The later Chinese-path run exercised the added
before/after implementation binding and D: temporary directory. Subsequent small
logging/check-counter changes do not rewrite earlier immutable run receipts.

## Limits and next gate

No general calibration, power, effect-size unbiasedness, matched-path recovery,
shared-environment control or empirical Q(t) estimation is claimed. Native
phytools optimization convergence is still unavailable and remains unknown,
not silently marked converged. No GUI layout changes were needed; a full GUI
regression suite was not run in this change set.

The next scientific run needs a prospectively fixed outer count, uncertainty
targets and both upper/lower m=1 controls. Nonconverged, failed, ineligible and
unavailable datasets must be reported separately. Only after that baseline can
larger power experiments be interpreted. The earlier environmental experiment
remains a model-mismatch stress test.
