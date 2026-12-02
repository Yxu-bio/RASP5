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
from xml.etree import ElementTree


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
    from PyQt5.QtGui import QColor, QImage, QPainter
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox, QWidget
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
    from gui.tree_legend_export import render_legend, save_legend_svg
    from infrastructure.tree.composite_range_pie_face import _ClassicRangeRingItem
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
        if action is window.legend_action:
            window.node_info_panel.top_tabs.setCurrentWidget(window.node_info_panel.appearance_tab)
            window.appearance_pages.setCurrentWidget(window.appearance_legend_page)
            assert window.legend_preview_button.isEnabled() and window.legend_preview_button.isVisible()
            QTest.mouseClick(window.legend_preview_button, Qt.LeftButton)
            QTest.qWait(30)
            window.appearance_pages.setCurrentWidget(window.appearance_style_page)
            return
        assert action is window.circular_tree_action
        window.show_tree_settings(window.appearance_layout_page)
        QTest.keyClick(window.tree_shape, Qt.Key_Up if action.isChecked() else Qt.Key_Down)
        QTest.qWait(30)

    def exercise():
        try:
            QTest.qWait(100)
            assert not window.legend_action.isEnabled()
            assert "Add Legend to Canvas" not in [action.text() for action in window.export_menu.actions()]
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
            QTest.qWait(60)
            assert [window.node_info_panel.top_tabs.tabText(i) for i in range(window.node_info_panel.top_tabs.count())] == [
                "Tree", "Nodes", "Info"
            ]
            window.show_tree_settings(window.appearance_style_page)
            assert window.node_info_panel.top_tabs.currentWidget() is window.node_info_panel.appearance_tab
            assert window.layout_editor.size_controls.isVisible()
            assert window.range_color_combo.isVisible()
            color_table = window.node_info_panel.color_table
            color_row = next(i for i in range(color_table.rowCount()) if color_table.item(i, 0).text() == "A")
            color_table.setCurrentCell(color_row, 0)
            assert window.node_info_panel.edit_color_button.isEnabled()
            with patch("gui.widgets.node_info_panel.QColorDialog.getColor", return_value=QColor("#bd4312")):
                QTest.mouseClick(window.node_info_panel.edit_color_button, Qt.LeftButton)
            assert result.independent_state_colors["A"] == "#bd4312"
            assert dict(window._tree_legend_data()[0])["A"] == ["#bd4312"]
            passed("Appearance groups symbol style, color mapping, size and figure legend in one pane")
            assert window.node_symbol_combo.isVisible()
            assert window.node_symbol_combo.currentData() == "pie"
            window.node_symbol_combo.setCurrentIndex(window.node_symbol_combo.findData("ring"))
            assert renderer.adapter._node_symbol_mode == "ring"
            QTest.qWait(60)
            window.grab().save(str(work / "classic_ring_ui.png"))
            window.resize(1200, 800)
            QTest.qWait(80)
            assert window.node_symbol_combo.isVisible()
            window.grab().save(str(work / "classic_ring_ui_1200.png"))
            window.resize(1400, 920)
            QTest.qWait(60)
            if not args.large:
                view = window.tree_panel.tree_widget
                rings = [item for item in view.scene().items() if isinstance(item, _ClassicRangeRingItem)]
                assert rings
                target = view.mapFromScene(rings[0].sceneBoundingRect().center())
                QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=target)
                QTest.qWait(60)
                assert window.current_selected_clade_key
            ring_payload = window.figure_payload()
            assert ring_payload["controls"]["node_symbol_mode"] == "ring"
            if not args.large:
                ring_svg = work / "classic_ring.svg"
                renderer.export_tree_svg(str(ring_svg))
                ring_root = ElementTree.parse(ring_svg).getroot()
                ring_text = [element.text for element in ring_root.iter() if element.tag.endswith("}text")]
                assert str(next(iter(result.node_results.values())).diva_node_id) in ring_text
                assert not any(element.tag.endswith("}image") for element in ring_root.iter())
            window.node_symbol_combo.setCurrentIndex(window.node_symbol_combo.findData("pie"))
            assert renderer.adapter._node_symbol_mode == "pie"
            window.apply_figure_payload(ring_payload)
            assert window.node_symbol_combo.currentData() == "ring"
            assert renderer.adapter._node_symbol_mode == "ring"
            legacy_payload = deepcopy(ring_payload)
            legacy_payload["controls"].pop("node_symbol_mode")
            window.apply_figure_payload(legacy_payload)
            assert window.node_symbol_combo.currentData() == "pie"
            assert renderer.adapter._node_symbol_mode == "pie"
            passed("Classic rings switch without changing results; saved and older tree figures restore correctly")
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
                assert legend.rect().contains(legend.export_legend_button.geometry())
                assert legend.rect().contains(legend.export_legend_button.geometry())
                legend.grab().save(str(work / ("legend_%s.png" % size[0])))
            with patch("gui.dialogs.tree_legend_dialog.get_save_file_name", return_value=(str(work / "legend"), "")):
                QTest.mouseClick(legend.export_legend_button, Qt.LeftButton)
            exported = QImage(str(work / "legend.png"))
            assert not exported.isNull() and exported == legend.image
            with patch("gui.dialogs.tree_legend_dialog.get_save_file_name", return_value=(str(work / "legend"), "")):
                legend.export_legend_svg_action.trigger()
            svg_root = ElementTree.parse(work / "legend.svg").getroot()
            svg_tags = [element.tag.rsplit("}", 1)[-1] for element in svg_root.iter()]
            svg_text = [element.text for element in svg_root.iter() if element.tag.endswith("}text")]
            assert "image" not in svg_tags and ("path" in svg_tags or "rect" in svg_tags)
            assert legend.title in svg_text
            assert {label for label, _ in legend.entries}.issubset(svg_text)
            assert "#dd1122" in (work / "legend.svg").read_text(encoding="utf-8")
            save_legend_svg([("AB", ["#ff0000", "#0000ff"])], "Split legend", work / "split.svg")
            split_svg = (work / "split.svg").read_text(encoding="utf-8")
            split_tags = [element.tag.rsplit("}", 1)[-1]
                          for element in ElementTree.fromstring(split_svg).iter()]
            assert "image" not in split_tags and "path" in split_tags
            assert "#ff0000" in split_svg and "#0000ff" in split_svg
            passed("Legend SVG keeps labels and segmented color swatches as editable vectors")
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
                tree_svg = work / "tree.svg"
                renderer.export_tree_svg(str(tree_svg))
                tree_root = ElementTree.parse(tree_svg).getroot()
                tree_tags = [element.tag.rsplit("}", 1)[-1] for element in tree_root.iter()]
                assert "image" not in tree_tags and "text" in tree_tags
                assert "path" in tree_tags or "circle" in tree_tags
                passed("Result tree SVG retains separate text, branches and pie graphics")
                mixed = build_diva_result(tree)
                root_key = "|".join(sorted(tree.get_leaf_names()))
                root_node = mixed.node_results[root_key]
                root_node.pie_labels = ["A", "B"]
                root_node.pie_percents = [55.0, 45.0]
                mixed.independent_state_colors.update({"A": "#d84632", "B": "#356ab6"})
                ring_renderer = DivaResultRenderer()
                ring_renderer.set_tree(tree.copy(method="deepcopy"))
                ring_renderer.set_result(mixed)
                ring_renderer.adapter.set_node_symbol_mode("ring")
                for circular in (False, True):
                    ring_renderer.set_circular_enabled(circular)
                    path = work / ("classic_ring_circular.svg" if circular else "classic_ring_rectangular.svg")
                    ring_renderer.export_tree_svg(str(path))
                    xml = path.read_text(encoding="utf-8")
                    labels = [element.text for element in ElementTree.fromstring(xml).iter()
                              if element.tag.endswith("}text")]
                    assert "#d84632" in xml and "#356ab6" in xml
                    assert str(root_node.diva_node_id) in labels and "<image" not in xml
                assert root_node.pie_percents == [55.0, 45.0]
                root_node.pie_labels = ["AB", "A"]
                ring_renderer.set_range_color_mode("composition")
                striped_ring = work / "classic_ring_composition.svg"
                ring_renderer.export_tree_svg(str(striped_ring))
                striped_xml = striped_ring.read_text(encoding="utf-8")
                assert all(color in striped_xml for color in (mixed.area_colors["A"], mixed.area_colors["B"]))
                assert "<image" not in striped_xml
                unsupported_tree = Tree("(NoDataA:1,NoDataB:1);", format=1)
                unsupported = build_diva_result(unsupported_tree)
                unsupported_node = next(iter(unsupported.node_results.values()))
                unsupported_node.pie_percents = []
                unsupported_node.pie_labels = []
                unsupported_renderer = DivaResultRenderer()
                unsupported_renderer.set_tree(unsupported_tree)
                unsupported_renderer.set_result(unsupported)
                unsupported_renderer.adapter.set_node_symbol_mode("ring")
                neutral_svg = work / "classic_ring_no_support.svg"
                unsupported_renderer.export_tree_svg(str(neutral_svg))
                neutral_xml = neutral_svg.read_text(encoding="utf-8")
                neutral_labels = [element.text for element in ElementTree.fromstring(neutral_xml).iter()
                                  if element.tag.endswith("}text")]
                assert str(unsupported_node.diva_node_id) in neutral_labels
                assert "#e4e4e4" in neutral_xml
                passed("Classic rings retain two-state probabilities, colors and node IDs in both tree layouts")
                dense_ring = _ClassicRangeRingItem(
                    [60.0] + [2.0] * 20,
                    160, 160,
                    [[color] for color in (["#4daf4a"] + ["#e41a1c", "#377eb8"] * 10)],
                    "70", line_color="#555555",
                )
                dense_image = QImage(160, 160, QImage.Format_ARGB32_Premultiplied)
                dense_image.fill(Qt.transparent)
                painter = QPainter(dense_image)
                dense_ring.paint(painter, None, None)
                painter.end()
                dense_image.save(str(work / "classic_ring_dense.png"))
                assert not any(
                    dense_image.pixelColor(x, y) == QColor("#ffffff")
                    for y in range(160) for x in range(160)
                    if 52 ** 2 < (x - 80) ** 2 + (y - 80) ** 2 < 75 ** 2
                )
                passed("Dense ring sectors contain no artificial white separator wedges")
                with patch("gui.dialogs.result_view_window.get_save_file_name", return_value=(str(work / "tree.png"), "")):
                    window._export_png()
                tree_image = QImage(str(work / "tree.png"))
                window.show_tree_settings(window.appearance_legend_page)
                if not window.legend_action.isChecked():
                    QTest.mouseClick(window.legend_button, Qt.LeftButton)
                assert renderer.adapter.layout_root()._rasp_canvas_legend_item.isVisible()
                with patch("gui.dialogs.result_view_window.get_save_file_name", return_value=(str(work / "tree_legend.png"), "")), patch.object(QMessageBox, "critical") as error:
                    window._export_png()
                    assert not error.called, error.call_args
                combined = QImage(str(work / "tree_legend.png"))
                assert not combined.isNull() and combined != tree_image
                passed("The Legend page controls the canvas legend; ordinary PNG export includes it")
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
                tip_window._show_tree_legend()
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
            QTest.qWait(60)
            assert not window.node_symbol_combo.isVisible()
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
