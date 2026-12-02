"""Phase 4 rendered Windows GUI evidence; generated files stay in --workdir."""
import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    work = args.workdir.resolve()
    for folder in ("runtime", "screenshots", "inputs", "exports"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    from PyQt5.QtCore import QSettings, Qt
    from PyQt5.QtGui import QFontInfo, QImage
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from app.bootstrap import ApplicationBootstrap
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from gui.dialogs.dec_config_dialog import DECConfigDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    import gui.dialogs.result_view_window as result_module
    from application.services.spatial_data_service import SpatialDataService

    app = ApplicationBootstrap().build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    report = {"baseline": args.baseline, "font": app.font().toString(), "screenshots": [], "checks": {}}

    def shot(widget, name):
        QTest.qWait(200)
        target = work / "screenshots" / (name + ".png")
        assert widget.grab().save(str(target))
        report["screenshots"].append(str(target))

    with patch.object(file_dialog_paths, "_settings", side_effect=lambda:
                      QSettings(str(work / "settings.ini"), QSettings.IniFormat)):
        host = MainWindow()
        host.resize(1280, 800)
        host.show()
        shot(host, "main_idle")
        shutil.copytree("D:/RASP5_GUI_Audit_20260905_2333/projects", work / "project")
        project = host.project_service.open(work / "project")
        host._set_current_project(project, restore=False)
        matrices = [item for item in project.objects if item.object_type == "range_matrix"]
        for item in (matrices[0], matrices[-1]):
            host.project_explorer.select_object(item.object_id)
            QTest.qWait(100)
            table = host.workspace.stack.currentWidget()
            for width, height in ((1000, 700), (1280, 800)):
                host.resize(width, height)
                shot(host, "matrix_%s_%dx%d" % (table.rowCount(), width, height))
            host.showMaximized()
            shot(host, "matrix_%s_maximized" % table.rowCount())
            host.showNormal()
            if not args.baseline:
                report["checks"]["matrix_%s" % table.rowCount()] = {
                    "row_height": table.rowHeight(0), "font_height": table.fontMetrics().height(),
                    "name_width": table.columnWidth(1), "visible_rows": table.viewport().height() // table.rowHeight(0)}
                assert table.rowHeight(0) <= table.fontMetrics().height() + 6
                widths = [table.columnWidth(i) for i in range(table.columnCount())]
                table.setColumnWidth(1, 310)
                selected = table.selected_trait_column()
                host.resize(1120, 740)
                QTest.qWait(100)
                assert table.columnWidth(1) == 310
                assert table.selected_trait_column() == selected
                assert table.item(0, 1).toolTip() == table.item(0, 1).text()
                table.setRowHeight(0, 40)
                host.resize(1160, 760)
                QTest.qWait(100)
                assert table.rowHeight(0) == 40
        for cls in (DECConfigDialog, SBGBConfigDialog):
            dialog = cls(["A", "B", "C", "D"])
            dialog.show()
            shot(dialog, cls.__name__)
            if not args.baseline:
                assert QFontInfo(dialog.font()).family() == "Segoe UI"
            dialog.reject()
        run = next(run for run in project.runs if run.method == "DEC")
        host.project_explorer.select_run(run.run_id)
        host.project_explorer.open_button.click()
        result = host.current_result_window
        assert result is not None
        panel = result.node_info_panel
        curve_dialog = getattr(panel, "time_dialog", None)
        if curve_dialog is None:
            panel.top_tabs.setCurrentWidget(panel.time_tab)
        else:
            panel.top_tabs.setCurrentWidget(panel.info_tab)
            panel.info_tabs.setCurrentWidget(panel.info_overview_page)
        prefix = "event_overview" if curve_dialog else "time"
        for size in ((1000, 700), (1280, 800)):
            result.resize(*size)
            result.splitter.setSizes([size[0] - 360, 360])
            shot(result, "%s_%dx%d" % (prefix, *size))
        result.showMaximized()
        shot(result, prefix + "_maximized")
        if curve_dialog is not None:
            panel.legacy_time_button.click()
            shot(curve_dialog, "time_curves")
        time_panel = panel.time_panel
        rows, points = time_panel._calculate_rows(time_panel._filtered_events(), "event")
        report["time_rows"] = rows
        report["time_points"] = points
        if not args.baseline:
            assert time_panel.values_table.rowCount() > 0
            assert time_panel.diagram.y_axis_title == "Event / node weight"
            viewport = time_panel.controls_panel
            panel.top_tabs.setCurrentWidget(panel.appearance_tab)
            result.appearance_pages.setCurrentWidget(result.appearance_scale_page)
            assert result.tree_root_age.isVisible()
            for control in (time_panel.unit_time_spin, time_panel.parent_event_check):
                point = control.mapTo(viewport, control.rect().topRight())
                assert point.x() <= viewport.width(), (control, point.x(), viewport.width())
            source = Path("D:/RASP5_GUI_Phase4_20260907/baseline/gui/widgets/node_info_panel.py")
            spec = importlib.util.spec_from_file_location("phase4_original_time", str(source))
            original = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(original)
            old = original.LegacyTimePanel()
            old.set_result(time_panel.current_result, time_panel.current_node_payloads)
            with patch.object(old, "_diagram_sample_count", return_value=120), \
                 patch.object(time_panel, "_diagram_sample_count", return_value=120):
                for mode in ("event", "area"):
                    for parent in (False, True):
                        for reverse in (False, True):
                            for chart in (old, time_panel):
                                chart.parent_event_check.setChecked(parent)
                                chart.reverse_time_check.setChecked(reverse)
                            before = old._calculate_rows(old._filtered_events(), mode)
                            after = time_panel._calculate_rows(time_panel._filtered_events(), mode)
                            assert before == after, (mode, parent, reverse)
            old.close()
            report["checks"]["time_calculation"] = "Original and new rows/points identical for event/area, parent-node placement and reverse-time combinations at equal sampling."

            for mode in ("independent", "biogeobears", "composition"):
                result.range_color_combo.setCurrentIndex(result.range_color_combo.findData(mode))
                palette = deepcopy(result._display_state_colors())
                canvas = work / "exports" / (mode + "_tree.png")
                legend = work / "exports" / (mode + "_legend.png")
                with patch.object(result_module, "get_save_file_name", return_value=(str(canvas), "PNG")), \
                     patch.object(QMessageBox, "critical") as failures:
                    result._export_png()
                    assert not failures.called, failures.call_args_list
                with patch.object(result_module, "get_save_file_name", return_value=(str(legend), "PNG")), \
                     patch.object(QMessageBox, "critical") as failures:
                    result._export_png_with_legend()
                    assert not failures.called, failures.call_args_list
                image, composed = QImage(str(canvas)), QImage(str(legend))
                assert not image.isNull() and not composed.isNull()
                assert composed.width() > image.width()
                assert composed.copy(0, 0, image.width(), image.height()) == image
                assert result._display_state_colors() == palette
            selected_key = next(iter(result.standard_node_payloads))
            result._on_node_entry_clicked(selected_key)
            with patch.object(result_module, "get_save_file_name", return_value=(str(work / "exports/selected_node.png"), "PNG")), \
                 patch("gui.tree_legend_export.export_png_with_legend") as compose:
                result._export_png_with_legend()
                assert len(compose.call_args[0][2]) == len(result.node_info_panel._legend_rows_for_result())
                assert result.current_selected_clade_key == selected_key
            with patch.object(result_module, "get_save_file_name", return_value=("", "")), \
                 patch.object(result.export_service, "export_tree_png") as export:
                result._export_png()
                result._export_png_with_legend()
                assert not export.called
            with patch.object(result_module, "get_save_file_name", return_value=(str(work / "missing/fail.png"), "PNG")), \
                 patch.object(QMessageBox, "critical") as failure:
                result._export_png_with_legend()
                assert failure.called
            existing = work / "exports/keep_on_failure.png"
            existing.write_bytes(b"existing file")
            with patch.object(result_module, "get_save_file_name", return_value=(str(existing), "PNG")), \
                 patch.object(result.renderer, "export_tree_png", side_effect=RuntimeError("test render failure")), \
                 patch.object(QMessageBox, "critical") as failure:
                result._export_png_with_legend()
                assert failure.called
                assert existing.read_bytes() == b"existing file"
            report["checks"]["png_export"] = "Default tree pixels retained in optional global legend export; independent/mixed/striped palettes; cancel and invalid destination."
        result.close()
        service = SpatialDataService()
        geojson = work / "inputs/areas.geojson"
        shutil.copy2(ROOT / "data/benchmarks/dore_ponerinae/Ponerinae_7_bioregions.geojson", geojson)
        areas, issues = service.import_area_geojson(str(geojson))
        spatial = SpatialDataManagerDialog(service, project=service.build_project(areas=areas, qa_issues=issues))
        spatial.resize(1280, 800)
        spatial.show()
        spatial.tabs.setCurrentWidget(spatial.map_widget)
        spatial.map_widget.fit_button.click()
        if not args.baseline:
            for area_item in spatial.map_widget._area_items_by_code.values():
                assert area_item.pen().isCosmetic()
                assert area_item.brush().color().alpha() == 42
            spatial.showMaximized()
        shot(spatial, "spatial_boundaries")
        spatial.reject()
        host.progress_panel.set_busy_indeterminate("Running DEC")
        cancelled = []
        host.progress_panel.set_cancel_handler(lambda: cancelled.append(True))
        shot(host, "task_running")
        if not args.baseline:
            assert host.progress_panel.progress_bar.isVisible()
            assert host.progress_panel.cancel_button.isVisible()
            long_message = "Running DEC: " + "Processing a long analysis input file name and checking the next tree. " * 8
            host.progress_panel.set_progress(45, long_message)
            host.resize(1000, 700)
            shot(host, "task_long_message")
            label = host.progress_panel.label
            assert label.text() == long_message and label.toolTip() == long_message
            assert label.display_text() != long_message
            assert label.fontMetrics().horizontalAdvance(label.display_text()) <= label.contentsRect().width()
            assert host.progress_dock.allowedAreas() == Qt.BottomDockWidgetArea
            assert not host.progress_dock.toggleViewAction().isVisible()
            shot(host, "task_fixed_bottom")
            assert label.toolTip() == long_message
            assert label.display_text()
            assert label.width() >= 110
            for control in (label, host.progress_panel.cancel_button, host.progress_panel.progress_bar):
                assert control.height() >= control.minimumSizeHint().height(), (type(control).__name__, control.height(), control.minimumSizeHint().height())
            assert label.fontMetrics().horizontalAdvance(label.display_text()) <= label.contentsRect().width()
            QTest.mouseClick(host.progress_panel.cancel_button, Qt.LeftButton)
            assert cancelled == [True]
            assert not host.progress_panel.cancel_button.isEnabled()
        host.progress_panel.set_done("DEC completed")
        shot(host, "task_completed")
        if not args.baseline:
            assert not host.progress_panel.progress_bar.isVisible()
            assert not host.progress_panel.cancel_button.isVisible()
        host.progress_panel.set_error("DEC failed: invalid input. Open the task log for details.")
        shot(host, "task_failed")
        if not args.baseline:
            assert "failed" in host.progress_panel.label.text()
            assert host.progress_panel.label.isVisible()
            report["checks"]["task_panel"] = "Busy progress and cancel visible; idle/completed/failed progress hidden, message and task access retained."
        host.close()
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Phase 4 rendered evidence saved: %s" % work, flush=True)


if __name__ == "__main__":
    main()
