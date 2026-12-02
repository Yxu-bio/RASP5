# Conditional-null outer calibration: developer experiment

This is an executable research harness, not a released significance test.
The GUI still exposes conditional null diagnostics, not a calibrated p value.

## Question and scope

Under independently generated binary traits, how often does the complete
fitted-Q conditional-null workflow produce a small prespecified empirical
tail score? The tree and saved geographic BSM histories are held fixed.
This is a conditional, fixed-geography experiment. It does not validate
geographic reconstruction, parameter-posterior uncertainty, other trees,
hidden-rate models, power, causal interpretation or evolutionary replication.

Outer truth is explicit Q, not the Q estimated from the source project's
observed trait data. The source trait history supplies its tree, taxon names,
state dictionary and configuration. Each scenario overrides the Mk model
and reconstruction root. Its true simulated history is retained for audit
but is never substituted for an inferred history in the tested statistic.

## Procedure

1. Save the complete versioned design before calculation: rates, fitting
   model, roots, seeds, counts, attempt limits, history pairs, alpha and tail.
2. Generate traits with native `phytools::sim.history`, using known Q and an
   explicit equal/stationary generative root. Retain every attempted tip CSV
   and native RDS. Accept only datasets containing both tip states.
3. For each accepted dataset, recreate the fitted trait-history source that
   the current GUI workflow requires. This fits Q from those tips and creates
   one history. The known generating Q is NOT passed to that fit.
4. Run the same production conditional-null implementation: refit observed
   tips and reconstruct K histories, generate B accepted datasets under the
   fitted Q, refit/reconstruct those datasets, and compare the same statistic
   S using the fixed geographic histories. Worker count does not change seeds.
5. A computation failure is retained, not replaced. An incomplete inner audit
   has no tail score. Attempt-limit exhaustion is explicit. Only monomorphic
   tip datasets are rejected and redrawn under the sampling condition.
6. For a complete inner sample, compute `(1 + extreme_count)/(B + 1)` with
   inclusive ties and the predeclared upper, lower or absolute-S tail. Mark a
   *candidate rejection* when that score is <= alpha. No tail selection after
   examining outcomes and no pooling across scenarios.

The +1 empirical rank avoids a zero Monte Carlo score; it does not establish
exact validity for this fitted-Q composite-null procedure. Ordinary Mk
fitting is unchanged and is not an ascertainment-corrected likelihood.

## Outputs and interpretation

`calibration.json` is published only after validation. An unavailable trial
can appear in a completed experiment, but the status is then
`finished_with_unavailable`, not `finished`. CLI exit codes: 0 all planned
outer datasets evaluable; 2 any unavailable/not-generated dataset; 130
cancellation. Interrupted runs keep partial evidence without publishing a
completed result. Native generation errors fail explicitly.

`summary.csv` reports planned, accepted, evaluable and unavailable counts,
candidate rejection fraction among evaluable trials, its equal-tail 95%
Clopper-Pearson Monte Carlo interval, and missing-outcome bounds among all
accepted outer datasets. These last bounds assign all missing outcomes first
to non-rejection, then to rejection; they are NOT confidence intervals.
Attempt-limit shortfalls are separate from accepted computation failures.
Intervals among evaluable cases can be selection-biased if failures are
informative. Never interpret unavailable outcomes as non-significant.

The reader verifies companions, seeds, acceptance decisions, source-fit
data/model bindings, complete inner audits, scores and summary denominators.
Moving the result directory and reopening it needs no engine execution or
original project access. Source fingerprints are provenance, not instructions
to rerun or alter the source project. This harness creates no project object.

## Running

Use the application's Python runtime and a new evidence directory:

```powershell
python tools/run_weave_calibration.py --project <project-directory> `
  --trait-history <trait-history-object-id> --bsm-history <bsm-object-id> `
  --state-one <focal-label> --design tools/weave_calibration_pilot.json `
  --output <new-evidence-directory>
```

The checked-in pilot is intentionally small: three scenarios, six accepted
outer datasets each, B=19, K=8, six workers, upper tail, alpha=.05. Its minimum
score is .05. It is a pipeline pilot, not sufficient to establish 5% error
control. Even 0/6 rejections has a two-sided 95% binomial upper limit near 46%.
Larger calibration designs must be declared before execution; change counts
and budgets in a separate design file and use a new output directory.

## Methodological references

- Morris, White and Crowther (2019), simulation-study design and Monte Carlo
  uncertainty: https://pmc.ncbi.nlm.nih.gov/articles/PMC6492164/
- Phipson and Smyth (2010), nonzero Monte Carlo permutation ranks:
  https://pubmed.ncbi.nlm.nih.gov/21044043/ . This reference is NOT a proof of
  fitted-Q bootstrap validity here.
