"""Native Qt checks for network filtering, using a copied Anolis BSM result."""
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
import traceback
from types import SimpleNamespace
import xml.etree.ElementTree as ET
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    faulthandler.enable()
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, QSettings, Qt, QTimer
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QApplication, QDialog, QStyle, QStyleOptionSlider, QWidget
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    report = {"checks": [], "timings": {}, "scale": args.scale}
    def fatal(kind, value, tb):
        report["error"] = "".join(traceback.format_exception(kind, value, tb))
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(report["error"], flush=True)
        os._exit(80)
    sys.excepthook = fatal
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "runtime/settings.ini"), QSettings.IniFormat)
    from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog

    manifest = json.loads((args.project / "rasp5-project.json").read_text(encoding="utf-8"))
    bsm = next(item for item in manifest["objects"] if item["type"] == "bsm_event_set")
    source_run = next(run for run in manifest["analysis_runs"] if run["id"] == bsm["generated_by_run_id"])
    run_path = work / "run"
    if not run_path.exists():
        shutil.copytree(str(args.project / source_run["run_directory"]), str(run_path))
    area = next(item for item in manifest["objects"] if item["type"] == "area_definition")
    shutil.copy2(str(args.project / area["path"]), str(work / "areas.geojson"))
    result = BioGeoBEARSAnalysisService(work_root=work / "unused_runs").load_existing_bsm_events(str(run_path))
    areas, issues = SpatialDataService().import_area_geojson(str(work / "areas.geojson"))
    owned = []
    errors = []
    def keep(window):
        owned.append(window)
        window.show()
        QTest.qWait(100)
        return window
    def passed(text):
        report["checks"].append(text)
        print("PASS:", text, flush=True)
    def numeric(editor, value):
        reset_clicks = QSignalSpy(editor.reset_layout_button.clicked)
        editor.threshold_edit.setFocus()
        editor.threshold_edit.selectAll()
        QTest.keyClicks(editor.threshold_edit, str(value))
        QTest.keyClick(editor.threshold_edit, Qt.Key_Return)
        QTest.qWait(70)
        assert len(reset_clicks) == 0, "Enter in threshold input activated Reset Auto Layout"
        assert editor.isVisible()
        assert editor.current_network["min_mean_per_map"] == float(value)
    def snapshot(editor):
        return deepcopy((editor.current_network["edge_rows"], editor.current_network["node_rows"], result.summary))
    def check_count(editor, total=10):
        rows = editor.current_network["edge_rows"]
        expected = [row for row in rows if row["mean_per_map"] >= editor.current_network["min_mean_per_map"]]
        expected = editor._filtered_edge_rows(expected)
        assert len(editor.edge_items) == len(expected)
        assert editor.edge_count_label.text() == "%d / %d edges | %d filtered out" % (
            len(expected), total, total - len(expected))

    def move_legend(editor):
        legend = editor._legend_item
        assert legend is not None and legend.isVisible()
        actual_widths = [row["path"].pen().widthF() for row in editor.edge_items.values()]
        assert all(any(abs(width - edge_width) < 1e-9 for edge_width in actual_widths)
                   for _, width in legend.samples)
        start = legend.pos()
        start_pixel = editor.view.mapFromScene(legend.sceneBoundingRect().center())
        end_pixel = start_pixel + QPoint(42, -26)
        viewport = editor.view.viewport()
        assert viewport.rect().contains(start_pixel) and viewport.rect().contains(end_pixel)
        QTest.mousePress(viewport, Qt.LeftButton, pos=start_pixel)
        move = QMouseEvent(QEvent.MouseMove, QPointF(end_pixel), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(viewport, move)
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=end_pixel)
        moved = legend.pos()
        assert moved.x() > start.x() and moved.y() < start.y(), (start, moved)
        assert editor.legend_positions[editor._legend_key()] == [moved.x(), moved.y()]
        return moved

    def exercise():
        try:
            from gui.dialogs.bsm_run_config_dialog import BSMRunConfigDialog
            from gui.main_window import MainWindow
            from gui.network_width_legend import NetworkWidthLegend
            owner = QWidget()
            owned.append(owner)
            item = SimpleNamespace(object_type="reconstruction_result", metadata={"method": "biogeo-rs"})
            owner._analysis_input_change_blocked = lambda: False
            owner.current_tree = None
            owner.current_project = SimpleNamespace(root_path=str(work), object_by_id=lambda _: item)
            owner.project_service = SimpleNamespace(verify_object_path=lambda *_: work / "result.json")
            owner.biogeographic_result_snapshot_service = SimpleNamespace(read=lambda *_, **__: SimpleNamespace(
                model_statistics={"artifact_path": "fitted.json"}, model_name="DEC"))
            owner.biogeo_rs_bsm_service = SimpleNamespace(select_cli=lambda _: None)
            owner._biogeo_rs_sources_options = lambda _: {}
            checked_titles = []

            def verify_dialog(dialog):
                assert not dialog.windowFlags() & Qt.WindowContextHelpButtonHint
                checked_titles.append(dialog.windowTitle())
                return QDialog.Rejected

            with patch.object(QDialog, "exec_", verify_dialog):
                MainWindow._start_biogeo_rs_bsm(owner, "fit")
                MainWindow._start_biogeo_rs_sources(owner, item)
            dialog = BSMRunConfigDialog(parent=owner)
            assert not dialog.windowFlags() & Qt.WindowContextHelpButtonHint
            assert checked_titles == ["Biogeographic Stochastic Histories", "BSM Source Allocation"]
            passed("Both BSM engines and the source-allocation dialog omit the native help button")

            for mode in ("map", "network"):
                editor = keep(BSMNetworkMapEditorDialog(result, area_records=areas))
                editor.layout_mode_combo.setCurrentIndex(editor.layout_mode_combo.findData(mode))
                QTest.qWait(100)
                assert editor.threshold_edit.text() == "0" and len(editor.edge_items) == 10
                assert len(editor.node_geometry) == 4
                if mode == "network":
                    editor.show_area_labels_check.setChecked(True)
                    editor.show_values_check.setChecked(True)
                    editor.view_fit()
                    QTest.qWait(50)
                    labels = editor.area_label_items
                    assert len(labels) == 4 and editor.area_label_size_spin.value() == 17
                    for code, node in editor.node_geometry.items():
                        bounds = labels["network:" + code].sceneBoundingRect()
                        closest_x = max(bounds.left(), min(bounds.right(), node["x"]))
                        closest_y = max(bounds.top(), min(bounds.bottom(), node["y"]))
                        assert math.hypot(closest_x-node["x"], closest_y-node["y"]) >= node["radius"] + 8
                        assert not editor._legend_item.sceneBoundingRect().intersects(bounds)
                    assert editor.grab().save(str(work / "island-labels.png"))
                    editor.show_area_labels_check.setChecked(False)
                    editor.show_values_check.setChecked(False)
                    editor.view_fit()
                science = snapshot(editor)
                nodes = deepcopy(editor.node_geometry)
                viewport = editor.view.transform()
                bounds = editor.scene.sceneRect()
                for value, expected in ((5, 0), (0.1, 8), (0.5, 2), (0, 10)):
                    numeric(editor, value)
                    assert len(editor.edge_items) == expected
                    assert editor.node_geometry == nodes and editor.view.transform() == viewport
                    assert editor.scene.sceneRect() == bounds
                    assert snapshot(editor) == science
                    check_count(editor)
                passed(mode + ": default includes 10 edges; exact thresholds, counts, nodes, viewport and science")

                editor.show_handles_check.setChecked(True)
                handle = editor.edge_items["B->A"]["handles"][0]
                handle.setPos(handle.pos() + QPointF(30, 15))
                saved = deepcopy(editor.manual_edge_layout["B->A"])
                numeric(editor, 5)
                assert "B->A" not in editor.edge_items
                numeric(editor, 0)
                assert editor.edge_layout["B->A"] == saved
                editor.show_handles_check.setChecked(False)

                slider = editor.threshold_slider
                option = QStyleOptionSlider()
                slider.initStyleOption(option)
                start = slider.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider).center()
                with patch.object(editor.network_service, "build_network", side_effect=AssertionError("Reaggregated during drag")), \
                        patch.object(editor, "_draw_areas", side_effect=AssertionError("Repainted map during drag")), \
                        patch.object(editor, "_draw_nodes", side_effect=AssertionError("Rebuilt nodes during drag")):
                    QTest.mousePress(slider, Qt.LeftButton, pos=start)
                    assert slider.isSliderDown()
                    for index in range(1, 16):
                        point = QPointF(start.x() + (slider.width() - start.x() - 10) * index / 15.0, start.y())
                        event = QMouseEvent(QEvent.MouseMove, point, Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
                        app.sendEvent(slider, event)
                        QTest.qWait(8)
                    QTest.mouseRelease(slider, Qt.LeftButton, pos=point.toPoint())
                    assert slider.value() > 800
                    check_count(editor)
                    times = []
                    for value in range(1000, -1, -50):
                        slider.setValue(value)
                        start_time = time.perf_counter()
                        editor._apply_threshold()
                        times.append(time.perf_counter() - start_time)
                        check_count(editor)
                    report["timings"][mode + "_max_filter_seconds"] = max(times)
                assert editor.edge_layout["B->A"] == saved
                assert snapshot(editor) == science
                passed(mode + ": native slider drag; cached edge-only refresh; hidden curve edits restored")

                editor.edge_percentile_edit.setText("50")
                editor.redraw()
                check_count(editor)
                # Two Anolis edges tie at the median; both remain visible.
                assert len(editor.edge_items) == (6 if mode == "network" else 10)
                editor.edge_percentile_edit.setText("0")
                editor.redraw()
                assert editor.node_geometry == nodes
                editor.show_values_check.setChecked(True)
                editor.edge_value_size_spin.setValue(16)
                auto_key = next(key for key in editor.edge_items
                                if not editor.edge_layout[key].get("label_manual"))
                auto_row = next(row for row in editor._visible_edge_rows if editor._edge_key(row) == auto_key)
                source = editor.node_geometry[auto_row["source_area"]]
                target = editor.node_geometry[auto_row["target_area"]]
                dx, dy = target["x"] - source["x"], target["y"] - source["y"]
                length = math.hypot(dx, dy)
                curve = editor.edge_layout[auto_key]["curve"]
                old_label = tuple(editor.edge_layout[auto_key]["label"])
                editor.update_edge_control(auto_key, "curve", QPointF(
                    curve[0] - 30.0 * dy / length, curve[1] + 30.0 * dx / length,
                ))
                assert not editor.edge_layout[auto_key].get("label_manual")
                assert tuple(editor.edge_layout[auto_key]["label"]) != old_label
                value_label = editor.edge_items["B->A"]["label"]
                assert value_label.font().pixelSize() == 16
                value_label.setPos(value_label.pos() + QPointF(12, -8))
                value_position = deepcopy(editor.edge_layout["B->A"]["label"])
                editor.show_area_labels_check.setChecked(True)
                editor.area_label_size_spin.setValue(15)
                assert editor.area_label_items
                area_key, area_label = next(iter(editor.area_label_items.items()))
                assert area_label.font().pixelSize() == 15
                moved_name = area_label.pos() + QPointF(18, 7)
                area_label.setPos(moved_name)
                assert area_key in editor.area_label_offsets
                editor.scene.clearSelection()
                clean = editor.preview_image()
                area_label.setSelected(True)
                assert editor.preview_image() == clean and area_label.isSelected()
                editor.redraw()
                assert editor.edge_layout["B->A"]["label"] == value_position
                assert editor.area_label_items[area_key].pos() == moved_name
                assert editor.filter_button.menu() and editor.display_button.menu()
                assert not editor.source_label.isVisible()
                editor.details_button.setChecked(True)
                assert editor.source_label.isVisible()
                editor.details_button.setChecked(False)
                editor.view_fit()
                moved = move_legend(editor)
                editor.legend_size_spin.setValue(115)
                assert editor._legend_item.pos() == moved and editor._legend_item.scale() == 1.15
                editor.show_legend_check.setChecked(False)
                assert not any(isinstance(item, NetworkWidthLegend) for item in editor.scene.items())
                editor.show_legend_check.setChecked(True)
                assert editor._legend_item.pos() == moved
                numeric(editor, 5)
                assert editor._legend_item is None
                numeric(editor, 0)
                assert editor._legend_item.pos() == moved
                editor.view_fit()
                assert editor.grab().save(str(work / (mode + "_legend_moved.png")))
                # Save and export immediately, without waiting for the slider timer.
                slider.setValue(250)
                payload = editor.build_layout_payload()
                assert not editor._threshold_timer.isActive()
                assert float(payload["controls"]["min_mean_per_map"]) == editor.current_network["min_mean_per_map"]
                slider.setValue(350)
                assert editor.preview_image().save(str(work / (mode + "_export.png")))
                svg_path = work / (mode + "_export.svg")
                pdf_path = work / (mode + "_export.pdf")
                editor.show_handles_check.setChecked(True)
                editor.export_svg_to_path(svg_path)
                editor.export_pdf_to_path(pdf_path)
                assert ET.parse(svg_path).getroot().tag.endswith("svg")
                assert "Mean dispersal events / map" in svg_path.read_text(encoding="utf-8")
                assert pdf_path.read_bytes().startswith(b"%PDF-")
                assert all(handle.isVisible() for items in editor.edge_items.values()
                           for handle in items.get("handles", []))
                editor.show_handles_check.setChecked(False)
                saved = deepcopy(editor.manual_edge_layout["B->A"])
                check_count(editor)
                assert not editor._threshold_timer.isActive()
                path = work / (mode + "_layout.json")
                editor.save_layout_to_path(path)
                restored = keep(BSMNetworkMapEditorDialog(result, area_records=areas, initial_layout_path=str(path)))
                assert restored.threshold_edit.text() == editor.threshold_edit.text()
                assert restored.threshold_slider.value() == editor.threshold_slider.value()
                assert restored.edge_layout["B->A"] == saved
                assert restored.edge_value_size_spin.value() == 16
                assert restored.area_label_size_spin.value() == 15
                assert restored.area_label_items[area_key].pos() == moved_name
                assert restored._legend_item.pos() == moved
                assert restored.legend_size_spin.value() == 115
                check_count(restored)
                legacy = json.loads(path.read_text(encoding="utf-8"))
                v4 = deepcopy(legacy)
                v4["version"] = 4
                for key in restored.area_label_items:
                    v4["area_label_offsets"][key] = [18, 7] if key == area_key else [0, 0]
                path.write_text(json.dumps(v4), encoding="utf-8")
                restored.load_layout_from_path(path)
                manual = restored.area_label_items[area_key]
                assert manual.pos() == manual.offset_origin + QPointF(18, 7)
                assert all(it.pos() == it.auto_position for k, it in restored.area_label_items.items() if k != area_key)
                restored.reset_names_button.click()
                assert all(it.pos() == it.auto_position for it in restored.area_label_items.values())
                assert restored._legend_item.pos() == moved and restored.edge_layout["B->A"] == saved
                legacy["version"] = 2
                legacy.pop("area_label_offsets")
                legacy.pop("legend_positions")
                legacy["controls"].pop("edge_value_size")
                legacy["controls"].pop("area_label_size")
                legacy["controls"].pop("show_legend")
                legacy["controls"].pop("legend_size")
                legacy["controls"]["min_mean_per_map"] = "5"
                path.write_text(json.dumps(legacy), encoding="utf-8")
                restored.load_layout_from_path(path)
                assert restored.threshold_edit.text() == "5" and len(restored.edge_items) == 0
                assert restored.threshold_slider.value() == 1000
                assert restored.edge_value_size_spin.value() == 10
                assert restored.area_label_size_spin.value() == 11
                assert not restored.area_label_offsets
                assert not restored.legend_positions and restored.legend_size_spin.value() == 100
                numeric(restored, 0)
                restored.view_fit()
                legend = restored._legend_item
                assert legend is not None and restored.scene.sceneRect().contains(legend.sceneBoundingRect())
                legend_in_view = restored.view.mapFromScene(legend.sceneBoundingRect()).boundingRect()
                assert restored.view.viewport().rect().contains(legend_in_view), legend_in_view
                if mode == "map":
                    restored.threshold_slider.setValue(250)
                    assert restored._threshold_timer.isActive()
                    restored.width_scale_spin.setValue(2)
                    assert not restored._threshold_timer.isActive()
                    assert sum(isinstance(item, NetworkWidthLegend) for item in restored.scene.items()) == 1
                    check_count(restored)
                passed(mode + ": percentile counts, immediate save/export, old thresholds and manual layouts preserved")
                passed(mode + ": native legend drag, resize, show/hide, filtering, layout save/reopen, and exports")

                numeric(editor, 0)
                editor.include_anagenetic_check.setChecked(False)
                assert not editor.edge_items and not editor.threshold_slider.isEnabled()
                assert "selected event types" in editor.edge_count_label.text()
                editor.include_anagenetic_check.setChecked(True)
                assert len(editor.edge_items) == 10 and editor.threshold_slider.isEnabled()
                for width, height in ((960, 700), (1280, 800)):
                    editor.resize(width, height)
                    QTest.qWait(100)
                    QTest.mouseClick(editor.fit_button, Qt.LeftButton)
                    QTest.qWait(50)
                    assert editor.width() == width
                    for control in (editor.threshold_slider, editor.threshold_edit, editor.edge_count_label):
                        assert editor.rect().contains(control.mapTo(editor, control.rect().topLeft()))
                        assert editor.rect().contains(control.mapTo(editor, control.rect().bottomRight()))
                    assert editor.view.height() > height * 0.6
                    assert editor.grab().save(str(work / ("%s_%d.png" % (mode, width))))
                passed(mode + ": empty selection distinguished from filtering; 960/1280-width layout")
                editor.threshold_slider.setValue(200)
                editor.close()
                editor.deleteLater()
                QTest.qWait(80)
                owned.remove(editor)
            empty = keep(BSMNetworkMapEditorDialog(None))
            assert not empty.threshold_slider.isEnabled()
            assert not empty.edge_items
            passed("Empty result and closing with a pending filter timer remain usable")
            for origin, target in (("map", "network"), ("network", "map")):
                fast = keep(BSMNetworkMapEditorDialog(result, area_records=areas))
                reference = keep(BSMNetworkMapEditorDialog(result, area_records=areas))
                for editor in (fast, reference):
                    editor.layout_mode_combo.setCurrentIndex(editor.layout_mode_combo.findData(origin))
                fast.threshold_slider.setValue(250)
                value = fast.threshold_edit.text()
                assert fast._threshold_timer.isActive()
                fast.layout_mode_combo.setCurrentIndex(fast.layout_mode_combo.findData(target))
                numeric(reference, value)
                reference.layout_mode_combo.setCurrentIndex(reference.layout_mode_combo.findData(target))
                assert not fast._threshold_timer.isActive()
                assert fast.node_geometry == reference.node_geometry
                assert fast.edge_layout == reference.edge_layout, "Pending filter used the previous layout's coordinates"
                check_count(fast)
            passed("Changing layout with a queued slider refresh matches a fully applied filter")
            fast = keep(BSMNetworkMapEditorDialog(result, area_records=areas))
            reference = keep(BSMNetworkMapEditorDialog(result, area_records=areas))
            fast.threshold_slider.setValue(250)
            value = fast.threshold_edit.text()
            fast.projection_combo.setCurrentIndex(fast.projection_combo.findData("robinson"))
            numeric(reference, value)
            reference.projection_combo.setCurrentIndex(reference.projection_combo.findData("robinson"))
            assert fast.edge_layout == reference.edge_layout
            assert fast.node_geometry == reference.node_geometry
            passed("Changing projection with a queued filter uses the new projection coordinates")

            fast.view_fit()
            robinson = move_legend(fast)
            fast.projection_combo.setCurrentIndex(fast.projection_combo.findData("equirectangular"))
            assert fast._legend_key() == "map:equirectangular" and fast._legend_item is not None
            fast.projection_combo.setCurrentIndex(fast.projection_combo.findData("robinson"))
            assert fast._legend_item.pos() == robinson
            fast.reset_legend_button.click()
            assert "map:robinson" not in fast.legend_positions
            passed("Legend placement is separate per projection and can be reset")

            partial = keep(BSMNetworkMapEditorDialog(result, area_records=areas[:2]))
            assert len(partial.edge_items) == 2
            assert partial.edge_count_label.text() == "2 / 10 edges | 0 filtered out | 8 unmapped"
            numeric(partial, 5)
            assert partial.edge_count_label.text() == "0 / 10 edges | 10 filtered out"
            partial.layout_mode_combo.setCurrentIndex(partial.layout_mode_combo.findData("network"))
            numeric(partial, 0)
            check_count(partial)
            missing = keep(BSMNetworkMapEditorDialog(result))
            missing.layout_mode_combo.setCurrentIndex(missing.layout_mode_combo.findData("map"))
            assert missing.edge_count_label.text() == "0 / 10 edges | 0 filtered out | 10 unmapped"
            passed("Map count distinguishes rendered, filtered and missing-coordinate edges")
        except Exception:
            errors.append(traceback.format_exc())
            print(errors[-1], flush=True)
        finally:
            for window in owned:
                window.close()
                window.deleteLater()
            QTimer.singleShot(100, app.quit)
    QTimer.singleShot(0, exercise)
    app.exec_()
    report["errors"] = errors
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    assert not errors, errors


if __name__ == "__main__":
    main()
