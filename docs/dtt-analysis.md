# DTT and variance decomposition

## Scope

DTT opens beside an existing continuous ancestral reconstruction in its
Result View. Its inputs are the saved result's reference tree, observed
trait values, analysis transform and complete internal-node estimates.
It supports the shared continuous-result format, including phytools and
BayesTraits results that contain full mapped node estimates. Model-fit-only
outputs or incomplete reconstructions cannot supply a DTT source.

S-DTT remains an advanced standalone tree-collection analysis under
Trait Dynamics - Tree Set, using existing burn-in and sampling settings.
It estimates each input tree with phytools::fastAnc. Running DTT from a
tree-set reconstruction instead uses that result's saved reference-node
summaries and is explicitly labelled as one reference reconstruction.
It does not claim to propagate the original per-tree or posterior uncertainty.
Legacy standalone DTT results remain readable. No installer was rebuilt.

## Workflow

1. Open a completed continuous reconstruction's Result View and click DTT.
   The main DTT menu leads to this same workspace.
2. Clicking a tree node only selects it. Clicking it again, or pressing Esc,
   clears the selection without changing an analysis or removing groups.
   Add lineage analysis explicitly submits that clade as an independent DTT;
   identical saved requests are reused without launching R or asking again.
   Add clade as group instead edits the current scope's group partition
   in the separate Groups tab. It does not shrink the scope.
3. Set units, youngest input tip age, time window, interval, replicates
   and seed. The saved source's analysis transform is locked; changing
   a display scale does not re-estimate ancestral values.
4. Nested groups are supported. Click Run DTT and confirm in the time-calibrated-tree popup
   that branch lengths represent elapsed time, not substitutions per site.
   No is the default. No/closing the popup keeps Parameters and starts no
   task; settings are retained. S-DTT asks about all selected trees.
   Cancel DTT beside the tree or the existing Cancel Task button stops R.
   The tree-side progress bar reports native slice completion and, during a
   long slice, completed resamples. S-DTT combines progress from all trees.
   These are work counters, not estimates of remaining time. Preparation,
   summary calculation, figure generation and saving use an indeterminate
   bar with the current phase. Sampling cannot mark the task successful:
   success requires a complete saved result and project import. Cancellation
   or failure stops the indicator without marking the task completed.
5. Completed analyses are appended to Saved analysis, with clade, taxon count
   and sampling settings. The previous plot remains visible while a new task
   runs. Selecting a row restores its plot/settings and highlights its clade;
   Whole tree returns to the latest saved unpartitioned whole-tree result.
   When none exists it prepares a whole-tree draft instead. No automatic
   whole-tree calculation is implied by adding a lineage. Changed settings
   create another saved version, never overwrite an existing result.
   Parameters collapse and can be reopened with the parameter icon.
   Changed settings/groups are labelled as pending. New grouped results open
   Variance decomposition; ungrouped results open Total. Without
   enabled named groups, only Total is displayed; the result tables and
   summary CSV also omit Within/Between. Adding groups enables Variance
   decomposition, Contribution fractions and Within-group contributions.
6. Enable Historical estimates and drag the 2-30 display-slice slider.
   Group-colored filled diamonds update immediately; observed taxa remain
   circles. This does not launch R or change the
   analysis interval, random draws, variance or percentile bands.
7. PNG, SVG and PDF exports include the current visible layer. SVG diamonds
   remain editable. Historical Estimates CSV exports the display interpolation
   with branch/group IDs; Slice Samples CSV instead exports the actual
   numerical endpoint selections and frequencies. Summary CSV is separate.
   Reopening a source tree or DTT project object restores all completed DTT
   analyses matching its source object/hash. Invalid or changed sources are
   reported, not guessed or silently recalculated.

For a selected lineage, Compare with whole tree overlays its total variance
with a grey whole-tree curve. Both retain absolute reference-tree ages and
share the same variance axis; only the selected lineage supplies the band,
observed taxa and optional historical estimates. Comparison requires the
same source, transform, time unit, age offset, split method, interval, seed,
replicate count and native method/version. A compatible earlier baseline
is used when a newer whole-tree run has different settings. It is available
only for Total disparity, not the decomposition/fractions views.
The display uses bundled Qt vector graphics without fitting, resampling or invoking R.
Comparison SVG/PDF/PNG exports preserve the displayed overlay; Comparison CSV
contains both labelled original summary series, including missing values.
The source analyses and native figures remain unchanged.

Across the application, the mouse wheel no longer changes spin boxes,
closed combo boxes, sliders or dials, even when focused. Wheel events over
these controls scroll the surrounding parameter page. Typing, buttons,
dragging and keyboard adjustment remain available; open dropdowns, tables,
tree views and figure zoom keep their normal wheel behavior.

Grouping does not start an independent lineage analysis. For a whole-tree
decomposition, select the Whole tree result, select a clade on the tree and
use Add clade as group. Its group appears in Groups; unassigned lineages
remain in Remaining lineages. Add other clades as needed and run DTT to
save Total = Within + Between as a separate result. To analyze only one
clade's variance instead, use Add lineage analysis. Both actions now have
tooltips stating their different scopes; the group checkbox is labelled
Decompose variance in the embedded editor.

Native progress is a separate optional progress.tsv stream with versioned
rasp5_dtt_progress_v1 records. Readers accept only complete newline-terminated
records with valid counters, so a concurrent partial write is not used.
No human-readable log text is parsed as progress, and the progress stream
is never treated as a numerical result or completion marker. The existing
worker, native process cancellation and parallel tree executor are reused.

Fresh analyses propose an interval of the smaller of five tree units and
one fiftieth of the selected lineage's time span (rounded by the numeric
control). The parameter page shows the actual lineage range and requested
slice count. Explicitly adding a lineage retains the current interval for comparable
sampling; ordinary node selection changes no parameters. A restored coarse interval must
be corrected explicitly, not silently replaced.
Run-time validation requires at least two requested slices and at least one
slice containing two branches across the selected input trees. It happens
before R is started. Individual empty S-DTT trees are still retained as NA.
Changing the unit label does not calibrate or rescale the input tree.
Successful numerical execution does not establish that an input is a time
tree. Branch lengths must already represent elapsed time; substitution
lengths cannot be interpreted as ages by changing a label or interval.
Non-ultrametricity alone is not grounds for rejection: dated fossil trees
can legitimately have tips of different ages.

Tree-linked DTT remains pinned to its saved reconstruction when unrelated
project inputs change. S-DTT Inputs and Parameters remain reversible.
Long taxon names do not enlarge the configuration controls without bound.
Time-tree confirmation is required on every new Run, including restored
configurations. Navigating Inputs/Parameters or collecting a draft does not
ask. The saved confirmed flag records the completed run, not permission to
skip confirmation for a later run. Invalid parameters are rejected before
the question; non-GUI service requests still require explicit confirmation.

## Scientific definition

This is **absolute trait variance through time using the deposited paper's
time slicing**, not geiger's relative DTT, Brownian-reference envelopes or MDI.

The starting method is Yu, Xu and Benson, *Decoupled phenotypic constraints
framed by respiratory adaptation in the rise of land vertebrates*,
[DOI 10.1126/sciadv.aeb0801](https://doi.org/10.1126/sciadv.aeb0801).
The local deposited function is disparity_analyses_with_gradual_equal_split
in runs/source_data/main_R_code/main_R_code/revised_bodysize_analyses.R;
[data archive](https://doi.org/10.6084/m9.figshare.29366372.v1).

- Node estimates: tree-linked DTT consumes the saved full reference-tree
  estimates, preserving their model, summary and transform. It does not
  re-run fastAnc. Standalone S-DTT/legacy computation uses phytools::fastAnc
  on each **full input tree**. Selecting a lineage restricts the branches
  sampled, not the estimation tree or the geological age origin.
- Ages: full-tree maximum root-to-tip duration plus youngest input tip age,
  minus each node's root-to-node duration. Fossil tips can have different ages.
  No arbitrary rescaling, rerooting or branch-length repair occurs.
- A branch crosses a slice when ancestor age >= slice >= descendant age.
  Bounds are inclusive, as in the deposited script. Floating-point boundary
  comparisons allow eight machine-epsilon units scaled by tree ages/slice
  age; endpoint probabilities are bounded to [0, 1] for last-bit roundoff.
  Truly outside slices are not moved into the tree.
- At a slice containing n branches, sample **with replacement** at each size
  n, n-1, ..., 5 when n >= 5; otherwise sample at size n.
- Fresh analyses default to **Gradual split (proximity weights)**:
  ancestor probability (slice - descendant_age)/duration;
  descendant probability (ancestor_age - slice)/duration.
  At an endpoint its own value is chosen with probability one. These are
  probabilities of choosing an endpoint value, **not linear interpolation**.
- **Paper original (reversed weights)** retains the old "gradual" setting:
  ancestor probability (ancestor_age - slice)/duration and descendant
  probability (slice - descendant_age)/duration. The deposited code gives
  the more distant endpoint more weight; it is retained explicitly for
  reproduction, not silently used as the new default. The corrected method
  is saved as "gradual_corrected"; old settings/results remain unchanged.
- Equal split uses equal endpoint probabilities. Both variants are generated
  with the original interleaved random-number stream; only the selected
  variant is reported. This preserves same-seed reference comparisons.
- The raw draw statistic is sample variance. Slices with fewer than two
  effective branches are **NA**, unlike the deposited function's single-draw
  NA-to-zero replacement. Empty slices are never represented as zero.

The consumed node summaries are point estimates. The replacement bootstrap and endpoint
choices do **not** propagate full ancestral-state posterior uncertainty.
Fresh results display **observed taxa only**, once per taxon at its selected
reference time-tree tip age. Node estimates and bootstrap endpoint selections
are used for numerical analysis, not drawn as extra observations. This
separates the paper's body-size observation layer from its resampling-based
variance layer. The deposited scripts do not include the final Fig.1B
scatter routine; this is not a claim to reproduce every author age-placement
or graphic rule. Fossil occurrence midpoints are not inferred or invented
from the tree. Repeated bootstrap selections remain saved as audit
frequencies, not independent observations or posterior samples.
Both variance-view axis lines span the full plot frame; their trait and
variance units remain independent.
Intervals are 2.5th/97.5th resampling percentiles, not that posterior or a
Brownian null envelope.

## Variance decomposition

The decomposition is a RASP5 extension of the time-slice samples, not a claim
that the paper reported this decomposition. Each branch has one group.
Named groups start at the chosen clade root's outgoing branches. The incoming
stem belongs to its parent group. Nested groups override outer groups.
Unassigned branches belong to **Remaining lineages**; they are not dropped.

For each paired bootstrap draw with N observations:

~~~text
Total   = sum_i (x_i - overall_mean)^2 / (N - 1)
Within  = sum_g sum_i_in_g (x_i - group_mean_g)^2 / (N - 1)
Between = sum_g n_g (group_mean_g - overall_mean)^2 / (N - 1)
Total = Within + Between
~~~

All contributions share **N-1**. Adding ordinary group variances with their
own denominators would not give this identity.

The main curves are **pooled replicate means**, with equal weighting of the
saved draws across rarefaction sizes and contributing trees. This retains
the deposited pooling of rarefaction draws. It is not a mean of normalized
tree curves. Separate component medians generally do not add; they are saved
for inspection but are not used for the additive main curves. Interval
endpoints also need not add.

Contribution fractions divide the mean component by mean Total, rather than
averaging replicate ratios. A zero denominator gives NA. Each group's curve
is its Within contribution to overall variance, not its unweighted standalone
group variance. CSV headers include group names.

## Dual-axis figures

The Total, decomposition and group-contribution figures place trait points
on the **left log10 axis** and absolute variance on the **right axis**.
Contribution fractions remain a separate fraction-only figure.

One observed trait is plotted per selected taxon within the requested time
window, regardless of bootstrap count or number of S-DTT trees. Point ages
come from the selected reference time tree, even when it is not among the
sampled trees, and need not lie on the variance grid. Fossil tips can occupy
different ages; coeval extant tips genuinely cluster at zero (or the specified
youngest-tip offset). The observation layer introduces no extra random
selection, subsampling or horizontal jitter.
Colors follow each taxon's deepest selected clade. Remaining lineages
remain visible. Coincident observed taxa are retained separately in the
saved table, even when their symbols overlap.
All selected trees still contribute their full variance draws; changing
the observation layer does not alter the variance. Choosing the corrected
gradual method does alter the numerical calculation and is recorded.

The left plotted coordinate depends on the explicitly selected analysis
transform: original values become log10(value); ln values are divided by
ln(10); log10 values are used directly, not transformed a second time.
Non-positive original-scale points cannot be displayed on a log10 axis.
They remain in the saved point table and numerical analysis, and omissions
are disclosed in the figure and warnings.
An isolated valid variance slice is shown as a diamond with its percentile
interval. Undefined adjacent slices remain gaps; they are not joined across.

**A log10 display does not change the variance definition.** The right axis
labels the actual saved scale (original trait, ln trait or log10 trait).
Standalone analyses default to Log10 in Parameters. Tree-linked DTT uses
the reconstruction's saved transform, so a Log10 reconstruction is needed
for variance on log10 traits. It cannot convert an original-scale node
estimate into an independently estimated log10 ancestral state.
The application neither changes restored transforms nor recomputes
old original-scale variance from logged points.

### Optional historical estimates

Tree-linked results can overlay filled diamonds from saved branch endpoints.
Diamonds use opaque group colors with a thin white outline to separate
overlapping markers and remain visible over variance bands. Observed taxa
retain their circular markers; shape distinguishes estimates from observations.
For k display slices, the ages are the midpoints of k equal time intervals
inside the requested window. Each branch crossing a slice contributes once.
The display rule is descendant_age <= slice < ancestor_age; exact nodes
are not duplicated as both incoming and outgoing branches.

For a branch of duration d and fraction f = (ancestor_age - slice) / d,
the point is (1-f) * ancestor_value + f * descendant_value on the saved
analysis scale, then converted to the left log10 axis. Closer to a child
therefore means closer to that child's value. This is a deterministic
display interpolation, not the endpoint-choice/bootstrap algorithm used
to calculate variance. It supplies neither fossil observations nor full
ancestral uncertainty. Coincident estimates remain distinct table rows.

The slider affects this layer only. Its 2-30 slices are independent of the
numerical DTT interval. Native variance output and figure assets stay
unchanged. The current overlay is composed on export, with individual
SVG polygons and vector PDF drawing. Contribution fractions have no trait
axis, so the historical layer is unavailable in that view.
The fixed axes include all positive estimates reachable at the supported
slider densities. This also covers original-scale branches crossing zero.
Non-positive interpolated estimates are omitted from log10 display, with
their count shown for the selected density in both the preview and export.

## Persistence and execution

The existing cancellable QThread/task lifecycle is used. Independent R
subprocesses handle S-DTT trees, limited by Parallel trees. A single tree uses
one R subprocess; increasing Parallel trees does not split one tree's draws.
No console window is requested. Chinese/space paths use argument arrays.

Each run preserves:

- dtt_request.json, configuration, group definitions and time grid;
- for tree-linked runs, reconstruction.json with full node/clade dictionary,
  exact reference tree, observations, saved summary/transform and source
  project object/hash; native requests explicitly select saved estimates;
- observed_points.tsv, one taxon/age/analysis-value/group row per selected
  reference-tree tip; observation_reference.nwk, exact-precision reference;
  explicit format/age-basis/row-count/SHA256 metadata for both files;
- per-tree exact-precision tree.nwk, trait and branch mapping CSVs, request,
  copied R script, node estimates, raw replicate TSV and completion metadata;
  v4 also hashes the actual request/completion and cross-checks their
  configuration, completed status, split method and seed on reopening;
- versioned trait_points.tsv with node ID, observed/estimated kind, age,
  analysis-scale value, group ID and taxon, plus recorded SHA256/count;
- versioned slice_samples.tsv with slice time, branch ID, selected endpoint
  node ID, branch group, frequency and analysis-scale value;
- sample_branches.tsv with both endpoint IDs/ages and branch group, plus
  SHA256/counts for both new tables; selected values are checked against the
  source node dictionary and per-slice frequencies against bootstrap sizes;
- engine/script hashes, actual R/phytools versions, effective thread count
  and per-tree seeds;
- logs, dtt_result.json, numerical CSV and saved PNG/SVG/PDF figures
  (one mode without named groups; four modes with groups).

The native plot manifest records validated SVG plot coordinates and is
hashed by the result. dtt_view.json separately stores the display mode,
historical-layer toggle and slice count, bound to the result hash. These
preferences are saved on adjustment and close. Reopening a linked DTT
restores its source reconstruction in Result View when that source remains
available and unchanged; otherwise its retained DTT output remains readable
in the legacy result viewer. No R computation is needed to view it.
Exports cannot overwrite files inside the saved analysis directory.

The phytools input writer now also preserves 17-digit branch lengths.
The Primates integration check exposed a previous rounding difference
(maximum node-value difference about 4.96e-7); newly computed fastAnc
and saved-source DTT now agree at the test tolerance. Existing saved
reconstructions keep their original estimates.

### Linked-workspace verification (2026-10-08/09)

- tools/run_dtt_linked_tree_checks.py: 14 checks using real Qt mouse events
  and native R, including menu entry, clade/group selection, confirmation,
  100 ms slider response, unchanged scientific files, SVG/PDF/PNG, relocated
  project restoration without R, source/format validation, cancel and failure.
  The additional mixed-sign case checks all supported slider ranges and
  non-positive omissions. The earlier 13-check Windows run at 150% scaling
  also detected uncaught Qt slot exceptions; no such exceptions remain.
- tools/run_dtt_linked_primates_checks.py: actual Primates tree and brain-size
  data, phytools reconstruction followed by linked DTT. All 42 taxa are
  retained once; 2/10/30 display slices yield 24/133/392 branch estimates.
  Saved-source and direct full-tree fastAnc summaries agree; original
  inputs are unchanged. No results are hard-coded into the application.
- The altered-estimator probe verifies consuming different saved node
  values; it is synthetic, not a new BayesTraits MCMC convergence test.
- Existing regressions: 33 native-method checks, 35 legacy figure checks
  and 12 standalone S-DTT/legacy GUI checks passed. The prior GUI script
  now starts from the retained S-DTT entry; single-result DTT is covered
  by the linked-tree script. Exported Primates PDF is a single vector
  page without raster images and was rendered for visual inspection.
- A fresh independent diff review found three restore issues, all fixed
  and verified in a focused Qt check: unavailable/modified source inputs
  now fall back to the valid saved DTT, restored subclade labels match
  their scope without resetting time bounds, and restored slider labels
  match their saved values.

rasp5_dtt_result_v1 is registered as a dtt_result project output. Unknown
or incomplete results are rejected; variance identities and figure hashes
are checked. Figures can be reopened/exported without running R again.
Cancel/failure retains diagnostic inputs and logs but publishes no successful
result. A relocated complete project remains viewable.

New figure metadata is rasp5_dtt_figures_v4, with
rasp5_dtt_observed_points_v1 observations and
rasp5_dtt_slice_samples_v1 samples and retained rasp5_dtt_trait_points_v1
source-node dictionaries. figures/plotted_points.tsv retains the displayed
observations, including taxon identity and full-precision age/log10 value.
Unknown versions, altered files and
inconsistent branch/endpoint/frequency records are rejected explicitly.
Historical v1, node-scatter v2 and bootstrap-scatter v3 snapshots remain readable:
their stored figures are not silently redrawn or their variance recomputed.
The GUI hides their redundant group modes/columns when no groups were set.
Run a new analysis for the observation-only figure. Old node-scatter results do not
invent slice samples during reopening or figure-only redraw. Internal raw replicate
decomposition fields remain available even for an ungrouped run.
Saved results must explicitly record their transform; the new Log10 default
applies only to fresh configurations. A snapshot with new point metadata
but no figure-format marker is rejected, not treated as legacy to bypass
point validation.

## Observation And Weight Verification (2026-10-08)

Evidence directory names in this record refer to local verification archives,
not installed example files. Generated inputs, snapshots and screenshots are
under `RASP5_DTT_ObservedPoints_20261008`; the original project is untouched.

- native_review_fixed/report.json: 33 native scientific checks. The independent
  dtt_proximity_check.R replays every corrected draw/frequency and checks
  exact ancestor/descendant boundary choices. Original/equal modes continue
  matching the deposited function.
- plots_review_fixed_100/report.json and plots_review_fixed_150/report.json: 35 checks each,
  including observation-only counts, reference-tree fossil ages, nested
  groups, transforms, full-height axes, source validation and v1/v2/v3
  reopening, at 100% and 150% display scaling.
- gui_review_fixed_100/report.json: 12 real Windows task, failure, cancellation,
  export, and project-close/reopen checks.
- sample_audit_review_fixed/report.json: 27 independent selection-frequency and
  corruption/cancellation checks. Bootstrap tables remain audit data,
  separate from the observation figure.
- user_review_fixed/report.json: actual 42-taxon Primates inputs, original
  and corrected modes. The display-only change preserves every summary
  row and original native draw/point bytes; explicit proximity weighting
  changes the variance. Original project file hashes are unchanged.
- published_review_fixed/report.json: 338-taxon published raw SL inputs, two native
  workers, 1,298 pooled replicates and saved/reopened figures. This is an
  integration check, not the authors' corrected CSL figure reproduction.
- Native SVGs for both datasets render nonblank in Qt; the Primates PDF
  also renders in Poppler. Python 3.6 parses all eight changed Python files.
- One fresh independent review replayed all three split methods and restored
  real v1/v2/v3 snapshots. Its two integrity findings are fixed and covered:
  deleting observation metadata while downgrading the format is rejected;
  paired changes to the saved method/configuration are checked against the
  actual native request and completed result.

## Limits

Currently supported: complete finite univariate traits, rooted bifurcating
trees with strictly positive time-duration edges. Logs require positive raw
values. Missing values, zero edges and polytomies are not silently fixed.
All S-DTT trees must have exactly the reference taxa, and each selected group
and lineage must be an exact clade on **every tree**; no implicit MRCA expansion
or silently discarded trees. Continuous numerical overflow is an error.

The time grid starts at Oldest slice and steps toward Youngest slice; when
the bounds are not aligned, the last included value remains >= Youngest slice.
Limits are 5,001 slices, 100,000 repeats per rarefaction size, and 64 parallel
trees. Native and pooled slice matrices are bounded to ten million numeric
cells to prevent unbounded RAM use. Excessive requests fail explicitly with
instructions to reduce replicates, trees or lineage size. They are not
subsampled behind the user's back.
Slice clouds are additionally limited to one million aggregated branch/endpoint
records across all selected trees. A conservative crossed-branch upper bound
is checked before native launch; reduce slices/trees or select a smaller
lineage if it is exceeded. No arbitrary thinning hides selected samples.
The matrix guard is not a total-process RAM quota. Parallel R workers also
load their own packages and trees; use a conservative Parallel trees setting
on low-memory machines.

Base SVG/PDF plots use native R vector graphics; comparison and historical
display exports use Qt vector graphics. PDF text may be outlined; no guarantee
of editable text is made here. This does not replace the application's
editable tree SVG exporter.

## Verification

All generated test input/output, temporary files and screenshots are on D:.

- tools/run_dtt_checks.py: actual bundled R processes, deposited-function
  gradual/equal per-draw comparison and independent base-R decomposition;
  nested groups, exact scopes, serial/two-worker identity, transforms, ages,
  Chinese/space paths, mixed-case/Unicode clade keys, NA slices, memory limits
  and strict result restore. All 29 checks passed. Each split mode matched
  240 original-function draws; maximum absolute error was 4.98e-14.
- tools/run_dtt_gui_checks.py: shown Windows Inputs/Parameters/group controls,
  independent plots/exports, task heartbeat, native R failure and cancellation,
  immediate result-window reopening, project registration and a relocated
  project reopened in a new MainWindow without recomputation. All eight checks
  passed at both 100% and 150% scale.
- tools/prepare_dtt_paper_fixture.py, tools/run_dtt_paper_checks.py:
  published raw skull lengths from Dataset sheet, two real 338-taxon time trees,
  two-worker analysis and saved figure reopening. This is a smoke test with two
  bootstrap repeats per rarefaction size, **not reproduction of the paper's
  corrected-CSL figure or its complete 25-tree/100-repeat design**.
- tools/run_analysis_flow_checks.py: all 32 existing workflow checks passed,
  including actual DEC and BioGeoBEARS runs and all reversible parameter pages.
- tools/check_dtt_result_table_preservation.py: 17 existing saved outputs
  produced identical numerical tables, captions and metadata against the
  exact pre-change ResultTableService. The older run_result_table_checks.py
  stopped at a stale hard-coded lnL assertion on a newer saved BGB run; that
  script is **not** reported as passing.
- tools/run_dtt_small_tree_checks.py: reproduces the reported 42-tip Nexus
  failure with the pre-fix R script and actual brain-size input. Verifies
  adaptive intervals, preflight, same ASR estimates, valid root endpoints,
  saved/manual settings, scoped hints and contributing/empty S-DTT trees.
  The actual Primates.tree is rerun at its original saved settings and its
  numerical rows are compared exactly with the user's successful snapshot.
  This targeted probe requires those user project files and the pre-fix
  runner in the D: work directory; it does not bundle them into the release.
- tools/run_dtt_plot_checks.py: real R/Qt checks of group/no-group displays,
  source endpoint ages, actual slice samples, original/ln/log10 coordinate conversions,
  original-scale variance preservation, nested groups/scopes, S-DTT point
  clouds, non-positive disclosures, hashes, unknown formats, relocated and
  historical snapshots, shown figures/tables and native exports. Uses the
  exact pre-change native runner to compare node and replicate bytes.
  Also covers isolated valid slices and missing transform/figure/point
  version metadata. The reviewer-driven cases are real native subprocess
  and shown-window regressions, not just mocked response tests.
- tools/run_dtt_slice_cloud_checks.py: instruments the exact pre-change native
  runner to record individual endpoint selections without RNG calls; checks
  gradual/equal frequency tables against every actual selection and reconstructs
  each total/within/between draw independently. Also checks display frequency
  conservation, early-slice branch samples, serial/parallel identity, strict
  invalid-table rejection, resource guards and cancellation.

Initial evidence: `RASP5_DTT_Implementation_Audit/VERIFICATION.md`.
Time-window fix: `RASP5_DTT_SmallTree_Fix_20261008/VERIFICATION.md`.
Dual-axis figures and fresh default: `RASP5_DTT_Fig1B_20261008/VERIFICATION.md`;
21 targeted checks at both 100%/150%, 29 scientific checks, full GUI task
flows at both scales, 17 unchanged non-DTT outputs and real public-data
integration. One fresh independent final review identified three edge cases,
which were fixed and covered by the targeted executable regressions.

Runtime confirmation and full-height axes:
`RASP5_DTT_Confirmation_20261008/VERIFICATION.md`.
The updated shown-window workflow has 12 checks at both 100% and 150%,
including actual default-No dialogs, No/title-bar close/Yes, restored
configurations, parameter preflight and confirmation saved in completed runs.
The plot suite has 23 checks, including pixel-level axis heights and a
read-only copy of the reported user result redrawn without refitting or
changing numerical files. Test evidence remains on D:; no package rebuilt.

Historical time-slice sample-cloud verification (superseded display):
`RASP5_DTT_SliceCloud_20261008/VERIFICATION.md`.
The scientific suite has 29 checks; the dedicated sample audit has 27,
including an empty S-DTT tree and all-nonpositive display state. Shown GUI
flows have 12 checks and plots/exports have 23 at each tested scale.
The user's actual 42-tip Primates tree was rerun with the saved settings:
all summary rows and original replicate/endpoint-table bytes are identical,
with 746,600 actual sample occurrences retained in 1,262 branch/endpoint
frequency records. Original project files are untouched. Public two-tree
338-tip data and rendered Qt SVG/Poppler PDF output also passed. One fresh
independent final review found an empty-state annotation overlap, fixed and
covered by the final native regression. This does not test peak memory at
the million-row limit or exhaust every cancellation timing.

## Tree workspace verification (2026-10-09)

Evidence is under `RASP5_DTT_Workspace_20261009`. User source projects were
copied before testing; no original inputs or installers were changed.

- run_dtt_workspace_checks.py: 11 real Primates workflow checks at 100% and
  150% scaling. Covers explicit selection/deselection, additive analyses,
  matching-request reuse without R, absolute-age comparison, vector exports,
  group decomposition, parameter versions, and four results restored from a
  relocated Chinese-path project. Group controls also pass viewport-boundary
  checks. Final desktop evidence: workspace_final_100/report.json;
  high-DPI evidence: workspace_final_150b/report.json.
- run_dtt_linked_tree_checks.py: 15 checks at 150%, including actual R tasks,
  source integrity, saved ancestral values, historical interpolation,
  signed observations and estimates, exports, native failure and cancellation.
  Evidence: linked_final_signed/report.json.
- run_dtt_gui_checks.py: 12 retained standalone/S-DTT checks, including
  two native workers, confirmation, task cancellation and project reopening.
  Evidence: standalone_final/report.json.
- run_parameter_wheel_checks.py: five groups of real Qt wheel checks,
  through the application bootstrap. Focused/unfocused spin boxes, closed
  and editable combos, sliders, dials, child editors and touchpad pixel
  deltas cannot change parameters. Keyboard/typing, dropdown scrolling,
  table scrolling and figure zoom remain functional. Evidence:
  wheel_final/report.json.
- run_tree_layout_editing_checks.py: nine existing layout regressions,
  including label-drag Escape cancellation, undo/redo, rectangular/circular
  trees, project persistence, exports and a 1,534-tip tree. Evidence:
  tree_layout/report.json.
- Poppler rendered the comparison PDF successfully. Its single page contains
  vector paths and no raster images; PDF text is outlined, not editable text.
  All 15 changed Python files compile in the bundled Python 3.6 runtime;
  the scoped git diff passes whitespace checks.
- One fresh independent read-only review found no actionable issues in the
  scoped changes, validated four saved results and checked configuration and
  source compatibility. The final omission disclosure has a separate actual
  native-run regression in the linked suite.

## Progress verification (2026-10-09)

Evidence is under `RASP5_DTT_Progress_20261009`; no installer was rebuilt.

- native/report.json: four dedicated checks of complete/partial progress
  records, live single-tree updates, two-worker aggregation and a frozen
  pre-change runner. Replicate, node, trait-point, slice-sample and branch
  tables are byte-identical; the numerical summary is unchanged.
- science/report.json: all 33 existing scientific checks passed, including
  all three endpoint split methods, independent variance decomposition,
  seeded serial/parallel equality and strict saved-result validation.
- linked_final_100/report.json: 17 shown-window checks passed. Actual
  progress is visible before completion; summary/render/save phases and
  terminal cleanup are checked. Both tree-side Cancel and main-window
  Cancel Task stop native sampling without importing a partial result.
  The 150% scale run in linked_150/report.json passed 16 checks before the
  additional main-window cancellation test was added.
- workspace_100/report.json: all 11 real Primates workspace checks passed,
  including group scope, result retention, caching and relocated reopening.
- standalone/report.json: all 12 standalone/S-DTT GUI checks passed.
  Six changed Python files compile in the bundled Python 3.6 runtime.
  Busy-state screenshots were visually checked at 100% and 150% scaling.
