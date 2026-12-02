# Discrete trait stochastic histories

## Workflow

Create/open a project, import a reference tree and a trait dataset, then select
**New Analysis > Trait Histories - Single Tree > Discrete Trait Histories**.
The existing Inputs / Parameters pages select the trait column, transition model,
root prior, history count, seed and parallel worker count. The existing task panel
reports progress and cancels the native processes.

The result provides a sample selector, a colored history tree, complete state
intervals, transitions and a model summary. Table exports include **all histories**;
SVG/PDF export the currently displayed history. SVG branches and text remain
vector objects. Saved project results can be reopened without R or resampling.
Full-history CSV exports use the existing cancellable background task and publish
the destination atomically. Cancellation does not overwrite a previous export.

## Scientific scope

- Backend: bundled R `phytools::make.simmap`; no new likelihood/sampling algorithm.
- Models: ER, SYM, ARD. Root priors: equal, estimated stationary frequencies,
  or FitzJohn, passed unchanged to phytools.
- One empirical rate matrix Q is fitted, then held fixed for all histories.
  This samples uncertainty in histories **conditional on fitted Q**, not a
  posterior over rates or a BayesTraits MCMC chain.
- The effective Q, requested settings, package/R versions, engine/script hashes,
  fitted-rate likelihood and fixed-Q conditional likelihood are saved.
  Native optimizer convergence is **not reported** and is not inferred from
  successful process exit.
- Each history has a separate recorded seed, independent of worker scheduling.
  The chunk size is 16. Small jobs may use fewer processes than requested.
- State strings are literal: `F`, `T` and `0` are categories, not booleans.
  Each cell is one category; combined labels are not expanded into uncertain
  observations or state probabilities.
- Initial scope: one rooted tree, complete observations of one categorical trait,
  at least two observed states, no unary/direct-ancestor nodes.
  Missing/ambiguous observations, rate-MCMC and tree-set mixtures are not yet exposed.
- Branch lengths are used unchanged. Ages are measured backwards from the most
  distant tip in **tree units**, not automatically Ma. A non-ultrametric tree
  retains different tip ages; this does not calibrate a phylogram.
- An absorbing/reducible Q may make a stationary root prior yield a non-finite
  conditional likelihood. Such a run fails with an explanation instead of
  importing histories from an invalid conditional model.

## Saved contract

Completion marker: `trait-histories.json`,
`format=rasp5-discrete-trait-histories`, `version=1`, `status=complete`.
It is published only after full validation. Unknown versions are rejected.

| File | Meaning |
| --- | --- |
| `tree.nwk`, `traits.csv`, `request.json` | Effective inputs and requested settings |
| `nodes.tsv` | Native node ID, tip label, age |
| `edges.tsv` | Ordered native edge ID, parent, child, original duration |
| `states.tsv` | One-based state ID and exact category label |
| `samples.tsv` | One-based history ID, actual seed, conditional log likelihood |
| `history-*.intervals.tsv` | Complete parent-to-child state segments on every edge |
| `history-*.events.tsv` | State transitions at interval boundaries |
| `fit.json`, `fit.rds` | Fitted Q, provenance and native reusable fit |
| `history-*.rds`, `history-*.json` | Original native samples and structured raw export |
| `*.request.json`, `*.log`, `*.progress` | Per-chunk requests, logs and progress evidence |

Interval columns:
`sample, edge, segment, older_age, younger_age, state`.
Event columns:
`sample, event, edge, age, from_state, to_state`.
An edge with no transition still has a state interval. Events are not substituted
for exposure intervals. Native edge order and child order are retained.

Every source has a saved size/SHA256. Reopening verifies hashes, topology,
branch lengths, complete sample/edge coverage, chronological continuity,
node endpoint consistency, observed tip states and exact event correspondence.
Cancelled/failed runs retain inputs and logs but publish no successful result.
The existing project analysis-package export includes these native/standardized files.

These intervals and events are inputs for future WEAVE analyses. This feature
does not yet implement trait/geography cross-history opportunity, null simulation
or evolutionary-replication statistics.

## Executable checks

Use the application's configured Python runtime:

```powershell
python -B tools/run_trait_history_checks.py --workdir D:\NewTraitHistoryTest
```

The test invokes real bundled R, replays native histories directly through
`make.simmap`, compares serial/multi-process results, exercises all three models
and root-prior modes, rejects corrupt results, drives the shown Qt workflow,
exports CSV/SVG/PDF, packages results, reopens a relocated Chinese-path project,
and cancels active sampling. No example result is hard-coded.

### Local verification, 2026-10-12

- Sixteen end-to-end checks passed at 100% and 150% scaling, exit code 0.
  Evidence: `D:/RASP5_TraitHistories_20261012/suite05-reviewed` and
  `D:/RASP5_TraitHistories_20261012/suite07-final150`.
- Serial/parallel histories match exactly. Direct native replay also matches
  the bundled public anoletree dataset (82 tips, six ecomorph categories).
- Checks include real native failure and cancellation, final-save rollback,
  cancellable atomic CSV export, moved-project reopen, and editable SVG/PDF.
- Existing unified analysis-flow checks and project-organization checks passed.
  Evidence: `flow-regression` and `organization-final` under the same evidence root.
- One independent final review identified three fixed issues: stopping siblings
  after shard failure, rolling back registered results after final-save failure,
  and moving full-history CSV export off the GUI thread. Each has a regression test.
- Python 3.6 syntax compatibility was checked. No installer was rebuilt and
  no retained test outputs were added to release assets.
