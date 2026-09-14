# Rectangular tree support display (2026-09-08)

## Cause and change

The circular annotation implementation also applied its branch-fit rule to
rectangular trees. It shrank numbers using the local node marker's height and
omitted numbers when the incoming branch had no space between endpoint glyphs.
An enabled support label could therefore be invisible or never created.

Actual shown-window baseline: the 19-tip Psychotria input had 17 supplied
supports, 16 created labels and **zero readable labels** at Fit. Adding
synthetic result pies reduced this to four created labels, still none readable.
Explicit short/zero incoming branches lost both supplied support labels.

Rectangular annotations now use a separate placement rule:

- Support below, branch length above the incoming edge, beside the node glyph.
- Short/zero branches do not discard their values or force tiny text.
- Detailed rectangular layouts reserve label spacing independently of toggles.
- Dense overview text uses the actual subtree's vertical space, not the local
  node marker height. Fine labels remain available on zoom and in vector output.
- Visibility toggles retain scene geometry, zoom and pan.

Circular annotations retain their existing geometry and angular spacing rules.
This patch does not change input support, branch lengths, inference, defaults
of scientific models, reconstructed probabilities or file formats.

Missing support remains missing: in particular, the bundled 1534-tip Dore tree
does not supply support labels. The 512-tip supported tree used below is an
explicit synthetic display fixture, not an analysis result.

## Executable verification

Run using the RASP Python/Qt environment, with test artifacts on D:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python tools/run_rectangular_support_checks.py --workdir D:/RASP5_Rectangular_Support_20260908/final
python tools/run_circular_tree_annotation_checks.py --workdir D:/RASP5_Rectangular_Support_20260908/circular_final
```

The rectangular check opens real Qt windows and clicks toolbar buttons. It
checks seven fixtures: ordinary Psychotria, Psychotria with synthetic pies,
short/zero edges, fractional support including explicit 1, missing support and
a named clade, the real 1534-tip tree, and a supported synthetic 512-tip tree.
Large trees are explicitly switched out of their initial automatic circular
mode before testing. Checks include repeated off/on, simultaneous branch
lengths, name toggles, circular/rectangular round trips, input-value preservation,
dense support overlap, and zoom recovery with names off. Small fixtures also
verify rendered PNG pixels and SVG exports. Large rectangular bitmap export is
not part of this regression.

Before/after screenshots and JSON reports are in
`D:/RASP5_Rectangular_Support_20260908/`. Ordinary input and result trees now
create and show all 17 supplied supports at Fit; short/zero branches retain both
supplied values. A compact large-tree overview intentionally does not show all
fine numbers at once.

The circular regression additionally exercises real 19/1534-tip inputs,
synthetic DIVA/DEC/BioGeoBEARS rendering results, continuous-trait gradient
annotations, node picking and PNG/SVG/PDF exports.

Changes apply to the source version. No release executable was rebuilt here.
