# PhyloWeave forward validation, developer v1

Status: executable developer simulator and four-route descriptive pilot.
This is **not** a completed power study or a new user-facing analysis engine.
Existing Weave statistics, GUI, task services and installed scientific packages
are unchanged. Nothing from this work is added to an installer.

## Scientific questions and boundaries

Keep three distinct targets:

1. The direct generative multiplier on anagenetic range expansion, m(1)/m(0).
2. Descriptive opportunity-adjusted association in the available histories.
3. A test of a specified independent-evolution null, conditional on its actual
   assumptions and any data selection.

Targets 1 and 3 are not the same hypothesis. In particular, a common geological
schedule may change both trait Q and geographic connectivity while m(1)=m(0).
Such a scenario has no direct trait multiplier, but a homogeneous Mk null does
not preserve that schedule. Its rejection cannot simply be called a false
positive for the same independence model. No causal interpretation is assigned
to an adjusted RR.

The existing 900-dataset paired-Q experiment is retained as separate evidence.
Neither that experiment nor the controls below replace a full power study.

## Generation

`tools/weave_forward.py` advances a joint (binary trait, geographic range) CTMC
forward on a fixed, explicitly rooted, bifurcating tree. All branches must have
finite positive lengths. Tip ages may differ; no clock calibration or rescaling
is performed. Ages are measured backwards from the most distant tip.

For an allowed addition of one area b to range R:

```
q[(X,R) -> (X,R+b)] = d * m(X) * sum(D[a,b] for a in R)
lambda_expansion = d * m(X) * omega(R, period)
```

Only destinations allowed by the range dictionary and max_range_size contribute
to omega. Local extirpation uses the native e component, not m(X). Trait changes
use q01/q10; simultaneous trait/geographic changes are not an event channel.
The implementation uses competing exponential hazards (Gillespie direct method),
not fixed time steps. It selects the actual geographic destination using its
rate, rather than treating total expansion intensity as a destination rule.

At each predetermined bifurcation, the parent's trait is inherited by both
daughters. Ordered daughter ranges are drawn from the normalized native
cladogenetic kernel. DEC, DIVALIKE, BAYAREALIKE and their +J presets are supported.
The multiplier affects **anagenetic d only**, not founder j or other node weights.
Node inheritance is saved separately and never counted as branch expansion.

Piecewise-constant periods may change both trait Q and the directional dispersal
matrix. Waiting times are restarted at period boundaries. Exact boundary nodes
use the younger period. All periods use the same legal range dictionary.

Root trait and root range distributions are mandatory and sampled independently.
This is not a fitted or data-conditioned root posterior. All replicates are
retained, including monomorphic tips; eligibility is reported, not used to
silently redraw data. The simulator never receives real or target tip values.

### Native kernels, not conditional BSM

`tools/weave_forward_kernels.R` uses the bundled BioGeoBEARS/cladoRcpp kernels.
It reuses RASP5's preset configuration function, resolves linked parameters, and
exports component Q matrices and ordered COO inheritance weights. It does not
fit a likelihood, optimize parameters, call runBSM, or condition events on tips.
The helper's placeholder geography establishes the area dictionary only.

The installed Rust CLI has no unconditional forward command or public Q/COO
export. This developer harness therefore requires the **bundled R runtime** to
export kernels. Production Rust analyses remain independent of this tool and
have not acquired a new R requirement. No Rust source/package is modified.

Native cladoRcpp Q rates show single-precision rounding. Component checks record
both actual discrepancies and an explicit float-precision tolerance; off-diagonal
component rates determine simulation hazards, whose sums are recomputed. Full
native matrices and hashes are retained. This is not a bit-identical R/Rust
sampling claim.

## Explicit v1 limits

- **Null ranges are excluded.** Requests to include them fail before running.
  Extinct-lineage handling, pruning and survival conditioning on a fixed tree
  need a separate explicit protocol, not silent deletion or resampling.
- Binary traits, 2-6 areas, single tree, static state space, no fossils inserted
  by the harness, no hidden categories or state-dependent cladogenetic weights.
- Piecewise matrices are supported; arbitrary continuous time variation,
  changing area dictionaries and range constraints are not.
- No null-test thresholds, p values, directionality or power claims.
- Four-route reconstruction currently supports one static geographic period.
  Shared-environment epoch histories can be generated and inspected, but do not
  yet have a matched four-route inferential workflow.

## Design and reproducibility

Examples live in `tools/weave_forward_designs/`:

- `heterogeneous-dec.json`: positive direct multiplier 3; directional weights
  yield positive opportunity values approximately 0.2, 1.1, 2, 10.1, 11 and 20.
- `common-environment-dec.json`: multiplier 1, but trait Q and connectivity both
  change at age 1. It is explicitly a shared-environment stress scenario.
- `eight-tip.nwk`: a small deterministic validation tree, not a real dataset.

Every output directory is new and non-overwriting. It contains the copied tree,
effective design, R command/logs, native kernels, versions, code/executable/input
SHA256, per-replicate true branch intervals and events, node inheritance, tips,
CSV/TSV reconstruction inputs and descriptive statistics. A completed run has
a file-hash receipt. Failure and cancellation cannot publish a complete receipt.

Seeds derive from master seed, replicate, branch/node and stream identity.
Scheduling does not change histories; one/four-process equality is tested.
At most twice the worker count is submitted at once. Create `CANCEL` in the output
directory to stop generation. The short native export finishes before the file
flag is checked; existing RASP cancellation tokens still govern its subprocess.
Partial files are evidence, not successful results. Resume is not implemented.

For each replicate, the summary records realized lineage-time by opportunity,
zero-opportunity fraction and realized positive contrast. Large input weights
alone must not be reported as large realized exposure heterogeneity.

## Four-route pilot

`tools/run_weave_forward_reconstruction.py` authenticates the completed forward
receipt and uses prespecified replicate IDs. The reconstruction project receives
only tree, tip traits, tip ranges and explicit settings, not true histories.
It reuses production phytools fitting/SIMMAP, Rust optimization, saved-fit BSM,
Weave and project persistence. Nonconvergence is an error, not successful fit.

Outputs:

| Route | Trait | Geography |
| --- | --- | --- |
| A | True history | True history |
| B | Reconstructed SIMMAP | True history |
| C | True history | Reconstructed BSM |
| D | Reconstructed SIMMAP | Reconstructed BSM |

The D adapter is checked against the production Weave result. Reopening the
project must reproduce the same saved result. Monomorphic datasets and failed
fits are reported without selecting replacements.

The current pilot uses an equal geographic reconstruction root prior; it does
not receive the true root state. Thus fixed-root generation versus equal-root
reconstruction is a documented difference, not an isolated information-loss
experiment. Under m(1)!=1, marginal independent reconstruction models also omit
the true coupling. Future comparisons must separate these assumptions, known
versus estimated parameters, and finite-history Monte Carlo variation.

## Executable validation and evidence

Run with RASP5's Python runtime, from the repository root:

```powershell
& $python tools/weave_forward.py --design tools/weave_forward_designs/heterogeneous-dec.json --output <new-directory>
& $python tools/run_weave_forward_checks.py --output <new-check-directory>
& $python tools/run_weave_forward_reconstruction.py --forward <completed-forward-directory> --output <new-pilot-directory> --replicates 1,2,3 --histories 16 --threads 2
```

Initial evidence: `_weave_evidence/forward-20261023/`.
`checks-reviewed/report.json` passes 19 groups including ordered two-period
matrix-exponential references and real cancellation/failure lifecycle checks.
`cancellation-reviewed/report.json` passes three review-driven cancellation
regressions. Final evidence paths are recorded in the companion test report.

The original 3,000 whole-tree known-truth controls used 1,000 replicates per
multiplier. Pooled adjusted RR was 0.99949, 3.02723 and 0.31677 for targets 1,
3 and 0.3, respectively. This is an aggregate diagnostic, **not** the average
single-dataset RR, a calibrated confidence interval, or empirical power.
The first 12,000 joint-branch simulations had maximum endpoint-frequency error
0.00114 against independently constructed Q and `ape::matexpo`.

The initial three prespecified reconstruction replicates all completed the four
routes, with 16 histories from each engine and project reopen checks. Three
replicates verify integration, not how much information is generally retained.

Next research step: preregister effect/heterogeneity/tree-size scenarios and
route-matched null pipelines, retain all eligibility/failure counts, estimate
power and error rates with Monte Carlo uncertainty, and separately label common
environment/model-misspecification scenarios. Do not pool history draws as
independent biological experiments.

References: [Gillespie's exact stochastic simulation](https://doi.org/10.1021/j100540a008)
and [Morris et al. on simulation-study design](https://pmc.ncbi.nlm.nih.gov/articles/PMC6492164/).
