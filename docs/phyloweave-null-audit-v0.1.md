# PhyloWeave conditional null audit

Status: executable research draft, NOT a calibrated hypothesis test. New runs
use audit v2, conditional on BOTH trait states occurring among tips. The
research simulation is retained as an internal development command only.
As of 2026-11-09, State x Event and conditional-null new-analysis GUI entries
are withdrawn and Weave expansion is stopped. Saved results remain readable.
No significance button or p value is exposed.
Existing descriptive results are unchanged.

## Former GUI and Project Workflow

The following records the historical workflow, not a currently available entry.
Current UI retirement and offline-result checks use
`tools/run_weave_closeout_checks.py`; old GUI launch tests are historical.

Trait Reconstruction > History Association > State x Event (PhyloWeave).
Choose Conditional null simulation (research), the two saved history sources,
focal state, K pairs, B target accepted datasets, maximum simulation attempts,
seeds, worker count and an explicit
simulation-root distribution. Descriptive association remains the default.
Switching modes retains selections and does not launch an extra task system.

The default total attempt limit is 10,000 (configurable up to 100,000, at least
B). Only all-one-state tips are rejected; no minority-count/balance rule is added.

The normal cancellable analysis worker writes a dedicated null-audit
subdirectory under its project run. Validated results become weave_null_result
objects. The existing result workspace shows research summary, all replicate
statuses and S values, mean counts/exposures, fitted rates and seeds. A Simulation
attempts table shows every acceptance/rejection, tip states, seeds and accepted
dataset IDs. The summary records attempts, accepted datasets, rejections by state,
acceptance rate and cap. It warns
prominently when only a subset of B repeats is usable. A completed project
task means the requested audit finished, not that every replicate is usable,
an optimizer converged or the statistical method is calibrated.

Native history validation runs off the GUI thread. Project metadata contains
only a compact summary, not duplicate copies of all simulated histories.
Each explicit result opening revalidates the nested saved files in the table
worker rather than scanning thousands of files or parsing the full audit on
the GUI thread. This deliberately bypasses table-cache reuse for null audits.
The normal project and analysis-package exporters retain all nested files,
failed attempts and source-run dependencies. Relocated projects reopen without
calling R/Rust. Failed final saves roll back result registration.

## Protocol

Inputs are a completed binary phytools history set and a completed R or Rust
BSM set from the same project, with exactly compatible effective trees and
supported geographic opportunities. Existing unsupported stratification and
modifier combinations remain unsupported; there is no silent raw-only null
test. Geographic data, fitted geographic model and BSM histories stay fixed.

1. Verify the original trait history manifest, fit, tree, tip observations and
   BSM model binding. Record input hashes and native versions.
2. Simulate tips with phytools::sim.history under saved fitted Q on the same
   tree, using row-to-column Q. Retain the first B datasets with both tip
   states, or stop at the total attempt cap. Save EVERY attempt's true history
   as RDS, tips as CSV and seed, including rejected attempts. Accepted dataset
   IDs follow attempt order, never completion order.
3. Refit the ORIGINAL observed tips and reconstruct K new histories using the
   existing TraitHistoryService. Independently sample K trait/BSM pairs with
   replacement and compute one S_obs using the existing Weave statistics.
4. For each accepted tip dataset, repeat precisely the same fit, K-history
   reconstruction and K-pair aggregation, yielding ONE S_null per replicate.
   Do not treat the K individual U values as K independent null replicates.

Observed S may differ from an earlier descriptive run: this audit deliberately
reconstructs K histories for both observed and null datasets with its recorded
seed schedule, instead of comparing pools with different reconstruction sizes.
The native ER/SYM/ARD choice and reconstruction root prior are retained. Q is
refitted for every polymorphic dataset; the generating Q is not passed as a
fixed Q to that refit. Native optimizer convergence remains uncertified, as in
the existing trait-history interface, and is explicitly reported as null.

## Root Distribution

The command requires an explicit generative root distribution:

- equal: 0.5 for each binary state.
- stationary: probabilities implied by the generating binary Q. A completely
  zero Q has no uniquely determined stationary distribution and is rejected.

This is separate from the saved reconstruction prior. In particular,
likelihood-based root weighting such as fitzjohn is NOT silently interpreted
as an unconditional root-state sampling distribution. Both settings and the
actual simulation probabilities are saved. Reconstructed histories continue
to use the original fit's root-prior setting.

The implementation was checked against the bundled phytools source and its
[sim.history documentation](https://www.phytools.org/static.help/sim.history.html).
The installed function's direction argument is supplied explicitly rather
than relying on matrix-orientation detection.

## Conditioning and Statistical Meaning

The research target is association under the specified trait/geographic
independence null, CONDITIONAL on both trait states being observed at tips.
It is not an unconditional test over all binary traits. Fixed-Q rejection
sampling implements that condition for the fitted generating model; it does
not prove calibration when Q is estimated from observed data.

Ordinary Mk fitting is unchanged. Rejection sampling is NOT an
ascertainment-corrected Mk likelihood. Outer simulation must apply the same
tip-polymorphism condition and complete inner workflow, especially at low
rates, rare states, asymmetric rates and different tree sizes. Model
misspecification and failure rates still need evaluation. No p value is exposed.

## Failure and Reproducibility

All attempts are retained. Both all-0 and all-1 (using actual labels) are
recorded as rejected_monomorphic, not sent to refitting. Once accepted, native
refit/sampling failure retains its error, inputs and logs with S unavailable
and is NEVER replaced. No filtering on S or optimizer success is used.
Statuses: completed (B usable), incomplete_replicates (B accepted, some failed),
attempt_limit_reached (fewer than B accepted, possibly zero). Reaching the cap
saves an incomplete result, never silently lowers B. Observed refit failure aborts.

Audit v1 stays readable with original no-redraw semantics and explicit legacy
labelling. Old results are never relabelled as v2 or recomputed on open.

Parallel workers are allocated across replicates, with one history worker
inside each replicate to avoid nested oversubscription. Simulation seeds use
attempt IDs; refit and pairing seeds use accepted dataset IDs. Generation runs
in stable attempt order; refits are parallelized across accepted datasets.
Stable labelled seeds are independent of scheduling. The existing cancellable executor and
Windows subprocess launch mechanism are reused. Ctrl+C terminates registered
process trees; cancellation never publishes a successful project result.
Partial files remain for diagnosis. The CLI does not change project objects;
the GUI registers its own audit run/result. Source histories are never changed.

An audit has its own directory containing input snapshots, generation
requests/logs, true simulated histories, observed/null reconstructed histories,
per-replicate pair statistics and a versioned null-audit.json. The final marker
is published only after validation. Unknown formats, missing companions and
hash mismatches fail explicitly. Saved audits can be read without R or Rust.
Native RDS logs/requests may retain original absolute paths; Python statistical
replay uses validated portable history tables, not those embedded paths.

## Development Command

Run with the bundled application Python (no external Python/R installation):

```powershell
& <bundled-python.exe> tools/run_weave_null_audit.py `
  --project <project-folder> `
  --trait-history <trait_history_set-object-id> `
  --bsm-history <biogeo_rs_bsm-or-bsm_event_set-object-id> `
  --state-one <focal-label> --pairs 100 --replicates 100 `
  --seed 29 --pair-seed 1 --threads 4 --simulation-root equal --max-attempts 10000 `
  --output <new-empty-audit-directory>
```

Successful complete audit: exit 0. Incomplete replicates or attempt cap: exit 2. Cancellation:
exit 130. Other failures are nonzero. This command is a developer/research
workflow. The GUI uses the existing project task manager. This work does not
rebuild an installer.

## Verification and Remaining Work

tools/run_weave_null_checks.py exercises known-history null/positive/negative
controls, genuine native simulation/refitting, serial/parallel equivalence,
R/Rust BSM inputs, fixed K aggregation, exact saved-statistic replay, explicit
monomorphic rejection (both labels), attempt caps including zero accepted
datasets, accepted-data failures without replacement, v1 compatibility,
root choices, corruption and cancellation.
tools/run_weave_checks.py remains the regression suite for descriptive GUI
analysis, project reopening and all six geographic models with both null-range
policies and both backends.

tools/run_weave_null_gui_checks.py covers the real GUI task, explicit root
selection, incomplete-replicate warnings, package export, relocated-project
reopen with engines disabled, nested-file corruption/cache invalidation,
cancellation and final-save rollback. tools/run_phyloweave_suite.py runs
trait-history, corHMM fit, BSM/trait linkage, descriptive Weave, null-pipeline
and null-GUI suites sequentially with native logs and a machine-readable
suite-report.json. On Windows its --workdir must be a fresh D: directory to
honor the existing upstream test safeguards. corHMM is tested as an upstream
fit/reconstruction backend, not falsely listed as a supported history source.

These checks do NOT establish false-positive control or power. No p value,
tail probability or significance label is emitted. Still needed before a
formal test: end-to-end outer simulation with geographically independent
and associated processes, reconstruction bias evaluation, hidden-rate/model
misspecification cases, calibration under tip-polymorphism selection and
treatment of failed fits, numerical
convergence diagnostics and multiplicity calibration. Time-stratified
opportunity export, origin-removal robustness and other history adapters
remain separate follow-up work.
