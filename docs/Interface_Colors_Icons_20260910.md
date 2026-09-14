# Interface Colors and Icons - 2026-09-10

## Scope

This is desktop presentation work, not a change to reconstruction methods, input
matching, scientific defaults, result schemas, tree layouts or figure palettes.

- Centralized neutral light chrome in `gui/presentation.py`, applied at startup.
- Restrained teal primary commands, pale selection backgrounds, subtle table
  headers, tab selection and dock separators. No decorative dashboard elements.
- Consistent Lucide icons for project types, common file commands, task status,
  analysis inputs and tree navigation. Text remains on domain-specific commands;
  icon-only Fit/Zoom/Reset controls retain tooltips and accessible names.
- Run status keeps its textual value next to the icon. Data-type icon colors are
  not geographic area colors and do not encode ancestral probabilities.
- Matrix column selection is a pale teal UI highlight; cell values are unchanged.
- Tree navigation and figure color/export controls occupy two toolbar rows.
- BayArea's preset/reset/OK/Cancel row spans the window instead of being squeezed
  into the right column. Labels fit at the existing minimum window size; no
  settings or button callbacks change.

## Icon Source

`gui/_lucide_data.py` contains 31 icons from the official `lucide` npm package,
version 1.8.0, available in the bundled development runtime. Paths are unmodified;
stroke width is 1.8 for compact controls. ISC/MIT notices are embedded in the
module. Source: https://github.com/lucide-icons/lucide

`gui/icons.py` uses Qt's SVG renderer and icon engine rather than font glyphs or
fixed-resolution bitmaps. No network requests, JavaScript runtime or new Python
dependency is needed at application runtime. The existing package mapping for
`gui` includes these modules and their notices.

## Verification

All test data and artifacts are in `D:/Temp1/RASP5_Visual_Refresh_20260910`.

- `run_analysis_flow_checks.py`: seven workflow groups, including two real DEC
  analyses, repeated analysis, parameter round trips and 1534-tip inputs.
- `run_interface_style_checks.py`: native Windows Qt render checks at 100%, 150%
  and 200%; icons in normal/disabled/selected states; small and normal windows;
  matrix selections; task states; configuration forms; result toolbar.
- Font pixels are checked because Windows Qt's offscreen platform produced blank
  text. Visual evidence uses the Windows platform with `WA_DontShowOnScreen`, not
  those unusable offscreen captures. The test does not steal desktop focus.
- Exported tree PNG pixels and scientific palette dictionaries are identical
  with the desktop theme on and off.
- The harness processes deferred widget destruction in a Qt event loop before
  exiting. Final native render runs return zero.

Example (use a fresh output directory and an existing test project containing a
completed DEC analysis):

```powershell
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_interface_style_checks.py --workdir D:/Temp1/rasp-style-check --project D:/Temp1/dec-test/project --scale 1.5
```

These are automated GUI render/regression checks, not a completed OS mouse or
Explorer drag-and-drop audit. Existing running processes do not hot-reload the
style. Restart the source application to see it. No release executable was rebuilt.
