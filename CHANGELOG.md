# Changelog

All notable first-party RASP5 changes are recorded here. Third-party engine
versions and patches are tracked separately in `release/engine-bundle.json` and
`release/THIRD_PARTY_ENGINES.md`.

## [Unreleased]

## [5.0.0-dev.20260930] - 2026-09-30

- Windows test installer now includes the pinned biogeo-rs 0.1.3 development
  backend alongside the existing R backend, with no external runtime installation.
- Includes Rust root-age scaling, explicit range constraints, saved result-tree
  scales, optimization diagnostics and the current BSM workflows.
- Ships compact tutorial inputs only; personal projects and audit outputs are excluded.
- Known limitation: a four-tip Rust six-model comparison can fail during summary generation.

### Added

- Optional tree PNG export with the global state legend alongside the tree.
  The default Export PNG action still exports only the tree canvas.
- A selected-object main workspace with full matrix tables, cached tree
  previews, and per-analysis Results / Inputs and Parameters / Log pages.
- Explicit New Analysis inputs, binary area-column selection, analysis-local
  matching/tree-set settings, and reuse of a previous run's settings.
- Analysis-owned figure navigation/previews and per-run application logs;
  background completion leaves the inspected object and open views unchanged.

- A unified RASP5 application version and release metadata.
- DIVA/S-DIVA, DEC/S-DEC, BioGeoBEARS/S-BioGeoBEARS, BayArea, BBM,
  BayesTraits, phytools, and S-phytools desktop workflows.
- Spatial occurrence/polygon QA, regionalization, range encoding, BSM event
  tables, and dispersal-network visualization.
- Fixed regression fixtures for Psychotria, Primate, Dore Ponerinae, and
  Kawahara butterflies.
- Reproducible engine-bundle manifest, checksums, upstream revisions, and patch
  documentation.
- Per-run application/runtime/engine provenance with executable and wrapper
  hashes for every primary analysis engine.
- A portable, object-driven project workflow for trees, tree sets, matrices,
  spatial inputs, DIVA/S-DIVA, DEC/S-DEC, BioGeoBEARS/S-BioGeoBEARS,
  BayArea/BBM results, BSM event sets, and persistent BSM network/map layouts.
- Project-backed BayesTraits, phytools, ape, S-phytools and S-ape runs and
  results, with recorded trait columns, tree-set selections, portable result
  snapshots, native files, logs, run export and explicit deletion.
- Project-backed BioGeoBEARS model comparisons with portable AIC/AICc/LRT
  tables, native candidate results, failure reports and candidate-specific
  tree/BSM actions.
- Saved reconstruction and trait tree figures under their source analyses, keeping
  source-result references, layout, labels, colors, selection, viewport and
  continuous-trait display scales separate from numerical results.
- Dependency-complete run ZIP export, downstream-aware explicit run deletion,
  and project cache cleanup that never removes completed analysis directories.
- Source CI/release gates, Windows staging and Inno Setup definitions, and
  Psychotria, Primate, and Dore end-to-end tutorials.

### Changed

- Fixed the Project sidebar and Tasks bar in the main layout, removing their
  close/float controls and visibility toggles while retaining sidebar resizing.
- New Project now asks for a name and parent location, previews the final path,
  and automatically creates a separate project folder. It suggests an unused
  default name and refuses existing destinations; cancel or creation failure
  leaves the open project unchanged.
- Unified first-party interface commands, status messages, legends and error
  descriptions in English, with consistent interface/log font roles. User
  names, data and existing raw logs are preserved; language switching is deferred.
- Made matrix rows and column allocation more compact while retaining manual
  sizing and selection. Time controls now scroll, with a structured Values table,
  retained Raw Text and axis labels matching the existing calculation.
- Increased spatial boundary contrast without changing area colors or geometry.
- Reduced idle/completed task-bar height; running tasks retain progress and
  cancellation, with full long-message tooltips.
- Replaced Python-side S-DIVA emulation with the modified DIVA config-mode
  workflow used by legacy RASP.
- Aligned S-series clade accounting and configuration semantics with the
  verified legacy behavior where appropriate.
- Patched `lagrange-ng` fixed-rate evaluate and per-period d/e propagation.
- Patched BayArea prior wiring and modern Windows build/runtime defects.
- Separated BSM generation/loading from ordinary result-tree rendering.
- Project-mode DIVA, DEC, S-DIVA, S-DEC, BioGeoBEARS, S-BioGeoBEARS, BayArea,
  and BBM result viewing now
  resolves the active result by stable project object ID, including cached/lazy
  viewing and visible-window refresh. Tip states use the originating run's
  recorded matrix column. Legacy result fields remain for projectless use;
  existing project run/file integration is unchanged.
- Trait result views now resolve project objects as well: discrete probabilities,
  continuous estimates and model statistics retain their distinct result types.
  Reopening a moved project restores the saved column, scales and uncertainty
  without rerunning an engine or reopening a closed view automatically.

### Fixed

- Time-control and task-bar clipping, including long task messages and side
  docking. Model-support intervals now display their less-than signs correctly
  in rich text; the thresholds and calculations are unchanged.
- Large-tree rendering, node identity, matrix profile selection, parameter
  propagation, and multiple long-running child-process lifecycle defects.
- BioGeoBEARS BSM source-area assignment and network aggregation now match the
  official BioGeoBEARS reference counts on the 1000-map Dore benchmark.
- Project BSM objects now verify every result-affecting source file, and
  reconstruction post-processing uses the matrix representation recorded by
  the originating run.
- Project BSM generation restores its source run's model and matrix column,
  ignoring later session-configuration edits. Failed source restores no longer
  leave the previous result attached to changed inputs.
- BayArea result restoration retains the burn-in chosen after sampling instead
  of resetting its configuration to the original requested burn-in.
- Result-view refresh retains the same result's display settings. Pending
  fit-to-window callbacks no longer override an explicitly restored viewport.
- The BioGeoBEARS comparison overview no longer references an undefined model
  count when the actual comparison dialog is opened.
- Tree export now reuses RASP's existing Qt application instead of creating a
  second one, which could replace its event dispatcher and crash on shutdown.

### Release status

- Version `5.0.0-dev.0` is a development beta candidate.
- `Lineage Range Dynamics`, DTT, and publication-style continuous-trait exports
  are not stable release methods.
- A per-user Windows development installer now passes same-host installation,
  Chinese/space-path relocation, DIVA/DEC/BioGeoBEARS smoke tests, and clean
  uninstall. Clean-machine and external-user acceptance, a clean source tag,
  signing, and final aggregate-license review remain required before a
  release-candidate tag.
