# Fresh-result activation and tree legends

## Reproduced crash

The reported workflow was a **new calculation in the same application process**,
followed by a double-click on the completed analysis. Opening a saved result
after restarting RASP5 was not a sufficient test.

On copies of the 36-taxon Anolis project, native Qt mouse events reproduced both:

- BioGeoBEARS-DEC: New Analysis, real configuration dialogs, real engine run,
  then repeated result activation. The third activation aborted.
- BSM: real 100-map calculation, then the first result activation aborted.

Both exposed the same unhandled Qt callback:
`TreeLayoutEditor.eventFilter: AttributeError: ... has no attribute 'view'`.
An earlier tree window had been closed and discarded, but `close()` only hides
the window. Its Python/Qt callback cycles survived until garbage collection;
Qt dispatched events while the wrapper attributes were being cleared. Windows
also recorded Qt5Core.dll failures for the user's two original crashes.

The fix explicitly calls `deleteLater()` on discarded result windows, so Qt
disposes them in its event loop. All five discard paths use the same helper:
deleting the active tree/result, switching projects, changing reconstruction
selection, and clearing an unavailable result. A normal user Close still keeps
the reusable window and its layout. No catch-all exception handler, delay, or
scientific calculation change was added.

## Legend button

The result tree toolbar now has **Legend**. It opens a reusable, non-modal
preview with **Export Legend PNG** and **Tree + Legend PNG**. It follows the
current independent, composition, or BioGeoBEARS-mix colors; continuous traits
use the existing numeric color scale. It is a global legend, not the selected
node's probabilities. Plain trees without state colors do not invent a legend.
The default Export PNG remains tree-only.

Legend generation does not rebuild the tree or change its viewport, labels,
pie sizes, selection, probabilities, or branch geometry. File writing is atomic
and cancelled/failed exports leave the dialog usable.

## Verification

- `tools/run_result_open_crash_checks.py`: real New Analysis/Generate BSM
  dialogs and engines on a project copy, immediate same-process double-clicks,
  prior tree window, repeated opening/closing and optional garbage collection.
- After the fix: fresh BGB-DEC and fresh 100-map BSM each passed 10 activations
  with forced garbage collection and normal process exit.
- `tools/run_tree_legend_checks.py`: small and 1534-tip real trees with synthetic
  display states, three palettes, live updates, global versus selected-node
  legend, layout/viewport preservation, repeated open/close, PNG pixel checks,
  cancelled/failed export and continuous scale. Large-tree combined raster
  export is not part of this legend check; small-tree combined export is.
- Existing text-group regression retains its functional assertions. Its cleanup
  now deletes the test-owned window via the Qt event loop, rather than deleting
  every top-level widget (including Qt-owned popups) before entering that loop.
- Independent review found a tip-only state color-edit refresh ordering issue.
  A three-tip regression reproduced it before the fix. Legend refresh now also
  runs after the renderer palette update, covering all three color modes.

Evidence is on D:, not inside the original demonstration project:
`D:/RASP5_Result_Open_20260911/` and `D:/RASP5_Tree_Legend_20260911/`.
The original Anolis project and engine output files were not modified.
