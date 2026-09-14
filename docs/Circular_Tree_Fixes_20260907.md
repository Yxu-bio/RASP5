# Circular tree display fixes (2026-09-07)

Scope: the circular-tree audit C01-C07. This changes presentation and mouse
hit-testing, not inference algorithms, model defaults, reconstruction
probabilities, branch lengths or project file formats.

## Changes

| Audit issue | Resolution |
| --- | --- |
| C01: default support=1 shown instead of input values | Read supplied numeric internal labels/support; suppress missing support. Newick parsing records display provenance without changing ETE names/support. Values are not converted between percentages and fractions. |
| C02: label toggles enlarge/shrink the tree | Circular branch geometry is independent of annotations. Tip names, lengths and support toggle in the existing scene without resetting zoom or pan. |
| C03: small tree squeezed inside long labels | Allocate a stable radius to branches; labels are outside tip markers and node pies are centered on branch endpoints. |
| C04: large names form a black ring | Fit text to each tip's angular space and reveal fine text as the user zooms. Keep enabled fine text in SVG/PDF. |
| C05: numbers through node pies | Place lengths/support on opposite sides of the incoming branch, reserving space for the endpoint glyphs. Values on branches with no free segment remain available in tooltips. |
| C06: rebuild on every label toggle | Update visibility in place. Switching layout or detail profile still rebuilds the tree. |
| C07: stale layout/name status | Derive status from actual controls, including restored figures. |

Actual click regression also exposed an existing circular-arc hit-test issue:
Qt included the invisible area between an arc and its chord. RASP arcs now
accept hits on their stroke only. Unpainted fine labels do not intercept clicks.

Independent review found an all-zero-length edge case. Such circular trees
now use explicitly labeled topology spacing to keep nodes selectable. Input
distances, numerical labels and analysis results remain zero/unchanged. The
notice is included in exports as well as the window.

Continuous-trait display edges can contain artificial gradient segments.
Annotations show each original branch once, using its original total length.

## Display Conventions

- Numeric internal Newick labels are treated as supplied support labels;
  named clades such as `N0024` are not. Newick itself does not distinguish a
  numeric node name from a numeric support label.
- Missing support is not inferred from ETE's implicit default of `1`.
  Explicit `0` and `1`, fractions, and percentages are retained.
- Fit is an overview, not a promise to make 1534 names readable in one window.
  Zoom reveals finer labels. Branch tooltips retain unrounded input values.
- Bitmap exports use the same readability rule as the screen. Vector exports
  retain enabled fine text for inspection at larger magnification.
- Labels cannot fit between overlapping endpoint glyphs on a zero/very short
  branch; its value is available by hovering the branch instead.

## Verification

Run with the application Python/Qt environment:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python tools/run_circular_tree_annotation_checks.py --workdir D:/RASP5_Circular_Tree_20260907/regression
```

The executable check uses actual shown Qt windows and toolbar/mouse events.
It checks support provenance, unchanged geometry and viewport across toggles,
pie/tip anchoring, exact radial branch distances, zoom readability, actual node
selection, existing figure payload round trips, status, and PNG/SVG/PDF exports.
It also runs the existing 1534-tip DIVA/DEC/BioGeoBEARS renderer checks and a
continuous-trait gradient annotation check. These reconstructed result fixtures
are synthetic and used only to verify rendering.

Separate shown-window evidence uses the existing real Psychotria DEC result,
the 19-tip input, the real 1534-tip Dore input, and an explicit 95/72 support
fixture. Data copies, screenshots and generated exports are under
`D:/RASP5_Circular_Tree_20260907/`, not inside the source repository.

Observed 1534-tip toolbar-toggle times in the first before/after GUI capture:
approximately 1.4-3.7 s before, 0.25-0.43 s after. These are local observations,
not performance guarantees. Layout switching still takes several seconds.

Previously saved figures remain readable using the existing format. Their
control state and viewport are restored, but old geometry-dependent framing
may need one Fit after this rendering correction. Newly saved figures round
trip against the corrected geometry.
