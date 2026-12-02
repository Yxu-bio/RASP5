# PhyloWeave: 100-tip validation results

Date: 2026-10-27, Asia/Shanghai.

## Decision

The present separate-reconstruction workflow has measurable power, but did not
meet the prespecified 80% target at 100 tips. Promotion power was 61/100
(exact 95% interval 50.7%-70.6%); suppression power was 34/100 (24.8%-44.2%).
Both upper interval limits are below 80%. These results favor changing the main
association inference architecture, retaining standardized histories and Weave
descriptive statistics as useful components. They do not support treating more
map samples as the primary remedy.

## Completed Experiment

- Three groups, each 100 independent datasets on 100-tip pure-birth time trees.
- Multipliers: 1 (null), 3 (promotion), 0.3 (suppression).
- One independently seeded tree per outer dataset; tree seeds shared across groups.
- Refit trait Q and independent DEC d/e from tip observations.
- Constant q01=q10=0.5, d=0.2, e=0.1, j=0; 3 areas, max range 3, exclude null;
  equal independent trait/range root priors, crown age 3.
- 19 accepted inner datasets per outer dataset, 32 paired conditional histories.
- Inclusive plus-one rank p <= 0.05, upper tail for promotion, lower for suppression.
- All 300 datasets eligible, all 300 geographic refits flagged converged.
- 5,700 accepted inner datasets; 52 monomorphic inner proposals rejected and recorded.
- No failed or incomplete analyses. No replacement of outer datasets.
- Background supervisor and all campaigns finished successfully.

## Full Reconstruction Results

| Generating effect | Direction | Triggered | Exact 95% interval |
| --- | --- | --- | --- |
| No direct effect, m=1 | Upper | 5/100 | 1.6%-11.3% |
| No direct effect, m=1 | Lower | 7/100 | 2.9%-13.9% |
| Promotion, m=3 | Upper | 61/100 | 50.7%-70.6% |
| Suppression, m=0.3 | Lower | 34/100 | 24.8%-44.2% |

The null directions are separate tests, not a combined two-sided 5% procedure.
Observed false-positive frequencies are 5% and 7%. Their confidence limits do
not meet the prespecified upper-limit <=10% screening criterion; this finite
sample therefore does not establish that calibration gate. The power failure
is decisive under the prespecified criterion regardless of that unresolved gate.

## Diagnostic Routes

| Histories supplied to Weave | Promotion detected | Suppression detected |
| --- | --- | --- |
| True trait + true geography | 95/100 | 67/100 |
| Reconstructed trait + true geography | 73/100 | 32/100 |
| True trait + reconstructed geography | 78/100 | 48/100 |
| Reconstructed trait + reconstructed geography | 61/100 | 34/100 |

For promotion, 59 datasets were significant with both true and reconstructed
histories, 36 with true histories only, 2 with reconstructed histories only, and
3 with neither. Thus the net reduction is 34 percentage points, not an assertion
that every reconstructed detection is a subset of true-history detections.

For suppression the corresponding counts are 28, 39, 6 and 27. Even true-history
power was only 67% for this particular suppression design.

These comparisons locate substantial attenuation in the tip-only independent
reconstruction pipeline. History uncertainty and the omission of trait-dependent
dispersal from the independent geographic reconstruction both contribute to its
scientific scope. They do not imply a numerical failure of stochastic mapping.
The current experiment does not separately identify their contributions.

The earlier 8-tip experiment used 8 paired histories and a fixed balanced tree;
this study used 32 and independent random trees. Comparing their power does not
isolate tip count alone.

## Verification and Evidence

The campaign independently validated each completed native result, convergence
metadata, saved inputs and file receipts during execution. On 2026-10-27 a fresh
read of all 300 bound experiment receipts checked their SHA256 values and audit
bindings, recomputed U from saved N0/N1/E0/E1, S from all history pairs, and both
applicable rank directions from the 19 saved null statistics. Every count above
matched the campaign summaries. This final pass did not rerun the engines or
repeat the full history-file hashing already performed by the campaign validators.

Evidence root:
`D:/RASP5-Weave-Evidence/study-scale-20261026`

Completed campaign records:

- `n100-m1-final/campaign.json`
- `n100-m3-final/campaign.json`
- `n100-m0p3-final/campaign.json`
- `background-state.json` (status `complete`)

Prospective protocol:
`docs/phyloweave-study-scale-validation-20261026.md`.

## Architectural Consequence

Preserve history import, standardization, opportunities, visualization and
descriptive statistics. For the primary association test, evaluate a joint model
that permits trait-dependent geographic rates and compares m=1 against estimated
m using tip data. Its likelihood and conditional history generation belong in a
scientific computation engine. A GUI-only adjustment of independently drawn
histories cannot substitute for that model. No new joint likelihood or claim of
validated joint inference was implemented by this experiment.
