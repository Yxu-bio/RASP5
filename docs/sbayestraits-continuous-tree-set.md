# S-BayesTraits Continuous Tree-Set Reconstruction

Updated: 2026-10-07. This documents the RASP5 wrapper, not a new native
BayesTraits algorithm. The bundled executable and scientific defaults are unchanged.

## Workflow

Choose **S-BayesTraits**, a reference tree, a tree set, and a continuous trait.
In Parameters, select Random Walk (Model A) or Directional (Model B), then
**All internal-node reconstruction (MCMC)** under **Result goal**. The run
button reads **Run Reconstruction**. Set tree discard/sampling separately
from MCMC BurnIn/Sample. **Parallel trees** controls simultaneous native jobs;
actual concurrency is capped by selected trees and available CPU cores.
Inputs and Parameters remain accessible before starting the single RASP task.

**Model fitting only** is a separate result goal. It produces model parameters
and likelihood summaries, not a full ancestral result tree, with ML or MCMC
as the estimation method. Its actions read **Run Model Fit** and **View Model Fit**.
For Continuous Model A/B, Alpha is the root value; this does not supply every
internal node. Choosing full-node reconstruction requires MCMC; a preceding ML
run is not required. MultiState can reconstruct selected nodes with ML or MCMC.
Numerical defaults, saved configuration keys and native commands are unchanged.

Each selected tree runs the existing native SaveModels / LoadModels stages.
The root uses model-building Alpha samples; non-root nodes use unknown-value
MCMC. The root is never introduced as a redundant AddMRCA pseudo-tip.

## Statistical Meaning

Reference nodes are matched by their complete descendant taxon sets. A larger
MRCA in another topology is not the same clade and is not substituted.
For a reference clade, each successful sampled tree containing that exact clade
has equal weight. The full posterior samples form a mixture; reported intervals
are not percentiles of tree-specific means. If no successful tree contains the
clade, no estimate is displayed and a warning explains the missing coverage.

Repeated source trees selected by the existing sampling procedure remain
separate sampled slots; source indices are retained in the run manifest.
**Effective trees** counts successful complete per-tree jobs. **Trees with clade**
counts those jobs containing the exact clade; **Selected trees** includes failures.
**Posterior samples** counts retained log rows, not effective sample size (ESS).

Equal-length chains use the existing pooled-sample interpolated quantiles.
For unequal chain lengths, each tree still has equal weight and quantiles use
the inverse empirical mixture CDF. Analysis and back-transformed summaries are
computed from samples, not by back-transforming a mean. Sample source blocks,
their weights, tree indices, columns and native log paths are saved per node.

Root and non-root samples come from different native stages. They are marginal
distributions, not row-matched joint ancestry samples. This wrapper is also
**not** the native likelihood-weighted multiple-tree MCMC chain used by
MultiState or statistics-only output. Its explicit equal-tree mixture should
be considered when interpreting results or comparing workflows.

## Artifacts, Failure and Cancellation

Each analysis has one run directory and one existing RASP task. Its manifest
records aggregate settings, execution mode, successful/failed trees and actual
concurrency. `per_tree/tree_XXXX/` retains native inputs, both command files,
model samples and both logs. Provenance records the executable SHA256 and
reported version; no alternate backend is selected silently.

Positive seeds are assigned as base seed plus sampled-slot index minus one,
wrapped into 1..2147483647. Seed zero retains native automatic seeding. The same
positive-seed request produces identical samples with sequential or parallel
execution in the recorded regression. Scientific parameters are not changed.

A partial failure is reported with the failed tree count and error messages.
All-tree failure fails the task. Malformed or non-finite required node samples
cannot count as a complete successful tree. Cancellation stops native children,
preserves inputs/logs, marks the run cancelled and registers no partial result.
Saved result snapshots restore posterior samples and coverage without rerunning.

## Cost and Validation

Full-node output needs two native runs per selected tree. Large trees, long
chains and many trees can require substantial time and memory. Reduce parallel
trees or tree sampling when necessary; do not assume that an exit code or short
smoke test establishes MCMC convergence. Inspect native per-tree chains.

Run `tools/run_sbayestraits_continuous_checks.py --workdir D:/<new-directory>`
with a configured RASP Python runtime. Test artifacts must be on D:.
Recorded native/direct-CLI and shown-GUI evidence is under
`D:/RASP5_SBayesTraits_Continuous_20261007`. It includes changing topologies,
Model A/B, transformations, exact clades, root samples, failures, cancellation,
and the public 42-tip example with 10 and 100 trees. Test chains are explicitly
short and are not convergence certification or a large-tree performance benchmark.
