# RASP5 Application Identity

The approved mark (2026-11-16) is a white R on a charcoal tile with a binary,
gradient-colored trait reconstruction motif. `rasp5-source.png` is the isolated
master asset. The transparent pixels outside the tile are intentional.

Run `python tools/build_brand_icon.py` with Pillow installed to encode
`rasp5.ico` at 16, 20, 24, 32, 40, 48, 64, 128 and 256 pixels. This does not
redraw the artwork. `manifest.json` records the source and output fingerprints.

Qt loads the ICO through `gui.icons.application_icon()`. The Windows installer
configuration references the same file for shortcuts and installation identity;
changing these sources does not update an already installed application.

Toolbar icons remain vector Lucide geometry. Their duotone presentation is
defined in `gui/icons.py`, with additional official paths in
`gui/_operation_icon_data.py`. The upstream license is retained in
`gui/_lucide_data.py`. White-on-primary and disabled states remain monochrome.

## Verification (2026-11-16)

- `tools/run_brand_icon_checks.py`: passed all 39 vector icons across five
  sizes, four modes and both toggle states, plus nine application ICO frames.
- `tools/run_interface_style_checks.py`: passed at 100% and 150% Windows
  scaling, including actual text rendering, dialogs, task controls, result
  toolbars and unchanged scientific tree-export pixels.
- Evidence is saved outside the application in the local branding test directory.
- The broader release-source check compiled the source but stopped on existing
  local absolute paths in tutorial data documentation. No installer was built;
  this is a separate release-preparation issue, not an icon-rendering failure.
