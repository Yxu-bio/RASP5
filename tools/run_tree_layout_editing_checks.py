"""Shown-window checks for tree text dragging, pie sizing and persistence."""
import argparse
from copy import deepcopy
import json
import math
import os
import shutil
from pathlib import Path
import sys
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--hidden", action="store_true")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QToolBar, QWidget
    if args.hidden:
        class Hidden(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                    obj.setAttribute(Qt.WA_DontShowOnScreen)
                return False
        hidden = Hidden(app)
        app.installEventFilter(hidden)
    from ete3 import Tree
    from gui.dialogs.result_view_window import ResultViewWindow
    from infrastructure.tree.tree_figure_layout import default_tree_layout
    from tools.run_large_tree_rendering_checks import build_diva_result, build_continuous_result, validate_export, LARGE_TREE_PATH
    from infrastructure.tree.tree_reader import TreeReader
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    from ete3.treeview import drawer

    newick = "((Alpha:0.9,Beta:1.2)95:0.4,(Gamma:1.1,Delta:0.7)72:0.6);"
    (work / "input.tree").write_text(newick, encoding="utf-8")
    checks = []
    original_save = drawer.save
    def save_with_bounds_check(scene, *args, **kwargs):
        roots = [i for i in scene.items() if hasattr(i, "_rasp_layout_labels")]
        assert len(roots) == 1
        root = roots[0]
        bounds = scene.sceneRect().adjusted(-1, -1, 1, 1)
        for item in root._rasp_layout_labels + [i for i, _ in root._rasp_layout_pies] + root._rasp_layout_tips:
            if item.isVisible():
                assert bounds.contains(item.sceneBoundingRect()), (item.sceneBoundingRect(), bounds)
        return original_save(scene, *args, **kwargs)

    def passed(text):
        checks.append(text)
        print("PASS: " + text, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def click(window, action):
        if action is window.edit_layout_action:
            window.show_tree_settings(window.appearance_labels_page)
            QTest.qWait(30)
            QTest.qWait(60)
            return
        button = window.findChildren(QToolBar)[0].widgetForAction(action)
        if button is not None and button.isVisible():
            QTest.mouseClick(button, Qt.LeftButton)
        else:
            assert action.isEnabled(), action.text()
            action.trigger()
        QTest.qWait(60)

    def make_window(tree_text=newick):
        tree = Tree(tree_text, format=1)
        result = build_diva_result(tree)
        renderer = DivaResultRenderer()
        renderer.set_tree(tree)
        renderer.set_result(result)
        window = ResultViewWindow()
        window.set_renderer(renderer)
        window.set_project_source("layout-test-result")
        window.set_result(result)
        window.resize(1440, 960)
        window.show()
        window.splitter.setSizes([1050, 390])
        QTest.qWait(120)
        return window, renderer, result, tree

    def points(adapter):
        return {node: item.content.mapToScene(item.branch_length, item.center)
                for node, item in adapter._scene.n2i.items()}

    def capture(window, name):
        QTest.qWait(100)
        pixmap = window.grab()
        assert pixmap.save(str(work / name))
        assert pixmap.scaledToWidth(850, Qt.SmoothTransformation).save(
            str(work / ("preview_" + Path(name).stem + ".jpg")), "JPG", 70)
        image = window.tree_panel.tree_widget.viewport().grab().toImage()
        colored = 0
        for y in range(0, image.height(), 3):
            for x in range(0, image.width(), 3):
                color = image.pixelColor(x, y)
                if max(color.red(), color.green(), color.blue()) - min(color.red(), color.green(), color.blue()) > 25:
                    colored += 1
        assert colored > 5, "Tree canvas is blank"

    def drag(window, item, delta, cancel=False):
        view = window.tree_panel.tree_widget
        # Put the actual text inside the viewport, then use its rendered coordinates.
        view.centerOn(item)
        QTest.qWait(20)
        initial = item.mapToScene(item.boundingRect().center())
        start = view.mapFromScene(initial)
        snapshot = points(window.renderer.adapter)
        spy = QSignalSpy(window.tree_panel.node_clicked)
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        if window.layout_editor.label is not item:
            capture(window, "failed_pick.png")
            raise AssertionError(("text pick", item.text(),
                                  window.layout_editor.label.text() if window.layout_editor.label is not None else None,
                                  window.layout_editor.editing, start.x(), start.y(),
                                  [(getattr(i, 'kind', ''), getattr(i, 'text', lambda: '')())
                                   for i in view.items(start) if hasattr(i, '_rasp_label_kind')]))
        timings = []
        for fraction in (0.2, 0.4, 0.6, 0.8, 1.0):
            position = start + QPoint(round(delta.x() * fraction), round(delta.y() * fraction))
            event = QMouseEvent(QEvent.MouseMove, QPointF(position), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
            started = time.perf_counter()
            app.sendEvent(view.viewport(), event)
            app.processEvents()
            timings.append(time.perf_counter() - started)
            moved = view.mapFromScene(item.mapToScene(item.boundingRect().center())) - start
            assert (moved - (position - start)).manhattanLength() <= 2, (moved, position - start)
            assert points(window.renderer.adapter) == snapshot
        if cancel:
            QTest.keyClick(view, Qt.Key_Escape)
            assert (item.mapToScene(item.boundingRect().center()) - initial).manhattanLength() < 1e-6
            QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + delta)
        else:
            QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + delta)
        assert not spy
        QTest.qWait(30)
        return max(timings)

    window, renderer, result, tree = make_window()
    adapter, editor = renderer.adapter, window.layout_editor
    original = [(node.name, node.dist, node.support) for node in tree.traverse()]
    probabilities = {key: deepcopy(node.pie_percents) for key, node in result.node_results.items()}
    click(window, window.show_branch_support_action)
    click(window, window.show_branch_length_action)
    assert not editor.isVisible()
    click(window, window.edit_layout_action)
    assert editor.isVisible()

    for mode in ("r", "c"):
        if (mode == "c") != window.circular_tree_action.isChecked():
            click(window, window.circular_tree_action)
        window.tree_panel.fit_to_view()
        view = window.tree_panel.tree_widget
        view.scale(1.4, 1.4)
        for kind in ("names", "lengths", "support"):
            root = adapter.layout_root()
            item = next(item for item in root._rasp_layout_labels if item._rasp_label_kind == kind and item.isVisible())
            before = adapter.tree_layout()
            drag(window, item, QPoint(36, -24))
            after = adapter.tree_layout()
            assert before != after
            editor.undo_stack.undo()
            assert adapter.tree_layout() == before
            editor.undo_stack.redo()
            assert adapter.tree_layout() == after
            drag(window, item, QPoint(-12, 18), cancel=True)
            assert adapter.tree_layout() == after
        capture(window, mode + "_text_dragged.png")
        passed(mode + ": tip names, lengths and support drag continuously; no branch motion; undo/redo and Escape")

    selected = tree.children[0]
    key = adapter._build_clade_signature(selected)
    window._set_selected_clade(key, toggle=False)
    QTest.qWait(80)
    root = adapter.layout_root()
    before_points = points(adapter)
    text_positions = { (i._rasp_layout_key, i.kind): i.mapToScene(i.boundingRect().center())
                       for i in root._rasp_layout_labels}
    centers = {k: item.mapToScene(item.boundingRect().center()) for item, k in root._rasp_layout_pies}
    tip_centers = [item.mapToScene(item.boundingRect().center()) for item in root._rasp_layout_tips]
    editor.default_size.setValue(150)
    assert all(abs(item.scale() - 1.5) < 1e-9 for item, _ in root._rasp_layout_pies)
    assert editor.node_size.isEnabled()
    editor.node_size.setValue(225)
    editor.tip_size.setValue(175)
    assert len(root._rasp_layout_tips) == 4
    assert all(abs(item.scale() - 1.75) < 1e-9 for item in root._rasp_layout_tips)
    assert tip_centers == [item.mapToScene(item.boundingRect().center()) for item in root._rasp_layout_tips]
    for item, node_key in root._rasp_layout_pies:
        assert abs(item.scale() - (2.25 if node_key == key else 1.5)) < 1e-9
        assert (item.mapToScene(item.boundingRect().center()) - centers[node_key]).manhattanLength() < 1e-7
    assert points(adapter) == before_points
    assert text_positions == {(i._rasp_layout_key, i.kind): i.mapToScene(i.boundingRect().center())
                              for i in root._rasp_layout_labels}
    window.node_info_panel.top_tabs.setCurrentWidget(window.node_info_panel.appearance_tab)
    capture(window, "pie_sizes.png")
    passed("Node and tip sizing preserve branch endpoints, marker centers and manually moved text")

    saved = adapter.tree_layout()
    window.range_color_combo.setCurrentIndex(1)
    QTest.qWait(70)
    assert adapter.tree_layout() == saved
    window.tree_panel.refresh_tree(preserve_view=True)
    QTest.qWait(60)
    assert adapter.tree_layout() == saved
    for item, node_key in adapter.layout_root()._rasp_layout_pies:
        assert abs(item.scale() - saved["node_pie_scales"].get(node_key, saved["pie_scale"])) < 1e-9
    assert all(abs(item.scale() - saved["tip_scale"]) < 1e-9 for item in adapter.layout_root()._rasp_layout_tips)
    click(window, window.show_branch_support_action)
    click(window, window.show_branch_support_action)
    assert adapter.tree_layout() == saved
    passed("Palette changes, selection/rebuild and annotation toggles retain manual layout")

    emitted = QSignalSpy(window.save_to_project_requested)
    window.save_to_project_action.trigger()
    assert len(emitted) == 1
    payload = json.loads(json.dumps(emitted[0][0]))
    assert payload["tree_layout"] == saved
    (work / "figure.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    restored, other, _, _ = make_window()
    restored.apply_figure_payload(payload)
    QTest.qWait(80)
    assert other.adapter.tree_layout() == saved
    assert all(abs(item.scale() - saved["tip_scale"]) < 1e-9 for item in other.adapter.layout_root()._rasp_layout_tips)
    capture(restored, "restored.png")
    old = deepcopy(payload)
    old["tree_layout"].pop("tip_scale")
    restored.apply_figure_payload(old)
    assert other.adapter.tree_layout()["tip_scale"] == 1.0
    old.pop("tree_layout")
    restored.apply_figure_payload(old)
    assert other.adapter.tree_layout() == default_tree_layout()
    restored.apply_figure_payload(payload)
    assert other.adapter.tree_layout() == saved
    passed("Save-to-project signal and JSON round trip into a fresh window; old figure payload remains compatible")

    live_root = adapter.layout_root()
    live_positions = [item.pos() for item in live_root._rasp_layout_labels]
    export_calls = []
    original_callback = adapter.tree_style.rasp_annotation_layout
    def inspect_export(root, n2i, n2f, style):
        bounds = original_callback(root, n2i, n2f, style)
        for item in root._rasp_layout_labels:
            offset = saved["labels"][style.mode].get(item._rasp_layout_key, {}).get(item.kind, [0.0, 0.0])
            parent = item.parentItem()
            expected = parent.mapFromItem(root, QPointF(*offset)) - parent.mapFromItem(root, QPointF())
            assert (item.pos() - item._rasp_base_label_pos - expected).manhattanLength() < 1e-6
        for item, key in root._rasp_layout_pies:
            assert abs(item.scale() - saved["node_pie_scales"].get(key, saved["pie_scale"])) < 1e-8
        assert all(abs(item.scale() - saved["tip_scale"]) < 1e-8 for item in root._rasp_layout_tips)
        export_calls.append(style.mode)
        return bounds
    adapter.tree_style.rasp_annotation_layout = inspect_export
    for ext in ("png", "svg", "pdf"):
        path = work / ("edited." + ext)
        with patch.object(drawer, "save", side_effect=save_with_bounds_check):
            getattr(renderer, "export_tree_" + ext)(str(path))
        validate_export(path, ext)
    adapter.tree_style.rasp_annotation_layout = original_callback
    assert len(export_calls) == 3
    assert adapter.layout_root() is live_root
    assert live_positions == [item.pos() for item in live_root._rasp_layout_labels]
    item = next(i for i in live_root._rasp_layout_labels if i.kind == "names")
    editor.select_label(item)
    editor.x_offset.setValue(8000)
    expanded_width = adapter._scene.sceneRect().width()
    editor.reset_text.click()
    assert adapter._scene.sceneRect().width() < expanded_width / 2
    editor.apply_state(saved)
    editor.reset_all.click()
    labels_reset = adapter.tree_layout()
    assert labels_reset["pie_scale"] == saved["pie_scale"]
    assert labels_reset["node_pie_scales"] == saved["node_pie_scales"]
    assert labels_reset["tip_scale"] == saved["tip_scale"]
    assert labels_reset["labels"] == adapter.default_tree_layout()["labels"]
    editor.reset_sizes.click()
    assert adapter.tree_layout() == adapter.default_tree_layout()
    editor.undo_stack.undo()
    assert adapter.tree_layout() == labels_reset
    editor.undo_stack.undo()
    assert adapter.tree_layout() == saved
    assert original == [(node.name, node.dist, node.support) for node in tree.traverse()]
    assert probabilities == {key: node.pie_percents for key, node in result.node_results.items()}
    passed("PNG/SVG/PDF retain tip sizing; separate label and symbol resets are undoable")

    window.resize(950, 680)
    QTest.qWait(60)
    capture(window, "small_window.png")
    assert editor.geometry().bottom() <= window.right_panel.height()
    window.appearance_pages.setCurrentWidget(window.appearance_style_page)
    assert not editor.isVisible()
    passed("Editing ends on leaving Labels; controls fit in a smaller window")
    window.mark_figure_clean()
    window.close()
    restored.close()
    window.show()
    QTest.qWait(60)
    assert adapter.tree_layout() == saved
    # Reuse the same GUI with a new source while it still has label selection.
    for continuous in (False, True):
        replacement_tree = Tree(newick, format=1)
        replacement = ContinuousTraitResultRenderer() if continuous else DivaResultRenderer()
        replacement.set_tree(replacement_tree)
        value = build_continuous_result(replacement_tree) if continuous else None
        if value is not None:
            replacement.set_result(value)
        window.set_renderer(replacement)
        window.set_project_source("replacement_" + str(continuous))
        window.set_result(value)
        QTest.qWait(100)
        assert replacement.adapter.tree_layout() == default_tree_layout()
        assert editor.undo_stack.count() == 0 and editor.label is None
        assert not editor.default_size.isEnabled() and not editor.node_size.isEnabled()
        assert editor.tip_size.isEnabled()
        editor.tip_size.setValue(150)
        assert all(abs(tip.scale() - 1.5) < 1e-9 for tip in replacement.adapter.layout_root()._rasp_layout_tips)
        assert editor.reset_sizes.isEnabled()
        editor.reset_sizes.click()
        assert replacement.adapter.tree_layout()["tip_scale"] == 1.0
        editor.tip_size.setValue(150)
        if not window.edit_layout_action.isChecked():
            click(window, window.edit_layout_action)
        root = replacement.adapter.layout_root()
        item = next(i for i in root._rasp_layout_labels if i.kind == "names" and i.isVisible())
        drag(window, item, QPoint(25, -15))
        assert replacement.adapter.tree_layout() != default_tree_layout()
    passed("Source replacement clears edits; plain/continuous trees allow tip sizing but disable pie sizing")
    window.mark_figure_clean()
    window.close()
    window.deleteLater()
    restored.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)

    target = work / "Ponerinae_1534.tree"
    shutil.copy2(str(LARGE_TREE_PATH), str(target))
    started = time.perf_counter()
    large, renderer, result, tree = make_window(TreeReader().read_tree(str(target)))
    elapsed = {"open_seconds": time.perf_counter() - started}
    adapter, editor = renderer.adapter, large.layout_editor
    assert len(tree) == 1534 and adapter._use_overview_profile()
    assert adapter.tree_layout()["pie_scale"] == 0.25
    assert all(i.scale() == 0.25 for i, _ in adapter.layout_root()._rasp_layout_pies)
    original = [(n.name, n.dist, n.support) for n in tree.traverse()]
    click(large, large.edit_layout_action)
    if not large.show_leaf_name_action.isChecked():
        click(large, large.show_leaf_name_action)
    for mode in ("c", "r"):
        if (mode == "c") != large.circular_tree_action.isChecked():
            click(large, large.circular_tree_action)
        view = large.tree_panel.tree_widget
        large.tree_panel.fit_to_view()
        root = adapter.layout_root()
        item = next(i for i in root._rasp_layout_labels if i.kind == "names")
        height = view.mapFromScene(item.sceneBoundingRect()).boundingRect().height()
        view.scale(max(1.0, 18.0 / max(1, height)), max(1.0, 18.0 / max(1, height)))
        scene = adapter._scene
        elapsed[mode + "_max_drag_frame_seconds"] = drag(large, item, QPoint(30, 20))
        assert adapter._scene is scene and adapter.layout_root() is root
        state = adapter.tree_layout()
        started = time.perf_counter()
        editor.default_size.setValue(175)
        elapsed[mode + "_resize_seconds"] = time.perf_counter() - started
        tip_centers = [tip.mapToScene(tip.boundingRect().center()) for tip in root._rasp_layout_tips]
        started = time.perf_counter()
        editor.tip_size.setValue(150 if mode == "c" else 200)
        elapsed[mode + "_tip_resize_seconds"] = time.perf_counter() - started
        assert adapter._scene is scene and adapter.layout_root() is root
        assert len(root._rasp_layout_tips) == 1534
        assert all(abs(tip.scale() - (1.5 if mode == "c" else 2.0)) < 1e-8 for tip in root._rasp_layout_tips)
        assert tip_centers == [tip.mapToScene(tip.boundingRect().center()) for tip in root._rasp_layout_tips]
        assert adapter.layout_root() is root and adapter.tree_layout()["labels"] == state["labels"]
        assert all(abs(i.scale() - state["node_pie_scales"].get(k, 1.75)) < 1e-8
                   for i, k in root._rasp_layout_pies)
        selected = next(n for n in tree.traverse() if not n.is_leaf() and len(n) == 2)
        key = adapter._build_clade_signature(selected)
        large._set_selected_clade(key, toggle=False)
        QTest.qWait(100)
        root = adapter.layout_root()
        assert adapter.tree_layout()["labels"] == state["labels"]
        editor.node_size.setValue(250)
        assert any(k == key and abs(i.scale() - 2.5) < 1e-8 for i, k in root._rasp_layout_pies)
        editor.default_size.setValue(125)
        assert all(abs(i.scale() - (2.5 if k == key else 1.25)) < 1e-8 for i, k in root._rasp_layout_pies)
        large.tree_panel.fit_to_view()
        capture(large, "large_" + mode + ".png")
    saved = adapter.tree_layout()
    # Detailed mode uses full pie faces instead of the overview dots.
    if not large.circular_tree_action.isChecked():
        click(large, large.circular_tree_action)
    large.tree_detail_combo.setCurrentIndex(2)
    QTest.qWait(100)
    assert not adapter._use_overview_profile()
    assert len(adapter.layout_root()._rasp_layout_pies) == 1533
    assert len(adapter.layout_root()._rasp_layout_tips) == 1534
    assert all(abs(tip.scale() - saved["tip_scale"]) < 1e-8 for tip in adapter.layout_root()._rasp_layout_tips)
    for i, k in adapter.layout_root()._rasp_layout_pies:
        assert abs(i.scale() - saved["node_pie_scales"].get(k, saved["pie_scale"])) < 1e-8
    for mode in ("c", "r"):
        if (mode == "c") != large.circular_tree_action.isChecked():
            click(large, large.circular_tree_action)
        root = adapter.layout_root()
        item = next(i for i in root._rasp_layout_labels if i.kind == "names" and i.isVisible())
        view = large.tree_panel.tree_widget
        height = view.mapFromScene(item.sceneBoundingRect()).boundingRect().height()
        factor = max(1.0, 18.0 / max(1, height))
        view.scale(factor, factor)
        elapsed[mode + "_detailed_max_drag_frame_seconds"] = drag(large, item, QPoint(-25, 18))
        assert adapter.layout_root() is root
        capture(large, "large_detailed_" + mode + "_local.png")
    saved = adapter.tree_layout()
    large.tree_detail_combo.setCurrentIndex(0)
    click(large, large.circular_tree_action)
    QTest.qWait(100)
    assert adapter.tree_layout() == saved
    payload = json.loads(json.dumps(large.figure_payload()))
    large.apply_figure_payload(payload)
    QTest.qWait(100)
    assert adapter.tree_layout() == saved
    assert original == [(n.name, n.dist, n.support) for n in tree.traverse()]
    for ext in ("png", "svg", "pdf"):
        path = work / ("large_edited." + ext)
        with patch.object(drawer, "save", side_effect=save_with_bounds_check):
            getattr(renderer, "export_tree_" + ext)(str(path))
        validate_export(path, ext)
    (work / "large_timings.json").write_text(json.dumps(elapsed, indent=2), encoding="utf-8")
    assert max(v for k, v in elapsed.items() if "drag_frame" in k) < 0.5, elapsed
    assert max(v for k, v in elapsed.items() if "resize_seconds" in k) < 1.0, elapsed
    passed("Dore 1534: circular/rectangular tip sizing, overview and detailed views, persistence and exports; scientific values unchanged")
    print(json.dumps(elapsed), flush=True)
    large.mark_figure_clean()
    large.close()
    large.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    (work / "report.json").write_text(json.dumps({"status": "passed", "checks": checks}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
