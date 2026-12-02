# Primate trait analysis

Updated 2026-09-14. This tutorial follows the current project workflow.
All example output below belongs in a separate D: folder; the original fixtures
and existing projects are not modified.

## Inputs and purpose

Use these repository fixtures:
- data/benchmarks/primate/Trees_States/Primates.tree: 42-tip reference tree.
- data/benchmarks/primate/Trees_States/characters.csv: mixed trait table.
- data/benchmarks/primate/Trees_States/100Trees.trees: tree sample.

Brain size species mean is continuous; Sociality is categorical. The fixture
also has intentionally missing cells. Do not treat all columns as area codes.
These examples demonstrate workflow, not a claim that one model is suitable
for every trait.

## Discrete workflow

1. Use New Project to create a project in a writable folder, or open an
   existing tutorial project.
2. Choose New Analysis, then ape.
3. Select/import the reference tree and import characters.csv as Trait dataset
   using the Import buttons in the input page.
4. Select Sociality as Trait column. Check Matching, then Parameters.
5. Select Discrete: ace (ER). Use Inputs to review your selection, then Run ape.
6. Select the completed analysis and use Open Result. Check the node table,
   state legend and selected-node values. The reference has 41 internal nodes.
7. Inspect the run's inputs, parameters and log. Save an edited tree layout
   with Save to Project or export a figure/node summary.
8. Start another analysis to try a different model; retain the first result
   for comparison. Merely selecting another dataset does not change it.

ER has one transition rate, SYM shares each forward/reverse rate, and ARD allows
separate directional rates. More parameters do not automatically make a model
appropriate. These are likelihood-based estimates, not Bayesian posterior
probabilities. See the [ape documentation](https://search.r-project.org/CRAN/refmans/ape/html/ace.html).

## Continuous workflow on the same data

1. Choose New Analysis, then phytools. Select the same tree and trait dataset.
2. Select Brain size species mean.
3. In configuration choose Continuous: fastAnc + 95% CI and transform none.
4. Run and open the result. Inspect node values, the color legend and the
   95% confidence interval columns. This case also returns 41 internal nodes.
5. Check the displayed value scale and color scale separately. Changing a
   display scale does not refit the model.
6. fastAnc without CI gives point estimates only. anc.Bayes gives MCMC
   estimates and requires additional diagnostics. anc.ML variants remain
   experimental; a failure is not silently replaced by another estimator.

An input log/log10 transform changes the modeled data and requires positive
values. Decide it from the scientific question, not to make the plot look
better. RASP5 does not infer physical units from a column name; retain the
dataset's unit definitions when reporting values.

## Tree-set workflow

1. Choose S-phytools for continuous node estimates, S-ape for categorical data,
   or S-BayesTraits for native MultiState reconstruction / model statistics.
2. Select the reference tree, trait dataset, trait column and imported tree set.
3. Set tree discard/sampling explicitly. Tree burn-in counts trees; it is not
   the same field as an MCMC iteration burn-in.
4. Start with three trees to check the workflow. Three trees are not a
   sufficient uncertainty study simply because the analysis succeeds.
5. In S-phytools results, Trees with clade counts successful trees contributing
   that node; Successful trees is the overall successful run count.
6. The aggregate interval describes the distribution of tree-specific node
   estimates for exact matching clades. It does not combine within-tree CIs
   and is not a pooled Bayesian posterior interval.
7. Retain source-tree indices and per-tree outputs. Inspect low-coverage clades
   before interpreting an aggregate.

S-BayesTraits is available under Trait Reconstruction - Tree Set. MultiState
uses native AddNode tags for exact reference clades. MCMC runs one chain across
the selected set; ML fits each selected tree. Node means use complete, finite
logged probability rows for that node. Supporting trees counts distinct tree
IDs in those rows, not the number of MCMC draws or all imported trees.
Nodes without valid rows have no estimate; they are not assigned zero probability.
Continuous Model A/B in S-BayesTraits offer model statistics or all internal-node
reconstruction (MCMC). All-node output runs both native stages per selected tree,
then combines full posterior samples for exact matching reference clades with
equal tree weights. Set Parallel trees to control concurrent jobs; the total work
still scales with the number and size of trees. See the
[continuous tree-set scope and interpretation](../sbayestraits-continuous-tree-set.md).
Importing a tree set does not silently change a single-tree analysis.

## BayesTraits outputs

Choose BayesTraits in New Analysis, then select Model and Output:

- MultiState: state probabilities for selected nodes.
- Continuous Model A/B, Model statistics only: model-level fits, no ancestral
  node tree. Selecting ML does not imply internal-node reconstruction.
- Continuous Model A/B, All internal-node reconstruction (MCMC): two-stage
  saved-model/unknown-value estimation. The root comes from model-building Alpha
  samples; other nodes come from the loaded-model stage.
- Independent Contrast, Correlation and Fat Tail: statistics-only in the
  current RASP5 interface.

The statistics table's Logged rows is not ESS. Minimum/maximum are extrema,
not uncertainty intervals. See the [current BayesTraits scope](../../BayesTraits功能说明与新旧差异说明.md).

**Root-sampling fix, 2026-09-14:** the earlier Model A test was trapped by a
redundant root AddMRCA. The root is now retained using model-building Alpha,
without adding a second unknown variable for it. The same paired case now visits
thousands of models and gives consistent repeat estimates. Older affected
analyses must be rerun in full; reopening a saved result does not correct it.
See [the fix and regression evidence](../BayesTraits_Root_Sampling_Fix_20260914.md).
Passing this case does not certify convergence on a user's different data.

## Reproduce the recorded case (source checkout only)

This optional developer regression script is not included in the Windows
installer. In a source checkout with the RASP Python environment, run:

~~~powershell
python -B tools/run_trait_tutorial_case.py --workdir .\trait_tutorial_output
~~~

Use a new empty directory. The script uses the existing bundled engines.
It runs fastAnc CI and ace ER on the original 42-tip tree, and both tree-set
methods on three original sampled trees. For BayesTraits it extracts a genuine
12-tip subtree, preserving its internal branch lengths and observed values.
No synthetic ages, new observations or artificial ultrametric adjustment
are introduced. The subset tree and trait CSV are retained in inputs/.

Two independent Model A runs use log10 brain size, seeds 20260914/20260915,
500,000 iterations per stage, burn-in 100,000 and sampling every 100 iterations.
Those are recorded test settings, not universally recommended defaults.
Both model-building and node-estimation logs are retained.

Outputs include:
- report.json and normalized result snapshots;
- native configuration, logs and provenance under phytools/, series/, bayestraits/;
- model_build/node_estimate chain CSVs and diagnostics CSVs;
- trace PDFs and diagnostic_session.txt.

The script's completed status means execution finished. It does not certify
convergence. The [original findings](../Trait_Refinement_20260914.md) are retained
as historical evidence; the [follow-up fix](../BayesTraits_Root_Sampling_Fix_20260914.md)
records the new checks.

## Check Bayesian output before interpretation

1. Check the exact input column, transform, prior, seed and generated commands.
2. Inspect both stages, not only the final node table.
3. Compare independent runs. Inspect traces and whether the loaded Model No
   actually changes; a fixed model with varying node draws needs investigation.
   For the displayed root, inspect Alpha in the model-building log, not Alpha
   from the node-estimation log. Root and other-node arrays are not row-matched
   draws from one joint chain; current tree displays summarize nodes individually.
4. Use effective sample size per chain and cross-chain diagnostics together.
   A large ESS within one chain can coexist with inconsistent independent runs.
5. The provided R script uses coda's classical Gelman-Rubin PSRF, not
   rank-normalized split R-hat. Constants receive NA rather than being declared
   converged. A repeated-run disagreement is not fixed by simply averaging it.
6. Investigate parameterization and sampling behavior before lengthening a
   problematic chain. Preserve failed or inconsistent outputs.

The external diagnostic script does not change RASP5 estimates. For the
definitions and limitations see [coda effectiveSize](https://search.r-project.org/CRAN/refmans/coda/html/effectiveSize.html)
and [coda gelman.diag](https://search.r-project.org/CRAN/refmans/coda/html/gelman.diag.html).
The saved-model workflow is described in the [BayesTraits V5 manual, pp. 45-46](https://www.evolution.reading.ac.uk/BayesTraitsV5.0.0/Files/BayesTraitsV5.0.0-Manual.pdf).

## Save and restore

Each project analysis owns its inputs, chosen trait column, parameters and log.
Close and reopen the project, then select the saved analysis and Open Result;
it should not require recomputation. Keep a separately saved figure when
manual tree layout edits matter. Input data, numerical output and figure
layout are different objects and should not be reported interchangeably.
