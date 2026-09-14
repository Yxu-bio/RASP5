# Trait module refinement and validation, 2026-09-14

Follow-up: the root-sampling defect below was subsequently isolated and fixed.
This document retains the original failed-case evidence, not the current status.
See [BayesTraits root fix](BayesTraits_Root_Sampling_Fix_20260914.md) for implementation,
new results and the requirement to rerun affected old analyses.

## Scope

This update improves method selection, result interpretation and the project-based
tutorial. Scientific algorithms, engine binaries, numerical defaults, input formats,
saved result values and export formats are unchanged.

- New Analysis explains ape, phytools, BayesTraits, S-ape and S-phytools without
  changing their identifiers or input requirements.
- Configuration distinguishes point estimates, confidence intervals, posterior
  intervals and across-tree intervals. MCMC completion is not labelled convergence.
- Continuous tree-set results show trees containing each reference clade and total
  successful trees. Older missing counts remain missing, not zero.
- Model statistics distinguish logged rows from effective sample sizes and
  minimum/maximum from interval limits. They are not ancestral-node estimates.
- The phytools form scrolls at small sizes; confirmation buttons remain accessible.
  Scrolling an unfocused input does not change it.
- The obsolete MultiState-only description and global-input tutorial are replaced:
  [Primate tutorial](tutorials/Primate_trait_end_to_end.md),
  [BayesTraits guide](../BayesTraits功能说明与新旧差异说明.md).

## Real engine checks

Inputs were copied to `D:/RASP5_Trait_Refinement_20260914` from the repository's
`data/benchmarks/primate/Trees_States`. Original data and user projects were unchanged.

| Check | Data | Observed execution result |
| --- | --- | --- |
| phytools fastAnc with 95% CI | 42 tips, brain size | 41 internal-node estimates |
| ape ER | Same tree, Sociality | 41 internal-node reconstructions |
| S-phytools fastAnc with CI | Reference plus three original sampled trees | Three successful runs, 41 matched nodes |
| S-ape ER | Same reference and sampled trees | Three successful runs, 41 matched nodes |
| BayesTraits Model A, all nodes | Genuine 12-tip subtree, log10 brain size, two seeds | Both returned 11 nodes; repeat-run validation failed |

Tree-set intervals reflect tree-specific estimates for exactly matching clades,
not a pooled posterior or combined within-tree confidence interval. Three trees
exercise the workflow; they are not a sufficient tree-uncertainty study.

## Original Model A finding (before the fix)

**At this initial test, the Model A continuous ancestral-node workflow failed
repeat-run validation.** The limitation was disclosed, the feature was not
silently disabled and the failed results were retained unchanged.

Seeds were `20260914` and `20260915`. Each run used 500,000 iterations, burn-in
100,000 and sampling every 100 iterations in both model-building and node-estimation
stages: 4,000 retained rows per stage/run. The subset preserves internal branch
lengths and observed trait values; only its root stem is set to zero.

- Model-building classical PSRF values were approximately 1.00003-1.00902 and
  within-chain ESS about 3,385-4,000. These alone do not prove convergence.
- During node estimation, each chain logged **one distinct Model No**. Alpha and
  Sigma-squared were also constant; repeat node estimates differed substantially.
- Classical PSRF was about 2.05 at node 13, 6.29 at node 18 and 84,114 at root node
  23. The root number reflects tiny within-chain variation around different values,
  not a useful stand-alone measure of error magnitude.
- Within-chain node ESS could still be high. It does not establish integration
  over the loaded model distribution or agreement between runs.

At that point the root cause was unresolved. If chains are effectively conditional on different
fixed models, the usual common-target interpretation of cross-chain PSRF also needs
care. Commands, loaded models and engine sampling behavior require investigation.
We did not remove the root, change priors or alter model definitions to pass a test.

The [official BayesTraits manual](https://www.evolution.reading.ac.uk/BayesTraitsV5.0.0/Files/BayesTraitsV5.0.0-Manual.pdf)
describes unknown-value estimation using a saved and subsequently loaded model
distribution. It does not establish that these fixed-model chains correctly
integrate over that distribution. Model B and MultiState were not numerically
revalidated here; this is not evidence that they, ape or fastAnc have the same issue.

Diagnostics use [coda effectiveSize](https://search.r-project.org/CRAN/refmans/coda/html/effectiveSize.html)
and [classical gelman.diag](https://search.r-project.org/CRAN/refmans/coda/html/gelman.diag.html),
not rank-normalized split R-hat. Burn-in is applied once. Constant parameters are
recorded as undiagnosed, not passing.

## Reproduction and evidence

Use a new empty D-drive folder; the script refuses to overwrite an earlier case:

```powershell
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_trait_tutorial_case.py --workdir D:/RASP5_Trait_Case_repeat
```

This calls real bundled engines through RASP5 services, saves snapshots and runs
separate developer diagnostics. It adds no in-app diagnostic feature. A report
status of `completed` means execution completed, not convergence passed.

Evidence in `D:/RASP5_Trait_Refinement_20260914/case_final/`:

- `report.json`: subset, parameters, seeds, execution results and metadata.
- `model_build_chain_*.csv`, `node_estimate_chain_*.csv`: parsed engine logs.
- `model_build_diagnostics.csv`, `node_estimate_diagnostics.csv`: diagnostics.
- `node_estimate_model_sampling.csv`: one logged model per chain.
- `model_build_traces.pdf`, `node_estimate_traces.pdf`: stage traces.
- `bayestraits/`: commands, raw logs, saved models and outputs.
- `diagnostic_session.txt`: diagnostic R/package versions.

## GUI checks and limits

Native Qt dialogs and result tables were exercised at 100% and 150% scaling:
method-specific explanations, tree-set inputs, forced MCMC, small-window scrolling,
wheel protection and unchanged numeric/configuration values. ML/MCMC wording also
uses explicit model-statistics fixtures.

```powershell
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_trait_refinement_checks.py --workdir D:/RASP5_Trait_GUI_repeat --scale 1.5 --case D:/RASP5_Trait_Refinement_20260914/case_final
```

Screenshots/reports are in `gui_final_100/` and `gui_final_150/` under the test root.
Existing result-table regression includes saved ape/phytools and non-trait results,
sorting, input isolation, missing files and a 15,340-row fixture (`result_tables_final/`).

This round does not establish long-chain convergence for anc.Bayes, every
BayesTraits model or every experimental anc.ML option. Native widget checks and
service-level engine runs do not replace an independent user's full tutorial run
on a second machine.
