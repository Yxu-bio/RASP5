"""Check opaque result symbols, selection, rendering and vector exports."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    work = parser.parse_args().workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QColor, QImage, QPainter, QPen
    from ete3 import Tree
    from infrastructure.tree.composite_range_pie_face import (
        _ProbabilityPieItem, _CompositeRangePieItem, _ClassicRangeRingItem)
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.dec.dec_output_parser import DECOutputParser
    from visualization.renderers.dec_result_renderer import DECResultRenderer

    checks = []

    def paint(item, branch):
        image = QImage(64, 64, QImage.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        painter.translate(8, 8)
        if branch:
            painter.setPen(QPen(QColor("#000000"), 3))
            painter.drawLine(-8, 24, 56, 24)
        item.paint(painter, None, None)
        painter.end()
        return image

    for name, factory in (
        ("ordinary", lambda selected: _ProbabilityPieItem([60, 40], 48, 48, ["#e41a1c", "#377eb8"], selected)),
        ("composite", lambda selected: _CompositeRangePieItem(
            [60, 40], 48, 48, [["#e41a1c", "#377eb8"], ["#4daf4a"]], "#666666", selected=selected)),
        ("ring", lambda selected: _ClassicRangeRingItem(
            [60, 40], 48, 48, [["#e41a1c"], ["#377eb8"]], "7", "#666666", selected)),
    ):
        plain = paint(factory(False), False)
        branch = paint(factory(False), True)
        selected = paint(factory(True), True)
        assert factory(False).boundingRect() == factory(True).boundingRect()
        for y in range(64):
            for x in range(64):
                radius_sq = (x + 0.5 - 32) ** 2 + (y + 0.5 - 32) ** 2
                if radius_sq < 20 ** 2:
                    assert plain.pixel(x, y) == branch.pixel(x, y), (name, x, y, "branch visible")
                    assert branch.pixel(x, y) == selected.pixel(x, y), (name, x, y, "selection recolors")
        assert any(branch.pixel(x, y) != selected.pixel(x, y)
                   for y in range(64) for x in range(64)), "Missing selection outline"
        assert branch.save(str(work / (name + ".png")))
        assert selected.save(str(work / (name + "-selected.png")))
    checks.append("Ordinary/composite/ring interiors hide branches; selection changes only the outline")

    # Partial sectors must not expose a branch through their unfilled remainder.
    partial = _ProbabilityPieItem([60], 48, 48, ["#e41a1c"])
    a, b = paint(partial, False), paint(partial, True)
    assert all(a.pixel(x, 32) == b.pixel(x, 32) for x in range(14, 50))
    checks.append("Incomplete sector totals retain an opaque unfilled background, without renormalization")

    tree = Tree(TreeReader().read_tree(str(root / "data/benchmarks/psychotria/Psychotria.tree")), format=1)
    fixture = root / "data/benchmarks/psychotria/dec_results_fixture.json"
    result = DECOutputParser().parse(reference_tree=tree, area_names=["A", "B", "C", "D"],
                                    results_json_path=fixture, nodes_tree_path=fixture)
    original = deepcopy({key: vars(value) for key, value in result.node_results.items()})
    geometry = [(n.name, n.dist, n.support) for n in tree.traverse()]
    renderer = DECResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(result)
    adapter = renderer.adapter
    root_key = "|".join(sorted(tree.get_leaf_names()))
    for mode in ("r", "c"):
        adapter.set_tree_mode(mode)
        for colors in ("independent", "composition", "biogeobears"):
            renderer.set_range_color_mode(colors)
            for symbol in ("pie", "ring"):
                adapter.set_node_symbol_mode(symbol)
                for selected in (False, True):
                    adapter._selected_clade_key = root_key if selected else ""
                    view = renderer.build_view()
                    items = [item for item in view.scene().items()
                             if isinstance(item, (_ProbabilityPieItem, _CompositeRangePieItem))]
                    assert len(items) == len(result.node_results), (mode, colors, symbol, len(items))
                    assert all(item.effectiveOpacity() == 1.0 for item in items)
                    assert sum(bool(item.selected) for item in items) == int(selected)
                    view.close()
                stem = work / (mode + "-" + colors + "-" + symbol)
                for extension in ("png", "svg", "pdf"):
                    path = str(stem) + "." + extension
                    getattr(renderer, "export_tree_" + extension)(path)
                    assert Path(path).stat().st_size > 100
                svg = ET.parse(str(stem) + ".svg")
                for element in svg.iter():
                    assert float(element.attrib.get("opacity", "1")) == 1.0
                    assert float(element.attrib.get("fill-opacity", "1")) == 1.0
    assert original == {key: vars(value) for key, value in result.node_results.items()}
    assert geometry == [(n.name, n.dist, n.support) for n in tree.traverse()]
    checks.append("24 tree scenes: both layouts, three color modes, pies/rings and selected/unselected")
    checks.append("36 PNG/SVG/PDF exports; SVG opacity is 1; input probabilities and tree unchanged")
    (work / "report.json").write_text(json.dumps({"status": "passed", "checks": checks}, indent=2), encoding="utf-8")
    for check in checks:
        print("PASS: " + check, flush=True)
    app.quit()


if __name__ == "__main__":
    main()
