# Expanded environmental-null experiment: results

Execution: 2026-10-24 to 2026-10-25. This is a developer diagnostic experiment,
not a general validation of statistical power or empirical Q(t) estimation.
See the [prospective protocol](phyloweave-epoch-expanded-protocol-20261024.md).
The earlier 16-dataset pilot and B=1 integration smoke runs are not pooled here.

## What was run

- Two balanced, ultrametric trees: 8 and 32 tips; root age 3.
- Direct trait multiplier m(1)=1 or 3, with m(0)=1; 20 prespecified datasets per cell.
- Equal trait roots and equal probabilities across seven legal geographic root ranges.
- Two environmental periods, known Q(t), directional geographic multipliers,
  DEC generation, null range excluded, maximum range size 3.
- Three nulls: known Q(t), known time-averaged Q, and fitted homogeneous Q.
- Four truth/reconstruction routes. The same homogeneous Mk/SIMMAP measurement
  procedure is used for observed and inner simulated tip datasets.
- B=19 per null arm, K=8 histories; upper inclusive rank (1+r)/(B+1), threshold <=0.05.
- Geography is fixed within each outer dataset's inner loop. This is a
  conditional trait-independence experiment, not a joint-model likelihood test.
- Two blocks concurrently, two native workers per block. No sample replacement,
  outcome-dependent stopping, GUI changes, installer changes or scientific-kernel changes.

## Completion and denominators

| Scenario | Requested | Analyzable | Monomorphic | Failed fits | Accepted inner fits | Inner attempts | Rejected inner attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| n8-m1 | 20 | 15 | 5 | 0 | 855 | 1058 | 203 |
| n8-m3 | 20 | 15 | 5 | 0 | 855 | 1061 | 206 |
| n32-m1 | 20 | 20 | 0 | 0 | 1140 | 1161 | 21 |
| n32-m3 | 20 | 19 | 1 | 0 | 1083 | 1125 | 42 |
| Total | 80 | 69 | 11 | 0 | 3933 | 4405 | 472 |

All 69 attempted geographic fits reported convergence in native metadata.
There were no inner fit failures or incomplete tests. The 11 monomorphic outer
datasets were retained, not replaced or counted as negative tests. Inner
monomorphic attempts were retained and rejected before fitting, under the
prespecified both-tip-states condition. Independent inferential units are outer
datasets, not the 3,933 fits or individual history pairs.

## Threshold results

TT = true trait / true geography; RT = reconstructed trait / true geography;
TR = true trait / reconstructed geography; RR = both reconstructed.
Values below are triggered / analyzable datasets, not estimated effect sizes.

| Scenario | Route | Known Q(t) | Time-averaged Q | Fitted homogeneous Q |
| --- | --- | ---: | ---: | ---: |
| n8-m1 | TT | 0/15 | 0/15 | 2/15 |
| n8-m1 | RT | 0/15 | 0/15 | 0/15 |
| n8-m1 | TR | 0/15 | 1/15 | 2/15 |
| n8-m1 | RR | 0/15 | 0/15 | 0/15 |
| n8-m3 | TT | 4/15 | 5/15 | 8/15 |
| n8-m3 | RT | 0/15 | 0/15 | 0/15 |
| n8-m3 | TR | 1/15 | 1/15 | 3/15 |
| n8-m3 | RR | 0/15 | 2/15 | 0/15 |
| n32-m1 | TT | 2/20 | 3/20 | 5/20 |
| n32-m1 | RT | 0/20 | 0/20 | 0/20 |
| n32-m1 | TR | 1/20 | 2/20 | 5/20 |
| n32-m1 | RR | 0/20 | 0/20 | 0/20 |
| n32-m3 | TT | 9/19 | 10/19 | 13/19 |
| n32-m3 | RT | 4/19 | 3/19 | 4/19 |
| n32-m3 | TR | 4/19 | 3/19 | 7/19 |
| n32-m3 | RR | 1/19 | 1/19 | 3/19 |

For the prespecified main route (both reconstructed, known Q(t)):

| Scenario | Triggers | Proportion | Exact binomial 95% interval |
| --- | ---: | ---: | --- |
| n8-m1 | 0/15 | 0.00% | 0.00-21.80% |
| n8-m3 | 0/15 | 0.00% | 0.00-21.80% |
| n32-m1 | 0/20 | 0.00% | 0.00-16.84% |
| n32-m3 | 1/19 | 5.26% | 0.13-26.03% |

For n32-m3, TT under known Q(t) was 9/19 (47.37%, interval 24.45-71.14%).
The corresponding fully reconstructed result was only 1/19. With n32-m1,
TT under fitted homogeneous Q was 5/20 (25%, interval 8.66-49.10%), versus
2/20 under known Q(t) (10%, interval 1.23-31.70%). The paired TT table was:
1 triggered in both, 1 known-only, 4 fitted-only, and 14 in neither.
These are small diagnostic samples; no multiple-comparison-adjusted conclusion
that one arm is universally better is made. Zero full-route triggers do not
establish accurate calibration when the same procedure has low sensitivity.

## Effect-size diagnostics

The following are **pooled event/exposure ratios**, not medians or means of
individual RR values. Average N0/N1/E0/E1 across history pairs within each outer
dataset, sum those quantities across the same analyzable outer datasets, then
calculate (sum N1 / sum E1) / (sum N0 / sum E0). No finite-only filtering or
pseudocount was used. These descriptive pooled ratios do not have biological
confidence intervals here and are not the statistic used for the rank test.

| Scenario | True / True | Reconstructed trait / True geo | True trait / Reconstructed geo | Both reconstructed |
| --- | ---: | ---: | ---: | ---: |
| n8-m1 | 0.717 | 0.861 | 0.987 | 1.082 |
| n8-m3 | 2.472 | 0.967 | 1.285 | 0.660 |
| n32-m1 | 1.049 | 0.942 | 1.087 | 0.956 |
| n32-m3 | 2.754 | 1.248 | 1.283 | 1.040 |

Including all 20 generated truths, even monomorphic tips, the TT ratios were
0.673, 2.490, 1.049 and 2.759 respectively. Thus small-sample fluctuation is
visible even before reconstruction; the n8-m1 estimate is not exactly one.
This separate truth summary is not substituted for the conditional test sample.

Across the 552 fully reconstructed history pairs there were 375 finite
adjusted RR values, 125 positive infinities and 52 no-event cases. Those are
history-pair statuses, not independent trials or failed fits. All contributed
their event/exposure totals to the pooled diagnostic. Per-scenario statuses,
N/T/E totals, raw ratios, S values and all confidence intervals are saved in
`main01-diagnostics.json`.

## Was opportunity genuinely heterogeneous?

The following uses all 20 generated histories per scenario, including
monomorphic tip datasets, and weights by actual lineage-time.

| Scenario | Largest time fraction at one omega | Zero-opportunity time | Total lineage-time |
| --- | ---: | ---: | ---: |
| n8-m1 | 25.71% | 5.28% | 280 |
| n8-m3 | 31.88% | 16.41% | 280 |
| n32-m1 | 36.78% | 6.22% | 744 |
| n32-m3 | 36.05% | 11.67% | 744 |

Positive realized opportunities span approximately 0.002 to 20. This is a
combined directional/range/period contrast, not a 10,000-fold change solely
between periods. Unlike the earlier 97.61%-constant-opportunity fixture, no
single opportunity value dominates this experiment to a comparable degree.

## Interpretation and next diagnostic

Interpretation update, 2026-10-25: see the
[conditional-mapping audit](phyloweave-mapping-semantics-audit-20261025.md).
Maps are samples from separately fitted conditional history models, not repeated
measurements of the realized generating history. A no-sampling calculation at
the saved Q gives 82.48% X=1 occupation for n32-m3, compared with 82.31% from the
saved maps and 44.11% in the realized histories. The large occupation gap is
therefore already present in this fitted model's conditional expectation; it is
not mainly the aggregate error from using eight maps. This does not establish
the precision of RR or isolate the causes of model/data mismatch. New sampling
is paused while the estimand and inference assumptions are clarified.

The current complete reconstruction pipeline has weak sensitivity in this
shared-environment setting, despite a known threefold generating multiplier.
Both single-reconstruction routes attenuate the pooled signal, and the complete
route attenuates it further. This is not evidence that the association formula
is universally invalid, nor that increasing B alone will restore the signal.

Do not attribute all attenuation to stochastic reconstruction information loss:
homogeneous Mk ignores the generating Q(t), and independent DEC ignores m(X).
Sparse events, finite K, tip information and both forms of model misspecification
are still entangled. The original proposed follow-up was to increase K on these
same datasets and inspect event-time alignment. The subsequent read-only audit
above supersedes that priority: finite-map occupation approximation is separated
from the fitted conditional expectation without increasing K. Known-parameter or matched-reconstruction controls can
then help separate model mismatch from posterior uncertainty. A fitted empirical
Q(t) model and epoch-aware SIMMAP remain separate future work, not claimed here.

The two balanced trees have different branching-time distributions and total
lineage-time, not merely different tip counts. These 80 draws cannot establish
performance across topologies, fossils, other geographic models, hidden rates,
different root priors or real-world estimated environmental schedules. Only
the prespecified upper-tail question was tested.

## Engineering verification and evidence

- Eleven final campaign checks passed, covering frozen plans/seeds/options,
  immutable completed bindings, duplicate rejection, atomic checkpoints,
  Windows locking, native convergence metadata, denominators and real child cancellation.
- Twelve epoch regression groups passed, including 24,000 CTMC draws checked
  against analytic transition probabilities, boundary ownership and replay.
- Three forward lifecycle/cancellation groups passed.
- Four-cell real CLI smoke tests passed, including Chinese output paths;
  completed smoke resume preserved every companion file byte-for-byte.
- An actual interrupted native campaign was resumed without replacing completed blocks.
- All 16 main blocks passed deep verification. A completed main-campaign reopen
  verified/reused all 16 with unchanged completion receipts and no refitting.
- Independent aggregate recalculation checked all 80 IDs, receipt hashes,
  saved-record equality, all 828 upper-tail ranks and aggregate trigger counts.
- Clopper-Pearson intervals agreed with R `stats::qbeta` for all 230 k/n pairs
  with 1<=n<=20; maximum absolute difference 7.22e-16.
- One fresh independent review identified recovery/provenance/convergence issues;
  these were fixed and executable checks passed. No further scientific algorithm
  change was made to improve the observed results.

Raw evidence (not included in installers):

`D:/RASP5-Weave-Evidence/epoch-expanded-20261024/main01`

Its parent contains `main01-completion.json` (before reopen) and
`main01-diagnostics.json`. Checks and the reproducible aggregate calculation are
under `E:/RASP/_weave_evidence/epoch-expanded-20261024`, including `summarize_main.py`.

Provenance note: the main experiment and completed reopen used coordinator
SHA256 `3852510f422a788fe6ce8e7f84c77ceb9727128f0781a4ff5b2702010406977d`.
That source is preserved as `run_weave_epoch_campaign-main01.py` in the evidence
folder. After completion, a lifecycle-only fix preserves logs when interruption
precedes result-directory creation; another fixes the displayed resume counter.
Neither changes the simulated data, refits, statistic or saved results. The final
11-check suite includes this boundary. The intentional implementation lock means
new coordinator versions cannot resume the old campaign; existing completed
blocks remain inspectable with `check_weave_epoch_experiment.py`.

## Evidence relocation (2026-10-25)

The complete `epoch-expanded-20261024` directory, including the main campaign
and smoke checks, now resides on D:. All 115,923 files (1,201,590,179 bytes)
were copied and verified against their original SHA256 hashes. The physical
C: copy was removed after verification. Its former directory is only a
compatibility junction pointing to D:, so immutable requests, logs and project
records containing historical absolute paths remain usable without rewriting
their contents or fingerprints.

From the D: copy, all 16 main blocks passed deep replay checks, and 69 saved
projects with 483 registered objects reopened successfully. No fit or history
was regenerated. The updated `summarize_main.py` reads D: directly and writes
`main01-diagnostics-current-location.json` beside the original diagnostic. Its
scientific values exactly match `main01-diagnostics.json`; only the evidence
location differs. The original diagnostic and pre-migration summary script
(`summarize_main-original-location.py`) remain preserved.

Migration evidence is under `D:/RASP5-Weave-Evidence`: the full hash manifest
`migration-20261025.json`, final journal `migration-state-20261025.json`, and
`migration-verification-20261025/summary.json` with per-block verification files.
New experiment outputs use D: directly, not C:. Installer contents are unchanged.
