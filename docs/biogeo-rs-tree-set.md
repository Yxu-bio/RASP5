# S-biogeo-rs Tree-set Integration

## Workflow

New Analysis > S-biogeo-rs uses the existing Inputs / Parameters draft.
Choose a reference tree, range matrix and tree set, then configure burn-in,
sampling, one of the six model presets and Parallel trees (default 2).
All scientific settings use the existing Rust single-model editor and templates.
The R S-BioGeoBEARS entry is unchanged and remains independently available.

Each sampled tree is optimized separately with the pinned development CLI.
External geographic inputs and their schedule dependencies are copied once before
fits start, so editing an original file cannot change the settings for later trees.
Concurrency is bounded by the requested count, number of trees and detected CPU
count. A fit remains single-worker; parallelism is across trees.

The current native dataset-batch/model-batch interface does not expose the v3
single-model posterior export. RASP therefore reuses its existing task and
project lifecycle with bounded per-tree v3 analysis requests, not a new task system.

## Aggregation And Accounting

- Only converged fits passing replay inspection and strict v3 parsing contribute.
- A node contributes only when its descendant taxon set exactly matches the
  reference-tree clade. A larger MRCA is not substituted.
- The displayed range probability is the equal-weight average over contributing
  trees, not an average with zeros inserted for missing clades.
- Supporting trees, eligible trees, failed trees and unmatched clades are separate.
- Failed/non-converged fits remain visible in Results > Tree fits and in logs.
- No eligible trees means a failed analysis, with no aggregate result registered.
- Cancelling retains diagnostic files and marks the task cancelled. It never
  publishes the incomplete aggregate.
- A tree-set aggregate is not a single saved fit and is not a BSM input.
  This task does not add multi-tree BSM or cross-tree model comparison.

## Saved Evidence

The project run records selected source indices and burn-in/sampling settings.
Inside each run, biogeo-rs-series contains series-request.json, a combined log and
numbered tree directories. Each tree retains its original translated Newick,
effective request, staged inputs/modifiers, engine version and SHA256, logs,
v3 fit, parameters and posteriors. The aggregate snapshot uses portable project
paths. Moving and reopening the project does not require recalculation.

BEAST comments are retained in the tree submitted to the engine. The shared
tree-reader comment handling is used only when parsing the tree for display.

## Verification

Run:

```powershell
python -u tools/run_sbiogeo_rs_checks.py
python -u tools/run_biogeo_rs_single_model_checks.py
```

Real CLI checks cover all six model presets with null range included/excluded,
Chinese and space-containing paths, direct CLI posterior agreement, exact-clade
means, serial/parallel agreement, a one-tree sample, invalid taxa, nonconvergence,
partial failure, cancellation and durable diagnostic manifests. Additional real
fits check edits to external source matrices during a run and absolute sibling
dependencies in time-strata schedules.

Qt checks use three sampled trees from the repository's public Psychotria example:
Inputs / Parameters, asynchronous completion, result tree, saved sampling indices,
Tree fits, copying/reopening a project, restoring parameters, cancellation and
failure cleanup. These are executable Qt interaction checks, not a claim of
pixel-level visual QA.

Evidence from 2026-09-28:

- Tree-set checks: D:/RASP5_sbiogeo_rs_checks/20260928_222615_322238
- Existing Rust single-tree/BSM checks:
  D:/RASP5_biogeo_rs_single_20260928/end_to_end_20260928_221043_182605
- Existing S-DIVA/S-DEC/R S-BioGeoBEARS accounting regression:
  D:/RASP5_sbiogeo_rs_checks/r_backend_accounting_20260928_215912_994954
- Existing visual-geography single/six-model CLI regression:
  D:/RASP5_biogeo_rs_visual_geography/20260928_222652_079099

The existing project-series state regression also passed with its temporary
directory redirected to D: (real S-DIVA/S-DEC/R S-BioGeoBEARS runs, cached/lazy
views, recorded matrix columns, relocation, switching, running-input protection,
failure/deletion and projectless compatibility).

One independent reviewer found a staged absolute schedule-dependency reference
problem. The shared copier now writes references to the copied sibling files;
the real CLI regression above verifies the fix.

No installer was rebuilt, no engines were replaced, and no scientific likelihood
or sampling algorithm was changed.
