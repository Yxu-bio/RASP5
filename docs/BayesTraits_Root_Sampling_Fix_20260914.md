# BayesTraits continuous root sampling fix

Date: 2026-09-14. This supersedes the unresolved status in the
[initial trait checks](Trait_Refinement_20260914.md), without replacing their evidence.

## Cause

RASP5 previously requested AddMRCA estimates for every internal node, including
the root. Model A already represents the root state with Alpha. In BayesTraits,
AddMRCA attaches an unknown pseudo-tip with a branch length of `MIN_BL = 1e-7`.
Adding that tip at the root constrains its value extremely close to Alpha.
Loaded-model proposals change Alpha while leaving this unknown value in place,
so nearly every model change is rejected. Different runs can stay on different
initial models, affecting all reconstructed nodes, not just the root.

This was confirmed in the public code for the recorded 5.0.2 source revision:
[pseudo-tip insertion](https://github.com/AndrewPMeade/BayesTraits-Release/blob/20e40f395c000fb354672159c0bab1e276df72e9/src/Trees.c),
[minimum branch length](https://github.com/AndrewPMeade/BayesTraits-Release/blob/20e40f395c000fb354672159c0bab1e276df72e9/src/TypeDef.h),
[loaded-model proposal](https://github.com/AndrewPMeade/BayesTraits-Release/blob/20e40f395c000fb354672159c0bab1e276df72e9/src/ModelFile.c).
The [manual](https://www.evolution.reading.ac.uk/BayesTraitsV5.0.0/Files/BayesTraitsV5.0.0-Manual.pdf)
describes Alpha as the ancestral root state in Model A and the two-stage workflow.
This fix corrects RASP's use of that workflow; the bundled executable is unchanged.

## Isolating the cause

The original 12-tip Primate subtree, observed log10 brain-size data, saved models,
seeds, priors and MCMC settings were retained. Each node-estimation run used
500,000 iterations, burn-in 100,000 and sample interval 100.

| Requested AddMRCA nodes | Distinct logged models, run 1 | Run 2 |
| --- | ---: | ---: |
| All 11 internal nodes, including root | 1 | 1 |
| All 10 non-root nodes | 2393 | 2394 |
| Root only | 1 | 1 |
| One non-root node | 2397 | 2311 |

Both configurations containing the redundant root locked model sampling.
Removing only that redundant variable restored model movement. The root is not
dropped from the scientific result: its existing model parameter is used instead.

## Implementation

- Model A/B continuous ASR commands omit the root AddMRCA but keep every non-root
  internal node. Root identity is determined by the full reference clade, not by
  assuming a particular displayed node number.
- The root's complete Alpha sample array comes from
  `model_build_trait.dat.Log.txt`. It is not copied from the reweighted loaded-model
  chain and is not replaced by a constant or point estimate.
- The usual median, mean, interval and none/log/log10 back-transform code applies
  to these root samples, just as for other nodes.
- Each node records its estimate column, stage and source log. A result metadata
  marker distinguishes the fixed workflow from older saved outputs.
- Missing root logs, missing/non-finite Alpha samples and incomplete internal-node
  output cause an explicit failure rather than a partial successful result.
  Failure to archive the required model-building log also stops the run.
- The shared A/B root path is fixed. Statistics-only and MultiState paths are
  unchanged; MultiState still supports selected-root reconstruction.

No executable, prior, numerical default, tree branch length or observed trait
value was changed. Existing files are not rewritten. Root/non-root sample arrays
come from different stages and must not be treated as row-matched joint samples;
RASP's current tree displays and node exports present marginal summaries.

## Regression evidence

Evidence root: `D:/RASP5_ModelA_Fix_20260914/`.

- `probe/`: four controlled command variants, raw logs and summary.
- `case_fixed/`: complete rerun through the current RASP services, both model
  stages, result snapshots and diagnostics. Both runs retain all 11 nodes.
- Non-root node classical PSRF values are approximately 0.9999-1.0006; their
  within-chain ESS are approximately 1,353-4,000. Root Alpha from model building
  has classical PSRF approximately 1.00003. These are targeted regression results,
  not a general convergence guarantee.
- `regression_final/`: two-tip/root-only, star and non-ultrametric synthetic fixtures;
  Model A/B none/log/log10 transformations; exact root/log agreement; complete
  node counts; snapshot round trips; CSV export; missing/corrupt output and locked-log failures;
  actual Model A statistics and MultiState runs; native rectangular/circular tree
  selection and nonblank PNG export.
- Native GUI screenshots show the selected root and all 11 result nodes.

Commands from the repository root (use new empty D-drive output directories):

```powershell
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_trait_tutorial_case.py --workdir D:/RASP5_ModelA_NewCase
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_bayestraits_root_checks.py --workdir D:/RASP5_ModelA_Regression --case D:/RASP5_ModelA_NewCase --legacy-case D:/RASP5_Trait_Refinement_20260914/case_final
```

The second command expects the recorded default paired-case settings. The
synthetic Model B checks validate shared plumbing and root extraction, not broad
convergence or identifiability of a directional model. In particular, passing them
does not make an ultrametric dataset suitable for estimating every directional
parameter. The scientific behavior of all upstream models is not audited here.

## Existing results

Older continuous A/B results without the fixed-root marker remain readable and
their table explicitly recommends a new run. **Rerun the entire affected analysis**:
correcting the root table alone cannot fix non-root samples conditioned on a
trapped model. Saving or reopening an old result does not repair it. Keep old
results only as historical evidence, clearly separated from new runs.

## GUI tree/sample counts

The subsequent GUI check found that BayesTraits log rows were also stored as
`effective_tree_count`. This accounting error is now corrected separately from
the root-sampling fix. The 12-tip example shows `Input trees: 1`,
`Effective trees: 1`, and `Logged samples: 4001`. MCMC log rows are not ESS.
MultiState and statistics-only parsing count distinct logged tree IDs for
multi-tree runs. CSV tree-count fields no longer contain MCMC sample counts.

Existing single-tree BayesTraits project snapshots have their accounting fields
corrected in memory when reopened; their files, node estimates, settings and
samples are unchanged. This display correction does not require rerunning the
analysis and does not repair the older root-sampling problem described above.

`tools/run_trait_count_checks.py --workdir <new D-drive folder> --project <saved GUI project>`
checks the real 12-tip/4001-sample project, fresh log parsing, old single-tree
snapshots, MultiState and model-statistics ML/MCMC tables, multi-tree counts,
CSV outputs and native rectangular/circular Information views. Evidence from
this check is in `D:/RASP5_Trait_Count_Fix_20260914/checks_2`; the existing
root-sampling engine regression was also rerun successfully in `root_regression`.
