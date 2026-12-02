# BioGeoBEARS R and biogeo-rs in RASP5

The two backends are separate. The R-package integration remains available for
scientific comparison; selecting biogeo-rs never silently falls back to R.

| User workflow | R package | biogeo-rs in current RASP5 |
| --- | --- | --- |
| Six-model fitting and comparison | Yes | Yes, versioned workflow result |
| Standalone six-preset single-model fitting | Yes | Yes, New Analysis > biogeo-rs |
| Sampled tree-set reconstruction | Yes, S-BioGeoBEARS | Yes, S-biogeo-rs; parallel per-tree fits and exact-clade aggregation |
| Fitted parameters, lnL and convergence | Yes | Yes, saved v3 fit and task record |
| Ancestral range tree and split probabilities | Yes | Yes, v3 posterior result tree |
| Project reopen, tree figure export | Yes | Yes, shared result viewer |
| BSM from an existing fit | Yes | Yes, pinned v3 compact Rust BSM; no refit |
| BSM sample/event count table | Yes | Yes |
| BSM per-event viewer and time filters | Yes | Yes, bounded preview, age/type filters, full filtered CSV export |
| Conditional dispersal source attribution | Yes | Yes, independent saved source allocation from the bound fit and v3 histories; no refit |
| BSM dispersal network and map | Yes | Yes, source-assigned or explicitly labelled candidate networks, saved layouts and SVG/PDF export |
| Interactive time-strata/matrix editing | Yes | Yes, visual period and static modifier editors; external TSV paths remain available |
| Root age / proportional branch scaling | Yes | Yes, explicit input preparation with original tree and scale-factor provenance |
| Direct allowed/excluded range editing | Yes | Yes, area-checkbox lists intersected with existing per-period constraints |
| Import an existing R `.Rdata` BSM | Yes | Existing legacy R-result import remains available independently of the chosen calculation backend |

Visual geography is stored with the analysis configuration, validated against the
selected matrix's area order, and rendered to versioned CLI-compatible TSV files
inside each run directory. The submitted request references those files. A visual
value and external path for the same modifier cannot be selected simultaneously.
The editor distinguishes raw positive area sizes from already transformed
extirpation multipliers; the CLI does not allow both in one request.

Root scaling and direct range lists are described in
[the input-settings integration note](biogeo-rs-input-settings.md), including
scaling order, time units, saved-tree replay and the remaining four-tip Rust
model-comparison failure.

The v3 Rust BSM output records the sampled split event class and ordered founder
daughter. Source areas are assigned separately by the 0.1.2 development CLI,
using the bound fit's effective directional dispersal matrix and a separate seed.
Open a saved BSM result and choose Assign Sources. The new analysis contains a
versioned source artifact, event browser and source-assigned network. Original
histories remain unchanged. Each assigned event contributes one edge count, not
its conditional probability. Undetermined events remain counted but are not
drawn as invented routes. The original BSM object's network still offers the
explicitly labelled candidate-equal allocation for comparison; it is never
silently switched to a newer source artifact. Older v2 BSM results remain readable
as count tables but require new v3 histories before source assignment.
See [the source-attribution integration note](biogeo-rs-source-attribution.md).

S-biogeo-rs reuses the project's tree-set burn-in/sampling inputs and records the
selected source indices. Select one of the six models in Parameters, along with
the number of parallel trees. Each tree receives the same scientific settings
but is optimized independently through the v3 single-model interface.
Only converged, replay-validated fits contribute. Node probabilities are equal-weight
means conditional on the exact reference clade being present in an eligible tree.
Supporting trees and total eligible trees remain separate. Failed/non-converged
fits are retained in the Tree fits table and run directory, not averaged as zeros.
An aggregate is not a single fitted model and is not offered as BSM input.

The CLI's current dataset-batch command produces v2 fits without the v3 per-node
posterior contract, so this workflow uses bounded tree-level concurrency within
the existing RASP task system. It does not compare likelihoods or calculate
Akaike weights across different trees. It does not add tree-set BSM or a six-model
test on every tree. Cancelling retains diagnostics but does not publish a partial
aggregate as a completed result. Evidence and regression commands are described
in [the tree-set integration note](biogeo-rs-tree-set.md).

The development v3 CLI is locally SHA256-pinned and is not in the installer.
Do not describe this branch as release-ready or scientifically identical to the
R package. In particular, source attribution follows the existing Rust younger-period
rule at exact time boundaries, whereas the R helper selects the older period.
Zero weights and unsupported multi-area founder targets remain undetermined.
The development CLI is not yet included in an installer. `.Rdata` is an R
serialization format for legacy interoperability, not a prerequisite for Rust
computation or a reason to route Rust runs through the R package.
