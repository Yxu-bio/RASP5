# corHMM Stochastic Histories

## Workflow

1. Fit one or more discrete characters with corHMM in New Analysis.
2. Select its saved result and click **Generate Histories** in the workspace,
   or use the same action in its result-tree window.
3. Choose history count, seed, workers and the sampling-step limit per branch.
4. View each history, switch between **Observed states** and **States + hidden
   categories**, or export current-view intervals/transitions to CSV and the
   selected history tree to editable SVG/PDF.

Histories form a separate project result; they do not replace the original fit.
Cancellation uses the existing task control. Failed/cancelled runs keep their
artifacts and logs, not a registered successful history result. A complete result
reopens offline, including after moving the project to a different directory.
No installer was rebuilt for this change.

## Scientific Contract

- Uses the selected saved native fit RDS, its effective tree, encoded observations,
  label dictionary and fitted joint Q. **No re-optimization** is performed.
- ER/SYM/ARD, custom/independent constraints, hidden rate categories and custom
  numeric root probabilities as well as all three original root choices are
  retained. Equal means a numeric uniform vector over joint states. The native
  fitted tree (including any tree-wide zero-length adjustment) and original tree are retained.
- RASP calls the uniform option `equal` (UI: Equal). Legacy saved `flat` aliases
  are read as Equal; raw saved provenance and hashes remain unchanged. This is
  distinct from passing a literal `flat` or NULL to the author API. Neither
  is used to request uniform roots. Old fit objects cannot start new histories.
- History uncertainty is conditional on one fitted Q, not a posterior sample of
  rate parameters. The selected fit does not report optimizer convergence, so the UI
  continues to say **not reported**.
- Joint histories preserve every observed-state/hidden-category transition.
  The observed projection merges adjacent segments having the same observed
  state. Hidden-only changes therefore do not become trait-change events.
- Ages are tree units before the most distant tip. Non-ultrametric tip ages are
  retained; branch units are not silently declared geological time.
- Seeds are deterministic per history, independent of worker count. Each Windows
  worker is a cancellable R subprocess with one native core; no fork-based R
  parallelism is required.

## Native Sampling

Only the author's 2.10.5 is loaded. Its public `makeSimmap(model=fit)` uses the
fitted tree, original tip-state dictionary, hidden categories, root and Q.
RASP does not rebuild the alphabet, modify the R namespace or replace likelihoods.
The one application policy is to stop if rejection sampling exhausts its
per-branch step budget (default 100,000), where the package would otherwise
substitute an equal-duration shortest path. Sample, seed and budget are saved
in the failure record; no substitute, successful result or automatic retry.
Same-seed successful RASP samples are compared with the unmodified public API.

## Saved Results

Completion marker: `corhmm-histories.json`, format `rasp5-corhmm-histories`, version 1.
Project type: `corhmm_history_set`, distinct from phytools `trait_history_set`.

The run contains its source fit/request/tree/traits/dictionary, R script copies,
R/package/script SHA256 provenance, effective tree and node/edge tables, full joint
state dictionary, native sampled RDS files, raw JSON, standardized state intervals
and transition tables, per-sample seeds and stdout/stderr. A file manifest covers
all required sources. Publication follows strict validation of file hashes,
topology/branch coverage, node continuity, observed tips, Q, state mapping, event
boundaries and aggregate counts. Unknown versions or incomplete data fail.

## Limits and Checks

Single fitted tree, with one or more characters including missing and ambiguous
observations. Native joint state names are reconciled with the fitted combination
dictionary; missing combinations and hidden-only states retain their identities.
New histories carry allowed tip-state sets, validated against the saved request
encoding. Old complete-character histories without this field retain exact tip
matching. Effective root priors must match both the project statistics and the
native RDS fit before sampling. Model/parameter uncertainty and multiple trees
are not sampled. Fixed-node fits are single-category, fit-only. Native ancestral
output can ignore the clamp; native makeSimmap clamps also do not provide the
verified conditioning required for this workflow. Neither result is published.

For multiple characters, the observed projection is the complete character
combination, not an automatically selected individual component. Existing
State x Event requires exactly two observed states; multi-state combinations
cannot bypass that rule. This extension does not introduce a corHMM null test.
Weave now accepts these histories for descriptive State x Event (two observed
states) and State x State (two or more observed states). The adapter projects
joint paths onto their observed states, merging hidden-only transitions, and
records the original joint dictionary and hidden-category count. It does not
refit or substitute an ordinary Mk model. The two histories must share the exact
effective tree: corHMM's branch-length adjustment is not silently undone or applied
to BSM. See [state coexistence](phyloweave-state-state.md).

The research conditional-null pipeline remains phytools-only. It cannot accept
corHMM histories, and its existing calibration does not validate hidden-rate
inference. The GUI explicitly blocks that combination.

Run `tools/run_corhmm_history_checks.py --workdir <fresh directory>` with the
application Python runtime. It exercises real corHMM fits, ER/SYM/ARD and roots,
native same-seed path replay, an independent root-pruning check, hidden-state
projection, the public primates example, parallel determinism, strict cap failure,
effective branch adjustments, malformed results, GUI generation/exports, Chinese paths,
project relocation/reopen and cancellation. Existing phytools history checks must
also pass after changes to the shared viewer/controller.

Local verification on 2026-10-21:

- `E:/RASP/_corhmm_history_checks/suite02`: nine full integration check groups,
  exit 0 (native models/roots, parallel replay, public example, failure, malformed
  output, GUI exports, project relocation and cancellation).
- `E:/RASP/_corhmm_history_checks/windows01`: five real Windows GUI follow-up
  groups, exit 0, including rendered text/layout, the actual result-tree button,
  correct failure labels, cancellation after sampling starts and atomic exports.
- `E:/RASP/_corhmm_history_checks/windows03-reviewed`: six Windows follow-up
  groups, exit 0, after the independent review fix. The source state dictionary
  is now checked against the verified project snapshot, both before and after
  copying. A swapped-label regression proves that sampling is refused before R
  launches. Explicit Qt teardown also completes without unhandled exceptions.
- An additional native two-history replay with Chinese taxa/state labels passed
  after making the source-tree decode explicitly UTF-8. This is also included in
  the reproducible main check script for future full runs.
- `D:/RASP5_CorHMM_History_20261021_phytools_regression01`: all 16 existing
  phytools history integration groups passed, exit 0.
- Python compilation and scoped `git diff --check` passed. The running paired-Q
  campaign and its statistical services/R scripts were not modified or stopped.
