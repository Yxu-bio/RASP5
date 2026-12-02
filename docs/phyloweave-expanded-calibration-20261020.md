# Expanded fixed-geography conditional-null experiment

## Prospective design

This design was recorded before launching the expanded runs. It is an
independent follow-up to the six-trial pilot, not an extension selected by
small tail scores. The three JSON files in
tools/weave_calibration_designs/expanded-20261020 are authoritative.

- Each of regular symmetric, low symmetric and asymmetric scenarios gets
  exactly 30 accepted outer datasets, seed 2026102001.
- Known rates remain 1/1, .02/.02 and 1/.1; fitted models remain ER, ER and ARD.
- B=19, K=8, equal generative and reconstruction roots, upper tail,
  inclusive ties, candidate rejection at score <= .05.
- Four workers per run, three independent scenario processes; no shared
  mutable project state. The existing production null workflow is unchanged.
- Outer attempt cap 10000; inner attempt cap 1000. Retain all monomorphic
  rejections. Accepted-data failures are not replaced or counted as success.
- Use the same eight-tip tree and Rust geographic BSM object as the pilot:
  source project under D:/RASP5_PhyloWeave_FullChecks_20261018_02/weave,
  trait_history_set_4fdf2a313ec4, biogeo_rs_bsm_a2cde0463826, focal state yes.
  Actual absolute source paths and hashes are stored by each run.
- Use new output directories under
  E:/RASP/_weave_evidence/calibration-expanded-20261020; never overwrite the pilot.

Do not stop early for apparently good/bad results, change seeds, merge the
pilot into the new sample, or pool different scenarios. Report per-scenario
Clopper-Pearson Monte Carlo intervals, all computation failures, attempts and
acceptance rates. Report completion shortfalls separately. The asymmetric
scenario is of particular interest, but all three are reported regardless of
their outcomes. This is not a multiple-scenario discovery test.

## Limits

Thirty repeats per scenario can expose gross problems, not demonstrate precise
5% error control. B=19 gives a minimum score of .05 and deliberately tests the
same coarse Monte Carlo procedure as the pilot. Higher B/K sensitivity, other
tree sizes/topologies, geographic uncertainty, misspecification and power are
not covered. Ordinary Mk likelihood is not ascertainment-corrected. No GUI
significance conclusion is unlocked by this run.

## Results

All three real CLI processes exited 0 with status `finished`: 90/90 outer
datasets were evaluable, with 1710/1710 complete inner datasets. No accepted
dataset failed, no attempt limit was reached, and no replacement was made for
calculation failure. The datasets are independent of the earlier pilot's
seed schedule; the pilot is not included in the following denominators.

| Scenario | Candidate rejections at .05 | Fraction | CP95 Monte Carlo interval |
| --- | ---: | ---: | --- |
| symmetric_regular | 3/30 | 10.00% | 2.11%-26.53% |
| symmetric_low | 1/30 | 3.33% | 0.08%-17.22% |
| asymmetric | 3/30 | 10.00% | 2.11%-26.53% |

These are separate scenario estimates, not a pooled false-positive estimate.
The regular and asymmetric point estimates exceed 5%; this is NOT evidence
that the method has passed calibration. All intervals include 5% and remain
wide, so this experiment also does not establish that the excess is systematic
or identify an algorithm bug. The outcome does not justify an equivalence
claim, a cutoff change, or an extra selection rule on accepted datasets.

| Outer generation | Attempted | Accepted | Monomorphic rejected |
| --- | ---: | ---: | ---: |
| symmetric_regular | 30 | 30 | 0 |
| symmetric_low | 128 | 30 | 98 |
| asymmetric | 58 | 30 | 28 |

The accepted outer pool was generated before its fitting results were known.
All rejected attempts retain their tips and true native history. Computation
failures would have remained unavailable; there were none in this run.

Evidence root: E:/RASP/_weave_evidence/calibration-expanded-20261020. Each of
regular, low and asymmetric contains its own calibration.json, summary.csv,
design, inputs, trial records and native logs. The independent reference
script check_intervals.R and cp95-reference-r.csv are in the evidence root.
R 4.5.3 reproduced all interval endpoints, maximum absolute difference
5.56e-16. Its standalone startup emitted locale warnings for inherited
C.UTF-8 settings; the base numerical checks passed and exited 0. Production
simulation subprocesses use the existing locale-cleaned R environment.

The separate full saved-result verifier then exited 0 in a fresh process.
It deep-read all three saved reports with engine execution forbidden,
independently recounted all 90 tail scores and decisions (570 inner datasets
per scenario, 1710 total), and confirmed prospective designs, source identity,
denominators and CSV values. Its result is verification.json in the evidence
root, marked `verification: passed` and `inference: not_calibrated`. No pilot
trial was used to complete a denominator. All calculation and verification
processes finished before this result was reported.

## Next scientific checks

Keep formal GUI significance conclusions disabled. The current data do not
separate finite outer Monte Carlo variation, B/K reconstruction noise and
fitted-Q approximation in a conditional composite-null test. Next designs
should vary B and K deliberately, then cover other tree sizes/topologies and
geographic histories. None of those unrun checks is claimed here. Mk fitting,
the statistic, the acceptance condition and the threshold were not retuned
after inspecting these outcomes.

## Verification tools

`tools/check_weave_calibration_results.py` checks saved design equality and
cross-scenario source identity, calls the existing deep reader with engine
execution forbidden, independently recounts every tail score and evaluable
denominator, and checks the exported CSV against the saved JSON. It does not
pool scenario outcomes or promote the experiment to calibrated status.

`tools/run_weave_calibration_verification_checks.py` completed four groups
against the frozen real pilot: all 18 scores/342 inner datasets, independent
rejection of changed scores and denominators, prospective design mismatch,
and CSV numeric drift. Mutation checks deliberately bypass the deep reader
to test the additional checker itself. Evidence is under
E:/RASP/_weave_evidence/calibration-expanded-verifier-checks-01/report.json.
Both scripts compile with application Python 3.6. No production engine,
GUI or null-calculation code was edited for this expanded experiment.

One fresh independent reviewer inspected the six new/changed files and found
no confirmed bug or misleading claim. It independently checked syntax,
prospective-versus-running design equality, old pilot outcome counts and
mutation rejection, without changing or interrupting the active runs. Its
lightweight checks bypassed the deep reader and therefore do not substitute
for the full final verifier. Interval arithmetic uses the previously tested
Clopper-Pearson implementation; final intervals are additionally checked
against native R before reporting completed results.
