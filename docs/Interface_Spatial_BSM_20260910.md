# Spatial and BSM Interface Follow-up - 2026-09-10

Continuation of `Interface_Colors_Icons_20260910.md`. This pass changes desktop
layout and command icons, not analysis settings, scientific colors or geometry.

## Changes

- Spatial Data Manager separates `Import and Encode` from `Project and Mapping`.
  Import, encoding progress, CSV export and matrix application stay fully visible
  at 960 x 700 instead of being hidden inside the previous short scroll area.
- Map Preview removes redundant boxes above the canvas. The four existing point
  status filters move beside the selection details and also serve as the legend,
  with swatches using the unchanged status colors. No duplicate legend to clip.
- BSM filters stay separate from edge appearance controls. Width scale sits with
  handles, values and area labels. Load/save/export commands occupy the bottom
  row. Map/circle mode-specific controls keep their previous behavior.
- Fit uses the shared Scan icon in both map views; file/reset commands use the
  existing Lucide set. No additional dependency or icon asset collection.
- DEC/S-DEC, BioGeoBEARS/S-BioGeoBEARS, DIVA/S-DIVA and BSM configuration windows
  use consistent primary Run and secondary Cancel/Close icons. Defaults, signals
  and configuration collection methods are unchanged.

## Verification

Artifacts: `D:/Temp1/RASP5_Design_Continuation_20260910`.

- `final1`, `final1.5`, `final2`: native Windows Qt rendering at 100%, 150%, 200%.
  Small/normal sizes, both spatial command pages, map/circle layouts and config
  footers checked. Screenshots inspected with real font rendering.
- Actual Qt import/encode workers process the repository's 1000-record Dore
  occurrence subset and 7-region GeoJSON. Result: 95 taxa, 1 empty range and
  10 unassigned coordinates, matching the existing fixture expectations. QA
  filters, CSV export, map filtering and point selection work.
- A small three-area BSM fixture checks GUI behavior, not sampling accuracy.
  Edited curve coordinates survive width, label, details, fit, resize, export
  and saved-layout round trips. Initial network data/geometry and analysis
  defaults are compared with pre-change source snapshots under `before`.
- `final_style`: main-window, input/configuration, icons and result-tree checks.
  Tree PNG pixels and scientific palette dictionaries are identical with the
  desktop theme enabled or disabled.

Re-run with a fresh D-drive output directory:

```powershell
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_spatial_editor_design_checks.py --workdir D:/Temp1/rasp-spatial-design-check --scale 1.5
```

`--before` optionally supplies the six pre-change dialog files for comparisons.
Tests use native Qt with `WA_DontShowOnScreen`; they do not take desktop focus.
They are not a substitute for OS mouse testing or moving a live window between
monitors with different DPI settings. No analysis engine was rerun in this pass,
and no release executable was rebuilt. Restart the source application to view
the changes.
