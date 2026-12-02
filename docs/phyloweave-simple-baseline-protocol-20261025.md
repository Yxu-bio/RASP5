# Simple baseline validation protocol, 2026-10-25

## Target and scope

Primary target: the upper/lower conditional rank test of S, where S is the
arithmetic mean of U over K independently paired trait/geographic maps. RR is
descriptive and is NOT presumed to estimate the generating multiplier m.
The primary route is `reconstructed_both`; truth-based routes are diagnostics.

Maps are samples of model/data-conditional histories, not independent biological
replicates or repeated observations of a realized true history. Independent
outer datasets are the units for false-positive/power assessment. Fixed-tree
experiments do not include tree uncertainty.

## Settings ledger

| Setting | Generation | Reconstruction |
| --- | --- | --- |
| Tree | Fixed eight-tip tree, root age 3 | Same topology and branch lengths, no rescaling or minimum-length modification |
| Trait | Binary constant Q: q01=q10=0.5 | Homogeneous ARD, either known fixed Q or empirical Q |
| Trait root | Equal 0/1 | Equal prior, not a fixed true root or equal posterior |
| Geographic process | DEC, d=0.2, e=0.1, j=0 | DEC, either fixed d/e or optimized d/e |
| Ranges | Three areas, max size 3, null excluded | Identical state space |
| Geographic root | Equal across all seven legal ranges | Equal prior |
| Root dependence | Independent trait/range draws | Separate models |
| Geographic modifiers | Unit off-diagonal dispersal weights, one period | Same explicit matrix, no time stratification |
| Tip observations | Generated discrete traits and exact ranges | Only these observations plus tree/settings are passed to engines |
| Eligibility | Prespecified outer IDs; monomorphic traits recorded and excluded | Same both-tip-states restriction in inner generation |

At m=1 these settings are intended to provide the simple matched-model baseline.
Native forward geographic kernels and Rust reconstruction still have different
implementations; matching settings is not by itself proof of numerical identity.
Prior kernel checks remain evidence, not a substitute for checking current
effective requests. No unconditional false-positive claim follows from the
conditional two-tip-state experiment.

## Cells and tails

| Parameter mode | Multiplier | Primary tail | Purpose |
| --- | ---: | --- | --- |
| known | 1 | upper | Known-parameter conditional-null baseline |
| refit | 1 | upper | Parameter-estimation conditional-null baseline |
| known / refit | 3 | upper | Power under trait-dependent geographic generation |
| known / refit | 0.3 | lower | Power for suppression |

The known arm fixes the marginal trait Q and geographic baseline d/e. It DOES
NOT pass m to BSM, ancestral states, true event times or realized histories to
either reconstruction engine. Under m != 1 the geographic coupling is absent
from reconstruction by design: that is the method being evaluated, not a reason
to dismiss an unfavorable power result. Known and refit cells reuse the same
forward seed/data within each multiplier and are paired, not independent outer
replicates.

The known inner generator uses generating Q; all observed and inner trait maps
also use that fixed Q. The refit inner generator uses the observed audit's fitted
Q, and each observed/inner dataset is fitted by the same empirical-Q procedure.
Geographic fitted parameters and BSM histories are held fixed within an outer
dataset's inner loop. Neither arm conditions reconstruction on true paths.

Upper score: `(1 + count(S_null >= S_observed)) / (B + 1)`.
Lower score: `(1 + count(S_null <= S_observed)) / (B + 1)`.
Ties are inclusive, threshold is `score <= 0.05`, and the direction is declared
before generation. No post-hoc tail choice or uncalibrated two-sided procedure.
With B=19, the minimum score is 0.05. With the default smoke B=3, it is 0.25;
that run cannot assess the 5% threshold. Refitted composite-null scores are not
automatically exact p values.

The zero-effect lower-tail false-positive study is also required before claiming
calibrated suppression inference; the initial six-cell smoke covers only the
upper-tail zero-effect cell and does not satisfy that later requirement.

## Failure, convergence and evidence

- Monomorphic outer datasets are retained as ineligible, with no replacement.
- Monomorphic inner attempts are logged and rejected up to an explicit limit.
- Failed, nonconverged geographic fits and incomplete inner tests remain visible;
  they are not replaced by favorable datasets. The batch returns nonzero when
  actual pipeline failures occur. An all-ineligible batch is not evidence of a
  working reconstruction pipeline.
- Known geographic parameters use native `mode=evaluate`, never an optimizer
  with zero free parameters. BSM may consume the replay-validated result only
  through an explicit developer opt-in. It is NOT marked optimizer-converged.
- Fixed-Q trait histories explicitly report `fixed_developer` and
  `histories_conditional_on_known_Q`. Empirical histories retain their existing
  metadata. phytools optimizer convergence is unavailable in this interface;
  successful execution is not reported as confirmed convergence.
- All runtime requests, native outputs, logs, truth and standardized results are
  retained in fresh D: directories. Existing output cannot be overwritten.
- Saved results are reopened and independently checked for ranks, counts, Q,
  fixed geographic parameters, branch settings, and forward-attempt replay.
- Existing GUI behavior, default fitted-model requests and installer are unchanged.

## Execution and progression

`tools/run_weave_simple_baseline.py` reuses the existing forward simulator,
project/task services, trait sampler, Rust fit/BSM services and epoch audit. It
does not implement a new likelihood or sampler. Parallelism is across inner
replicates; seeds do not depend on worker completion order.

Initial end-to-end scope: one prespecified outer dataset per cell, B=19, K=8,
four workers. This is six pipeline executions on three paired generating
datasets, NOT a false-positive/power calibration. Keep early failed development
runs separate and do not count them as scientific outer replicates.

Next gate is a prospectively specified, adequately sized m=1 calibration for
both tails, reporting eligible, analyzable, failed and unavailable totals and
binomial intervals. Only then interpret power across independent outer data.
No automatic large campaign is started by this protocol. Shared-environment
experiments remain a separate later stage: a fixed known environmental schedule
belongs in the conditioning set, while an unobserved/random shared environment
requires its own null definition. m=1 alone does not specify that conditioning.

The earlier epoch experiment is retained as a model-mismatch stress test, not a
verdict on stochastic mapping or on the entire Weave architecture. See the
[mapping audit](phyloweave-mapping-semantics-audit-20261025.md).
