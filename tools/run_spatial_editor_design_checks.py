"""Native Qt layout/interaction checks without taking desktop focus; artifacts in --workdir."""
import argparse
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--scale", default="1")
    parser.add_argument("--before", type=Path)
    args = parser.parse_args()
    work = args.workdir.resolve()
    for name in ("runtime", "screenshots", "inputs", "exports", "fixture"):
        (work / name).mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QObject, QEvent, QPointF, QSettings, Qt, QTimer
    from PyQt5.QtGui import QColor
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QDialogButtonBox, QMessageBox, QPushButton, QWidget
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class HiddenWindows(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = HiddenWindows(app)
    app.installEventFilter(hidden)
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "runtime/settings.ini"), QSettings.IniFormat)
    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog
    from gui.dialogs.sdec_config_dialog import SDECConfigDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
    from gui.dialogs.sdiva_config_dialog import SDivaConfigDialog
    from gui.dialogs.bsm_run_config_dialog import BSMRunConfigDialog
    from tools import run_phase2_spatial_checks as phase2
    from gui.main_window import MainWindow
    report = {"scale": args.scale, "checks": [], "screenshots": [], "durations": {}}

    def passed(text):
        report["checks"].append(text)
        print("PASS: " + text, flush=True)

    def capture(widget, name):
        QTest.qWait(120)
        path = work / "screenshots" / (name + ".png")
        assert widget.grab().save(str(path))
        report["screenshots"].append(str(path))

    def inside(widget, container):
        assert widget.isVisible(), widget
        assert container.rect().contains(widget.mapTo(container, widget.rect().topLeft()))
        assert container.rect().contains(widget.mapTo(container, widget.rect().bottomRight())), widget

    def buttons_fit(container):
        for button in container.findChildren(QPushButton):
            if button.isVisible():
                inside(button, container)
                assert button.width() >= button.sizeHint().width(), button.text()

    def prior_class(filename, name):
        spec = importlib.util.spec_from_file_location("before_" + name, str(args.before / "gui/dialogs" / filename))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return getattr(module, name)

    host = MainWindow()
    names = ("ponerinae_occurrences_subset_1000.csv", "Ponerinae_7_bioregions.geojson", "taxa_bioregions_7areas_matrix.csv")
    for name in names:
        shutil.copy2(str(root / "data/benchmarks/dore_ponerinae" / name), str(work / "inputs" / name))
    target = host.matrix_reader.read(str(work / "inputs" / names[2]))
    dialog = SpatialDataManagerDialog(SpatialDataService(), matrix_taxa=target.taxa_names,
        matching_source_names={"active_matrix": names[2]}, apply_matrix_callback=lambda matrix: None, parent=host)
    dialog.resize(1120, 800)
    dialog.show()
    capture(dialog, "spatial_empty")
    text = dialog.encode_button.grab().toImage()
    assert sum(QColor(text.pixel(x, y)).lightness() > 220 for x in range(text.width())
               for y in range(text.height())) > 20, "Button font rendering is blank"

    def wait_worker(attribute):
        start = time.monotonic()
        while getattr(dialog, attribute) is not None:
            assert time.monotonic() - start < 120, attribute
            QTest.qWait(30)
        report["durations"][attribute] = round(time.monotonic() - start, 3)

    with patch.object(QMessageBox, "information"), patch.object(QMessageBox, "warning") as warnings, \
            patch.object(QMessageBox, "critical") as failures:
        for name, button, worker in ((names[0], dialog.load_occurrences_button, "occurrence_import_worker"),
                                    (names[1], dialog.load_areas_button, "area_import_worker")):
            with patch.object(dialog, "_open_file_name", return_value=(str(work / "inputs" / name), "")):
                QTest.mouseClick(button, Qt.LeftButton)
                wait_worker(worker)
        QTest.mouseClick(dialog.encode_button, Qt.LeftButton)
        wait_worker("encoding_worker")
        assert not warnings.called and not failures.called, (warnings.call_args_list, failures.call_args_list)
        project = dialog.project()
        assert len(project.occurrences) == 1000
        assert len(project.areas) == 7
        assert len(project.encoded_matrix.taxa_names) == 95
        assert "1 empty ranges" in dialog.readiness_label.text()
        for width, height in ((960, 700), (1120, 800)):
            dialog.resize(width, height)
            for tab in (0, 1):
                dialog.command_tabs.setCurrentIndex(tab)
                capture(dialog, "spatial_commands_%d_%d" % (tab, width))
                assert dialog.width() == width and dialog.height() == height
                assert dialog.command_scroll.verticalScrollBar().maximum() == 0
                buttons_fit(dialog.command_tabs)
                for button in dialog.command_tabs.currentWidget().findChildren(QPushButton):
                    inside(button, dialog.command_scroll.viewport())
        dialog.command_tabs.setCurrentIndex(0)
        QTest.mouseClick(dialog.review_qa_button, Qt.LeftButton)
        dialog.qa_filter.setCurrentText("Empty range")
        assert dialog.qa_table.rowCount() == 1
        dialog.qa_filter.setCurrentText("Unassigned coordinate")
        assert dialog.qa_table.rowCount() == 10
        capture(dialog, "spatial_QA")
        path = work / "exports/encoded.csv"
        with patch.object(dialog, "_save_file_name", return_value=(str(path), "")):
            QTest.mouseClick(dialog.export_button, Qt.LeftButton)
        assert path.is_file() and path.stat().st_size > 0
        dialog.tabs.setCurrentWidget(dialog.map_widget)
        dialog.map_widget.fit_button.click()
        capture(dialog, "spatial_map")
        map_view = dialog.map_widget
        assert map_view.drawn_area_count() == 7 and map_view.drawn_point_count() == 1000
        assert map_view.view.height() >= 240, map_view.view.size()
        for size in ((960, 700), (1120, 800)):
            dialog.resize(*size)
            capture(dialog, "spatial_map_%d" % size[0])
            assert dialog.width() == size[0] and dialog.height() == size[1], dialog.size()
            for checkbox in map_view.status_filter_checkboxes.values():
                inside(checkbox, map_view)
                assert checkbox.width() >= checkbox.sizeHint().width(), checkbox.text()
            for status, checkbox in map_view.status_filter_checkboxes.items():
                swatch = checkbox.icon().pixmap(12, 12).toImage()
                assert swatch.pixelColor(swatch.width() // 2, swatch.height() // 2) == map_view.STATUS_COLORS[status]
        map_view.status_filter_checkboxes["matched"].setChecked(False)
        assert map_view.drawn_point_count() == 10
        map_view.status_filter_checkboxes["matched"].setChecked(True)
        assert map_view.drawn_point_count() == 1000
        assert map_view.select_point_by_row_index(2)
        assert "Pseudoponera_stigma" in map_view.info_text.toPlainText()
        dialog.showMaximized()
        capture(dialog, "spatial_maximized")
        dialog.reject()
    passed("Dore 1000 records / 7 areas: real import and encode workers, 95 taxa, QA, CSV export; both command tabs fit 960/1120 widths")

    result, unused = phase2._check_parser_and_event_table(work / "fixture", app)
    areas, matrix = phase2._build_spatial_inputs()
    editor = BSMNetworkMapEditorDialog(result, area_records=areas, range_matrix=matrix, project_save_enabled=True)
    editor.threshold_edit.setText("0")
    editor.refresh_network(reset_layout=False)
    editor.show()
    if args.before:
        old = prior_class("bsm_network_map_editor_dialog.py", "BSMNetworkMapEditorDialog")(
            result, area_records=areas, range_matrix=matrix)
        old.threshold_edit.setText("0")
        old.refresh_network(reset_layout=False)
        assert old.current_network == editor.current_network
        assert old.node_geometry == editor.node_geometry
        assert old.edge_layout == editor.edge_layout
        old.reject()
    for mode in ("map", "network"):
        phase2._set_combo_data(editor.layout_mode_combo, mode)
        QTest.qWait(80)
        assert len(editor._visible_edge_rows) == 5
        editor.show_handles_check.setChecked(True)
        QTest.qWait(80)
        handle = next(item for item in editor.scene.items() if type(item).__name__ == "_ControlHandle" and item.role == "curve")
        handle.setPos(handle.pos() + QPointF(25, 15))
        saved = deepcopy(editor.manual_edge_layout)
        geometry = deepcopy(editor.edge_layout)
        editor.width_scale_spin.setValue(1.5 if mode == "map" else 2.0)
        editor.show_values_check.setChecked(True)
        editor.show_area_labels_check.setChecked(True)
        QTest.mouseClick(editor.fit_button, Qt.LeftButton)
        QTest.mouseClick(editor.details_button, Qt.LeftButton)
        QTest.mouseClick(editor.details_button, Qt.LeftButton)
        assert all(phase2._layout_signature(editor.manual_edge_layout[key]) == phase2._layout_signature(value)
                   for key, value in saved.items()), mode + " manual curve coordinates changed"
        assert {key: phase2._layout_signature(value) for key, value in geometry.items()} == {
            key: phase2._layout_signature(value) for key, value in editor.edge_layout.items()}, (mode, geometry, editor.edge_layout)
        editor.show_handles_check.setChecked(False)
        for width, height in ((1000, 700), (1280, 800)):
            editor.resize(width, height)
            capture(editor, "bsm_%s_%d" % (mode, width))
            assert editor.width() == width and editor.height() == height
            buttons_fit(editor)
            for control in (editor.width_scale_spin, editor.width_scale_label, editor.fit_button):
                inside(control, editor)
            assert editor.view.height() > editor.height() * 0.60
        png = editor.preview_image()
        assert not png.isNull()
        assert png.save(str(work / "exports" / (mode + ".png")))
        assert all(phase2._layout_signature(editor.manual_edge_layout[key]) == phase2._layout_signature(value)
                   for key, value in saved.items())
        assert {key: phase2._layout_signature(value) for key, value in geometry.items()} == {
            key: phase2._layout_signature(value) for key, value in editor.edge_layout.items()}
    editor.reject()
    phase2._check_network_editor(work / "fixture", app, result, areas, matrix)
    passed("Map/circle: curve edits survive width/labels/details/fit/resize/export; existing layout save/load regression; baseline graph data and geometry unchanged")

    for cls, filename in ((SDECConfigDialog, "sdec_config_dialog.py"), (SBGBConfigDialog, "sbgb_config_dialog.py"),
                          (SDivaConfigDialog, "sdiva_config_dialog.py"), (BSMRunConfigDialog, "bsm_run_config_dialog.py")):
        parameters = () if cls == BSMRunConfigDialog else (["A", "B", "C", "D"],)
        config = cls(*parameters)
        value = config.values if cls == BSMRunConfigDialog else config.config
        initial = deepcopy(value())
        if args.before:
            old = prior_class(filename, cls.__name__)(*parameters)
            assert (old.values() if cls == BSMRunConfigDialog else old.config()) == initial
            old.reject()
        config.show()
        for width, height in ((900, 650), (1100, 760)):
            config.resize(width, height)
            capture(config, "%s_%d" % (cls.__name__, width))
            buttons_fit(config)
        box = getattr(config, "button_box", getattr(config, "buttons", None))
        run = box.button(QDialogButtonBox.Ok) if box is not None else config.ok_button
        cancel = box.button(QDialogButtonBox.Cancel) if box is not None else config.cancel_button
        assert run.property("primary") and not run.icon().isNull() and not cancel.icon().isNull()
        assert value() == initial
        QTest.mouseClick(cancel, Qt.LeftButton)
        assert not config.isVisible()
    passed("DEC/BGB/DIVA/BSM: Run/Cancel icons, primary action, small/normal rendering; configuration defaults equal pre-change baseline")
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    QTimer.singleShot(0, app.quit)
    assert app.exec_() == 0


if __name__ == "__main__":
    main()
