# Prospective simple-null calibration

This protocol is recorded before starting `simple-null-calibration-20261025/main01`.
It concerns the existing separate trait/geographic reconstruction pipeline.
Stochastic histories are conditional draws, not repeated observations of a true path.

## Fixed design

- 300 prespecified independent forward datasets, in blocks of five. The first
  operational checkpoint is 30; checkpoint size is not chosen from scores.
- Fixed balanced eight-tip tree, root age 3, constant binary Q with q01=q10=0.5.
- DEC, d=0.2, e=0.1, j=0, three areas, maximum range size 3, null excluded.
- Constant unit off-diagonal dispersal weights, trait multiplier m=1.
- Independent equal root priors for trait states and all seven legal ranges.
- The same forward data are used in known-parameter and refitted-parameter arms.
  The latter fits ARD Q and DEC d/e. Known parameters are evaluated, not optimized.
- 19 accepted inner simulations per eligible outer dataset, at most 1000 attempts.
  Both observed tip trait states are required in outer and inner data. Outer
  monomorphic data are retained and not replaced. Inner rejections are retained.
- Eight conditional histories per reconstruction. At most two concurrent blocks,
  four native workers per block. Evidence and runtime temporary files are on D:.

## Measurement and inference

The primary route is `reconstructed_both`; the other three routes are diagnostic.
S is the arithmetic mean of U over the prescribed history pairs. RR is descriptive;
this experiment does not certify RR as an estimator of a generating multiplier.

Both directional scores are predeclared and computed from the same stored S values:
upper `(1 + count(S_null >= S_obs))/20`, lower
`(1 + count(S_null <= S_obs))/20`. A directional score <=0.05 triggers its respective
test. Inclusive ties are conservative. These are separate tests, not a combined
two-sided procedure. There is no retrospective selection of the favorable tail.

For each mode and direction report triggered/analyzable, exact marginal 95%
Clopper-Pearson interval, eligible and unavailable counts. Failed/incomplete tests
are not non-rejections. Also report the bounds obtained if all unavailable eligible
outcomes had rejected versus none. The independent unit is an outer dataset, not
a map, pair or inner replicate. Pairwise disagreements use only complete paired
tests. BSM convergence and fixed evaluations are counted separately.

The target is conditional false-positive frequency for this tree and constant
model. Root distributions and model assumptions match at m=1. This does not test
power, general tree shapes, hidden rates, environment confounding or model misspecification.
An interval containing 5% is not proof of calibration. Checkpoint intervals are
descriptive marginal intervals, not simultaneous guarantees over repeated looks.
Even 300 eligible datasets give about 1.26 percentage points of Monte Carlo SE
near 5%; actual denominators may be smaller because of conditioning or failures.

## Persistence

The existing epoch campaign coordinator owns execution, cancellation and resume.
The manifest freezes the full 300-dataset plan, designs, seeds, software hashes and
inference declaration. Verified outputs are rechecked before reuse. Only interrupted
attempts can replay identical seeds in a new directory; scientific failures remain.
Resume must use identical scientific settings and software. Stage limits may advance
only to complete block boundaries. A checkpoint is not completion of all 300.

Example first stage:

```text
python -B tools/run_weave_epoch_campaign.py --profile simple-null --output D:/RASP5-Weave-Evidence/simple-null-calibration-20261025/main01 --outer 300 --chunk 5 --inner 19 --histories 8 --threads 4 --jobs 2 --max-attempts 1000 --through 30
```

Continuation uses the same command with `--resume` and a later block boundary.
No simulator, likelihood, map sampler or GUI inference rule is changed by this coordinator profile.
