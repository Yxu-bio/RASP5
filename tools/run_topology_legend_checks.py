"""Native GUI, saved-figure and vector export checks for topology and canvas legends."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--scale", default="1")
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, Qt
    from PyQt5.QtGui import QColor, QImage, QMouseEvent, QPainter
    from PyQt5.QtWidgets import QApplication, QWidget
    from PyQt5.QtTest import QSignalSpy, QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = boot.build_qt_application()
    sys.excepthook = sys.__excepthook__
    app.setQuitOnLastWindowClosed(False)

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from ete3 import Tree
    from ete3.treeview import drawer
    from gui.dialogs.result_view_window import ResultViewWindow
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    from tools.run_large_tree_rendering_checks import build_diva_result, build_continuous_result, validate_export

    checks = []
    def passed(message):
        print("PASS: " + message, flush=True)
        checks.append(message)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def make_window(continuous=False, newick="((Alpha:0.9,Beta:2.4)95:0.4,(Gamma:3.1,Delta:0.7)72:0.6);"):
        tree = Tree(newick, format=1)
        result = build_continuous_result(tree) if continuous else build_diva_result(tree)
        renderer = ContinuousTraitResultRenderer() if continuous else DivaResultRenderer()
        renderer.set_tree(tree)
        renderer.set_result(result)
        window = ResultViewWindow()
        window.set_renderer(renderer)
        window.set_project_source("topology-legend-source")
        window.set_result(result)
        window.resize(1280, 820)
        window.show()
        QTest.qWait(80)
        return window, renderer, result, tree

    def widths(adapter):
        return [item.branch_length for node, item in adapter._scene.n2i.items() if node.up is not None]

    def legend(adapter):
        return adapter.layout_root()._rasp_canvas_legend_item

    def drag(window, delta, cancel=False):
        adapter = window.renderer.adapter
        item = legend(adapter)
        view = window.tree_panel.tree_widget
        view.centerOn(item)
        QTest.qWait(20)
        start = view.mapFromScene(item.mapToScene(item.boundingRect().center()))
        before = QPointF(item.pos())
        state = adapter.tree_layout()
        spy = QSignalSpy(window.tree_panel.node_clicked)
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        assert window.layout_editor.legend_drag is not None, [(type(i).__name__, i.zValue()) for i in view.items(start)]
        event = QMouseEvent(QEvent.MouseMove, QPointF(start + delta), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        app.sendEvent(view.viewport(), event)
        assert item.pos() != before
        if cancel:
            QTest.keyClick(view, Qt.Key_Escape)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + delta)
        assert not spy
        if cancel:
            assert item.pos() == before and adapter.tree_layout() == state
        else:
            after = adapter.tree_layout()
            assert after != state
            window.layout_editor.undo_stack.undo()
            assert adapter.tree_layout() == state
            window.layout_editor.undo_stack.redo()
            assert adapter.tree_layout() == after
        return item.pos()

    window, renderer, result, tree = make_window()
    adapter = renderer.adapter
    view = window.tree_panel.tree_widget
    view.scale(4, 4)
    view.centerOn(view.sceneRect().center())
    bars = (view.horizontalScrollBar(), view.verticalScrollBar())
    start = next(QPoint(x, y) for y in range(24, view.viewport().height()-30, 12)
                 for x in range(24, view.viewport().width()-30, 12)
                 if adapter.node_at_view_position(view, QPoint(x, y)) is None)
    origin = [bar.value() for bar in bars]
    delta = QPoint(*(min(20, value - bar.minimum()) for value, bar in zip(origin, bars)))
    assert delta.x() > 0 and delta.y() > 0
    spy = QSignalSpy(window.tree_panel.node_clicked)
    with patch.object(view.scene(), 'draw', side_effect=AssertionError('Pan redrew the tree')):
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        app.sendEvent(view.viewport(), QMouseEvent(QEvent.MouseMove, QPointF(start + delta),
                      Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + delta)
    assert not spy and [bar.value() for bar in bars] == [origin[0]-delta.x(), origin[1]-delta.y()]
    blank = start + delta
    QTest.mouseDClick(view.viewport(), Qt.LeftButton, pos=blank)
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=blank)
    current = [bar.value() for bar in bars]
    QTest.mousePress(view.viewport(), Qt.LeftButton, pos=blank)
    app.sendEvent(view.viewport(), QMouseEvent(QEvent.MouseMove, QPointF(blank + delta),
                  Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    assert window.tree_panel._pan_start is None and not spy and [bar.value() for bar in bars] == current
    window.tree_panel.fit_to_view()
    passed("Blank canvas drags pan both axes without picking nodes or rendering the tree again")
    original = [(n.name, n.dist, n.support) for n in tree.traverse()]
    probabilities = {k: deepcopy(n.pie_percents) for k, n in result.node_results.items()}
    window.show_tree_settings(window.appearance_legend_page)
    window.legend_button.click()
    assert legend(adapter).isVisible()
    window.legend_font_size.setValue(16)
    window.legend_columns.setValue(2)
    assert legend(adapter).font.pixelSize() == 16
    item = legend(adapter)
    swatches = QImage(int(item.boundingRect().width()) + 1, int(item.boundingRect().height()) + 1, QImage.Format_ARGB32)
    swatches.fill(Qt.white)
    painter = QPainter(swatches)
    painter.setBrush(QColor("#808080"))
    item.paint(painter, None)
    painter.end()
    assert swatches.pixelColor(16, int(20 + item.row_height)).name() == QColor(item.entries[0][1][0]).name()
    passed("Legend swatch colors are independent of the graphics scene's incoming painter brush")

    for mode in ("r", "c"):
        if (mode == "c") != window.circular_tree_action.isChecked():
            window.circular_tree_action.trigger()
        QTest.qWait(40)
        real_widths = widths(adapter)
        assert max(real_widths) - min(real_widths) > 10
        window.branch_mode_actions["cladogram"].trigger()
        QTest.qWait(40)
        assert adapter.tree_style.force_topology
        equal_widths = widths(adapter)
        assert max(equal_widths) - min(equal_widths) < 1e-6, equal_widths
        assert "all input lengths are zero" not in window.statusBar().currentMessage()
        pos = drag(window, QPoint(-75, 65))
        drag(window, QPoint(20, -15), cancel=True)
        window.refresh_view(False)
        QTest.qWait(40)
        assert legend(adapter).pos() == pos
        window.branch_mode_actions["phylogram"].trigger()
        assert all(abs(a - b) < 1e-6 for a, b in zip(real_widths, widths(adapter)))
        assert legend(adapter).pos() == pos
        window.tree_panel.fit_to_view()
        assert window.grab().save(str(work / (mode + "-legend.png")))
        passed(mode + ": equal display branches, reversible layout, draggable legend, Escape, undo/redo and redraw persistence")

    window.circular_tree_action.trigger()
    window.branch_mode_actions["cladogram"].trigger()
    window.appearance_pages.setCurrentWidget(window.appearance_labels_page)
    drag(window, QPoint(20, 15))
    assert window.layout_editor.editing
    window.appearance_pages.setCurrentWidget(window.appearance_legend_page)
    window._on_state_color_changed(result.state_order[0], "#cc1177")
    assert "#cc1177" in legend(adapter).entries[0][1]
    window.legend_button.click()
    assert not legend(adapter).isVisible()
    window.legend_button.click()
    assert legend(adapter).isVisible()
    passed("Legend stays editable over label editing; colors refresh and hide/show retains position")

    # Move outside the original tree envelope; exports must grow, not crop.
    state = adapter.tree_layout()
    state["legend"]["positions"]["r"] = [-280.0, -175.0]
    window.layout_editor.commit(state, "Position test legend")
    saved = window.figure_payload()
    (work / "saved-figure.json").write_text(json.dumps(saved, indent=2), encoding="utf-8")
    window.mark_figure_clean()
    window.close()
    reopened, new_renderer, _, _ = make_window()
    reopened.apply_figure_payload(json.loads((work / "saved-figure.json").read_text(encoding="utf-8")))
    QTest.qWait(50)
    adapter = new_renderer.adapter
    assert reopened.branch_mode_actions["cladogram"].isChecked()
    assert adapter.tree_layout() == saved["tree_layout"]
    assert legend(adapter).pos() == QPointF(-280, -175)
    assert legend(adapter).entries[0][1] == ["#cc1177"]
    reopened.show_tree_settings(reopened.appearance_legend_page)
    reopened.tree_panel.fit_to_view()
    assert reopened.grab().save(str(work / "saved-reopened.png"))
    passed("Serialized figure reopens with topology, legend colors, visibility, size, columns and separate layout positions")

    original_save = drawer.save
    def checked_save(scene, *args, **kwargs):
        roots = [i for i in scene.items() if hasattr(i, "_rasp_layout_labels")]
        item = roots[0]._rasp_canvas_legend_item
        assert item.isVisible() and item.pos() == QPointF(-280, -175)
        assert scene.sceneRect().adjusted(-1, -1, 1, 1).contains(item.sceneBoundingRect())
        return original_save(scene, *args, **kwargs)
    with patch.object(drawer, "save", checked_save):
        for ext in ("png", "svg", "pdf"):
            path = work / ("positioned-legend." + ext)
            getattr(new_renderer, "export_tree_" + ext)(str(path))
            validate_export(path, ext)
    svg = (work / "positioned-legend.svg").read_text(encoding="utf-8")
    assert "State legend" in svg and "<image" not in svg
    passed("PNG/SVG/PDF include positioned legend without clipping; SVG legend is vector text, not a bitmap")
    assert original == [(n.name, n.dist, n.support) for n in tree.traverse()]
    assert probabilities == {k: n.pie_percents for k, n in result.node_results.items()}
    passed("Original branch lengths, support and reconstruction probabilities unchanged")

    old = deepcopy(saved)
    old["controls"].pop("branch_mode")
    old["tree_layout"].pop("legend")
    reopened.apply_figure_payload(old)
    assert reopened.branch_mode_actions["phylogram"].isChecked() and not legend(adapter).isVisible()
    for bad in (None, {"visible": True}, {"visible": True, "font_size": 12, "columns": 1, "positions": {"r": [float("nan"), 0]}}):
        payload = deepcopy(saved)
        payload["tree_layout"]["legend"] = bad
        try:
            reopened.validate_figure_payload(payload)
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError("Invalid legend accepted")
    passed("Old saved figures retain branch-length layout and no added legend; invalid settings rejected")

    continuous, continuous_renderer, _, _ = make_window(True)
    continuous._add_canvas_legend()
    assert "Continuous color scale" in legend(continuous_renderer.adapter).title
    assert len(legend(continuous_renderer.adapter).entries) == 6
    continuous.branch_mode_actions["cladogram"].trigger()
    for mode in ("r", "c"):
        if (mode == "c") != continuous.circular_tree_action.isChecked():
            continuous.circular_tree_action.trigger()
        ca = continuous_renderer.adapter
        edges = []
        for node in ca.tree.traverse():
            if node.is_root() or getattr(node, "_rasp_dummy", False):
                continue
            parts = [node]
            ancestor = node.up
            while ancestor is not None and getattr(ancestor, "_rasp_dummy", False):
                parts.append(ancestor)
                ancestor = ancestor.up
            edges.append(sum(ca._scene.n2i[part].branch_length for part in parts))
        assert max(edges) - min(edges) < 1e-6, edges
    drag(continuous, QPoint(-35, 30))
    continuous_renderer.export_tree_svg(str(work / "continuous.svg"))
    assert "Continuous color scale" in (work / "continuous.svg").read_text(encoding="utf-8")
    passed("Continuous result uses its actual color-scale labels and supports topology, drag and vector export")

    # Partial continuous results leave some edges unsegmented. They must not
    # become ten times shorter than their gradient-bearing neighbors.
    partial_tree = Tree("((A:1,B:2):1,C:3);", format=1)
    partial_result = build_continuous_result(partial_tree)
    partial_result.tip_values.pop("C", None)
    partial_result.plot_tip_values = dict(partial_result.tip_values)
    partial = ContinuousTraitResultRenderer()
    partial.set_tree(partial_tree)
    partial.set_result(partial_result)
    partial.adapter.set_topology_only(True)
    partial_view = partial.build_view()
    branch_c = partial.adapter.tree & "C"
    branch_a = partial.adapter.tree & "A"
    pieces = [branch_a]
    while getattr(pieces[-1].up, "_rasp_dummy", False):
        pieces.append(pieces[-1].up)
    scene = partial.adapter._scene
    assert abs(scene.n2i[branch_c].branch_length - 2 * sum(scene.n2i[n].branch_length for n in pieces)) < 1e-6
    partial_view.close()
    passed("Gradient subdivisions do not alter biological edge lengths, including mixed missing-value branches")

    zero, zero_renderer, _, zero_tree = make_window(newick="((A:0,B:0):0,(C:0,D:0):0):0;")
    zero.circular_tree_action.trigger()
    assert zero_renderer.adapter.tree_style.force_topology
    assert not zero.branch_mode_actions["phylogram"].isEnabled()
    assert not zero.branch_mode_actions["chronogram"].isEnabled()
    assert zero_renderer.adapter.tree_style.force_topology
    assert all(n.dist == 0 for n in zero_tree.traverse())
    passed("Zero-length tree automatic spacing still works and retains input zeros")
    for w in (reopened, continuous, zero):
        w.mark_figure_clean()
        w.close()

    if args.large:
        from infrastructure.tree.tree_reader import TreeReader
        from tools.run_large_tree_rendering_checks import LARGE_TREE_PATH
        large, large_renderer, _, large_tree = make_window(newick=TreeReader().read_tree(str(LARGE_TREE_PATH)))
        la = large_renderer.adapter
        original_lengths = [n.dist for n in large_tree.traverse()]
        large._add_canvas_legend()
        large.branch_mode_actions["cladogram"].trigger()
        for mode in ("c", "r"):
            if (mode == "c") != large.circular_tree_action.isChecked():
                large.circular_tree_action.trigger()
            QTest.qWait(40)
            tips = [la._scene.n2i[n] for n in la.tree.iter_leaves()]
            positions = [i.radius if mode == "c" else i.content.mapToScene(i.branch_length, i.center).x() for i in tips]
            assert max(positions) - min(positions) < 1e-6
            drag(large, QPoint(-30, 20))
            large.tree_panel.fit_to_view()
            large.grab().save(str(work / ("dore-1534-" + mode + ".png")))
            path = work / ("dore-1534-" + mode + ".svg")
            large_renderer.export_tree_svg(str(path))
            assert "State legend" in path.read_text(encoding="utf-8")
        assert original_lengths == [n.dist for n in large_tree.traverse()]
        large.mark_figure_clean()
        large.close()
        large.deleteLater()
        passed("Real Dore 1534-tip tree: both topology layouts, legend drag and SVG export; input lengths unchanged")
    for w in (window, reopened, continuous, zero, partial_view):
        w.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    (work / "report.json").write_text(json.dumps({"status": "passed", "scale": args.scale, "checks": checks}, indent=2), encoding="utf-8")
    app.quit()


if __name__ == "__main__":
    main()
