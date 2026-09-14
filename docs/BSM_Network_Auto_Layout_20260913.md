# BSM network initial routing (2026-09-13)

## Change

- Map routing previously reversed both the normal vector and the offset sign for
  reverse-direction edges. This put reciprocal edges on nearly the same curve.
- Initial Map and Circle routes now use a deterministic candidate search:
  separate reciprocal directions, avoid other node bubbles, discourage long
  overlapping sections and crossings, and prefer shorter/gentler curves.
- Node positions, node/edge colors, event counts, widths, and arrow drawing are
  unchanged. Routes start at the source center and arrows stop outside the target.
- Routing uses the full unfiltered network and caches every route. Filtering,
  line-width changes, and ordinary redraws do not reroute existing curves.
- Existing saved/manual layouts take precedence. Reset Auto Layout explicitly
  discards edits and regenerates routes. Save the old layout first to keep both.
- Reset and coordinate-system changes no longer restore stale handle positions
  from graphics that are about to be discarded. Auto -> the same effective mode
  keeps the layout; explicit Circle mode skips expensive geographic bounds scans.

## Verification

Artifacts: D:/RASP5_Network_Auto_Layout_20260913/

Native Qt widgets and event loops were exercised; screenshots are QWidget.grab()
captures, not drawings reconstructed from source.

1. final_checks/report.json: copied Anolis 100-map result, 10 directed edges;
   both modes, actual arrows, unchanged scientific data and node positions,
   deterministic routing, manual drag/width/filter/save/load, Reset, coordinate
   changes with handles visible, empty/missing-coordinate/collinear fixtures.
2. final_checks also includes a **synthetic 42-edge network** on the repository's
   real seven-area geography. It is a visual stress test, NOT a new or recovered
   Dore 1000-map biological result.
3. filter_regression/report.json and final_filter_dpi150/report.json: exact
   thresholds, native slider dragging, queued filters, projection changes,
   960/1280-width windows, 100%/150% scale, export and layout persistence.
4. spatial_regression/report.json: existing spatial import/editor and network
   save/load/drag/width/labels/export checks.
5. Python 3.6 syntax and git diff whitespace checks passed. Independent final
   review reported no findings.

Independent sampled near-line length (scene units within 6 units of another
curve, excluding the first/last 10% of each curve; lower is better):

| Fixture | Before | After | Other-node collisions before / after |
| --- | ---: | ---: | ---: |
| Anolis Map | 1754.01 | 104.13 | 0 / 0 |
| Anolis Circle | 176.12 | 46.65 | 0 / 0 |
| Synthetic 42-edge Map | 11930.38 | 1927.39 | 0 / 0 |
| Synthetic 42-edge Circle | 3381.38 | 2044.64 | 7 / 0 |

These are regression measurements, not a universal aesthetic score.
Actual before/after PNGs are in final_checks/.
On the tested machine routing took about 0.1 s for Anolis and 1.3-1.4 s for the
42-edge fixture. The latter Map window took about 4 s including detailed
geography rendering; that is not the routing time alone.

## Scope

This is a visual-layout heuristic, not a scientific-analysis change or a
crossing-free guarantee. Dense networks still have crossings, and extreme
line-width settings or crowded labels can still need manual refinement.
No new dependencies: NumPy is already in environment-windows-py36.yml.

Reproduce:

```powershell
$env:PYTHONPATH=''
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_network_auto_layout_checks.py --workdir D:/RASP5_Network_Auto_Layout_20260913/recheck --before D:/RASP5_Network_Auto_Layout_20260913/baseline/bsm_network_map_editor_dialog.py --project D:/RASP5_Demo_Anolis_20260910/Anolis_Island_Radiation
```
