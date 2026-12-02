# Known-epoch conditional null validation

## Scope

This developer experiment addresses environmental misspecification in the null
generator. It does not fit Q(t), implement epoch SIMMAP, or advertise a calibrated
GUI significance test. Existing homogeneous null audits remain unchanged.

The forward simulator generates joint trait/geographic histories on the fixed
eight-tip tree. The new designs use equal binary trait roots and equal probability
over all seven nonempty geographic ranges. Reconstructed traits and geography use
the same respective root priors. The older fixed-A designs and evidence are not
modified or overwritten. Independent geographic reconstruction still omits the
trait-dependent expansion multiplier, so route differences are not solely loss
of historical information.

## Paired arms and estimand

Within each outer dataset, the same observed statistic and saved geographic
histories are used for three arms:

1. `known_epochs`: the actual, prespecified period boundaries and binary Q(t).
2. `known_time_average`: the true Q(t) averaged by **tree lineage-time** in each
   epoch, without using the observed trait states. This deliberately omits timing
   while avoiding an additional fitted-rate comparison.
3. `fitted_homogeneous`: the single Q fitted to this outer dataset's observed
   traits by the same ordinary Mk pipeline used to compute the statistic.

The null concerns trait independence from the **fixed geographic history or
saved-history ensemble**, conditional on the specified environmental schedule,
tree and both observed tip states. It is not an unconditional joint null that
resimulates and refits geography in every inner replicate. Under direct multiplier
1, the generator uses independent root priors and no trait dependence in geography.
Under multiplier 3, it supplies an association alternative; rejected independence
does not by itself establish a causal trait mechanism in empirical data.

Known Q(t) is an oracle available in this simulation study, not an estimator that
we can currently derive for empirical data. Neither a known time-average Q nor a
fitted homogeneous Q is an environment-matched null for the epoch scenarios.

## Exact forward generation and unchanged reconstruction

`infrastructure/weave/epoch_trait_simulator.py` generates a binary CTMC with
row-to-column Q and ages before present. A branch crossing a boundary is split,
and the next exponential waiting time uses the younger period. No event is
fabricated at the boundary. Both daughters inherit the parent's trait. Explicit
root probabilities are sampled, not inferred from the simulated observations.

Every simulated dataset and true path is saved. Monomorphic attempts are rejected
only for the stated both-tip-states condition, counted, and retained on disk.
Attempt limits produce incomplete tests, not synthetic successful samples. A
failed fit of an accepted dataset is retained and never replaced.

Observed and accepted null tip data go through the existing
`WeaveNullService.replicate` / `TraitHistoryService` implementation: ordinary
homogeneous ARD Mk refitting, then SIMMAP conditional on the fitted Q. Null Q(t)
is not passed as the reconstruction Q. Each side uses K histories and the same
pairing and statistic code. The observed refit is shared by all three arms.

Four routes are recorded:

- true trait / true geography: one pair;
- reconstructed trait / true geography: K pairs;
- true trait / reconstructed geography: K pairs;
- reconstructed trait / reconstructed geography: K pairs using production Weave.

Each route compares its own observed S with its own B null S values. The
predeclared score is `(1 + number(null_S >= observed_S)) / (B + 1)`, an inclusive
upper-tail rank. The exploratory 5% trigger is `score <= 0.05`. With B=19 its
minimum is 0.05. Incomplete or missing S values yield no score; all-tie samples
yield 1. These are separate route diagnostics, not a multiple-testing-adjusted
joint decision. Suppression requires a separately declared lower/two-sided test.

## Geographic opportunity

Production Weave now accepts explicit **dispersal-matrix-only strata** from a
replayed, fingerprint-bound Rust fit. Each BSM segment's q_index selects the
matching unit-d legal-expansion opportunity. Schedule ages, area order, allowed
state counts and bundled matrix fingerprints are checked. The developer experiment
also compares these opportunities against its native forward-kernel export.

This is intentionally narrow. Period distance/environment/area-size modifiers,
range constraints and combinations with static dispersal matrices remain explicit
unsupported cases rather than silently reverting to static opportunity. Existing
static readers and statistics are unchanged.

## Execution and evidence

Run with the existing RASP5 Python runtime from `E:/RASP`:

```powershell
& $py tools/run_weave_epoch_checks.py --output <new-check-directory>
& $py tools/run_weave_epoch_experiment.py `
  --design tools/weave_forward_designs/common-environment-equal-null.json `
  --output <new-null-directory> --outer 8 --inner 19 --histories 8 --threads 4
& $py tools/run_weave_epoch_experiment.py `
  --design tools/weave_forward_designs/common-environment-equal-three.json `
  --output <new-three-directory> --outer 8 --inner 19 --histories 8 --threads 4
```

The two default designs use independent outer seeds and preserve all prespecified
IDs, including monomorphic/failed datasets. Arms within an outer dataset share
prespecified simulation and refit seed schedules for paired comparisons; their
acceptance attempts need not match. They are not independent estimates.

Runs use new directories, existing subprocess/cancellation facilities and bounded
worker pools. Creating a `CANCEL` file in the experiment directory or interrupting
the command cancels the experiment; partial artifacts remain. Inputs, true paths,
native fits/logs, every attempted null dataset, root priors, Q schedules, source
hashes, route summaries and inclusive rank counts are saved. An `experiment.json`
with `status=complete` means the batch lifecycle completed, **not that every
dataset was analyzable or every model converged**. Inspect per-dataset statuses
and the analyzable denominator. `test_status=incomplete` and
`inner_fit_failures` are propagated to a nonzero batch exit, including when the
outer reconstruction completed. Cancelled native deep/replay inspectors are
terminated through the same tracked-child cancellation scope as reconstruction.

Completed receipts can be validated offline with `read_receipt` from
`tools/run_weave_epoch_experiment.py`. A stronger offline check replays every
attempted trait history from its saved model and seed, validates eligibility,
and independently recomputes U, S and the inclusive tail count:

```powershell
& $py tools/check_weave_epoch_experiment.py `
  --experiment <completed-experiment-directory> --output <new-verification.json>
```

The [2026-10-24 test report](phyloweave-epoch-null-test-report-20261024.md)
records the frozen-code pilots and their limits. No installation package was
changed.

## Interpretation limits

Eight outer datasets per scenario are a pipeline pilot, not a precise false-positive
or power study. Report analyzable counts, monomorphic counts, failures and binomial
uncertainty. Retain RR-unavailable cases (for example, no expansions) instead of
presenting only finite ratios. The same small tree cannot establish generality.
After the pipeline is independently reviewed, increase outer replication and tree
diversity, and separately study fitted/misspecified Q(t), fixed-A roots, and
nonhomogeneous reconstruction models.
