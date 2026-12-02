# Paired true-Q versus fitted-Q calibration

Status: developer experiment, not a GUI significance feature. The prospective
designs in tools/weave_calibration_designs/paired-q-20261021 specify three
separate 300-outer-trial scenarios, B=19, K=8, upper tail, inclusive ties and
candidate score <= .05. The smoke design is implementation verification only
and must never be pooled with the prospective experiment.

## Exactly one intervention

Each accepted outer dataset is generated with the scenario's known Q and
contains both tip states. Fit the outer data with the unchanged ordinary Mk
pipeline. Run the current fitted-Q null audit. The control arm substitutes
the known Q only for inner tip-data generation, then uses the same existing
refit/reconstruct/pair workflow for every accepted inner dataset.

The control copies the first arm's observed histories and record byte-for-byte;
it does NOT use the known Q in ancestral reconstruction. Readers check the
shared audit SHA256, identical observed histories, fitted input snapshots,
tree, opportunity table, settings and seed schedules. Both roots remain equal
so changing Q cannot also change the generative root distribution. Inner
generation uses common attempt seeds across arms, and fitting/pairing uses
common accepted-index seeds; accepted tips need not be the same. This pairing
does not imply independent arms or independent biological history pairs.

## Prespecified design

- Regular: q01=q10=1, fitted ER.
- Low: q01=q10=.02, fitted ER.
- Asymmetric: q01=1, q10=.1, fitted ARD.
- 300 accepted outer trials per scenario, outer attempt cap 10000.
- 19 accepted inner datasets per arm, inner attempt cap 1000.
- 8 reconstructed histories / history pairs; equal roots; new seed 2026102101.
- Same eight-tip tree and saved geographic histories as the earlier experiment.
- No cutoff changes, optional stopping on scores, minority-frequency filter,
  replacing accepted failures, or pooling scenarios. Previous pilot and
  expanded experiments are not included in these denominators.

Only monomorphic simulated tips are redrawn. Every rejected attempt retains
its tips, native history and seed. Source-fit failures and incomplete arms
remain unavailable. If the fitted-Q audit fails before retaining a validated
observation, the control is explicitly shared_observed_unavailable. Per-arm
denominators and complete-pair denominators are separate. This potential
selection must be considered if failures occur.

## Outputs and interpretation

The versioned paired result retains the original fitted-Q summary plus a
paired summary and paired-trials.csv, with Q_true, Q_hat, observed S, both
scores, statuses and decisions. Per-arm Clopper-Pearson intervals quantify
outer Monte Carlo uncertainty. The 2x2 paired decision table, paired rejection
rate difference, and exact interval for direction *among discordant pairs*
are saved. That last interval is not a confidence interval for the rate
difference. Do not compare overlapping marginal intervals as a test of a
paired difference.

Native optimizer convergence and rate-bound status remain unreported when
the source interface does not expose them; logs and fitted rates are retained.
The code must not infer convergence/bound hits from process exit or rates.

The known-Q arm is a diagnostic reference for symmetry/exchangeability of
this conditional workflow. A discrepancy localizes the fitted-generator
approximation; it does not uniquely identify ascertainment bias. Ordinary
Mk likelihood is unchanged. Hidden rates, power, geographic reconstruction
uncertainty, other trees and formal multiple testing remain outside scope.

## Verification

tools/run_weave_q_comparison_checks.py exercises real ER/ARD paired runs,
serial/parallel equivalence, exact shared observations, saved relocation,
score/Q/count mutations, explicit arm failure and cancellation propagation.
tools/run_weave_null_checks.py regresses the ordinary research null workflow.
tools/check_weave_q_comparison_results.py independently recounts saved ranks,
CSV values and paired cells while prohibiting engine execution on reopen.

Current implementation preflights are separate from the 300-trial experiment.
No full-scale calibration result is claimed until completed reports and
independent verification files exist. No installer is rebuilt.

## Long-running execution

tools/run_weave_q_campaign.py snapshots the three prospective designs and
starts their existing CLI workflows concurrently, four workers each (12
native workers total). Each scenario has its own directory and log; its
independent saved-result checker runs after calculation. campaign.json tracks
process exit codes and verification, never statistical calibration.

The campaign requires 9 GiB free initially and cancels if the volume falls
below 1 GiB. Creating its CANCEL file requests process-tree cancellation.
Partial evidence remains. There is no resume or automatic rerun/replacement;
an interrupted campaign must be examined before further work. Background
launch is hidden on Windows. This is a developer experiment launcher, not a
second application task system or a new end-user runtime prerequisite.

## Completed preflight evidence

- Eight paired implementation check groups passed, including real ER/ARD
  native runs and exact serial/two-worker agreement:
  `_weave_evidence/paired-q-checks-20261021-02/report.json`.
- Fifteen ordinary null regression groups passed, including real R/Rust
  geographic inputs, attempt caps, failed fits and native child cancellation:
  `_weave_evidence/paired-q-null-regression-20261021-01/report.json`.
- Five campaign lifecycle groups passed with mocked subprocesses (not native
  scientific checks), covering design/worker budget, stop-file cancellation
  initial disk protection, full-disk status failure, absolute project paths
  and exceptional sibling cleanup:
  `_weave_evidence/paired-q-campaign-checks-20261021-03/report.json`.
- A separate real B=19/K=8 low-rate paired preflight completed both arms, 38
  usable inner datasets. True rates .02/.02, fitted rates approximately
  .0894773/.0894773; candidate scores .4 (known Q) and .25 (fitted Q).
  These are diagnostic smoke values, not an error-rate estimate. Independent
  no-engine replay passed:
  `_weave_evidence/paired-q-smoke-verification-20261021.json`.
- All 18 trials in the earlier v1 calibration pilot still deep-read with
  engine execution prohibited. Modified/new Python modules compile with the
  application's Python 3.6 runtime.

The first preflight uncovered JSON integer-key/string-key comparison in the
shared opportunity check. It failed explicitly before known-Q simulation;
the comparison was normalized and the successful preflight used a fresh
directory. No failed preflight is included in the prospective experiment.

One fresh independent review found three launcher issues (status-write failure
blocking cancellation, late sibling cancellation, and relative project paths).
All three were corrected with executable regressions. No additional concrete
issue was reported in the paired statistical path or prospective designs.

## Prospective campaign launched

The full campaign started on 2026-10-21. Evidence root:
`D:/RASP5_Weave_PairedQ_20261021_01`. Supervisor PID at launch: 39184.
The launch check confirmed all three scenarios entered outer trial 1/300
and native inner reconstruction. Status is RUNNING, not completed or calibrated.
The live state is campaign.json; each scenario has a separate .log and
calibration.partial.json as paired trials finish. Final reports and independent
verification will be written by the launcher when their calculations finish.
Do not use this launch record as evidence that 900 trials have completed.
