# BayArea: distance-effect model comparison

RASP5 can estimate a Savage-Dickey Bayes factor from a completed BayArea
`DISTANCE NORM` run. This is posterior postprocessing: it does not rerun MCMC,
change the tree or node probabilities, or require R on the user's computer.

## Open the comparison

1. Complete a BayArea `DISTANCE NORM` analysis and inspect its parameter traces.
   The [Psychotria convergence tutorial](BayArea_distance_norm_convergence.md)
   provides the inputs, settings and a reproducible four-chain case.
2. Select that analysis under **Analyses** and open its result tree.
3. Click **Distance Effect** in the result-window toolbar.
4. Read the status and warnings before interpreting the Bayes factor. Inspect
   **Chains**, **Bandwidth Sensitivity** and **Diagnostics** as well as the
   **Comparison** tab.
5. Use **Export Report...** to export JSON or CSV. **Method and Sources** records
   the calculation method and the source parameter files.

New analyses calculate the report automatically. For a result saved before
this feature was introduced, click **Recalculate**. It reads the original
files in the background and saves the report back to that analysis. Reopening
the project retains the report. The main **Results** page also includes a
**Distance effect** table; the node table remains the default.

To change burn-in, use BayArea's Tracer View and **Calculate**. The comparison
is recalculated with the updated retained samples. **Recalculate** in the
comparison window uses that result's saved burn-in, not a different analysis's
current settings. The RASP convention retains logged cycles **>= burn-in**.

## What is being compared?

The alternative is the fitted distance-dependent model. The null fixes the
distance exponent `beta` (`distP` in the trace) to zero. Under the supported,
untruncated `DISTANCE NORM` model, beta = 0 removes distance dependence.

The null uses the **same gain and loss priors as this fitted run**. It is not
a second run made with the GUI's `INDEPENDENCE` recommended settings, whose
priors may differ. No separate INDEPENDENCE chain is needed or launched.

```
BF distance / no distance = prior density at beta = 0
                           / posterior density at beta = 0
```

- BF > 1 favors the distance-dependent alternative; BF < 1 favors the null.
- BF near 1 means little discrimination between these models under the chosen
  priors. It does not establish that distance has no biological importance.
- `ln BF` is the natural logarithm in the same direction, not `2 ln BF`.
- A density at zero is not the proportion of MCMC samples equal to zero.
- A Bayes factor is not a posterior model probability. Changing the prior
  scale changes the comparison and must be reported.

For **Distance power + = T**, the alternative has beta > 0, with a half-Cauchy
prior and a right-hand boundary density at zero. For signed beta, the prior
is Cauchy and zero is an interior point. The original saved prior scale is
used, never substituted with the current GUI default.

## Status and limitations

| Status in the window | Meaning |
| --- | --- |
| Approximate estimate | The implemented screening rules found no warning; this is not proof of convergence or BF accuracy. |
| Provisional estimate | A value is shown, but chain agreement, ESS, drift, local sampling or bandwidth sensitivity needs attention. Do not present it as settled evidence. |
| Insufficient samples near zero | Fewer than 20 pooled draws are within one KDE bandwidth of zero; the numeric BF is withheld. A tiny estimated KDE tail must not become an enormous, misleading BF. |
| Comparison unavailable | The original files/settings cannot support this calculation. Read the specific reason in the window. |

The first implementation supports repaired-engine, untruncated DISTANCE NORM
runs without raw additional engine options. It does not compare arbitrary
BayArea models, truncated-distance models or custom raw-option variants.
INDEPENDENCE remains available for compatibility but is not recommended for
new inference because of its previously observed mixing problems.

The original chain directories must retain `*.parameters.txt`,
`bayarea_manifest.json`, `bayarea_stdout.log`, `bayarea.areas.txt`,
`bayarea.geo.txt` and `bayarea.tree.txt`. The manifest and engine log must
identify the repaired engine and agree on model/prior settings. Files from
unpatched engines are not assigned a guessed prior. All chains must have
matching settings and inputs. Missing chains, duplicate paths and malformed
samples are reported, not silently dropped.

If the raw files are no longer available, an already saved report can still
be viewed and exported, but cannot be recalculated until its sources are
restored. A failed recalculation keeps the saved report and labels it as the
previous report rather than overwriting it with an unavailable result. Moving
the whole project preserves its relative source paths.

## Estimation details

The Python implementation evaluates Gaussian kernels directly at zero using
the R `bw.nrd0` rule (sample SD and type-7 IQR). Positive-only samples use
reflected kernels, doubling both the posterior and prior boundary densities.
The bandwidth is selected from the original draws, not from a doubled,
mirrored sample. All retained draws are pooled with equal weight.

The report includes separate per-chain estimates, approximate kernel
contribution counts, and bandwidths 0.5h, h and 2h. More than a two-fold change
or a change in BF direction triggers a warning. Bandwidth sensitivity is
**not a confidence interval**. ESS, half-mean shifts and split-Rhat use
RASP5's existing lightweight diagnostics, not rank-normalized diagnostics.

## Verified example

The existing Psychotria four-chain run (4 x 5,000,000 cycles, sampling every
1,000 cycles, burn-in 500,000, base seed 20260829) retained 18,004 samples.
Its approximate BF was **1.184**, with ln BF **0.169**. This is close to one,
not strong support for a distance effect. These values describe that saved
run and prior, not a required value for other datasets or seeds.

See [implementation verification](../bayarea_distance_comparison_verification.md)
for executable tests and remaining observations.

## Sources

- [Landis et al. (2013), Systematic Biology](https://doi.org/10.1093/sysbio/syt040):
  BayArea and distance-effect comparison using a Savage-Dickey ratio.
- [R stats bandwidth documentation](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/bandwidth.html):
  `bw.nrd0` rule.
- [R stats density documentation](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/density.html):
  kernel density estimation and FFT-grid approximation.

R is used only for development-time numerical cross-checks. The application
uses Python for this feature and does not invoke an R process.
