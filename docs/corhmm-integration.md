# corHMM engine

RASP5 uses one engine: the author's unmodified corHMM 2.10.5 in the bundled R
runtime. [Source pin and rebuild instructions](corhmm-engine.md).
No existing trait or geographic backend is replaced. No installer was rebuilt.

## Entry and outputs

New Analysis > Trait Reconstruction - Single Tree > corHMM.
Select one or more discrete character columns in Parameters > Model. ER, SYM
and ARD are supported, with 1-8 hidden rate categories, stationary/equal/
Maddison-FitzJohn/custom root priors, rate bounds, evaluation limit, likelihood
tolerance and random seed. Lewis ascertainment correction is unavailable because
the author's returned score fails the conditional-on-variable-tips check. Parameters has three
tabs: Model, Constraints, Fixed Nodes. Inputs/Parameters navigation and the
existing task/cancellation/project system are retained.

Multi-character models support native dependent constraints, independent ARD
constraints (one rate category), or a custom rate-index matrix. Zero forbids a
transition; equal positive integers link rates; positive indices are consecutive
from one. Import a square numeric CSV without headers or edit the labeled table.
State order is category-major over the displayed observed-combination dictionary.
Changing characters/categories/collapse requires resetting indexed constraints.
Initial rates or a fully fixed rate vector use native parameter-index order and
require one start. Custom root probabilities use the displayed joint-state order.
Fixed nodes use an exact descendant-taxa clade and a one-based state index.
They require one rate category and fit-only mode. The native likelihood for this
case is independently verified. Native hidden-category clamps do not fix a joint
state, and native ancestral reconstructions do not consistently propagate clamps.
For independent models with missing combinations, only active parameter IDs count:
they are numbered consecutively, preserving shared rates; the original IDs are saved.

The result tree can show marginal probabilities, joint ancestral assignments,
or scaled likelihoods. Hidden categories are summed for observed-state displays.
Joint assignments are drawn as one-hot assignments, NOT as posterior certainty;
scaled likelihoods are NOT labeled marginal posterior probabilities. Fit-only
mode saves statistics without inventing ancestral nodes. The workspace provides
observed/hidden estimates, tip-state estimates, Q, effective parameter-index
matrix, per-start likelihoods, parameter count, AIC and AICc. Hidden-category
labels can switch between fits; R1 is not a named biological regime.

Literal state labels including F, T and 0 are encoded through an explicit state
dictionary. R numeric state codes never replace the user's labels in displays.
Missing cells use `?` internally; `A&B` encodes uncertainty between A and B.
An ambiguous set is not a separate state and not a count of simultaneous states.
Multi-character combination labels preserve both character names and values.
The collapse option controls whether unobserved combinations are omitted.
In the author version, collapse=FALSE retains the complete state space:
unobserved combinations remain in the model alphabet, Q, tip likelihoods,
ancestral estimates and histories. RASP no longer rejects this configuration.
Internal nodes, including the root, map by exact descendant taxa, not node order.

## Scientific and execution semantics

- Likelihoods and reconstruction use native corHMM::corHMM, not GUI calculations.
- Reconstruction uses the selected native marginal/joint/scaled/none algorithm;
  observed/hidden joint-state probabilities and joint ancestral assignments are
  different concepts and are labeled separately.
- Root priors: yang (stationary), equal (uniform), maddfitz (Maddison/FitzJohn),
  custom (explicit numeric probabilities).
  Equal is passed as an explicit numeric vector over all observed/hidden state
  combinations, as permitted by the official fitting API. `equal` is a RASP
  setting, not a string forwarded to corHMM. The old RASP alias `flat` is accepted
  only for compatibility and normalized to `equal`; old source files are not
  rewritten. The official fitting flags are `yang` and `maddfitz`; `flat` is NOT
  an official uniform fitting flag. Describing its non-Yang behavior as a native
  uniform-prior bug was incorrect: forwarding that alias would be adapter misuse.
- Native rate defaults are 1e-9 to 100; optimizer is NLOPT_LN_SBPLX,
  maxeval=1000000, ftol_rel=sqrt(machine epsilon).
- RASP defaults to four independently seeded native random starts. On Windows,
  parallelism uses separate R processes, each nstarts=1 and n.cores=1; corHMM's
  native mclapply multicore route is not used. The best finite lnL is selected,
  with deterministic lowest-start-index tie breaking. Worker count changes do
  not change the start seeds or selection policy.
- The selected native fit does not expose a convergence code. RASP reports
  **not reported**, never infers convergence from successful process exit.
  Fully fixed rate vectors report optimization as not applicable. Their fitted
  rate-parameter count is zero for AIC/AICc; native package scores are retained
  separately because native corHMM counts the rate indices even with `p` fixed.
- Fitting adds sqrt(machine epsilon) to every branch only if any branch is at
  or below machine epsilon. Node reconstruction separately floors very short
  branches to 1e-5. Original and effective trees, offset and count are retained.
  Negative/nonfinite lengths and unary nodes are rejected.
- AICc is unavailable when tips <= parameters + 1, even if native corHMM
  computes an algebraically finite but invalid small-sample correction.
- Each run saves full-precision tree, encoded trait matrix and label dictionary,
  request JSON, script copy, all native fit RDS files, stdout/stderr logs,
  selected result and project snapshot. Provenance records R/script/package-code
  SHA256. Package version and R version appear in the result and run record.
- Results reopen without rerunning R. Unknown format/version or incomplete
  node/state/Q coverage is rejected. Failures and cancellation retain artifacts
  without publishing a successful project result. No fallback engine is used.

## Current Limits

Single tree; at most 64 joint observed/hidden states and at least two identifiable
states per selected character. No tree-set aggregation or automatic batch search
over models/category counts is exposed. Independent mode is native ARD with one
category; other constraints can use an explicit custom matrix. Native `p` fixes
the entire vector, not a mixture of fixed and fitted parameters. No continuous
trait models are supplied by this interface. Package plotting helpers are not
all replicated as separate RASP commands.

Saved single-tree fits now offer **Generate Histories**, using corHMM::makeSimmap
with strict failure instead of shortest-path substitution. Observed-state and
joint observed/hidden-category views are separate. See [corHMM stochastic
histories](corhmm-histories.md) for the contract, safety adapters and tests.
Existing phytools histories remain available unchanged.

**Fixed-node fits cannot publish ancestral estimates or generate histories.** Native fitting and makeSimmap
apply their node constraints at different stages; equivalent conditioning has
not been verified. This workflow fails explicitly instead of ignoring the
constraints. Multi-character histories currently project onto the complete
observed combination, not a user-selected individual character.

New fit requests/results use version 2; version 1 fitted results remain readable.
The request retains all encoded columns, combination/character dictionaries and
allowed tip states. Root prior weights, custom rate indices, fixed parameters,
Q and information-criterion counts are validated against the request.

Earlier result snapshots and complete histories are read-only. Starting new
histories with an old fitted object is refused before launching R. Users may
explicitly run a new fit with 2.10.5; this never overwrites the old result.
New fits record package code and winning fit fingerprints. Character combination
order, hidden categories, root weights and indexed constraints are bound to the
actual fitted matrix names, not inferred by parsing historical state names.

## Sources and Checks

- [Author source and native API at the integrated revision](corhmm-engine.md)
- [Current scientific and integration checks](corhmm-upgrade-20261104.md)

Run tools/run_corhmm_checks.py --workdir <fresh D: directory> with the application
Python runtime. Checks cover native/direct agreement, serial/parallel seeds,
ER/SYM/ARD, root priors, hidden-state marginalization, public primates data,
schema rejection, GUI navigation, Chinese paths, root display, project reopen,
analysis export, cancellation, missing dependencies and final-save rollback.

Historical validation (the following results describe the versions then installed):

Local validation on 2026-10-12:

- 14 integration check groups passed at both 100% and 150% DPI, Python exit 0.
- Direct native corHMM replay agrees on lnL, rates and node probabilities,
  including explicit Equal priors with hidden categories.
- The bundled public primates example, Unicode taxa/states, invalid small-sample
  AICc, unknown formats and malformed results were exercised.
- Independent review identified the need to map Equal to official numeric weights
  and incomplete active-ID rollback; both were covered by executable regressions.
- Existing analysis-flow and categorized-method navigation regressions passed,
  including real DEC runs and the original R BioGeoBEARS six-model comparison.

Evidence: D:/RASP5_CorHMM_20261012/suite11-reviewed (100%),
D:/RASP5_CorHMM_20261012/suite12-final150 (150%),
D:/RASP5_CorHMM_20261012/flow01 and organization01.

Expanded verification on 2026-11-02: original analysis 14 groups, expanded
analysis 14 groups, original histories 10 groups, all process exits 0. High-DPI
editor checks, state-order reset, exact numeric round trip and syntax checks
also passed. See [expanded integration evidence and remaining limits](corhmm-expanded-20261102.md).

2026-11-03: Equal now persists as `root_prior="equal"`. Legacy `flat` settings,
fits and histories remain readable without changing their scientific settings or
files. New fitting requests still pass the same official numeric uniform vector;
this is an identifier/attribution correction, not a new root model or native fix.

Verification: `tools/run_corhmm_equal_prior_checks.py` passed five groups (exit 0)
in `D:/RASP5-Weave-Evidence/corhmm-equal-20261103/suite01`: config/GUI alias
normalization, real one/two-category fits with two starts and direct native
replay, snapshot reopen, real history generation, and exact same-seed legacy
history replay without file changes. `ui01` passed editor and 13 syntax checks.
Independent pruning and native history replay also passed for `histories-2`.
A fresh independent read-only review found no alias-change correctness or
compatibility regressions. No installer was rebuilt.
