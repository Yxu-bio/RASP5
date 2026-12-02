"""Executable regression for circular annotations, real Qt views and exports.

The 19/1534-tip trees are real fixtures; reconstructed probabilities in this
check are synthetic display fixtures, not new scientific analyses.
"""
import argparse
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--only", choices=("small", "large"))
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = str(runtime)
    os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    sys.path.insert(0, str(ROOT))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QPoint, QPointF, Qt
    from PyQt5.QtTest import QTest
    from ete3 import Tree
    from gui.dialogs.result_view_window import ResultViewWindow
    from infrastructure.tree.tree_annotations import TreeLabel, input_support
    from infrastructure.tree.tree_reader import TreeReader
    from tools import run_large_tree_rendering_checks as old

    report = {"checks": [], "fixtures": "Real trees; synthetic rendering results", "timings": {}}

    def passed(name, detail=None):
        report["checks"].append({"check": name, "detail": detail})
        print("PASS: " + name, flush=True)
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    def labels(view):
        return [item for item in view.scene().items() if isinstance(item, TreeLabel)]

    def click(window, action):
        if action is window.circular_tree_action:
            window.show_tree_settings(window.appearance_layout_page)
            QTest.keyClick(window.tree_shape, Qt.Key_Up if action.isChecked() else Qt.Key_Down)
        else:
            window.show_tree_settings(window.appearance_labels_page)
            button = window.annotation_checks[action]
            assert button.isVisible(), action.text()
            QTest.mouseClick(button, Qt.LeftButton, pos=QPoint(8, button.height() // 2))
        QTest.qWait(25)

    def readable(label, view):
        t = label.deviceTransform(view.viewportTransform())
        return label.isVisible() and label.readable_at(math.hypot(t.m11(), t.m12()))

    def endpoints(adapter):
        return {node: item.content.mapToScene(item.branch_length, item.center)
                for node, item in adapter._scene.n2i.items()}

    def assert_pies(adapter):
        count = 0
        for node, item in adapter._scene.n2i.items():
            face = adapter._scene.n2f[node]["float"]
            if not face.w or not face.h:
                continue
            point = face.mapToScene(QPointF(face.w / 2, face.h / 2))
            endpoint = item.content.mapToScene(item.branch_length, item.center)
            assert math.hypot(point.x() - endpoint.x(), point.y() - endpoint.y()) < 1e-6
            count += 1
        if not adapter._use_overview_profile() or adapter._selected_clade_key:
            assert count
        for leaf in adapter.tree.iter_leaves():
            item = adapter._scene.n2i[leaf]
            marker = item.mapped_items[0]
            if marker is not None:
                assert abs(marker.pos().x() + marker.boundingRect().center().x() - item.branch_length) < 1e-7

    for format_code in (0, 1):
        tree = Tree("((Alpha:0.2,Beta:0.3)95:0.15,(Gamma:0.25,Delta:0.15)72:0.1);", format=format_code)
        original = [(n.name, n.support, n.dist) for n in tree.traverse()]
        assert sorted(input_support(n) for n in tree.traverse() if input_support(n) is not None) == [72, 95]
        assert original == [(n.name, n.support, n.dist) for n in tree.traverse()]
        for value in (0, 1, 0.97, 100):
            t = Tree("((A:1,B:1)%s:1,C:2);" % value, format=format_code)
            assert input_support(t.children[0]) == value
        missing = Tree("((A:1,B:1):1,C:2);", format=format_code)
        assert all(input_support(n) is None for n in missing.traverse())
    named = Tree("((A:1,B:1)N0024:1,C:2);", format=1)
    assert all(input_support(n) is None for n in named.traverse())
    for value in (0, 1, 0.91, 100):
        nhx = Tree("((A:1,B:1):1[&&NHX:support=%s],C:2);" % value, format=1)
        assert input_support(nhx.children[0]) == value
    passed("Supplied support only: 0, 1, fractions, percentages, missing values, named clades, NHX")

    zero = Tree("((A:0,B:0)95:0,C:0);", format=1)
    zero_result = old.build_bgb_result(zero)
    zero_renderer = old.build_discrete_renderer(old.BioGeoBEARSResultRenderer, zero, zero_result)
    zero_window = ResultViewWindow()
    zero_window.set_renderer(zero_renderer)
    zero_window.set_result(zero_result)
    zero_window.resize(1400, 900)
    zero_window.show()
    QTest.qWait(50)
    for action in (zero_window.circular_tree_action, zero_window.show_branch_length_action,
                   zero_window.show_branch_support_action):
        if not action.isChecked():
            click(zero_window, action)
    zero_view = zero_window.tree_panel.tree_widget
    zero_points = endpoints(zero_renderer.adapter)
    assert len({(p.x(), p.y()) for p in zero_points.values()}) == len(list(zero.traverse()))
    assert all(node.dist == 0 for node in zero.traverse())
    assert {label.text() for label in labels(zero_view) if label.kind == "lengths"} == {"0"}
    assert "cladogram" in zero_window.statusBar().currentMessage().lower()
    zero_window.node_info_panel.top_tabs.setCurrentWidget(zero_window.node_info_panel.list_tab)
    assert not zero_window.current_selected_clade_key
    point = zero_points[zero.children[0]]
    QTest.mouseClick(zero_view.viewport(), Qt.LeftButton, pos=zero_view.mapFromScene(point))
    QTest.qWait(50)
    assert zero_window.current_selected_clade_key == "A|B"
    assert zero_window.grab().save(str(work / "zero_lengths_topology.png"))
    zero_renderer.export_tree_svg(str(work / "zero_lengths_topology.svg"))
    from xml.etree import ElementTree
    exported = ElementTree.parse(work / "zero_lengths_topology.svg")
    assert sum(t.text == "0" for t in exported.iter("{http://www.w3.org/2000/svg}text")) == len(zero_points) - 1
    zero_window.close()
    zero_window.deleteLater()
    app.processEvents()
    passed("All-zero branches: cladogram spacing, original zero labels on canvas and export, and node picking")

    sources = {"small": ROOT / "data/benchmarks/psychotria/Psychotria.tree",
               "large": old.LARGE_TREE_PATH}
    trees = {}
    for name, source in sources.items():
        target = work / (name + ".tree")
        shutil.copy2(str(source), str(target))
        trees[name] = Tree(TreeReader().read_tree(str(target)), format=1)

    for name, tree in trees.items():
        if args.only and name != args.only:
            continue
        result = old.build_bgb_result(tree)
        renderer = old.build_discrete_renderer(old.BioGeoBEARSResultRenderer, tree, result)
        window = ResultViewWindow()
        window.resize(1400, 900)
        window.set_renderer(renderer)
        window.set_result(result)
        window.show()
        window.splitter.setSizes([1040, 360])
        QTest.qWait(100)
        if not window.circular_tree_action.isChecked():
            click(window, window.circular_tree_action)
        view = window.tree_panel.tree_widget
        window.tree_panel.fit_to_view()
        QTest.qWait(50)
        before_rect, before_zoom = view.sceneRect(), view.transform()
        before_points = endpoints(renderer.adapter)
        before_scale = renderer.adapter.tree_style._scale
        toggle_times = []
        for _ in range(2):
            for action in (window.show_branch_length_action, window.show_branch_support_action,
                           window.show_leaf_name_action):
                start = time.perf_counter()
                click(window, action)
                toggle_times.append(time.perf_counter() - start)
                assert view is window.tree_panel.tree_widget
                assert before_rect == view.sceneRect()
                assert before_zoom == view.transform()
                assert before_scale == renderer.adapter.tree_style._scale
                assert before_points == endpoints(renderer.adapter)
        report["timings"][name + "_toggle_max_s"] = max(toggle_times)
        passed(name + ": Labels checkboxes keep the scene, branch endpoints, scale and viewport")

        for action in (window.show_leaf_name_action, window.show_branch_length_action,
                       window.show_branch_support_action):
            if not action.isChecked():
                click(window, action)
        assert sum(label.kind == "lengths" for label in labels(view)) >= len(tree) // 2
        expected_support = {"%.3g" % input_support(node) for node in tree.traverse()
                            if input_support(node) is not None}
        shown_support = {label.text() for label in labels(view) if label.kind == "support"}
        assert shown_support <= expected_support
        if name == "small":
            assert shown_support
        assert_pies(renderer.adapter)
        assert window.grab().save(str(work / (name + "_all_labels_fit.png")))
        nodes = renderer.adapter._scene.n2i
        for node, item in nodes.items():
            parent_radius = nodes[node.up].radius if node.up is not None else item.xoff
            assert abs(item.radius - parent_radius - item.branch_length) < 1e-7
        passed(name + ": node pies at branch endpoints; no annotation padding in radial distances")

        if name == "large":
            name_labels = [label for label in labels(view) if label.kind == "names"]
            fit_count = sum(readable(label, view) for label in name_labels)
            assert fit_count == len(name_labels)
            target = name_labels[len(name_labels) // 2]
            view.scale(8, 8)
            view.centerOn(target.sceneBoundingRect().center())
            QTest.qWait(100)
            zoom_count = sum(readable(label, view) for label in name_labels)
            assert zoom_count > 1000
            assert window.grab().save(str(work / "large_zoomed_names.png"))
            passed("Explicitly enabled circular tip labels remain paintable at Fit and on zoom", {"fit": fit_count, "zoom": zoom_count})

        # Actual viewport click on a rendered node, including after label toggles.
        node = next(n for n in tree.traverse() if not n.is_leaf() and not n.is_root())
        point = endpoints(renderer.adapter)[node]
        view.centerOn(point)
        QTest.qWait(25)
        hit = view.itemAt(view.mapFromScene(point))
        print("Node click:", node.name, type(hit).__name__, getattr(getattr(hit, "node", None), "name", None),
              "pixel", view.mapFromScene(point), "expected", node.dist,
              "hit_dist", getattr(renderer.adapter.extract_node_from_item(hit), "dist", None), flush=True)
        assert window.grab().save(str(work / (name + "_node_click.png")))
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=view.mapFromScene(point))
        QTest.qWait(75)
        key = renderer.adapter._build_clade_signature(node)
        assert window.current_selected_clade_key == key
        assert_pies(renderer.adapter)
        passed(name + ": clicking a rendered node still selects the correct clade")

        saved = window.figure_payload()
        window.apply_figure_payload(json.loads(json.dumps(saved)))
        QTest.qWait(100)
        restored = window.figure_payload()
        assert saved["controls"] == restored["controls"]
        assert saved["selected_clade_key"] == restored["selected_clade_key"]
        for old_value, new_value in zip(saved["viewport"]["transform"], restored["viewport"]["transform"]):
            assert abs(old_value - new_value) < 1e-7
        passed(name + ": existing figure payload restores flags, selection and zoom")

        click(window, window.circular_tree_action)
        assert "Rectangular" in window.statusBar().currentMessage()
        click(window, window.circular_tree_action)
        assert "Circular" in window.statusBar().currentMessage()
        assert "Tip names: on" in window.statusBar().currentMessage()
        passed(name + ": layout switch and status agree")
        for kind in ("png", "svg", "pdf"):
            path = work / (name + "_annotated." + kind)
            getattr(renderer, "export_tree_" + kind)(str(path))
            old.validate_export(path, kind)
        svg = (work / (name + "_annotated.svg")).read_text(encoding="utf-8")
        assert str(tree.get_leaves()[0].name) in svg
        passed(name + ": PNG, SVG, PDF exports (vector exports retain fine labels)")
        window.close()
        window.deleteLater()
        app.processEvents()

    # Shared renderer regression, not a fresh run of the analysis engines.
    for name, renderer_class, builder in (
            ("DIVA", old.DivaResultRenderer, old.build_diva_result),
            ("DEC", old.DECResultRenderer, old.build_dec_result),
            ("BioGeoBEARS", old.BioGeoBEARSResultRenderer, old.build_bgb_result)):
        tree = trees["large"].copy(method="deepcopy")
        result = builder(tree)
        renderer = old.build_discrete_renderer(renderer_class, tree, result)
        metrics = old.exercise_renderer(app, name, renderer, result)
        passed(name + ": existing 1534-tip renderer regression", metrics)
    tree = trees["small"].copy(method="deepcopy")
    result = old.build_continuous_result(tree)
    renderer = old.ContinuousTraitResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(result)
    renderer.set_circular_enabled(True)
    renderer.set_show_branch_length(True)
    view = renderer.build_view()
    source_distances = {"|".join(sorted(n.get_leaf_names())): n.dist for n in tree.traverse()}
    number_labels = [label for label in labels(view) if label.kind == "lengths"]
    assert number_labels
    for label in number_labels:
        assert not getattr(label.node, "_rasp_dummy", False)
        key = "|".join(sorted(label.node.get_leaf_names()))
        assert label.text() == "%.3g" % source_distances[key]
    old.dispose_renderer(renderer)
    passed("Continuous-trait gradient uses original branch values, never artificial segment lengths")

    report["status"] = "passed"
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    app.closeAllWindows()
    app.processEvents()
    print("Completed: " + str(work), flush=True)


if __name__ == "__main__":
    main()
