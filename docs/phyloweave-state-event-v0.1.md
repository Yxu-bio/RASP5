# PhyloWeave State x Event: first descriptive implementation

Status: implementation draft, not a validated hypothesis test. This first
vertical slice implements saved-history alignment, opportunity integration,
paired statistics and project persistence. It does not implement the entire
PhyloWeave research proposal.

## Entry and Inputs

As of 2026-11-09, this new-analysis entry and its conditional-null mode are
withdrawn from the user interface. The calculation services and saved-result
readers remain for internal verification and historical results. Weave expansion
is stopped; see [current checkpoint](phyloweave-roadmap.md). The settings below
document the retained calculation, not an available GUI workflow.

Former entry: Trait Reconstruction > History Association > State x Event (PhyloWeave).
Select a completed, saved two-observed-state phytools or corHMM history set and a completed R
BioGeoBEARS or biogeo-rs BSM history set from the current project. Choose the
focal trait label, number of pairs and pairing seed. Labels are preserved;
X=1 is the selected label and X=0 is the other label. corHMM's hidden-rate
categories are projected to observed states; hidden-only transitions are not
trait changes. The original joint dictionary, fit settings, categories and
backend versions remain recorded. No likelihood fitting or backend substitution
occurs. The conditional-null research workflow remains phytools-only.

The effective rooted trees must have identical taxa, clades and branch
lengths (relative tolerance 1e-10, absolute tolerance 1e-12). Child rotations
and engine-specific node numbers do not change the mapping. No pruning,
rescaling or MRCA substitution occurs. Unary/direct-ancestor trees are not
accepted by the current shared alignment implementation.

The comparison covers the whole tree, in its native branch-length units.
It does not infer geological ages or convert substitutions to time. Ages run
backwards from the most distant tip. An event exactly at a trait change uses
the pre-change trait state; adjacent continuous intervals contribute duration
only once. Zero-duration intervals contribute zero opportunity.

## Statistics

Target event: anagenetic R -> R union {b}, adding exactly one area to a
non-empty range. Extirpations, singleton range switching and all
cladogenetic events are excluded. A founder split is never counted as several
branch expansions. Source-allocation route probabilities are not inputs.

For each trait/BSM history pair:

- N0, N1: target-event counts by trait state at the event time.
- T0, T1: total lineage duration in each trait state.
- E0, E1: integral of trait-state occupancy times relative geographic
  expansion opportunity, splitting at both histories' change times.
- RR_raw = (N1/T1)/(N0/T0).
- RR_adjusted = (N1/E1)/(N0/E0).
- U = N1 - (N0+N1)*E1/(E0+E1); S is the mean U across the requested pairs.

Ratios retain explicit finite, positive_infinity, no_events, no_exposure and
unavailable_opportunity statuses. No pseudocount is added. Finite-only ratio
quantiles are labeled as such; the fraction above one includes infinite
ratios and excludes unavailable ratios, with its denominator reported.
When there is no effective contrast, U=0 is retained with no_contrast status,
including zero total opportunity and zero events. This convention is not
evidence for a null association. An event count with zero corresponding
opportunity is an inconsistency and fails validation.

Pairs are sampled independently and uniformly with replacement using the
recorded seed. Exact sample IDs are saved. Repeated history pairs do not
constitute additional independent biological replicates. Quantiles describe
variation across reconstructed history pairs, not confidence/credible
intervals of a jointly fitted association parameter. No p value is produced.

These maps are possible histories conditional on each separate fitted model and
its data, not repeated measurements of a single realized history. Pairing them
approximates a product of separate conditional distributions, not a posterior
under a coupled trait/geography model. More pairs or maps can reduce Monte Carlo
error for that target but cannot change the target into a joint posterior or
guarantee recovery of a generating rate multiplier. Comparing simulated truth
with a map-derived statistic requires a declared estimator/estimand; pathwise
agreement is not a general correctness criterion. The
[2026-10-25 audit](phyloweave-mapping-semantics-audit-20261025.md) separates native
export consistency, finite-map approximation and conditional-model interpretation.

## Geographic Opportunity Support

R homogeneous BSM: read the actual saved Q and state dictionary from
BSM_inputs_file.Rdata, sum legal one-area expansion entries and divide by
the saved fitted d. Native numerical precision is retained. Existing static
geographic modifiers already embodied in Q are retained. d=0, branch-specific
exponents and trait-dependent Q produce unavailable adjusted statistics.
Stratified R BSM currently fails explicitly, rather than guessing a mapping
between its per-period state dictionaries. The R source binding is the saved
sibling BSM input object, not a retrospective engine-issued fingerprint;
analysis-time SHA256 and existing project source hashes are recorded/checked.

Rust BSM v3: full/compact and sharded full/compact preserve the necessary
complete branch paths. Native bsm-inspect --deep and saved-fit inspection
with --replay are used. The fit must match the BSM's engine fingerprint.
For homogeneous models, unit-d opportunity sums source-to-new-target
multipliers over occupied source areas and legal target ranges. It is NOT
merely the number of unoccupied areas. Empty ranges have zero opportunity;
the saved state dictionary enforces maximum range size. Static dispersal
multipliers with w=1 are supported. Without modifiers this is |R| times the
number of permitted one-area additions.

Rust strata, state constraints, branch-length exponents, x/n/u modifiers,
w other than 1, or unknown geographic input roles currently produce raw
statistics only, with an explicit limitation in the saved result and GUI.
This is an adapter limitation, not a claim that these models are impossible.
The desired next engine interface is a fingerprint-bound export of per-period
legal range expansions and unit-d relative weights, with branch dependence
where necessary. Event-only route candidates cannot supply this denominator:
opportunity is also needed during intervals with no observed events.

## Persistence and Failure Handling

The existing RASP project run manager and cancellable worker are reused.
There is no new task database or service. Each run retains request.json,
history-pairs.csv, opportunities.json, native inspection/export logs and a
versioned weave-result.json. Source file hashes, effective tree fingerprint,
backend versions and inspector executable hashes are recorded. Only a
complete validated result is registered. Cancellation and failed final saves
do not register successful outputs.

Saved results reopen through the ordinary workspace without executing R or
Rust. Companion files, requested/effective settings, summary values and
count/exposure-derived statistics are checked. Unknown versions are rejected.
Raw source histories remain dependencies in the same project. This work does
not rebuild installers or modify either scientific engine.

## Verification and Next Steps

Run tools/run_weave_checks.py with a fresh --workdir and --audit-root pointing
to the existing native R/Rust audit dataset. Tests cover hand-calculated
exposures/ratios, degenerate statuses, exact interval intersections, genuine
multi-core SIMMAP, all six models with include/exclude for both backends,
native event-count reconciliation, full/compact sharded histories, seeded
repeatability, Chinese/space paths, GUI progress/cancellation/failure,
transactional save failure, project reopen and corrupt-result rejection.
The GUI cache also tracks all three companion files. Same-session tests
modify, delete and restore each file after loading a result, requiring stale
rows to disappear on validation failure and valid tables to reload on repair.

These are implementation correctness checks, not evidence of statistical
power, type-I error control or causal interpretation. Next: extend validated
geographic opportunity export, simulate known-history positive/negative
controls, then implement the same K-pair summary inside each re-fitted
trait-null replicate and calibrate error rates before exposing formal tests.
The conditional null development pipeline is now described in
[phyloweave-null-audit-v0.1.md](phyloweave-null-audit-v0.1.md). It reconstructs
observed and simulated tips symmetrically and produces audit distributions,
not calibrated p values. Origin-removal diagnostics and Event x Event remain
unimplemented. Descriptive corHMM integration and State x State are now available;
see [state coexistence](phyloweave-state-state.md). This does not extend the
phytools-only null calibration to hidden-rate models or to the new D statistic.
