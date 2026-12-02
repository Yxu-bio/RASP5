# RASP5 project workflow v2

## Goal

RASP5 is moving from a method-driven session model to a typed, file-backed
project model:

```text
Select a data object
  -> show compatible actions
  -> configure an analysis
  -> create an independent run record
  -> keep logs, parameters, and outputs
  -> expose results as downstream objects
```

The project is a normal folder, not a database. `rasp5-project.json` records
stable object IDs and relationships while all scientific inputs and outputs
remain directly accessible as files.

## First vertical slice

### Start page, menus and return navigation (2026-11-16)

The start page now combines project actions and recent projects with three local
example/tutorial routes. Recent projects record last-open time and support
pin/unpin and removal from the list only; no project files are deleted. Missing
paths remain visible and marked unavailable. Narrow windows stack the two
columns. In an open project the left tree is the directory; the right pane
displays the selected object or analysis. First visits show a selection prompt.
Reopening a project restores the last inspected item if it still exists.

Psychotria and Primates examples use the existing Create and Import dialog to
make project-managed input copies. The regional Ding2020 route copies its
multi-clade dataset to an explicitly selected location, without claiming that
the dataset folder is a saved analysis project. Tutorials open local HTML;
missing documents or examples produce an explicit message.

Top-level menus are File, Data, Biogeography, Traits, Regional Assembly, View
and Help. Regional Assembly is not a BSM subfeature. Single Tree replaces
On Consensus Tree, without changing accepted trees or analysis semantics.
BSM menu commands target the selected saved result, not a previously loaded
global result. Existing result-page actions remain available.

Opening an input from Inputs and Parameters exposes Back to Analysis. Returning
restores the originating analysis, parameter tab and vertical position. A
project switch or unrelated analysis selection clears the return target.
Search table replaces Filter rows: case-insensitive literal substring matching
across all displayed columns, not a numeric threshold or exact-state query.
Neither operation changes scientific inputs, results or parameters.

Executable evidence: `tools/run_home_navigation_checks.py` exercises real DEC
and comparison results, recent-project actions, narrow layouts, example copies
and tutorial targets. Existing import, tree-set and interface checks are also
rerun. This is a local UI change, with no packaging or release.

### Tree-set browsing and analysis navigation (2026-11-16)

View Tree Set now opens a read-only browser of the imported NEXUS collection.
It lists tree names and binary/non-binary/parse-error status, supports filtering
and previous/next navigation, and renders only the selected tree. Loading runs
in a background worker. Failed entries show their error instead of the previous
tree. Viewing does not change analysis inputs, burn-in or sampling settings.

Analyses are grouped by purpose, with counts and collapsed historical groups.
Running groups are revealed; explicit result selection reveals its containing
run. Refresh preserves fold state using stable IDs. Saved figures stay with
their source analysis; unlinked results and figures have separate groups.
Run labels include dates, with complete inputs and run paths in tooltips.
This changes navigation only, not stored runs or their scientific interpretation.

Validation: `tools/run_tree_set_explorer_checks.py`, including a real 1001-tree
collection, distinct topologies, invalid/non-binary entries, filtering,
close-during-load and grouped result navigation, plus existing import and
interface regression checks.

### Project / import / analysis separation (2026-11-16)

- With no project open, the workspace shows New Project, Open Project and up to
  eight recent projects. Empty project and task docks are hidden.
- In an open project, Import Data in the sidebar opens the shared multi-file
  importer. Trees and tree sets are detected; ambiguous tables prompt for their
  role (range matrix, trait dataset or occurrences). Data > Import Data groups
  explicit-type and data-folder entries; spatial tools are in Data.
- Ordinary tree, tree-set, range and trait imports add project-managed files
  and preview them. They do not replace loaded analysis inputs, clear results,
  or change the saved active selection. Existing internal `_import_and_load_*`
  entry points now follow this import-only behavior.
- New Analysis selects its inputs in a draft. Inline import uses the same
  validation/registration path and selects only that draft field. Only confirming
  the analysis applies the draft. Cancelling retains imported files, not changes
  to the previous analysis inputs.
- Dragging files onto the start screen remains a shortcut with an explicit
  Create and Import confirmation. It is not another permanent home-page button.
  The spatial manager retains its own occurrence/area selection behavior.
- No project schema migration, scientific default change or packaging is involved.

Validation: `run_import_workspace_checks.py` at 100% and 150% scaling;
`run_first_import_project_checks.py` (including spatial, failure/cancel and a
real DEC run); `run_analysis_flow_checks.py` (including real DEC, BioGeoBEARS
and six-model comparison); `run_interface_style_checks.py`.

### Unified analysis configuration (2026-09-23)

All methods in New Analysis now use the same **Inputs / Parameters** tabs,
including single-tree, tree-set, trait and BioGeoBEARS model-comparison analyses.
Use **Parameters** after choosing inputs; use **Back to Inputs** or the Inputs
tab to review them. Unchanged inputs retain parameter edits. Changing inputs
prompts before replacing edited parameters. Only **Run <method>** (or
**Compare Models**) confirms the draft; no second configuration window opens.
Cancellation creates no analysis and does not activate draft inputs.

New BioGeoBEARS configurations, including S-BioGeoBEARS and model comparison,
default to **Null range: Exclude**. Include remains available. Saved settings
and analyses retain their explicit selection; legacy settings without a null
range field retain the historical Include behavior. This is a RASP5 choice,
not BioGeoBEARS' upstream default (which is Include). Existing results and
downstream BSM configurations are not rewritten.

The implementation reuses the existing method editors and run-time checks.
Regression entry: `tools/run_analysis_flow_checks.py --workdir <D-drive folder>`.
It exercises all 14 editors, backtracking, cancellation, resized windows, a
1534-tip input, and real DEC and BioGeoBEARS runs.

### DEC unified configuration trial (2026-09-08)

New Analysis now supports importing inputs directly into the project, including
from an empty project. DEC keeps Inputs and Parameters in one window; returning
to unchanged inputs retains parameter edits. Cancellation keeps explicitly
imported data but creates no run and does not activate the draft inputs.
At this stage other methods retained their configuration-window handoff;
the September 23 update above supersedes that limitation. This was the first
workflow-consolidation slice, not a completed menu or visual redesign.
See [the DEC trial guide](Analysis_Flow_DEC_Trial_20260908.md) for usage, scope,
real-engine checks and D-drive evidence.

### GUI audit closeout (2026-09-07)

The GUI audit's Phase 1-3 findings F01-F13 and Phase 4 findings F14-F19
are completed within their recorded scope. Phase 4 covers matrix density,
optional PNG legends, Time-page readability, English interface/font consistency,
spatial outlines and compact task feedback. The project object model, scientific
calculations and default tree-only PNG export are unchanged.

See [the Phase 4 closeout](GUI_Audit_Phase4_20260907.md) for checks, local
screenshot evidence and remaining Phase 5 acceptance work. These GUI audit
phase numbers are separate from the historical spatial-development phases.
This closeout does not certify a rebuilt installer or clean-machine release.

### Main window consolidation (2026-09-05)

The current UI supersedes the original four-group workbench described in the
historical steps below. The manifest still distinguishes runs, result objects
and saved layouts, but the user manages one analysis entry:

```text
Data                              Main content follows the selection
  Trees                           Matrix: full table, column selection
  Tree sets                       Tree: cached interactive preview
  Range matrices                  Analysis: Results / Inputs and Parameters / Log
  Spatial data                    Saved figure: preview and existing editor
  Traits
Analyses
  DEC - completed
    Saved tree figure
  BioGeoBEARS Model Test
  BioGeoBEARS BSM
    Saved circle or map layout
```

- Single-click inspection does not activate an input or change any analysis.
  Matrix browsing uses its own column selection and scroll position.
- Use **New Analysis...**, including when entering via a method menu. Select
  the reference tree, matrix/dataset and range representation or trait column.
  Binary area columns can be selected individually. Series methods additionally
  require the tree set, burn-in and optional sampling. Check Matching is next to
  these inputs. Parameters shows the method form in the same window with a visible
  input summary; Run launches that confirmed input selection. Inputs remains
  available for review before running.
- Select an analysis to inspect its result(s), read-only requested/effective
  parameters and source links, or individual logs. Model comparisons include a
  result selector; View Tree / Generate BSM follows the chosen candidate.
- New Analysis with These Settings pre-fills the source analysis without
  modifying it. Keeping its inputs restores its method settings; changing the
  method/data uses the existing method's default configuration.
- Completion updates the analysis and bottom task state, not the selected page
  or another result window. Use View Task to inspect the last task. Existing
  cancellation support is retained; this does not add parallel scheduling or
  cancellation to engines which do not support it.
- Application messages are hidden under View > Application Log. Per-analysis
  `rasp.log` contains progress/input/failure messages alongside native engine
  logs. These files remain readable after reopening or moving the project.
- Saved tree/network layouts are children of their source analysis, not a
  second scientific run in the navigation. New GUI saves include a preview;
  older layouts without previews still open in their existing editor. Imported
  BSM stays independent unless it has a recorded reconstruction source.

The compatibility input widgets and existing renderers remain internal adapters;
they are no longer competing permanent panels. Scientific engine calculations
and project schema are unchanged.

Run `tools/run_project_workspace_checks.py` for the focused GUI test. It runs a
real small DEC, checks selection isolation during configuration/execution,
independent failed/completed logs, column subsets, tree-set and trait drafts,
full 1534-row matrix display, large-tree preview caching and project relocation.
Screenshots and timings are in `runs/project_workspace_latest/`.

The implemented reconstruction slice covers:

- creating and opening a persistent RASP5 project;
- copying imported trees, tree sets, range matrices, and trait tables into the
  project with relative paths and SHA256 hashes;
- a Project Explorer with Data and Analyses, with results inside each analysis
  and saved figures nested below their source analysis;
- selecting an object to inspect it and double-clicking it to open its view;
  viewing a data object does not activate it as an analysis input;
- `Tree + Range matrix -> DIVA / DEC / BioGeoBEARS / BayArea / BBM run ->
  Reconstruction result`;
- `Reference tree + Tree set + Range matrix -> S-DIVA / S-DEC /
  S-BioGeoBEARS run -> Reconstruction result`, including the tree-set filtering
  settings and exact selected source-tree indices;
- `Tree + Trait dataset -> BayesTraits / phytools / ape run -> Trait result`;
- `Reference tree + Tree set + Trait dataset -> S-phytools / S-ape run ->
  Trait result`, keeping native per-tree files inside the aggregate run;
- `BioGeoBEARS reconstruction result -> BSM run -> BSM event set`;
- `BSM event set -> BSM network layout run -> persistent network/map layout`;
- `Tree + Range matrix -> BioGeoBEARS Model Test -> persistent comparison
  table + separate candidate reconstruction results -> tree view / BSM`;
- `Reconstruction or trait node result -> Tree figure -> saved layout,
  labels, colors, selection and viewport`, separate from numerical results;
- `Occurrence + Area definition -> Spatial range encoding run -> Range matrix
  + spatial assignment audit`;
- storing the effective parsed occurrence records and edited area definitions
  as project objects, rather than depending on the original files remaining in
  place or claiming that filtered source rows were used;
- explicitly attaching/detaching a compatible area definition to a manually
  imported range matrix; this visualization relation never changes the
  reconstruction run's scientific inputs;
- importing an existing BSM bundle into the project as a self-contained event
  set without inventing a link to whichever BioGeoBEARS result is currently
  active;
- recording requested settings, generated engine input/configuration,
  engine-reported parameters where available, engine hashes, logs, input object
  IDs, and output object IDs;
- recording the selected range representation when a table contains more than
  one possible state/range column;
- preserving available configuration and log artifacts for failed DIVA,
  S-DIVA, DEC, S-DEC, BioGeoBEARS, S-BioGeoBEARS, BayArea, BBM, and trait runs;
- verifying object hashes before reuse so an old run is not silently paired
  with edited input or result files;
- recording and verifying the complete content-hash manifest of files that can
  affect a BSM event set, rather than trusting its rebuildable index alone;
- reopening the project after moving the complete project folder;
- restoring occurrence, area, encoded matrix, and assignment-audit objects on
  demand when Spatial Data Manager is opened, so large spatial files are not
  parsed during project startup;
- restoring the active tree set on project reopen and preventing input changes
  while an analysis runs; independent object inspection remains available;
- using each run's recorded matrix representation for result post-processing,
  even when the source table contains several possible state columns;
- lazy result restoration: opening a project does not parse or display a large
  result until the user opens that result object.
- DIVA, DEC, S-DIVA, S-DEC, BioGeoBEARS, S-BioGeoBEARS, BayArea, and BBM result
  views now resolve the active reconstruction object by stable project ID and keep the parsed result only in
  an object-keyed runtime cache. Titles, node results, and tip states no longer
  depend on the legacy current-result or current-method fields. Tip states use
  the run's recorded matrix column, even if another column is currently selected.
  Projectless analyses retain the legacy session path during migration.
- Project BSM generation uses the source run's recorded configuration and matrix
  column, not later edits to the session configuration. Only single-tree
  BioGeoBEARS results expose this operation; BayArea, BBM, and S-BioGeoBEARS do
  not become eligible because an old BioGeoBEARS configuration remains in memory.
- Restored BayArea results retain the burn-in actually selected after sampling,
  while the original requested configuration remains unchanged in the run record.
- Trait results use the same object-keyed active-view cache and lazy restoration.
  Discrete node probabilities open in Result View, continuous estimates retain
  their transforms, display/plot scales and uncertainty, and statistics-only
  results open in Trait Model Statistics without fabricated node results.
  Selected trait columns are recorded per run; changing the active column does
  not reinterpret an old result. Completed runs refresh an already-visible
  result window but do not reopen a closed one.
- exporting a selected run as a ZIP containing its run record, generated files,
  output objects, and the complete recorded upstream run/data dependency chain;
- explicitly deleting a finished run together with only the output objects it
  generated, while blocking deletion when a downstream run still uses them;
- clearing only the project's dedicated `cache/` directory. Completed run
  directories are never removed by age or during application startup/shutdown;
  an interrupted explicit deletion is restored before that cache can be cleared.
  Persistent result, configuration, log, and source-manifest paths are rejected
  from `cache/`, and old manifests that still reference such a path block cleanup.

The current BioGeoBEARS wrapper obtains the model configuration and input
lineage from the selected reconstruction result, refits the model, and then
runs stochastic mapping. The project records this as
`configuration_and_inputs_refit_before_bsm`; it does not claim that the saved
node-result JSON itself is a reusable BioGeoBEARS `res` object.

For a project BSM result, map polygons are resolved through its exact lineage:
BSM event set -> BioGeoBEARS result -> range matrix -> area definition. A
standalone imported BSM event set, or a reconstruction based on a manually
imported range matrix, does not silently borrow unrelated spatial data from the
current window.

S-series analyses now use the same project run lifecycle as single-tree
analyses. Their native per-tree engine files remain inside the aggregate run
directory, while one portable aggregate snapshot is registered as the result
object. BSM network/map layouts can now be saved as downstream project objects;
other figure layouts still use legacy session state in this milestone.

A saved BSM layout records its BSM event set and the exact range matrix and
area definition used by the editor. The effective `map` or `network` mode is
frozen even when the user selected `Auto`, so later attachment changes cannot
silently reinterpret map control points as a circle-network layout.

## Project layout

```text
My project/
|-- rasp5-project.json
|-- data/
|   |-- trees/
|   |-- tree_sets/
|   |-- range_matrices/
|   |-- occurrences/
|   |-- area_definitions/
|   `-- traits/
|-- runs/
|   `-- run_<timestamp>_<id>/
|       |-- run.json
|       |-- summary.txt
|       |-- generated native configuration and inputs
|       |-- engine logs
|       `-- native result files
|-- cache/
|   `-- rebuildable temporary data only
`-- derived/
    |-- bsm_network_layouts/
    `-- tree_figures/
```

`imported_from` is provenance only. Runtime loading uses the relative project
path, so moving the complete project folder does not break its objects.

## Manual test

1. Start RASP5 and choose `File -> New RASP5 Project...`. Set **Project name**
   and choose an existing parent **Location**. Confirm the **Project folder**
   preview, then click **Create**; RASP5 creates and opens that child folder.
   The default name is `New Project`, incremented when taken. Existing folders
   are not overwritten; reopen them using `Open RASP5 Project...` instead.
   A new project starts empty so matrix type is always chosen explicitly.
2. Choose `Import Data...` in the sidebar, or `File -> Import Data -> Import Range Matrix`, and import a range matrix.
3. Use the same importer, or `File -> Import Data -> Tree...`, for its matching reference tree. To
   test an S-series method, also import a matching tree set.
4. Confirm the imported objects appear under the appropriate `Project -> Data`
   categories. Single-click them to inspect; this does not select analysis inputs.
5. Choose DIVA, S-DIVA, DEC, S-DEC, BioGeoBEARS, S-BioGeoBEARS, BayArea, or BBM
   through `New Analysis...`. Confirm tree, matrix, columns and any tree-set
   settings, then configure and run the method.
6. Confirm one run appears under `Analyses`, with its reconstruction in its
   `Results` tab rather than a separate navigation entry.
7. Select the run and inspect requested settings, generated configuration, and
   effective engine parameters in `Inputs and Parameters` and its own `Log` tab.
8. Select the DEC analysis and click `View Tree` to open Result View.
9. Select a BioGeoBEARS result and click `Generate BSM`. Confirm the BSM event
   analysis appears under Analyses. Selecting its event result exposes `Open Network`.
10. Open the BSM network editor, adjust the layout, and choose `Save to
    Project`. Confirm a network layout appears below the BSM analysis.
    `Save Layout` remains an ordinary export to a user-selected file.
11. Double-click the saved layout. Confirm the editor restores the linked BSM
    event set, exact map dependencies, saved controls, and edge positions.
12. To reuse an old BSM run, use `Load Existing BioGeoBEARS BSM Result...`.
    External files are copied into the project; already-managed files are not
    copied again. This imported event set remains standalone unless a future
    explicit attachment operation verifies its source result.
13. Open Spatial Data Manager, load an occurrence CSV and an area GeoJSON,
    encode them, and choose `Apply Encoded Matrix`. Confirm the occurrence and
    effective area objects appear under Data, the encoding run appears under
    Analyses, the range matrix appears under Data, and the spatial assignment
    audit belongs to the encoding run's inputs/results records.
14. For a range matrix imported independently from spatial data, activate a
    compatible area definition, select the range matrix, and click `Attach Area
    Map`. `Detach Area Map` removes only this visualization relation.
15. Select a result object or its analysis run and choose `Export Run...`.
    Confirm the ZIP contains `rasp5-run-package.json` plus `project/` files for
    that run and its recorded upstream inputs. This is a portable archive for
    inspection and sharing; save it outside the project folder. It is not yet
    a project-import format.
16. Select a leaf run and choose `Delete Run...`. Confirm the run folder and
    its generated output objects disappear while its input objects remain.
    Trying to delete a reconstruction or BSM run that still has downstream
    runs must be rejected until those downstream runs are deleted first.
17. Choose `File -> Clear Project Cache`. Confirm files under `cache/` are
    removed in the background and all folders under `runs/` remain unchanged.
18. Close RASP5, move the complete project folder, reopen RASP5, and choose
    `File -> Open RASP5 Project...`.
19. Confirm the tree, tree set, matrix, spatial sources, runs, reconstruction
    results, BSM event sets, BSM network layouts, and assignment audit are
    present. Reconstruction, BSM, layout, and spatial source files are loaded
    only when their corresponding view is opened.
20. Switch between DIVA, DEC, S-DIVA, S-DEC, BioGeoBEARS, S-BioGeoBEARS, BayArea,
    and BBM results. Confirm
    the title, node probabilities, tree counts, and tip states match the selected
    result. Selecting another range column must not change an old result's tip
    states. After reopening the project, `View -> Open Result Window` also
    restores these active results on demand. A failed load leaves no previous
    result attached to new inputs; a failed window refresh does not invalidate
    a saved analysis.
21. Select an existing single-tree BioGeoBEARS result and change the currently
    selected matrix column or the session's model settings. Generating BSM from
    that result must still use its recorded inputs and model. To analyze changed
    inputs/settings, create a new reconstruction run and generate BSM from it.

### Trait workflow

1. Create a project and import
   `data/benchmarks/primate/Trees_States/Primates.tree` using `Open Tree File`.
2. Use `File -> Import Trait Dataset` for
   `data/benchmarks/primate/Trees_States/characters.csv`. Select it and choose
   `New Analysis...`, then choose BayesTraits, phytools, ape, S-phytools or S-ape.
   Method choice determines whether the input selector lists traits or ranges.
3. For a quick continuous test, choose `phytools`, select `Brain size species mean`
   and `fastAnc + 95% CI`, then run. For a discrete test, choose `ape`, select
   `Sociality` and the ER model. Confirm an analysis and a trait result appear.
4. Select the trait analysis and click `Open Result`. Change the browsed trait
   column and reopen the old result: its original column, node estimates and
   tip states must remain unchanged.
5. In BayesTraits, a model fit without internal-node reconstruction produces a
   statistics result; double-clicking it opens Trait Model Statistics, not a tree.
   Existing model restrictions and Experimental labels still apply.
6. For S-phytools/S-ape, import
   `data/benchmarks/primate/Trees_States/100Trees.trees`, prepare a small subset,
   and run the corresponding method. Inspect the recorded selection in the run
   summary; native per-tree files remain under that run's `per_tree/` folder.
7. Select a run to inspect its inputs, selected trait columns, generated
   configuration and logs. `Export Run...` and `Delete Run...` work as for the
   biogeographic methods; deleting a run does not delete its input datasets.
8. Close RASP5, move the complete project, and reopen it. No result window opens
   automatically. Select the trait analysis and Open Result to restore it without running
   BayesTraits or R again, including continuous scales and uncertainty.

### Model comparison and saved tree figures

1. In an open project, import
   `data/benchmarks/psychotria/Psychotria.tree` and
   `data/benchmarks/psychotria/distribution.csv` as a range matrix.
2. Choose `New Analysis...`, then `BioGeoBEARS Model Test`, and confirm its inputs.
   The existing menu entry also uses this project workflow. Enable the +J
   candidates to compare all six models. These are existing model choices,
   not a recommendation to select +J based on an LRT alone.
3. The completed run contains the comparison snapshot, batch logs/configuration
   and native files in `models/<candidate>/`. Select the analysis and use
   `Open Comparison` to reopen AIC/AICc, weights, LRT and
   diagnostic tables. Opening this table does not load all candidate trees.
4. Select a successful candidate in the comparison window and choose `View Tree`
   or `Generate BSM`. Candidates can also be selected within the analysis's
   Results tab. BSM uses that candidate's model and original matrix column,
   not the current session settings. It still refits recorded inputs/configuration
   before mapping; this change does not introduce reuse of a native fitted R object.
5. A comparison with some failed candidates keeps their errors and the successful
   results. If all candidates fail, the run is marked failed and its report remains
   available. New comparisons use new directories, without overwriting earlier runs.
6. Open any project reconstruction or trait node result. Adjust circular/rectangular
   layout, names, branch labels, detail level, colors, node selection and zoom.
   In continuous-trait results, the Display/Color scales and existing figure groups
   are saved too. Click the top-left save icon, whose tooltip starts with
   `Save to Project`. No save icon is enabled for projectless results.
7. A new `tree figure` appears below its source analysis. Double-click it to restore
   its source result and saved display settings. Repeated saves create separate
   figures; they do not overwrite the numerical result or automatically save later
   unsaved edits. Opening the source result itself starts from its ordinary defaults.
   Statistics-only trait fits do not create a tree figure.
8. Move the complete project and reopen the comparison and saved figures.
   No engine runs just to restore them. `Export Run...` includes their upstream
   dependencies; deleting a figure keeps its analysis, while deleting an analysis
   referenced by a saved figure is blocked. PNG/SVG/PDF export remains available
   in the restored tree view.

Automated evidence:

```powershell
E:\Anaconda3\python.exe tools\run_project_workflow_checks.py
E:\Anaconda3\python.exe tools\run_project_dec_state_checks.py
E:\Anaconda3\python.exe tools\run_project_series_state_checks.py
E:\Anaconda3\python.exe tools\run_project_family_state_checks.py
E:\Anaconda3\envs\RASP\python.exe tools\run_project_trait_checks.py
E:\Anaconda3\envs\RASP\python.exe tools\run_project_comparison_figure_checks.py
```

This check runs real DIVA, S-DIVA, DEC, S-DEC, BioGeoBEARS, S-BioGeoBEARS,
BayArea, BBM, and BSM analyses on the Psychotria fixture, saves a BSM network
layout, moves the project folder, opens it again, verifies BSM source hashes,
restores results and the layout through the main window, exports a dependency-
complete run package, checks downstream deletion blocking, deletes a leaf run,
and verifies that cache cleanup leaves completed runs untouched.

The focused DEC state check uses real fixed-rate Psychotria analyses to
verify distinct node probabilities, result selection independent of legacy
session fields, visible-window refresh, cache reuse, lazy restoration after
relocation, invalid result/node-tree handling, deletion, and projectless use.
A two-column matrix also verifies that opening an unloaded old result while a
new analysis is running cannot replace that analysis's selected range column.

The S-series state check runs real S-DIVA, S-DEC, and S-BioGeoBEARS analyses on
two Psychotria trees with two alternative range columns. It checks cached and
lazy views, model titles, clade probabilities and tree counts, visible-window
refresh, project relocation, invalid snapshots, run deletion, and projectless
compatibility. It also replaces the matrix while a result view is open and
verifies that a subsequent analysis references the new matrix object. Input
loaders defer project result-view updates until callers finish changing object
references. The established project run/file lifecycle is unchanged.

The single-tree family state check runs real BioGeoBEARS, BayArea, and BBM
analyses on Psychotria. It verifies result identity despite stale session fields,
cached/lazy views, source matrix columns, project relocation, BayArea's selected
burn-in, deletion/failure cleanup, and projectless compatibility. It also drives
the GUI BSM entry with deliberately changed session settings, then executes its
actual worker for two maps and restores the linked event set. Cancelling BSM
generation and opening a linked BSM set retain and refresh an already-visible
tree view; neither opens one that was closed. These short runs
test data flow, not chain convergence or BSM sampling precision.

The trait check drives the actual Project Explorer Run button and background
workers on a mixed-trait Psychotria fixture. It executes BayesTraits discrete
nodes, model statistics and continuous ASR, phytools CI, ape, S-phytools and
S-ape. It checks selected columns and exact source-tree indices, preserves
result values through project relocation, verifies cached/lazy views, captures
a real R failure log, and checks packaging, deletion and projectless use.
The short BayesTraits MCMC run validates integration, not convergence.

The comparison/figure check drives the GUI Run and Save actions with Psychotria:
six real BGB models, two real maps from a selected DEC+J candidate, phytools
continuous CI and ape discrete reconstruction. It verifies independent figures,
matrix/config source binding, refresh and relocation, AIC/LRT values, labels,
palettes, scales, selection, zoom, PNG/SVG/PDF export, run packaging and deletion.
Injected parser failures check partial/all-failed reports. These small runs test
software integration, not model suitability or BSM sampling precision.
The export check also verifies that ETE reuses the existing QApplication;
creating a second application during export caused a native Qt shutdown crash.

## Remaining boundaries

The eight integrated biogeographic methods now share the object-backed
result-view state. Existing trait runs/results now have their project lifecycle
too. Both use the existing single active-result role internally; the result's
object type distinguishes a trait result from a biogeographic reconstruction.
There is no second competing active-result selection.

BSM networks and reconstruction/trait tree figures now have project persistence.
This does not persist every auxiliary statistics/time-chart dialog or turn the
existing experimental continuous composite export into a stable method. This
change does not add S-BayesTraits or enable sealed DTT/Lineage Range Dynamics
features. Arbitrary external files mentioned in raw BayesTraits commands are
not copied by interpreting command text. Projectless session compatibility
remains supported; legacy fields are not removed wholesale.
