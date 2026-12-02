"""Native Qt regressions for text groups. Real trees; synthetic display pies."""
import argparse
from copy import deepcopy
import faulthandler
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time


def main():
    faulthandler.enable()
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    work = Path(args.workdir).resolve() / ("large" if args.large else "small")
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root_path = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root_path))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QToolBar, QWidget
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class HiddenWindows(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = HiddenWindows(app)
    app.installEventFilter(hidden)
    from ete3 import Tree
    from gui.dialogs.result_view_window import ResultViewWindow
    from infrastructure.tree.tree_figure_layout import copy_tree_layout, default_tree_layout, validate_tree_layout
    from infrastructure.tree.tree_reader import TreeReader
    from tools.run_large_tree_rendering_checks import build_diva_result, LARGE_TREE_PATH, validate_export
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    source = LARGE_TREE_PATH if args.large else root_path / "data/benchmarks/psychotria/Psychotria.tree"
    target = work / "input.tree"
    shutil.copy2(str(source), str(target))
    tree = Tree(TreeReader().read_tree(str(target)), format=1)
    original_tree = [(n.name, n.dist, n.support) for n in tree.traverse()]
    result = build_diva_result(tree)
    original_probabilities = {key: list(n.pie_percents) for key, n in result.node_results.items()}
    renderer = DivaResultRenderer()
    renderer.set_tree(tree)
    renderer.set_result(result)
    window = ResultViewWindow()
    window.set_renderer(renderer)
    window.set_project_source("group-layout-test")
    window.set_result(result)
    window.resize(1420, 940)
    window.show()
    window.splitter.setSizes([1070, 350])
    QTest.qWait(100)
    adapter, editor = renderer.adapter, window.layout_editor
    checks, timings, font_timings = [], [], []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)

    def action(action):
        button = window.findChildren(QToolBar)[0].widgetForAction(action)
        assert action.isEnabled()
        if button is not None and button.isVisible():
            QTest.mouseClick(button, Qt.LeftButton)
        else:
            action.trigger()
        QTest.qWait(50)

    def choose(kind):
        combo = editor.text_target
        QTest.keyClick(combo, Qt.Key_Home)
        for _ in range(combo.findData(kind)):
            QTest.keyClick(combo, Qt.Key_Down)
        assert combo.currentData() == kind

    def value(spin, number):
        assert spin.isEnabled() and spin.isVisible()
        spin.setFocus()
        QTest.keyClick(spin, Qt.Key_A, Qt.ControlModifier)
        QTest.keyClicks(spin, str(number))
        start = time.perf_counter()
        QTest.keyClick(spin, Qt.Key_Return)
        QTest.qWait(30)
        (font_timings if spin is editor.font_size else timings).append(time.perf_counter() - start)
        assert spin.value() == number, (spin.value(), spin.text(), number)

    def endpoints():
        return {n: i.content.mapToScene(i.branch_length, i.center) for n, i in adapter._scene.n2i.items()}

    def positions(root):
        return {i: i.mapToItem(root, i.boundingRect().center()) for i in root._rasp_layout_labels}

    def delta(item, mode, offset):
        x, y = offset
        if mode == "r":
            return QPointF(x, y)
        angle = math.radians(adapter._scene.n2i[item.node].rotation)
        return QPointF(x * math.cos(angle) - y * math.sin(angle),
                       x * math.sin(angle) + y * math.cos(angle))

    def screenshot(name):
        QTest.qWait(70)
        assert window.grab().save(str(work / (name + ".png")))

    action(window.edit_layout_action)
    if window.circular_tree_action.isChecked():
        action(window.circular_tree_action)
    if not window.show_leaf_name_action.isChecked():
        action(window.show_leaf_name_action)
    assert editor.text_target.currentData() == "names"
    def text_item(kind, key=None):
        return next(i for i in adapter.layout_root()._rasp_layout_labels if i._rasp_label_kind == kind
                    and (key is None or i._rasp_layout_key == key))

    value(editor.font_size, 12)
    family_index = editor.font_family.findText("Arial", Qt.MatchFixedString)
    assert family_index >= 0
    editor.font_family.setCurrentIndex(family_index)
    editor.font_family.activated.emit(family_index)
    editor.font_italic.click()
    first = text_item("names")
    label_key = first._rasp_layout_key
    assert first.font().italic() and first.font().family() == "Arial" and first.font().pointSize() == 12
    editor.select_label(first)
    editor.font_bold.click()
    assert editor.label_id == (label_key, "names") and text_item("names", label_key).font().bold()
    assert not next(i for i in adapter.layout_root()._rasp_layout_labels if
                    i._rasp_label_kind == "names" and i._rasp_layout_key != label_key).font().bold()
    editor.reset_font.click()
    assert text_item("names", label_key).font().italic() and not text_item("names", label_key).font().bold()
    editor.undo_stack.undo()
    assert text_item("names", label_key).font().bold()
    probe = window.figure_payload()
    action(window.circular_tree_action)
    assert text_item("names", label_key).font().bold() and text_item("names", label_key).font().italic()
    for ext in ("svg", "pdf", "png"):
        target = work / ("styled-names." + ext)
        getattr(renderer, "export_tree_" + ext)(str(target))
        validate_export(target, ext)
    from xml.etree import ElementTree
    svg = ElementTree.parse(str(work / "styled-names.svg"))
    assert any(el.get("font-style") == "italic" for el in svg.iter())
    window.apply_figure_payload(probe)
    assert text_item("names", label_key).font().bold() and editor.text_target.currentData() == "names"
    legacy = deepcopy(probe)
    for k in ("label_fonts", "node_label_fonts"):
        legacy["tree_layout"].pop(k)
    legacy["tree_layout"]["pie_scale"] = 1.8
    legacy["tree_layout"]["automatic_pie_size"] = True
    window.apply_figure_payload(legacy)
    assert not text_item("names", label_key).font().italic()
    value(editor.font_size, 11)
    assert adapter.tree_layout()["pie_scale"] == 1.8
    editor.reset_font.click()
    editor.reset_sizes.click()
    assert adapter.tree_layout() == adapter.default_tree_layout()
    passed("Group and individual fonts, reset and undo, circular export, saved and legacy figures")
    for act in (window.show_leaf_name_action, window.show_branch_length_action, window.show_branch_support_action):
        if act.isEnabled() and not act.isChecked():
            action(act)

    for mode in ("r", "c"):
        if (mode == "c") != window.circular_tree_action.isChecked():
            action(window.circular_tree_action)
        root = adapter.layout_root()
        initial_nodes = endpoints()
        names = [i for i in root._rasp_layout_labels if i.kind == "names"]
        editor.select_label(names[0])
        value(editor.x_offset, 6.0)
        value(editor.y_offset, -3.0)
        individuals = deepcopy(adapter.tree_layout()["labels"])
        for kind in ("names", "lengths", "support"):
            members = [i for i in root._rasp_layout_labels if i.kind == kind]
            if not members:
                assert not editor.text_target.model().item(editor.text_target.findData(kind)).isEnabled()
                continue
            before = positions(root)
            state_before = adapter.tree_layout()
            choose(kind)
            assert editor.x_caption.text() == ("Radial offset" if mode == "c" else "X offset")
            value(editor.x_offset, 20.0)
            value(editor.y_offset, -8.0)
            assert adapter.layout_root() is root
            after = positions(root)
            for item, old_position in before.items():
                expected = delta(item, mode, [20.0, -8.0]) if item.kind == kind else QPointF()
                assert (after[item] - old_position - expected).manhattanLength() < 1e-6
            assert endpoints() == initial_nodes
            assert adapter.tree_layout()["labels"] == individuals
            state_after = adapter.tree_layout()
            editor.undo_stack.undo()
            editor.undo_stack.undo()
            assert adapter.tree_layout() == state_before
            editor.undo_stack.redo()
            editor.undo_stack.redo()
            assert adapter.tree_layout() == state_after
        passed(mode + ": only the chosen class moves; individual edits and branches stay fixed; undo/redo")

        choose("names")
        saved = adapter.tree_layout()
        QTest.mouseClick(editor.reset_text, Qt.LeftButton)
        assert "names" not in adapter.tree_layout()["group_offsets"][mode]
        assert adapter.tree_layout()["labels"] == individuals
        editor.undo_stack.undo()
        assert adapter.tree_layout() == saved
        editor.select_label(names[0])
        assert editor.text_target.currentData() == "selected"
        QTest.mouseClick(editor.reset_text, Qt.LeftButton)
        assert adapter.tree_layout()["group_offsets"] == saved["group_offsets"]
        assert names[0]._rasp_layout_key not in adapter.tree_layout()["labels"][mode]
        editor.undo_stack.undo()

        view = window.tree_panel.tree_widget
        label = names[0]
        transform = label.deviceTransform(view.viewportTransform())
        height = label.boundingRect().height() * math.hypot(transform.m11(), transform.m12())
        view.scale(max(1, 14 / height), max(1, 14 / height))
        view.centerOn(label)
        QTest.qWait(40)
        before_drag = label.mapToScene(label.boundingRect().center())
        start = view.mapFromScene(before_drag)
        choose("names")
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        assert editor.label is label and editor.text_target.currentData() == "selected"
        for displacement in (QPoint(3, 2), QPoint(12, 8), QPoint(24, 16)):
            event = QMouseEvent(QEvent.MouseMove, QPointF(start + displacement), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
            app.sendEvent(view.viewport(), event)
            actual = view.mapFromScene(label.mapToScene(label.boundingRect().center())) - start
            assert (actual - displacement).manhattanLength() <= 2
        QTest.keyClick(view, Qt.Key_Escape)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + QPoint(24, 16))
        assert (label.mapToScene(label.boundingRect().center()) - before_drag).manhattanLength() < 1e-6
        assert adapter.tree_layout() == saved and endpoints() == initial_nodes
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        move = QMouseEvent(QEvent.MouseMove, QPointF(start + QPoint(10, -6)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        app.sendEvent(view.viewport(), move)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=start + QPoint(10, -6))
        assert adapter.tree_layout()["group_offsets"] == saved["group_offsets"]
        assert adapter.tree_layout()["labels"] != saved["labels"]
        editor.undo_stack.undo()
        assert adapter.tree_layout() == saved
        passed(mode + ": independent resets; smooth single-text drag with group offsets; Escape and committed-drag undo")

        action(window.show_leaf_name_action)
        choose("names")
        value(editor.x_offset, 25.0)
        action(window.show_leaf_name_action)
        assert adapter.tree_layout()["group_offsets"][mode]["names"] == [25.0, -8.0]
        choose("names")
        window.tree_panel.fit_to_view()
        screenshot(mode + "_group_controls")
        passed(mode + ": offsets configured while labels are hidden apply when shown again")

    saved = adapter.tree_layout()
    assert saved["group_offsets"]["r"] and saved["group_offsets"]["c"]
    window.tree_panel.refresh_tree(preserve_view=True)
    QTest.qWait(70)
    assert adapter.tree_layout() == saved
    spy = QSignalSpy(window.save_to_project_requested)
    window.save_to_project_action.trigger()
    assert len(spy) == 1
    payload = json.loads(json.dumps(spy[0][0]))
    assert payload["tree_layout"] == saved
    (work / "figure.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    fresh_renderer = DivaResultRenderer()
    fresh_renderer.set_tree(Tree(TreeReader().read_tree(str(work / "input.tree")), format=1))
    fresh_result = deepcopy(result)
    fresh_renderer.set_result(fresh_result)
    fresh_window = ResultViewWindow()
    fresh_window.set_renderer(fresh_renderer)
    fresh_window.set_project_source("group-layout-test")
    fresh_window.set_result(fresh_result)
    fresh_window.show()
    fresh_window.apply_figure_payload(payload)
    QTest.qWait(70)
    assert fresh_renderer.adapter.tree_layout() == saved
    assert any(i._rasp_group_delta.manhattanLength() > 0 for i in fresh_renderer.adapter.layout_root()._rasp_layout_labels)
    fresh_window.close()
    fresh_window.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    window.apply_figure_payload(payload)
    QTest.qWait(70)
    assert adapter.tree_layout() == saved
    old = deepcopy(payload)
    old["tree_layout"].pop("group_offsets")
    window.apply_figure_payload(old)
    QTest.qWait(70)
    assert adapter.tree_layout()["group_offsets"] == {"r": {}, "c": {}}
    assert adapter.tree_layout()["labels"] == saved["labels"]
    window.apply_figure_payload(payload)
    QTest.qWait(70)
    passed("Separate rectangular/circular offsets survive rebuild and figure JSON; old figures remain compatible")

    for bad in ({"r": {"names": [float("nan"), 0]}}, {"c": {"names": [0, 20000]}}, {"r": {"unknown": [0, 0]}}):
        invalid = default_tree_layout()
        invalid["group_offsets"] = bad
        try:
            validate_tree_layout(invalid)
            raise AssertionError("Invalid group offset accepted")
        except ValueError:
            pass
    assert copy_tree_layout(old["tree_layout"])["group_offsets"] == {"r": {}, "c": {}}

    calls = []
    original_layout = adapter.tree_style.rasp_annotation_layout

    def inspect_export(parent, n2i, n2f, style):
        bounds = original_layout(parent, n2i, n2f, style)
        for item in parent._rasp_layout_labels:
            group = saved["group_offsets"][style.mode].get(item.kind, [0, 0])
            individual = saved["labels"][style.mode].get(item._rasp_layout_key, {}).get(item.kind, [0, 0])
            angle = math.radians(n2i[item.node].rotation) if style.mode == "c" else 0
            expected = QPointF(group[0] * math.cos(angle) - group[1] * math.sin(angle) + individual[0],
                               group[0] * math.sin(angle) + group[1] * math.cos(angle) + individual[1])
            container = item.parentItem()
            local = container.mapFromItem(parent, expected) - container.mapFromItem(parent, QPointF())
            assert (item.pos() - item._rasp_base_label_pos - local).manhattanLength() < 1e-6
            assert bounds.adjusted(-1, -1, 1, 1).contains(item.mapRectToItem(parent, item.boundingRect()))
        calls.append(style.mode)
        return bounds

    adapter.tree_style.rasp_annotation_layout = inspect_export
    for ext in ("png", "svg", "pdf"):
        target = work / ("grouped." + ext)
        getattr(renderer, "export_tree_" + ext)(str(target))
        validate_export(target, ext)
    adapter.tree_style.rasp_annotation_layout = original_layout
    assert len(calls) == 3
    passed("PNG/SVG/PDF use the combined offsets and include displaced labels")

    choose("names")
    window.resize(980, 720)
    QTest.qWait(70)
    assert editor.geometry().bottom() <= window.right_panel.height()
    screenshot("compact_group_controls")
    QTest.mouseClick(editor.reset_all, Qt.LeftButton)
    assert adapter.tree_layout() == adapter.default_tree_layout()
    editor.undo_stack.undo()
    assert adapter.tree_layout() == saved
    assert original_tree == [(n.name, n.dist, n.support) for n in tree.traverse()]
    assert original_probabilities == {key: list(n.pie_percents) for key, n in result.node_results.items()}
    assert max(timings) < (3.0 if args.large else 1.0), timings
    passed("Compact controls fit; reset is undoable; scientific values unchanged; updates are responsive")
    (work / "report.json").write_text(json.dumps({"checks": checks, "offset_seconds": timings,
                                                 "font_relayout_seconds": font_timings}, indent=2), encoding="utf-8")
    window.close()
    window.deleteLater()
    QTimer.singleShot(100, app.quit)
    app.exec_()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
