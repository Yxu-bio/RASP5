# Simple-null calibration checkpoint report

Protocol: [prospective design](phyloweave-simple-null-calibration-20261025.md).

## Implementation and executable evidence

The existing campaign coordinator now supports a `simple-null` profile, a frozen
full outer plan, and operational `--through` checkpoints. Each known/refit pair
has identical forward data and audit seed schedules. Saved S values provide
separate predeclared upper/lower plus-one ranks. Missing eligible scores remain
unavailable, with explicit counts and possible-outcome bounds.

Evidence root: `D:/RASP5-Weave-Evidence/simple-null-calibration-20261025`.

- `checks01/report.json`: four focused groups passed (plan/streams, scientific
  contract/commands, missingness/pairing, inclusive two-direction ranks).
- `legacy-checks01/report.json`: eleven existing coordinator check groups passed,
  including actual subprocess cancellation and immutable resume bindings.
- `native-mini01/campaign.json`: two paired outer datasets, B=3, K=4. Stage 1
  checkpoint and explicit resume to stage 2 succeeded. First-stage chunks were
  verified and reused; no second computation of those datasets. Twelve native
  inner reconstructions completed. Fixed geographic evaluation was reported
  separately from convergence of fitted geographic parameters.
- `verify-mini01/report.json`: all saved forward simulations, parameter contracts,
  native histories, both directional ranks and persisted summaries checked again.
- `verify-main01/report.json`: the full 30-dataset checkpoint independently reopened
  and verified successfully, including frozen software/input hashes, replay of
  all accepted/rejected simulations, native history validation and recomputation
  of upper/lower ranks and the final summaries.
- One fresh independent reviewer found no actionable issue in the scoped change
  and independently repeated read-only verification of the native mini campaign.

These checks establish execution and persistence; the mini is not calibration data.

## Formal first checkpoint

`main01` freezes 300 independent forward draws and executes the first 30 in this
stage, B=19, K=8, two blocks in parallel with four native workers each. It uses
fresh seeds and is separate from all development fixtures. All twelve selected
blocks finished with exit code 0 and status `checkpoint` (30/300, not completion
of the full plan).
The formal computation took 39.13 minutes, excluding separate final verification.

Of the 30 paired forward datasets, one was monomorphic in both arms and retained
as ineligible; 29 were analyzable. No reconstruction failures, incomplete tests
or missing scores occurred. There were 1,102 accepted inner reconstructions:
551 with fixed Q and 551 with refitted Q. The generators attempted 561 and 608
inner histories respectively; 10 and 57 monomorphic draws were rejected and
recorded. Geographic results comprised 29 fixed evaluations and 29 converged
fits, without conflating fixed evaluation with optimization convergence.

Primary route: both trait and geographic histories reconstructed.

| Parameter handling | Direction | Triggered / analyzable | Fraction | Marginal exact 95% interval |
| --- | --- | --- | --- | --- |
| Known parameters | Upper | 0/29 | 0.00% | 0.00%-11.94% |
| Refit parameters | Upper | 0/29 | 0.00% | 0.00%-11.94% |
| Known parameters | Lower | 2/29 | 6.90% | 0.85%-22.77% |
| Refit parameters | Lower | 2/29 | 6.90% | 0.85%-22.77% |

The two lower-tail triggers in the known arm and the two in the refit arm occur
on different datasets (paired cells: both=0, known-only=2, refit-only=2,
neither=25). Identical aggregate proportions do not establish equivalent tests.
Zero upper-tail triggers do not establish a zero false-positive probability.
These intervals remain wide; neither stability near 5% nor general calibration
is established by this checkpoint. Upper and lower tests are not pooled.

All diagnostic routes, shown as known-upper / known-lower / refit-upper /
refit-lower trigger counts (each denominator 29):

| Histories | Counts |
| --- | --- |
| True trait, true geography | 1 / 1 / 3 / 1 |
| Reconstructed trait, true geography | 1 / 2 / 0 / 2 |
| True trait, reconstructed geography | 2 / 0 / 2 / 3 |
| Both reconstructed (primary) | 0 / 2 / 0 / 2 |

The remaining 270 planned draws are unexecuted, not failed or non-rejecting.
Resume preserves the frozen 300-draw design and completed sample bindings.
After this null calibration, the prospective next scientific step is power at
m=3 (upper) and m=0.3 (lower), retaining the deliberate independent-reconstruction
model mismatch under alternatives. This checkpoint itself contains no power data.

Scientific scope: constant m=1, fixed eight-tip tree, matched equal independent
root priors, both tip states required. This measures conditional false-positive
frequency of the actual pipeline, not power or recovery of an exact historical path.
