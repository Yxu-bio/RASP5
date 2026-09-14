# Results workspace: output tables (2026-09-13)

This revision supersedes the earlier HTML summary with large numeric tiles.
The Results tab is for computed outputs, not a second input/configuration page.

## Result contents

- DEC / BioGeoBEARS / saved BayArea and BBM snapshots / S-series:
  one row per node with top range(s) and the corresponding percentage.
  A second table retains all saved range probabilities or state supports.
- Discrete traits: top state(s) per node, plus the full saved state table.
- DIVA: equally optimal ranges; no invented statistical probabilities.
- Continuous traits: the existing display-scale estimate and saved intervals.
  Point-estimate-only results do not gain interval columns.
- BayesTraits model-only results: existing numeric column summaries.
- BSM: normalized event counts and saved dispersal routes, without the network
  display threshold. Counts and mean/map remain those in the saved index.
- Model comparison: saved AIC/AICc/likelihood/weight rows and LRT entries,
  including failed models and absent estimates.

Tables are read-only and support numeric sorting, filtering and copying.
Tied top states retain the same individual support value, not a sum.
Node numbering follows the same adapters as the result tree and CSV export.
No new inference, probability normalization, engine execution or result-file
rewrite is introduced.

## Page boundaries

- Status and downstream commands remain in the existing analysis header.
- A result selector appears only when the analysis has multiple output objects.
- Inputs, settings and the reuse-settings command are in Inputs and Parameters.
- Log and Raw Metadata remain available, including full-precision statistics.
- Removed: large metric tiles, repeated input lists, settings and dataset counts
  inside Results.

## Loading

Reads use private result objects, not MainWindow's current tree/matrix.
A single background reader per panel accepts the latest pending selection.
Completed reads for obsolete selections are discarded. Only three completed
table datasets are cached; file path/size/modification time invalidate the cache.
BSM source files participate in that cache key. The existing bounded source
signature check rejects a stale saved index; Results does not rebuild it.
Closing the widget never destroys a running QThread or accesses Qt from a worker.
Missing/corrupt output files show a read error instead of the previous result.
An older BSM output without a complete saved route summary directs users to
Open Events; this inspection page does not silently rebuild scientific outputs.

## Verification

Run with the application Python:

~~~powershell
E:/Anaconda3/envs/RASP/python.exe -B tools/run_result_table_checks.py --workdir D:/RASP5_Result_Tables_20260913/final_100 --project D:/RASP5_Demo_Anolis_20260910/Anolis_Island_Radiation --scale 1
~~~

Repeat with --scale 1.5 and a separate workdir. The older
run_result_summary_checks.py command delegates to these checks.

Evidence is under D:/RASP5_Result_Tables_20260913/.
Native Qt checks instantiate the real MainWindow, operate it using QTest, and
capture rendered widgets without using the broken Computer Use screen capture.

Coverage:
- Six actual Anolis analyses: DEC, DIVA, BioGeoBEARS-DEC, 100-map BSM,
  ape discrete and phytools continuous.
- Independent value checks against the existing BGB parser and continuous
  snapshot; no project/current-input mutation.
- Multi-output selection, repeated refresh, sorting, filter/copy, missing file,
  run/failure states, delayed reads, quick switches and closing during a read.
- Explicit fixtures (not new biological analyses) for BayArea, S-DIVA,
  tied probabilities, transformed continuous estimates, model-only traits,
  model comparison and a 15,340-row table.
- Normal, smaller and maximized windows at 100% and 150% scaling.
- Existing project-workspace regression also passed: one real DEC run,
  isolated inputs/logs, reopening the project and 1,534-taxon data pages.

## Independent review

One independent reviewer identified two P2 issues: stale BSM source/index
relationships and omitted S-ape supporting-tree counts. Both were corrected
and added to executable checks. S-ape now retains the saved supporting/total
counts (including zero), without changing its state probabilities.
The stale-BSM check updates an event CSV in the disposable project copy,
verifies that the visible cache is invalidated and confirms no index rewrite.
