# Rust root scaling and range constraints

Implemented locally on 2026-09-30 for single-model, six-model comparison and
S-biogeo-rs. The R backend and installer are unchanged.

## Root age

Parameters > Model settings > Root age is optional. Blank preserves the original
tree scale. A positive value scales the longest root-to-tip path to that age.
Missing lengths require an explicit fill value. The requested minimum branch
length is applied before proportional scaling; neither fill nor minimum is
applied again by the engine. No hidden R-style minimum is introduced.

Every sampled tree is scaled independently, as is the display reference tree.
Time-period boundaries are not rescaled: users supply them in the target age
units. The engine rejects schedules that do not cover the resulting root age.

The run stores the untouched original, a 17-significant-digit Newick without a
root edge, and inputs/tree-preparation.json recording the factor, original height,
requested age and branch adjustments. The original project data is never edited.
Rust result snapshots retain the effective result tree so reopening does not
silently revert to the original scale.

## Range constraints

Parameters > Range constraints offers Unrestricted, Allow only listed ranges,
or Exclude listed ranges. Each row is a non-empty range with area checkboxes.
The Include null range setting remains separate. Duplicate, unknown-area,
oversize and empty rows are rejected. Observed tip states cannot be silently
removed or automatically re-enabled.

The explicit list applies to all time periods. It is intersected with any
existing period allowed_ranges file; other matrices and period boundaries are
preserved. Constraints are written as biogeo-allowed-ranges-v1 tables referenced
by the official eight-column schedule. With no prior schedule, one period covers
the effective tree height. No likelihood or transition algorithm is implemented
in RASP5.

Exclude mode requires enumerating the remaining states because the engine
accepts an explicit allow list. Expansion is capped at 100,000 candidate states
before allocation; use a smaller maximum size or an explicit allow list for
larger problems. The UI never generates an exponential table.

## Reuse and verification

The saved fit and all geographic dependencies remain self-contained for posterior
evaluation and BSM. Batch and single requests use different engine bundle file
numbers, so posterior replay compares the ordered schedule and each dependency's
bytes rather than those incidental filenames; model identity and lnL checks
remain in force.

Run tools/run_biogeo_rs_input_settings_checks.py with the project Python runtime.
Evidence is written only under D:/RASP5_Rust_Settings_20260930. The checks exercise
include/exclude-null six-model fits, direct CLI equality, posterior replay,
single-model/BSM, independently scaled tree sets, snapshot reopen, Qt controls,
invalid settings, observed-tip conflicts and external-constraint intersection.
An independent review found an escaped-apostrophe label incompatibility with ETE.
The Rust boundary now adapts quoted labels while keeping ETE responsible for
topology parsing; a real O'Brien-tip fit, scaling and snapshot reopen are tested.
The existing six integration suites cover unchanged inputs and downstream GUI
workflows as well.

## Separate engine finding

The pinned 0.1.3-dev.20260929 executable panicked during model comparison for a
four-tip/three-area test after all six fits completed:
internal error: model comparison criterion fields must be populated together.
This occurs in Rust main.rs:3178 and is not converted to successful RASP output.
The complete reproduction is retained at
D:/RASP5_Rust_Settings_20260930/151654_239872/six_False/biogeo-rs/workflow.tsv.
Eight-tip checks pass; the four-tip comparison issue still requires an engine fix.
These interface additions do not establish numerical equivalence with R.
