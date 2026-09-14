"""Native Qt checks for global legend previews; synthetic display states, real trees."""
import argparse
from copy import deepcopy
import faulthandler
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    work = Path(args.workdir).resolve() / ("large" if args.large else "small")
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    faulthandler.enable()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, Qt, QTimer
    from PyQt5.QtGui import QColor, QImage
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox, QToolBar, QWidget
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    def fatal(kind, value, tb):
        traceback.print_exception(kind, value, tb)
        sys.stderr.flush()
        os._exit(3)
    sys.excepthook = fatal
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from ete3 import Tree
    from gui.dialogs.result_view_window import ResultViewWindow
    from gui.tree_legend_export import render_legend
    from infrastructure.tree.tree_reader import TreeReader
    from tools.run_large_tree_rendering_checks import build_diva_result, build_continuous_result, LARGE_TREE_PATH
    from visualization.renderers.diva_result_renderer import DivaResultRenderer
    from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
    source = LARGE_TREE_PATH if args.large else root / "data/benchmarks/psychotria/Psychotria.tree"
    target = work / "input.tree"
    shutil.copy2(str(source), str(target))
    tree = Tree(TreeReader().read_tree(str(target)), format=1)
    window = ResultViewWindow()
    window.resize(1400, 920)
    renderer = DivaResultRenderer()
    renderer.set_tree(tree)
    window.set_renderer(renderer)
    window.show()
    checks, errors, timings = [], [], {}

    def passed(text):
        checks.append(text)
        print("PASS:", text, flush=True)

    def click(action):
        toolbar = next(bar for bar in window.findChildren(QToolBar) if bar.widgetForAction(action))
        button = toolbar.widgetForAction(action)
        assert button.isEnabled() and button.isVisible(), action.text()
        QTest.mouseClick(button, Qt.LeftButton)
        QTest.qWait(30)

    def exercise():
        try:
            QTest.qWait(100)
            assert not window.legend_action.isEnabled()
            assert not window.export_png_legend_action.isEnabled()
            tips = {name: ("A" if i % 2 else "AB") for i, name in enumerate(tree.get_leaf_names())}
            colors = {"A": "#dd1122", "AB": "#2266cc", "UNUSED": "#22aa33"}
            renderer.apply_leaf_states(dict(tips, UnmatchedTaxon="UNUSED"), colors)
            window.set_leaf_state_context(tips)
            assert window.legend_action.isEnabled()
            assert dict(window._tree_legend_data()[0]) == {"A": [colors["A"]], "AB": [colors["AB"]]}
            click(window.legend_action)
            legend = window._legend_dialog
            assert legend.isVisible() and not legend.isModal()
            passed("Bare tree has no invented legend; colored tips use only matching taxa and exact colors")
            result = build_diva_result(tree)
            original = {key: list(node.pie_percents) for key, node in result.node_results.items()}
            renderer.set_result(result)
            window.set_result(result)
            if args.large:
                click(window.circular_tree_action)
            QTest.qWait(100)
            for mode in ("independent", "composition", "biogeobears"):
                window.range_color_combo.setCurrentIndex(window.range_color_combo.findData(mode))
                QTest.qWait(50)
                expected = [(label, window.node_info_panel._range_color_segments(label) or [color])
                            for label, color in window.node_info_panel._legend_rows_for_result()]
                assert legend.entries == expected
                if mode == "composition":
                    assert len(dict(legend.entries)["AB"]) == 2
                else:
                    assert len(dict(legend.entries)["AB"]) == 1
                window.grab().save(str(work / (mode + "_tree.png")))
                legend.grab().save(str(work / (mode + "_legend.png")))
            window.node_info_panel.state_color_changed.emit("A", "#dd1122")
            assert dict(legend.entries)["A"] == ["#dd1122"]
            passed("Open legend follows legacy, composition, BGB-mix and edited colors")
            key = next(iter(result.node_results))
            window._set_selected_clade(key)
            before_entries = list(legend.entries)
            assert set(dict(before_entries)) == set(result.state_order)
            state = renderer.adapter.tree_layout()
            state["pie_scale"] = 1.3
            state["group_offsets"]["c" if args.large else "r"]["names"] = [7.0, -3.0]
            renderer.adapter.set_tree_layout(state)
            window.tree_panel.zoom_in()
            QTest.qWait(80)
            before = deepcopy(window.figure_payload())
            scene = renderer.adapter._scene
            start = time.perf_counter()
            for repeat in range(5):
                legend.close()
                click(window.legend_action)
                assert window._legend_dialog is legend
            timings["five_legend_opens_seconds"] = time.perf_counter() - start
            assert renderer.adapter._scene is scene
            assert window.figure_payload() == before
            assert legend.entries == before_entries
            assert {key: list(node.pie_percents) for key, node in result.node_results.items()} == original
            passed("Legend is global, not selected-node probabilities; no tree rebuild, zoom/layout or scientific changes")
            for size in ((480, 280), (700, 540)):
                legend.resize(*size)
                QTest.qWait(60)
                assert legend.rect().contains(legend.export_tree_button.geometry())
                assert legend.rect().contains(legend.export_legend_button.geometry())
                legend.grab().save(str(work / ("legend_%s.png" % size[0])))
            with patch("gui.dialogs.tree_legend_dialog.get_save_file_name", return_value=(str(work / "legend"), "")):
                QTest.mouseClick(legend.export_legend_button, Qt.LeftButton)
            exported = QImage(str(work / "legend.png"))
            assert not exported.isNull() and exported == legend.image
            with patch("gui.dialogs.tree_legend_dialog.get_save_file_name", return_value=("", "")):
                QTest.mouseClick(legend.export_legend_button, Qt.LeftButton)
            with patch("gui.dialogs.tree_legend_dialog.get_save_file_name", return_value=(str(work / "missing" / "bad.png"), "")), patch.object(QMessageBox, "critical") as error:
                QTest.mouseClick(legend.export_legend_button, Qt.LeftButton)
                assert error.call_count == 1
            pixels = render_legend([("AB", ["#ff0000", "#0000ff"])])
            swatch_colors = {pixels.pixelColor(x, y).name() for x in range(30, 73) for y in range(78, 97)}
            assert {"#ff0000", "#0000ff"}.issubset(swatch_colors)
            passed("Standalone PNG pixels match preview; segmented colors, cancelled export and unwritable destination")
            if not args.large:
                with patch("gui.dialogs.result_view_window.get_save_file_name", return_value=(str(work / "tree.png"), "")):
                    window._export_png()
                tree_image = QImage(str(work / "tree.png"))
                with patch("gui.dialogs.result_view_window.get_save_file_name", return_value=(str(work / "tree_legend.png"), "")), patch.object(QMessageBox, "critical") as error:
                    QTest.mouseClick(legend.export_tree_button, Qt.LeftButton)
                    assert not error.called, error.call_args
                combined = QImage(str(work / "tree_legend.png"))
                assert not combined.isNull() and combined.width() > tree_image.width()
                assert combined.copy(0, 0, tree_image.width(), tree_image.height()) == tree_image.convertToFormat(combined.format())
                passed("Default tree PNG unchanged; optional Tree + Legend preserves the tree pixels")
            window.close()
            assert not legend.isVisible()
            window.show()
            click(window.legend_action)
            assert legend.isVisible()
            tip_tree = Tree("((x:1,y:1):1,z:2);", format=1)
            tip_result = build_diva_result(tip_tree)
            tip_result.state_order = ["AB"]
            for node in tip_result.node_results.values():
                node.states = node.pie_labels = ["AB"]
                node.state_supports = {"AB": 100.0}
            tip_renderer = DivaResultRenderer()
            tip_renderer.set_tree(tip_tree)
            tip_renderer.set_result(tip_result)
            tip_window = ResultViewWindow()
            try:
                tip_window.set_leaf_state_context({"x": "A", "y": "B", "z": "C"})
                tip_window.set_renderer(tip_renderer)
                tip_window.set_result(tip_result)
                tip_window.show()
                tip_window.legend_action.trigger()
                for mode, color in (("independent", "#113355"), ("composition", "#dd2244"), ("biogeobears", "#663399")):
                    tip_window.range_color_combo.setCurrentIndex(tip_window.range_color_combo.findData(mode))
                    tip_window.node_info_panel.state_color_changed.emit("A", color)
                    current = tip_window._legend_dialog
                    assert dict(tip_renderer.adapter.tip_state_legend())["A"] == [color]
                    assert dict(current.entries)["A"] == [color], (mode, current.entries)
                    fresh_entries, fresh_title = tip_window._tree_legend_data()
                    assert current.image == render_legend(fresh_entries, fresh_title)
            finally:
                tip_window.close()
                tip_window.deleteLater()
            passed("Live preview and standalone image update when an edited state occurs only at tips")
            continuous = build_continuous_result(tree)
            cr = ContinuousTraitResultRenderer()
            cr.set_tree(tree.copy(method="deepcopy"))
            cr.set_result(continuous)
            window.set_renderer(cr)
            window.set_result(continuous)
            entries, title = window._tree_legend_data()
            assert entries == legend.entries and len(entries) == 6
            assert "Continuous" in title and "analysis" in title
            legend.grab().save(str(work / "continuous_legend.png"))
            passed("Parent close hides legend; reopen works; continuous results use their numeric color scale")
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            window.close()
            window.deleteLater()
            QTimer.singleShot(100, app.quit)
    QTimer.singleShot(0, exercise)
    app.exec_()
    report = {"tips": len(tree), "checks": checks, "timings": timings, "errors": errors}
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert not errors, errors


if __name__ == "__main__":
    main()
