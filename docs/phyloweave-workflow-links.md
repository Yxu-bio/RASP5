# PhyloWeave upgrade: saved-analysis links

This is the first incremental workflow slice of the supplied upgrade proposal.
It keeps the existing RASP5 application, project format, task manager and engines.
It does not rename the application or add a parallel analysis system.

## Available workflow

1. Save BSM histories and a single-tree trait reconstruction in the same project.
2. Open the BSM event table, select an event, and choose **Link trait analysis...**.
3. Choose a saved continuous or discrete trait result. Matching requires the full
   taxon set, rooted topology and effective branch lengths, not display node IDs.
4. **Show on trait tree** selects the event-associated descendant clade. While
   the link and event table remain open, selecting another event updates that
   trait-tree selection; clearing the event selection clears the highlight.
5. **Apply to events** applies the shared youngest/oldest bounds to that event
   table. Bounds use input-tree units with age zero at the most distant tip.
6. For a continuous reconstruction, **Add as DTT group** copies the exact clade
   and time window into the existing tree-side DTT draft. Existing groups and
   saved DTT results remain. DTT runs only when explicitly requested through its
   existing task controls. Previously calculated figures are not relabelled or
   silently cropped to pretend they used the new settings.
7. **Save link** creates an `analysis_link` project result with source object IDs,
   event data, selection meaning, bounds, tree fingerprints and source SHA256s.
   Double-click it after reopening the project to restore the link. Relative
   source paths support moving the complete project, including Chinese paths.

## Scientific meaning and validation

- An anagenetic event selects the descendants of the child endpoint of its
  recorded branch. A cladogenetic event selects the entire split-node clade,
  explicitly labelled as such, not a guessed founder daughter or landing area.
- These are **event-associated descendants**, not descendants continuously
  resident in an area. No residence reconstruction is inferred from a node pie.
- R histories use the explicit `node`, `ancestor`, `parent_br`, `edge.length` and
  `time_bp` fields in the complete branch endpoint table. Rust histories use the
  versioned `nodes.tsv` and `edges.tsv` dictionaries, retaining raw engine IDs.
- Trait validation checks its actual written engine tree against its project
  reference tree before linking. BayesTraits uses its saved numeric taxon map;
  phytools/ape use their saved native Newick input.
- Branch comparison tolerance is relative `1e-10`, absolute `1e-12`. Rotating
  children is allowed; different taxa, topology, scaling or material rounding is
  rejected. There is no silent taxon intersection, MRCA replacement or time
  normalization. A nonzero DTT age-zero offset must be resolved explicitly.
- Source hashing/revalidation runs in the existing cancellable task lifecycle.
  Incomplete or changed sources fail; cancellation publishes no link result.
  Rust histories also pass the engine's read-only `bsm-inspect --deep`; the
  cached selected event must still exist in the actual history/source table.
  This validation requires the bundled CLI, but never refits or resamples.
  Source manifests include size and SHA256, and use the existing analysis-package
  export without creating a separate archive format.
- Group preparation is not a statistical test. Saved DTT resampling intervals
  are not a significance test of association between traits and geography.

## Current limits and subsequent stages

- Branch-level links require single-tree ancestral estimates. Tree-set averages
  and model-fit-only results cannot supply an exact branch mapping.
- Rust needs full/compact BSM v3. R needs a complete branch endpoint table. Unary
  or direct-ancestor trees with repeated descendant sets are explicitly rejected
  until the result-tree selection API can distinguish those nodes.
- Saved links restore event context and trait-tree navigation. They do not open
  another event browser automatically. Time-window transfer is explicit; changing
  the link does not mutate an already saved DTT calculation.
- Discrete-trait stochastic histories are now a separate saved analysis using
  native SIMMAP; see [Discrete trait histories](discrete-trait-histories.md).
  Existing saved links still target ancestral trait reconstructions, not the
  new history sets. Complete crossing of geographic and trait state segments, eligible lineage-time
  denominators, state-specific event summaries, or simulated null tests. Those
  remain the next stages of the proposal. No likelihood or sampling algorithm
  was rewritten in the GUI.

## Reproducible checks

`tools/run_analysis_link_checks.py --workdir <new D: directory>` reads actual
512-history R and Rust audit outputs, runs fresh fastAnc and ace reconstructions
and a real two-core DTT, exercises Qt selection/save/cancel, and reopens a moved
Chinese-path project. `--audit` selects the retained cross-engine audit fixture.
The script also checks topology/taxon/branch mismatches, unknown link versions,
invalid time windows and changed native inputs. Test output is kept outside the
application and installer trees.
It also exercises sorted R event tables, filtered reselection, native rejection
of truncated histories, absent-event rejection and analysis-package export.

### Local verification, 2026-10-11

- The 15 workflow checks passed at both 100% and 150% display scaling, with no
  error dialogs or unhandled Qt exceptions. Evidence is retained under
  `D:/RASP5_WorkflowLinks_20261011/integration_final` and `integration_final_150`.
- The existing 17 tree-linked DTT checks passed again, including real R
  cancellation, saved-estimate reuse, moved-project reload and SVG/PDF export.
  Evidence: `D:/RASP5_WorkflowLinks_20261011/dtt_final`.
- Actual source-allocation v1 and probability-allocation v2 events were checked
  against their histories for both anagenetic and cladogenetic records.
- Independent review identified three corrected regressions: sorted R rows
  carrying another event, accepting a cached event after history truncation,
  and missing file sizes required by the existing analysis-package exporter.
- No installer was rebuilt; these are local application changes only. The
  retained audit fixtures and test outputs are not application release assets.
