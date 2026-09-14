# BSM network filter slider

New BSM Network Map Editor windows now start at a mean-event threshold of **0**.
The existing numeric input is linked to a horizontal slider in both map and
circle layouts. Its upper bound follows the selected event types' maximum edge
weight, with room to hide every edge. A larger manually entered threshold is
also supported.

The label beside the slider reports visible edges, total eligible edges and
filtered-out edges. Totals refer to the selected event types. In circle mode,
the existing percentile filter also contributes to the filtered-out count.
An event selection with no dispersal edges is distinguished from existing edges
hidden by a high threshold.
Map edges that pass the filters but lack endpoint coordinates are counted
separately as unmapped, not as visible or filtered out.

The metric is unchanged: event count in one direction divided by the number of
BSM histories. It is neither a probability nor a significance threshold.
Scientific event tables, model parameters and calculation defaults are unchanged.

## Interaction

- Dragging updates the numeric threshold and visible edges. Refreshes are
  coalesced at 45 ms; releasing the slider applies the final value immediately.
- Filtering reuses aggregated edges and updates only edge graphics. It does not
  reload BSM events, redraw spatial polygons, move nodes, or reset the viewport.
- Hidden edges retain manually edited curves and labels. Circle-node positions
  use the unfiltered network so removing weak edges does not rearrange nodes.
- Save Layout and image export apply any pending filter update first.
- Existing layout JSON files keep their explicitly saved thresholds, including
  the old value of 5. No layout format/version change was needed.

A related defect was reproduced: Enter in the threshold field activated Qt's
implicit default **Reset Auto Layout** button. Command buttons in this dialog
no longer act as implicit defaults; Enter commits the field without resetting
curves, exporting, opening a file dialog, or closing the editor.

## Checks

`tools/run_network_filter_checks.py` uses native Windows Qt controls and actual
mouse events on a slider handle, with a copy of the real 100-map Anolis result.
It tests both layout modes, numeric entry, visible counts, empty event selection,
curve retention, fixed node positions and viewport, rapid filtering, immediate
save/export, saved-layout reload, and closing with a pending timer.
It also covers immediate mode/projection changes while filtering is queued, and
partial/missing spatial coordinates. The independent final review identified
these boundary cases; both received focused fixes and executable checks.

Anolis has 10 directed edges. Mean thresholds of 0, 0.1, 0.5 and 5 display 10, 8,
2 and 0 edges respectively. The 50th-percentile circle filter keeps 6 edges
because two weights tie at the median; ties are not arbitrarily removed.

The native suite passed at 100% and 150% scaling, with 960- and 1280-pixel logical
window widths. Screenshots at each size use the existing Fit view command.
The existing `run_spatial_editor_design_checks.py` regression also passed,
covering real spatial import/encoding, network layout persistence and exports.

Artifacts and before-change code:
`D:/RASP5_Network_Filter_20260912/`

Example:

```powershell
$env:PYTHONPATH = ''
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_network_filter_checks.py --workdir D:/RASP5_Network_Filter_20260912/recheck --project D:/RASP5_Demo_Anolis_20260910/Anolis_Island_Radiation
```
