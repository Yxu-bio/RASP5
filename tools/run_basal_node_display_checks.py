"""Regression checks for overlapping basal result symbols, with evidence on D:."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from ete3 import Tree
    from domain.models.biogeobears_result import BioGeoBEARSNodeResult, BioGeoBEARSResult
    from domain.services.range_state_color_mapper import RangeStateColorMapper
    from gui.dialogs.result_view_window import ResultViewWindow
    from infrastructure.tree.tree_reader import TreeReader
    from visualization.renderers.diva_result_renderer import DivaResultRenderer

    tree = Tree(TreeReader().read_tree(str(
        root / "data/benchmarks/psychotria/Psychotria.tree")), format=1)
    original_tree = [(n.name, n.dist, n.support, tuple(c.name for c in n.children))
                     for n in tree.traverse()]
    result = BioGeoBEARSResult(reference_tree=tree, model_name="BioGeoBEARS-DEC")
    clade = lambda n: "|".join(sorted(n.get_leaf_names()))
    for index, node in enumerate(n for n in tree.traverse() if not n.is_leaf()):
        key = clade(node)
        result.node_results[key] = BioGeoBEARSNodeResult(
            node_key=key, display_node_id=str(index),
            states=["A", "B"], state_supports={"A": 60.0, "B": 40.0},
            pie_labels=["A", "B"], pie_percents=[60.0, 40.0])
    RangeStateColorMapper.apply_to_result(result, area_order=["A", "B"])
    original_probabilities = deepcopy({k: vars(n) for k, n in result.node_results.items()})
    renderer = DivaResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(result)
    window = ResultViewWindow()
    window.set_renderer(renderer)
    window.set_project_source("basal-regression")
    window.set_result(result)
    window.resize(1280, 880)
    window.show()
    window.splitter.setSizes([850, 430])
    QTest.qWait(120)
    adapter = renderer.adapter
    checks = []
    overlap_seen = False
    for circular in (False, True):
        if window.circular_tree_action.isChecked() != circular:
            window.circular_tree_action.trigger()
        for symbol in ("pie", "ring"):
            window.node_symbol_combo.setCurrentIndex(window.node_symbol_combo.findData(symbol))
            QTest.qWait(120)
            for node in [tree] + [n for n in tree.children if not n.is_leaf()]:
                key = clade(node)
                window._set_selected_clade(key, toggle=False)
                QTest.qWait(120)
                faces = {k: item for item, k in adapter.layout_root()._rasp_layout_pies}
                face = faces[key]
                floating = [item for item in faces.values() if hasattr(item, "w")]
                assert face.zValue() == max(item.zValue() for item in floating)
                view = window.tree_panel.tree_widget
                view.centerOn(face)
                QTest.qWait(80)
                point = view.mapFromScene(face.mapToScene(face.boundingRect().center()))
                assert adapter.node_at_view_position(view, point) is node
                if circular and node is tree:
                    overlap_seen |= any(
                        face.sceneBoundingRect().intersects(other.sceneBoundingRect())
                        for k, other in faces.items() if k != key)
                QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=point)
                QTest.qWait(120)
                assert window.current_selected_clade_key == ""
                faces = {k: item for item, k in adapter.layout_root()._rasp_layout_pies}
                face = faces[key]
                view = window.tree_panel.tree_widget
                view.centerOn(face)
                QTest.qWait(80)
                point = view.mapFromScene(face.mapToScene(face.boundingRect().center()))
                QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=point)
                QTest.qWait(120)
                assert window.current_selected_clade_key == key
            window._set_selected_clade(clade(tree), toggle=False)
            QTest.qWait(120)
            window.tree_panel.fit_to_view()
            filename = ("c" if circular else "r") + "_" + symbol + ".png"
            assert window.grab().save(str(work / filename))
            checks.append(filename + ": root and basal child click, deselect and front stacking")
    assert overlap_seen, "Fixture did not exercise overlapping basal symbols"
    # A manually moved visible label still takes precedence over symbols below it.
    face = dict((key, item) for item, key in adapter.layout_root()._rasp_layout_pies)[clade(tree)]
    label = next(item for item in adapter.layout_root()._rasp_layout_labels
                 if item._rasp_label_kind == "names" and item.node.is_leaf())
    original_position, original_z = label.pos(), label.zValue()
    parent = label.parentItem()
    center = face.mapToScene(face.boundingRect().center())
    delta = parent.mapFromScene(center) - parent.mapFromItem(label, label.boundingRect().center())
    label.setPos(label.pos() + delta)
    label.setZValue(10000)
    view = window.tree_panel.tree_widget
    view.centerOn(label)
    QTest.qWait(80)
    position = view.mapFromScene(label.mapToScene(label.boundingRect().center()))
    assert view.itemAt(position) is label
    assert adapter.node_at_view_position(view, position) is label.node
    label.setPos(original_position)
    label.setZValue(original_z)
    checks.append("Visible moved tip label retains click priority over a root symbol")
    for extension in ("svg", "png", "pdf"):
        target = work / ("basal." + extension)
        getattr(renderer, "export_tree_" + extension)(str(target))
        assert target.stat().st_size > 100
    assert original_tree == [(n.name, n.dist, n.support, tuple(c.name for c in n.children))
                             for n in tree.traverse()]
    assert original_probabilities == {k: vars(n) for k, n in result.node_results.items()}
    checks.append("SVG/PNG/PDF export; tree geometry and ancestral probabilities unchanged")
    (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")
    for check in checks:
        print("PASS: " + check, flush=True)
    window.close()
    app.quit()


if __name__ == "__main__":
    main()
