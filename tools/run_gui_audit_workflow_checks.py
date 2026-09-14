"""Visible Qt regression for audit F06-F13. All artifacts live in --workdir."""
import argparse
import csv
import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--source-project", type=Path, required=True)
    parser.add_argument("--visible", action="store_true")
    args = parser.parse_args()
    work = args.workdir.resolve()
    for folder in ("runtime", "screenshots", "inputs", "exports", "phase2"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows" if args.visible else "offscreen"
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")

    from PyQt5.QtCore import QPointF, QSettings, Qt, QTimer
    from PyQt5.QtGui import QFont, QFontDatabase
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QLineEdit, QMessageBox
    from application.services.spatial_data_service import SpatialDataService
    from domain.models.spatial_data import EncodedOccurrenceAuditRow
    from gui import file_dialog_paths as paths
    from gui.main_window import MainWindow
    from gui.dialogs.dec_config_dialog import DECConfigDialog
    from gui.dialogs.sdec_config_dialog import SDECConfigDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
    from gui.dialogs.bsm_run_config_dialog import BSMRunConfigDialog
    from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog
    from gui.dialogs.bsm_event_table_dialog import BSMEventTableDialog
    from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    from tools import run_phase2_spatial_checks as phase2

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if not args.visible:
        for font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf", "msyh.ttc"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    app.setFont(QFont("Segoe UI", 10))
    settings = QSettings(str(work / "file_dialogs.ini"), QSettings.IniFormat)
    report = {"platform": app.platformName(), "checks": {}, "screenshots": []}

    def settle():
        QTest.qWait(150)

    def capture(widget, name):
        settle()
        target = work / "screenshots" / (name + ".png")
        assert widget.grab().save(str(target))
        report["screenshots"].append(str(target))

    def choose(combo, value):
        index = combo.findData(value)
        assert index >= 0, value
        combo.setCurrentIndex(index)

    def click(button):
        QTest.mouseClick(button, Qt.LeftButton)
        settle()

    with patch.object(paths, "_settings", return_value=settings):
        host = MainWindow()
        host.resize(1280, 800)
        host.show()
        capture(host, "F08_no_project")
        assert host.workspace.project_buttons["New Project..."].isVisible()
        assert not host.project_explorer.new_analysis_button.isEnabled()
        project = host.project_service.create(work / "empty_project", name="Audit workflow")
        host._set_current_project(project, restore=False)
        capture(host, "F08_empty_project")
        assert host.workspace.project_buttons["Import Tree..."].isVisible()
        assert not host.project_explorer.new_analysis_button.isEnabled()
        with patch.object(host, "_choose_file", return_value=""):
            click(host.workspace.project_buttons["Import Tree..."])
        assert not project.objects
        data = ROOT / "data/benchmarks/psychotria"
        for filename in ("Psychotria.tree", "distribution.csv"):
            shutil.copy2(data / filename, work / "inputs" / filename)
        tree = host._import_and_load_tree(str(work / "inputs/Psychotria.tree"))
        assert not host.project_explorer.new_analysis_button.isEnabled()
        matrix_item = host._import_and_load_matrix(str(work / "inputs/distribution.csv"))
        assert host.project_explorer.new_analysis_button.isEnabled()
        report["checks"]["F08"] = "Visible project/import actions; cancel keeps empty project; analysis enabled after tree + matrix only."

        # Exercise actual Qt file dialogs, without invoking the known-broken CU capture API.
        dialog_observations = []
        def handle_file_dialog(selected, accept, name):
            dialog = app.activeModalWidget()
            assert isinstance(dialog, QFileDialog)
            dialog_observations.append(dialog.directory().absolutePath())
            capture(dialog, name)
            if accept:
                if selected is not None:
                    entry = dialog.findChild(QLineEdit, "fileNameEdit")
                    entry.setFocus()
                    entry.setText(str(selected))
                dialog.accept()
            else:
                dialog.reject()
        QTimer.singleShot(200, lambda: handle_file_dialog(work / "inputs/Psychotria.tree", True, "F07_import_dialog"))
        selected = host._choose_file("Import tree", "Trees (*.tree)")
        assert Path(selected) == work / "inputs/Psychotria.tree"
        assert Path(dialog_observations[0]) == Path(project.root_path)
        assert Path(paths.initial_path(host, "import")) == work / "inputs"
        export_initial = Path(paths.initial_path(host, "export"))
        assert export_initial != work / "inputs"
        QTimer.singleShot(200, lambda: handle_file_dialog("", False, "F07_cancel_import"))
        assert host._choose_file("Import matrix", "CSV (*.csv)") == ""
        assert Path(paths.initial_path(host, "import")) == work / "inputs"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(work / "exports/tree.png"), "PNG")):
            paths.get_save_file_name(host, "Export", "tree.png", "PNG (*.png)")
        assert Path(paths.initial_path(host, "export")) == work / "exports"
        assert Path(paths.initial_path(host, "import")) == work / "inputs"
        settings.sync()
        with patch.object(paths, "_settings", return_value=QSettings(str(work / "file_dialogs.ini"), QSettings.IniFormat)):
            assert Path(paths.initial_path(host, "export")) == work / "exports"
        assert Path(paths.initial_path(host, "package")) == Path(project.root_path).parent
        paths.remember_path(host, "export", Path(project.root_path) / "tree.png")
        paths.remember_path(host, "package", Path(project.root_path) / "wrong.zip")
        assert Path(paths.initial_path(host, "package")) == Path(project.root_path).parent
        QTimer.singleShot(200, lambda: handle_file_dialog(None, True, "F07_package_default"))
        destination = host._choose_save_file("Export package outside project", "default_package.zip", "ZIP (*.zip)")
        assert Path(destination) == work / "default_package.zip"
        assert Path(paths.initial_path(host, "import")) == work / "inputs"
        paths.remember_path(host, "package", work / "exports/remembered.zip")
        assert Path(paths.initial_path(host, "package")) == work / "exports"
        QTimer.singleShot(200, lambda: handle_file_dialog("", False, "F07_cancel_package"))
        assert host._choose_save_file("Export package", "cancelled.zip", "ZIP (*.zip)") == ""
        assert Path(paths.initial_path(host, "package")) == work / "exports"
        host.workspace.open_tree_window(tree)
        window = host.workspace._tree_windows[tree.object_id]
        assert paths.project_root(window) == str(Path(project.root_path))
        host.workspace.close_tree_windows()
        report["checks"]["F07"] = "Real import/cancel and default package dialogs; independent import/export/package folders persist; packages default outside project and ignore incompatible remembered folders; cancel preserves folder; parentless tree export has project scope."

        defaults = {"tree": tree.object_id, "range_matrix": matrix_item.object_id}
        inputs = ProjectAnalysisInputsDialog(host, "DEC", defaults)
        inputs.show()
        assert inputs.matching_text.placeholderText().startswith("Not checked")
        click(inputs.match_button)
        assert "Matched: 19" in inputs.matching_text.toPlainText()
        capture(inputs, "F08_checked_inputs")
        inputs.reject()
        for cls, kwargs, expected in (
            (DECConfigDialog, {}, "Run DEC"),
            (SDECConfigDialog, {}, "Run S-DEC"),
            (SBGBConfigDialog, {}, "Run BioGeoBEARS"),
            (SBGBConfigDialog, {"title": "S-BioGeoBEARS"}, "Run S-BioGeoBEARS"),
            (SBGBConfigDialog, {"show_test_j_models": True, "show_model_selector": False}, "Compare Models"),
        ):
            dialog = cls(["A", "B", "C", "D"], parent=host, **kwargs)
            before = deepcopy(dialog.config().__dict__)
            dialog.show()
            assert dialog.ok_button.text() == expected
            capture(dialog, "F09_" + expected.replace(" ", "_"))
            click(dialog.cancel_button)
            assert dialog.config().__dict__ == before
        bsm = BSMRunConfigDialog(parent=host)
        bsm.set_source_summary("Source result: completed BioGeoBEARS-DEC\nTree: Psychotria\nRange matrix: distribution")
        bsm.show()
        assert bsm.buttons.button(QDialogButtonBox.Ok).text() == "Generate BSM"
        assert bsm.values() == {"bsm_nummaps": 100, "bsm_seed": 12345, "bsm_maxtries_per_branch": 40000}
        capture(bsm, "F09_generate_BSM")
        bsm.reject()
        report["checks"]["F09"] = "DEC/S-DEC/BGB/S-BGB/model-comparison/BSM action names verified; cancel preserves config; numeric defaults unchanged."

        result, _ = phase2._check_parser_and_event_table(work / "phase2", app)
        areas, matrix = phase2._build_spatial_inputs()
        spatial_project = phase2._check_spatial_project_roundtrip(work / "phase2", areas, matrix)
        for col in spatial_project.encoded_matrix.state_columns:
            spatial_project.encoded_matrix.rows[0][col] = "0"
        spatial_project.encoded_audit_rows[0] = EncodedOccurrenceAuditRow(2, "Taxon1", 120, -60, [], "unmatched")
        spatial = SpatialDataManagerDialog(SpatialDataService(), project=spatial_project,
            matrix_taxa=["Taxon1", "Taxon2"], matching_source_names={"active_matrix": "Test range matrix"}, parent=host)
        spatial.show()
        spatial.resize(1280, 800)
        assert "Test range matrix" in spatial.readiness_label.text()
        assert "1 empty ranges" in spatial.readiness_label.text()
        assert "1 unassigned" in spatial.readiness_label.text()
        click(spatial.review_qa_button)
        spatial.qa_filter.setCurrentText("Empty range")
        assert spatial.qa_table.rowCount() == 1
        assert spatial.qa_table.item(0, 1).text() == "Taxon1"
        capture(spatial, "F10_empty_range_QA")
        spatial.qa_filter.setCurrentText("Unassigned coordinate")
        assert spatial.qa_table.rowCount() == 1
        for width, height in ((960, 700), (1280, 800)):
            spatial.resize(width, height)
            capture(spatial, "F10_QA_%dx%d" % (width, height))
            assert spatial.height() <= height, (spatial.size(), spatial.minimumSizeHint(),
                [(child.objectName() or type(child).__name__, child.minimumSizeHint().height(), child.height())
                 for child in (spatial.command_scroll, spatial.readiness_label, spatial.tabs, spatial.map_widget, spatial.qa_page)])
        spatial.reject()
        with (work / "inputs/empty_range.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Name", "A", "B"])
            writer.writerow(["Taxon1", 0, 0])
            writer.writerow(["Taxon2", 1, 0])
        empty_item = host._import_and_load_matrix(str(work / "inputs/empty_range.csv"))
        inputs = ProjectAnalysisInputsDialog(host, "DEC", {"tree": tree.object_id, "range_matrix": empty_item.object_id})
        inputs.show()
        click(inputs.match_button)
        assert "1 empty ranges" in inputs.matching_text.toPlainText()
        assert "empty range" in inputs.error_label.text()
        capture(inputs, "F10_input_empty_range")
        inputs.reject()
        report["checks"]["F10"] = "Existing diagnostics exposed; empty-range and unassigned-row filters locate Taxon1; input check rejects empty range before config."

        editor = BSMNetworkMapEditorDialog(result, area_records=areas, range_matrix=matrix, parent=host)
        editor.threshold_edit.setText("0")
        editor.refresh_network(reset_layout=False)
        editor.resize(1280, 800)
        editor.show()
        settle()
        assert not editor.details_panel.isVisible()
        assert editor.view.width() > editor.width() * 0.9
        editor.show_handles_check.setChecked(True)
        handle = next(value for value in editor.scene.items() if type(value).__name__ == "_ControlHandle" and value.role == "curve")
        handle.setPos(handle.pos() + QPointF(15, 10))
        saved = deepcopy(editor.manual_edge_layout)
        geometry = {key: phase2._layout_signature(value) for key, value in editor.edge_layout.items()}
        editor.width_scale_spin.setValue(1.5)
        click(editor.details_button)
        click(editor.details_button)
        assert all(editor.manual_edge_layout[key] == value for key, value in saved.items())
        assert {key: phase2._layout_signature(value) for key, value in editor.edge_layout.items()} == geometry
        preview = editor.preview_image()
        assert not preview.isNull()
        assert all(editor.manual_edge_layout[key] == value for key, value in saved.items())
        assert preview.save(str(work / "screenshots/F06_figure_export.png"))
        for mode in ("map", "network"):
            choose(editor.layout_mode_combo, mode)
            for width, height in ((1000, 700), (1280, 800)):
                editor.resize(width, height)
                editor.view_fit()
                capture(editor, "F06_%s_%dx%d" % (mode, width, height))
            editor.showMaximized()
            editor.view_fit()
            capture(editor, "F06_%s_maximized" % mode)
            editor.showNormal()
        editor.close()
        report["checks"]["F06"] = "Canvas dominant, details collapsible; map/circle screenshots; curve edits survive width/details/preview rendering."

        # Reopen a COPY of real DEC/BGB/10-map BSM results, never modify original evidence.
        shutil.copytree(args.source_project, work / "existing_project")
        project = host.project_service.open(work / "existing_project")
        host._set_current_project(project, restore=False)
        host.workspace.show_project(project)
        capture(host, "F12_project_counts")
        host.showMaximized()
        capture(host, "F12_project_maximized")
        host.showNormal()
        assert "4 analyses | 2 saved figures" in host.workspace.project_status.text()
        original_names = {obj.object_id: obj.name for obj in project.objects}
        for obj in project.objects:
            assert "run_2026" not in host.project_explorer.object_label(obj)
        dec_run = next(run for run in project.runs if run.method == "DEC")
        host.project_explorer.select_run(dec_run.run_id)
        for _ in range(1500):
            if not host.workspace.result_text.loading:
                break
            QTest.qWait(20)
        assert host.workspace.result_text.model.rowCount() > 0
        assert "Period" not in host.workspace.result_text.toPlainText()
        raw = json.loads(host.workspace.raw_metadata.toPlainText())
        assert raw["effective_parameters"]["engine_reported"][0]["dispersion"] == 0.04138945023563714
        capture(host, "F13_DEC_summary")
        host.workspace.run_tabs.setCurrentWidget(host.workspace.raw_metadata)
        capture(host, "F13_raw_metadata")
        for method in ("BioGeoBEARS-DEC", "BioGeoBEARS-DEC-BSM"):
            run = next(run for run in project.runs if run.method == method)
            host.project_explorer.select_run(run.run_id)
            for _ in range(1500):
                if not host.workspace.result_text.loading:
                    break
                QTest.qWait(20)
            if method == "BioGeoBEARS-DEC":
                summary = host.workspace.result_text.toPlainText()
                assert "Log likelihood" in summary and "-34.5407" in summary
                assert json.loads(host.workspace.raw_metadata.toPlainText())["result_statistics"]["log_likelihood"] == -34.5406807642875
            capture(host, "F13_" + method)
        events = BSMEventTableDialog(result, parent=host)
        events.show()
        assert events.events_table.horizontalHeaderItem(7).text() == "Source range"
        assert "source_range" in events.events_table.horizontalHeaderItem(7).toolTip()
        assert events.events_table.rowCount() == len(result.events)
        capture(events, "F13_event_headers")
        events.close()
        report["checks"]["F13"] = "Real DEC/BGB/BSM summaries inspected; full numeric metadata retained; event columns clearer, parser/filter/CSV checks unchanged."

        figure = next(obj for obj in project.objects if obj.object_type == "tree_figure")
        host.project_explorer.select_object(figure.object_id)
        capture(host, "F11_figure_actions_preview")
        assert host.project_explorer.delete_run_button.text() == "Delete..."
        assert "sources" in host.project_explorer.export_run_button.toolTip().lower() or "source analyses" in host.project_explorer.export_run_button.toolTip()
        assert host.workspace.stack.currentWidget() is host.workspace.figure_preview
        preview_view = host.workspace.figure_preview.view
        before_scale = preview_view.transform().m11()
        preview_view.zoom(1.2)
        assert preview_view.transform().m11() > before_scale
        before_count = len(project.runs)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No) as confirm:
            click(host.project_explorer.delete_run_button)
            assert "Delete Saved Figure" in confirm.call_args[0]
            assert "Source analyses and input data will be kept" in confirm.call_args[0][2]
        assert len(project.runs) == before_count
        source_id = figure.metadata["source_result_object_id"]
        package = host.project_service.package_analysis_run(project, figure.generated_by_run_id, destination)
        assert Path(destination).is_file()
        assert package["run_count"] >= 2
        host.project_service.delete_analysis_run(project, figure.generated_by_run_id)
        assert project.object_by_id(source_id) is not None
        assert project.run_by_id(dec_run.run_id) is not None
        assert project.object_by_id(figure.object_id) is None
        assert all(obj.name == original_names[obj.object_id] for obj in project.objects)
        reopened = host.project_service.open(work / "existing_project")
        assert reopened.object_by_id(source_id) is not None
        host._set_current_project(reopened, restore=False)
        capture(host, "F11_after_delete_reopen")
        report["checks"]["F11"] = "Cancel keeps figure; actual package includes sources; actual figure deletion keeps DEC source and input data, verified after reopen."
        report["checks"]["F12"] = "Meaningful display names only; original names/IDs untouched; 4 real analyses + 2 saved figures counted separately."
        host.close()
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
