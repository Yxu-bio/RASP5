"""Native Qt checks for readable result tables and fresh/saved pie sizes."""
import argparse
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--scale", default="1")
    parser.add_argument("--baseline")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    from PyQt5.QtCore import QPoint, QPointF, Qt, QTimer
    from PyQt5.QtGui import QWheelEvent
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtTest import QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    from application.services.diva_analysis_service import DivaAnalysisService
    from domain.models.diva_dataset import DivaDataset
    from infrastructure.diva.diva_output_parser import DivaOutputParser
    from infrastructure.tree.tree_reader import TreeReader
    from infrastructure.tree.tree_figure_layout import default_tree_layout
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from gui.dialogs.result_view_window import ResultViewWindow
    from ete3 import Tree

    project = Path(args.project)
    manifest = json.loads((project / "rasp5-project.json").read_text(encoding="utf-8"))
    tree_obj = next(o for o in manifest["objects"] if o["type"] == "tree")
    run = next(r for r in reversed(manifest["analysis_runs"]) if r["method"] == "DIVA" and r["status"] == "completed")
    log = next((project / (r.get("path", "") if isinstance(r, dict) else r)
                for r in run["log_paths"] if "console" in str(r)), None)
    if log is None:
        log = next((project / "runs" / run["id"]).glob("*.diva.console.log"))
    shutil.copy2(str(project / tree_obj["path"]), str(work / "input.tree"))
    shutil.copy2(str(log), str(work / "diva.log"))
    newick = TreeReader().read_tree(str(work / "input.tree"))
    windows, checks, measurements = [], [], {}

    def record(name):
        checks.append(name)
        print("PASS: " + name, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks, "measurements": measurements}, indent=2), encoding="utf-8")

    def make_window():
        tree = Tree(newick, format=1)
        names = tree.get_leaf_names()
        dataset = DivaDataset("Anolis", "Four islands", names,
                              {v: i for i, v in enumerate(names, 1)},
                              dict(enumerate(names, 1)), "", [], list("ABCD"))
        dataset.reference_tree = tree
        result = DivaOutputParser().parse_log_file(str(work / "diva.log"), dataset)
        DivaAnalysisService(work_root=str(runtime))._attach_pie_chart_data(result)
        renderer = DivaResultRenderer()
        renderer.set_tree(tree)
        renderer.set_result(result)
        window = ResultViewWindow()
        windows.append(window)
        window.set_renderer(renderer)
        window.set_project_source("spacing-test")
        window.set_result(result)
        window.resize(1200, 850)
        window.show()
        window.splitter.setSizes([650, 550])
        QTest.qWait(150)
        return window, renderer.adapter, result

    def select_long(window, result):
        node = next((v for v in result.node_results.values() if v.diva_node_id == 70),
                    max(result.node_results.values(), key=lambda v: len(v.node_key)))
        window._set_selected_clade(node.node_key, toggle=False)
        QTest.qWait(80)

    def capture(window, name, enforce=True):
        QTest.qWait(100)
        assert window.grab().save(str(work / (name + ".png")))
        panel = window.node_info_panel
        a, b = panel.list_table, panel.legend_table
        counts = [table.viewport().height() // table.verticalHeader().defaultSectionSize() for table in (a, b)]
        measurements[name] = {"size": [window.width(), window.height()], "visible_rows": counts,
                              "list_rows": a.rowCount(), "legend_rows": b.rowCount()}
        if enforce:
            assert counts[0] >= 3 and counts[1] >= 3, measurements[name]
            assert a.rowCount() == 35
            for table in (a, b):
                bottom = table.mapTo(panel, table.rect().bottomRight()).y()
                assert bottom <= panel.height(), (name, bottom, panel.height())

    def load_baseline(name):
        spec = importlib.util.spec_from_file_location("baseline_" + name, str(Path(args.baseline) / (name + ".py")))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def exercise():
        if args.baseline:
            old_panel = load_baseline("node_info_panel").NodeInfoPanel
            old_editor = load_baseline("tree_layout_editor").TreeLayoutEditor
            with patch("gui.dialogs.result_view_window.NodeInfoPanel", old_panel), patch("gui.widgets.tree_layout_editor.TreeLayoutEditor", old_editor):
                old, adapter, result = make_window()
            adapter.set_tree_layout(default_tree_layout())
            old.resize(1200, 800)
            old.edit_layout_action.trigger()
            select_long(old, result)
            capture(old, "before_editing", enforce=False)
            old.close()
        window, adapter, result = make_window()
        values = deepcopy([(v.states, v.state_supports) for v in result.node_results.values()])
        assert adapter.tree_layout()["pie_scale"] == 1.8
        assert all(i.scale() == 1.8 for i, _ in adapter.layout_root()._rasp_layout_pies)
        select_long(window, result)
        capture(window, "normal")
        window.edit_layout_action.trigger()
        capture(window, "editing")
        panel = window.node_info_panel
        table_heights = [panel.list_table.height(), panel.legend_table.height()]
        for key in (min(result.node_results, key=len), max(result.node_results, key=len)):
            window._set_selected_clade(key, toggle=False)
            QTest.qWait(60)
            assert panel.list_table.height() == table_heights[0]
            assert panel.legend_table.height() >= table_heights[1] - 2
        record("Long node descriptions scroll without squeezing either table")
        for size in ((950, 680), (1200, 800)):
            window.resize(*size)
            QTest.qWait(80)
            assert window.height() <= size[1], (window.height(), size)
            capture(window, "editing_{}x{}".format(*size))
            assert window.layout_editor.geometry().bottom() <= window.right_panel.height()
        window.showMaximized()
        QTest.qWait(200)
        assert window.isMaximized()
        capture(window, "maximized")
        window.showNormal()
        window.resize(1200, 850)
        QTest.qWait(80)
        panel.list_splitter.setSizes([1, 10000])
        capture(window, "splitter_minimum")
        panel.list_splitter.setSizes([300, 240])
        for unused in range(3):
            window.edit_layout_action.trigger()
            QTest.qWait(30)
            window.edit_layout_action.trigger()
            QTest.qWait(30)
        capture(window, "repeated_edit_toggle")
        editor = window.layout_editor
        window.tree_panel.tree_widget.setFocus()
        QTest.qWait(50)
        before = adapter.tree_layout()
        editor.verticalScrollBar().setValue(0)
        for control in (editor.default_size, editor.tip_size, editor.text_target):
            event = QWheelEvent(QPointF(control.rect().center()),
                                QPointF(control.mapToGlobal(control.rect().center())),
                                QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier,
                                Qt.NoScrollPhase, False)
            app.sendEvent(control, event)
        assert adapter.tree_layout() == before
        assert editor.text_target.currentData() == "selected"
        assert editor.verticalScrollBar().maximum() == 0 or editor.verticalScrollBar().value() > 0
        editor.text_target.setCurrentIndex(1)
        QTest.qWait(50)
        editor.ensureWidgetVisible(editor.reset_all)
        assert editor.viewport().rect().contains(editor.reset_all.mapTo(editor.viewport(), editor.reset_all.rect().center()))
        editor.text_target.setCurrentIndex(0)
        record("Unfocused wheel input does not edit symbol sizes or text targets; label controls remain reachable")
        window.show_tree_settings(window.appearance_style_page)
        QTest.qWait(60)
        assert panel.top_tabs.currentWidget() is panel.appearance_tab
        window.resize(950, 680)
        window.splitter.setSizes([610, 340])
        QTest.qWait(80)
        tab_bar = panel.top_tabs.tabBar()
        assert tab_bar.tabRect(3).right() <= tab_bar.rect().right()
        assert window.grab().save(str(work / "appearance_950x680.png"))
        window.resize(1200, 850)
        QTest.qWait(60)
        editor.default_size.setValue(220)
        QTest.qWait(60)
        assert editor.reset_sizes.isVisible() and editor.reset_sizes.isEnabled()
        QTest.mouseClick(editor.reset_sizes, Qt.LeftButton)
        QTest.qWait(60)
        assert adapter.tree_layout()["pie_scale"] == 1.8
        record("Small/normal/maximized windows keep tables readable; Appearance size reset stays reachable")
        window.edit_layout_action.trigger()
        window.circular_tree_action.trigger()
        window.tree_panel.fit_to_view()
        QTest.qWait(80)
        assert adapter.tree_layout()["pie_scale"] == 1.8
        assert all(i.scale() == 1.8 for i, _ in adapter.layout_root()._rasp_layout_pies)
        capture(window, "circular_default_pies")
        editor.default_size.setValue(220)
        saved = window.figure_payload()
        other, other_adapter, unused = make_window()
        other.apply_figure_payload(saved)
        assert other_adapter.tree_layout()["pie_scale"] == 2.2
        old = deepcopy(saved)
        old.pop("tree_layout")
        other.apply_figure_payload(old)
        assert other_adapter.tree_layout() == default_tree_layout()
        assert values == [(v.states, v.state_supports) for v in result.node_results.values()]
        record("Fresh small-tree pies start at 180%; explicit 220% and legacy 100% saved figures keep their size; results unchanged")
        for item in windows:
            item.close()
            item.deleteLater()
        QTimer.singleShot(100, app.quit)

    def failure(kind, value, tb):
        report = "".join(traceback.format_exception(kind, value, tb))
        (work / "failure.txt").write_text(report, encoding="utf-8")
        print(report, flush=True)
        os._exit(80)

    sys.excepthook = failure
    QTimer.singleShot(0, exercise)
    app.exec_()


if __name__ == "__main__":
    main()
