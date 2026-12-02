# Conditional mapping semantics audit, 2026-10-25

## Scope and conclusion

This is a read-only audit of the completed 80-dataset environmental campaign,
restricted to its 69 eligible datasets. No new forward datasets, fits, stochastic
maps or null replicates were generated. The installer and production inference
code are unchanged. All new evidence is on D:.

The maps are possible histories conditional on the observed tips, tree, fitted
rates and model. They are not repeated measurements of the realized generating
history. Their mean need not equal that realized history, even under a correctly
specified model. A discrepancy alone does not demonstrate a mapping bug.

For the conspicuous occupation discrepancy in this experiment, a deterministic
calculation now separates finite-map Monte Carlo approximation from the fitted
model's conditional expectation. The latter is itself far from the realized
generating occupation. Increasing K under the same fitted Q does not change that
conditional expectation. This does not establish the Monte Carlo precision of
RR, event alignment, per-dataset tests or the geographic histories.

## What the existing implementation conditions on

- `trait_histories.R` obtains an empirical Q and then samples all maps at that
  fixed Q. It records `histories_conditional_on_fitted_Q`. This experiment uses
  homogeneous ARD and an equal root prior, not estimated epoch Q(t), a Q posterior
  sample, or the realized generating root state.
- Equal root prior does not mean equal root posterior probabilities after
  conditioning on tips.
- The initial reconstruction project's trait maps are not the observed maps used
  by the rank experiment. `WeaveNullService.replicate(0, ...)` refits/remaps the
  observed tips, and all four observed routes use that audit's saved maps. This
  audit reads those exact `observed/histories` objects, not the initial set.
- The geographic history set is held fixed in the conditional-null inner loop.
- Independent pairing approximates a product of separate conditional history
  distributions, not a joint posterior under a trait-dependent geographic model.
- The actual statistic tested is mean U. The reported pooled RR is a ratio of
  averaged/summed event and exposure components, not mean per-map RR or a fitted
  estimate of the generating multiplier m.
- The existing production NOTE already disclaims joint-parameter confidence or
  credible intervals. The overstatement was in interpreting the recovery
  diagnostics as if they measured faithful recovery of one realized history.

## Native export checks

All 69 datasets, 552 saved maps and 57,065 exported intervals were checked against
the original RDS maps. The check reads native `maps`, `mapped.edge`, Q, edge order,
tip labels/states, and node depths. It compares every exported state interval's
label and old-to-young endpoints with the native branch segment order.

State dictionaries, Q labels, actual tip observations, root settings, total
branch lengths, native occupation sums and standardized occupation sums agree.
The totals also match the exact maps used in the saved four-route summaries.
Hand-calculated asymmetric intervals check the pre-change event-boundary rule.
Source hashes were verified before and after inspection. This excludes the
tested label/direction/export errors as the explanation of the occupation gap;
it does not prove every engine algorithm or all application code error-free.

## Deterministic fixed-Q expectation

For each saved fit, scaled pruning and outside messages give conditional branch
endpoint weights. A block matrix exponential integrates the state-occupation
reward between endpoints. The same calculation is split at age 1 for old/recent
occupation. Q, observed tips, topology, branch lengths and equal root prior are
unchanged. There is no optimization and no stochastic history generation.

This is a diagnostic application of Markov reward expectations, not a new GUI
reconstruction engine. It follows the simulation-free mapping principle in
[Minin and Suchard (2008)](https://pmc.ncbi.nlm.nih.gov/articles/PMC2607419/).
It computes numerical conditional means, not the full path distribution or a
parameter-integrated posterior. It does not compute a deterministic RR.

Checks passed:

- 48 independent reward-matrix comparisons against quadrature using closed-form
  two-state transition probabilities, including highly asymmetric and near-zero
  rates, at tolerance 1e-9.
- Exhaustive four-tip-pattern enumeration on a two-tip toy tree: total probability
  one and likelihood-weighted conditional occupation equals the unconditional
  analytic expectation; state-label swapping exchanges T0/T1.
- T0+T1 equals total branch length and old+recent occupation equals total
  occupation on each branch.
- Conditional likelihood agrees with each saved native fit; maximum absolute
  lnL difference across 69 datasets is 5.329071e-14.

During diagnostic development an initial `ape::matexpo` reward-block calculation
failed the independent quadrature check. It was replaced by general
`expm::expm` before any expectation result was accepted. This change is confined
to the new diagnostic and does not change the previous generator or map sampler.

## Results

Fractions below use the same eligible datasets in each row and weight by branch
duration. Saved-map occupation is averaged within a dataset before pooling.
These are not 552 independent biological observations.

| Scenario | Datasets | Realized X=1 time | Saved-map mean | Fixed-Q conditional expectation |
| --- | ---: | ---: | ---: | ---: |
| n8-m1 | 15 | 32.94% | 81.50% | 81.24% |
| n8-m3 | 15 | 37.80% | 83.36% | 82.88% |
| n32-m1 | 20 | 45.68% | 84.20% | 84.53% |
| n32-m3 | 19 | 44.11% | 82.31% | 82.48% |

For n32-m3, the saved-map approximation differs from the deterministic mean by
0.17 percentage points, while the deterministic mean differs from realized truth
by 38.37 points. This is a descriptive difference, not an attribution percentage
or a calibrated error bound. Individual datasets have larger finite-map errors:
the largest absolute mean-occupation gap across all 69 is 5.59 percentage points.

The temporal structure of n32-m3 is especially informative:

| Epoch | Realized X=1 time | Saved-map mean | Fixed-Q conditional expectation |
| --- | ---: | ---: | ---: |
| Ages 3 to 1 | 7.14% | 79.44% | 79.34% |
| Ages 1 to 0 | 60.86% | 83.62% | 83.91% |

Generation uses q01=0.05/q10=2 in the older epoch and q01=2/q10=0.05 in the
recent epoch. The observed X=1 tip proportion averages 84.54%. A single fitted
Q is used across the entire reconstruction tree; its per-dataset stationary
X=1 fraction has median 85.94%. This is consistent with the homogeneous model
explaining X=1-rich tips by persistent X=1-rich histories rather than the
generating temporal reversal. This is an interpretation of the saved fits, not
an isolated causal estimate of misspecification: model, fitted-rate error and
limited tip information have not been separated by a matched-Q(t) calculation.
The same occupation discrepancy occurs with m=1, so its occurrence does not
require a trait-dependent geographic multiplier.

## Correct interpretation and remaining limits

1. Computational correctness asks whether saved maps and statistics implement
   their declared conditional model. The native checks address that layer.
2. Monte Carlo accuracy asks whether finite maps approximate that conditional
   model's expectation. The deterministic occupation calculation addresses one
   such summary. It is not a check that maps resemble the generating path.
3. Inferential performance asks whether a specified estimator/test answers its
   stated question over independent datasets generated under stated mechanisms.
   It requires an explicit estimand and calibration design. Maps are not extra
   experimental replicates, and their ranges are not automatic confidence or
   credible intervals for a joint association parameter.

Simulation-based validation is not inherently a mistake; using realized-path
agreement as the universal validity criterion is. The present campaign evaluates
a model-mismatched measurement pipeline under an environmental generator. Its
results do not invalidate stochastic mapping in general, do not establish the
irrecoverability of historical information, and do not validate inference of m.

Known Q(t) in the NULL GENERATOR does not make the RECONSTRUCTION model Q(t).
In this experiment both observed and null tips still pass through homogeneous
ARD. Do not call the entire inference pipeline correctly specified simply
because one null arm uses the generating environmental schedule.

Further bulk simulations and new maps remain paused. The outstanding decision is
whether the product targets descriptive association under separate models, a
calibrated conditional independence test, or estimation of a coupled rate effect.
Those are different targets. Joint/epoch-aware reconstruction, empirical Q(t)
estimation, eventwise accuracy, geographic diagnostics and full uncertainty
propagation are not implemented by this audit.

## Evidence

`D:/RASP5-Weave-Evidence/mapping-semantics-20261025/` contains:

- `audit.json`: all native-map checks, per-dataset occupation, fitted Q and hashes.
- `native-check.json`: RDS-to-interval verification results.
- `conditional-occupation.json`: deterministic conditional expectations and tests.
- `occupation-summary.json`: reconciled comparison, source fingerprints and limits.
- Native request and stdout/stderr logs. Original experiment files are unchanged.

Reproducible scripts are in
`E:/RASP/_weave_evidence/epoch-expanded-20261024/`: `audit_mapping_semantics.py`,
`inspect_native_maps.R`, `inspect_conditional_occupation.R`, and
`summarize_mapping_semantics.py`. All use saved files; output paths must be new.
