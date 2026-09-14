# GUI crash investigation, 2026-09-12

## Scope

Follow-up to the fresh BioGeoBEARS/BSM result-window crash fixed on September 11.
This pass checked window and worker lifetimes, failure callbacks, project/log
write failures, repeated viewing, project switching, and real analysis workflows.
It did not change scientific engines, models, numerical defaults or data formats.

All input copies, temporary projects, native screenshots and exported figures are
under `D:/RASP5_Crash_Audit_20260912/`. The original Anolis project was not edited.
Production changes are confined to `gui/main_window.py` and
`gui/dialogs/region_geojson_builder_dialog.py`.

## Confirmed findings and fixes

| ID | Severity | Reproduction and observed failure | Fix |
| --- | --- | --- | --- |
| C01 | P0 | Start a region GeoJSON build, close the dialog, let the thread finish while its cancellation question is open, then choose Yes. The finished callback clears `self.worker`; `reject()` then calls `None.cancel()`. | Retain the local worker reference across the modal question. |
| C02 | P1 | Close the main window while an analysis worker is active. The close event was accepted, allowing the application to exit before the task finishes. | Reuse the existing analysis-busy check and refuse closing while computation or result loading is active. Closing after completion still works. |
| C03 | P0 | Make the temporary project's manifest read-only, then close the main window. The unhandled `PermissionError` escapes `closeEvent()`. | Show the save error and keep the window and in-memory project open. Restoring permission permits a successful retry. |
| C04 | P0 | Make the manifest read-only before a worker's real Qt `finished` signal. Final project saving throws before the worker reference and busy state are cleared. | Report the write error while still releasing the worker and restoring UI actions. |
| C05 | P0 | Deliver an analysis failure signal while the manifest is read-only. Recording the failure throws another `PermissionError` from the error handler itself. | Use a narrow GUI helper for failure-record I/O errors. Keep the original task error visible and allow pending state to be cleared. |
| C06 | P0 | Make `rasp.log` read-only, then deliver a GUI log callback. Appending the line throws before the on-screen log updates. | Keep the on-screen text, show an explicit write warning, and report incomplete disk logging when the worker ends. Subsequent writes can resume when permission is restored. |

C02 is a confirmed premature-exit risk, **not a claimed reproduced native crash**:
the test deliberately waited for its controlled thread to finish during cleanup.
The other five cases reproduced unhandled Qt callback exceptions. Before-fix
subprocesses failed and saved their tracebacks; after-fix processes exited normally.

These are targeted I/O and lifetime changes, not a global exception suppressor.
Only `OSError` is handled in the new file-writing boundaries. Programming errors
are not silently ignored, and failed analyses are not marked successful.

If writing fails, **File > Save Project retries the project manifest only**.
It does not regenerate missing run-specific files or recover lost log lines.
The error messages now state this limitation and point to **View > Application
Log** for the in-memory text, rather than the analysis page's disk-backed log.

## Executable evidence

The new `tools/run_gui_crash_audit_checks.py` runs each case in a separate process.
It uses the actual Windows Qt platform, real widgets, the Qt event loop, QTest
keyboard events and real QThreads. Windows are rendered without stealing desktop
focus. The cancellation question is a real modal dialog; most other warning boxes
are intercepted by the test so assertions can inspect whether they were shown.
The additional `error-modal` case retains the real failure dialogs and allows the
thread's finished signal to run while the original error dialog is still open.

Controlled workers reproduce timing and failure handling; they are not presented
as real engine computations. A test-only exception hook writes a traceback before
ending the failing process. No such hook was added to the application.

| Check | Coverage / evidence |
| --- | --- |
| New crash cases | `before/{region-race,save-failure,finish-save,error-save,log-save}/report.json` contain the reproduced exceptions; `before/main-close/report.json` records the accepted-close defect. |
| Final lifecycle regression | `final/<case>/report.json`: main-close, save-failure, finish-save, error-save, log-save, region-race, spatial-race, dialogs, tree, project. |
| Final refinements | `final_refinement/{error-save,log-save,error-modal}/report.json`: exact Application Log entry point, one write warning, and real nested error dialogs with Qt mouse clicks; normal exit. Modal screenshots are alongside the report. |
| Worker close guards | BGB, BSM, DEC, BayArea, trait and project-file workers; normal close after completion. |
| Failure-record handling | Actual Qt failure signals with read-only manifests for BGB, BSM, DEC, DIVA, BayArea and BBM. Project reopen after restoring permission retains failed status and the original message. |
| Spatial cancellation timing | Occurrence import, area import and encoding finishing while confirmation is open. Existing local-worker handling passed; no change to Spatial Data Manager was needed. |
| Dialog lifecycle | 15 dialog types, three cycles each: tabs, resize, maximize/restore, Escape, reopen and deferred deletion. |
| Tree lifecycle | 12 small-tree cycles: layout editor, pies, annotation toggles, legend, refresh, disposal and garbage collection. |
| Project switching | Real saved range, discrete-trait and continuous-trait results, switching to an empty project and back, three cycles. |
| Real analysis flow | `analysis_flow/`: two real DEC runs, invalid/cancelled/repeated input actions, parameter navigation, input ownership, tree-set and trait imports, and 1534-tip input navigation. |
| Fresh BGB result | `fresh_results_final/`: a real new Anolis BGB-DEC calculation, previous view present, ten same-process result activations with forced garbage collection; normal exit. |
| Fresh BSM result | `fresh_results_final/`: a real new 100-map BSM calculation, ten same-process result activations with forced garbage collection; normal exit. |
| Spatial and network workflow | `spatial_network/report.json`: real occurrence/area import and encoding, map/circle switching, edits preserved through style changes, layout save/load and exports. |
| Large-tree annotation/export | `large_tree_final/large/report.json`: 1534-tip rectangular and circular display, grouped and individual text editing, undo/redo, persistence, and PNG/SVG/PDF exports; normal exit. |

Example focused check (using the application's Python environment):

```powershell
$env:PYTHONPATH = ''
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_gui_crash_audit_checks.py --workdir D:/RASP5_Crash_Audit_20260912/recheck --case region-race
```

The `project` case additionally needs `--project` pointing to the Anolis project;
it makes its own copy before testing.

A fresh independent review found no defects in the scoped production diff. Its
identified modal-reentrancy coverage gap was subsequently tested by `error-modal`.

## Limits

- This is not a guarantee that every crash has been eliminated.
- Long-running BayArea/BBM chains were not rerun here. Their GUI failure handlers
  were exercised with controlled worker signals, separately from the real DEC,
  BGB and BSM computations.
- The 1534-tip test exercises visualization with display fixtures, not a new
  full-size scientific reconstruction.
- Read-only files test actual Windows write failures. Disk-full, disappearing
  network drives, forced engine termination, GPU/driver failures and sustained
  memory exhaustion were not exhaustively simulated.
- Some nonfatal ETE scene-removal warnings still appear during repeated drawing.
  The tested processes exit successfully; a warning alone is not classified as
  a crash.
- The known Computer Use capture fault is not a RASP5 defect and was not revisited.

No commit, push or release was performed as part of this investigation.
