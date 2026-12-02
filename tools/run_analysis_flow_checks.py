"""Shown Windows GUI checks for the unified analysis configuration flow."""
import argparse
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    sys.excepthook = sys.__excepthook__
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QPoint, QTimer, Qt, QObject, QEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QAction, QDialog, QDialogButtonBox, QMessageBox, QPushButton, QWidget
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.dec_config_dialog import DECConfigDialog
    from domain.models.sdec_config import SDECConfig

    checks = []
    timings = {}
    dialogs = []
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    project = window.project_service.create(work / "project", name="Analysis Flow Test")
    window._set_current_project(project, restore=False)
    sample = root / "data/benchmarks/psychotria"
    for name in ("Psychotria.tree", "distribution.csv", "dataset.trees"):
        shutil.copy2(str(sample / name), str(work / name))
    with (work / "distribution.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with (work / "alternate.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Name", "First", "Second"])
        for row in rows:
            writer.writerow([row["Name"], row["State"], row["State"].translate(str.maketrans("ABCD", "BCDA"))])
    (work / "invalid.tree").write_text("Not a tree", encoding="utf-8")
    (work / "empty.csv").write_text("Name,State\n", encoding="utf-8")

    def settle(ms=80):
        QTest.qWait(ms)

    def click(button):
        assert button.isVisible() and button.isEnabled(), button.text()
        QTest.mouseClick(button, Qt.LeftButton)
        settle()

    def screenshot(widget, name):
        settle()
        pix = widget.grab()
        assert pix.save(str(work / (name + ".png")))
        assert pix.scaledToWidth(850, Qt.SmoothTransformation).save(str(work / (name + ".jpg")), quality=70)

    def passed(message):
        print("PASS: " + message, flush=True)
        checks.append(message)
        (work / "report.json").write_text(json.dumps({"checks": checks, "timings": timings}, indent=2), encoding="utf-8")

    def make_dialog(defaults=None, source_run=None):
        dialog = ProjectAnalysisDialog(window, method="DEC", defaults=defaults, source_run=source_run)
        dialog.show()
        dialogs.append(dialog)
        settle()
        return dialog

    def import_file(dialog, button, filename):
        with patch("gui.dialogs.project_analysis_inputs_dialog.get_open_file_name", return_value=(str(work / filename), "")):
            click(button)
        assert not dialog.error_label.text(), dialog.error_label.text()

    def parameters(dialog):
        click(dialog.buttons.button(QDialogButtonBox.Ok))
        assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
        return dialog.dec_editor

    def in_dialog(widget, dialog):
        assert widget.isVisible(), type(widget).__name__
        position = widget.mapTo(dialog, QPoint(0, 0))
        assert dialog.rect().contains(position), (position.x(), position.y())
        assert dialog.rect().contains(position + widget.rect().bottomRight()), (widget.width(), widget.height())

    def drive_entry(entry, callback):
        failures = []
        def drive():
            dialog = next((w for w in app.topLevelWidgets() if isinstance(w, ProjectAnalysisDialog) and w.isVisible()), None)
            try:
                assert dialog is not None
                dialogs.append(dialog)
                callback(dialog)
            except BaseException as exc:
                failures.append(exc)
                if dialog is not None:
                    dialog.reject()
        QTimer.singleShot(100, drive)
        entry()
        if failures:
            raise failures[0]

    def wait_run():
        deadline = time.monotonic() + 150
        while window._project_reconstruction_running() and time.monotonic() < deadline:
            settle(100)
        assert not window._project_reconstruction_running(), "DEC did not finish in 150 seconds"
        assert project.runs[-1].status == "completed", project.runs[-1].error_message

    try:
        assert window.project_explorer.new_analysis_button.isEnabled()
        screenshot(window, "empty_project")
        active_before = deepcopy(project.active_object_ids)
        d = make_dialog()
        assert not d.error_label.text(), "An untouched input draft is not an error"
        assert not d.match_button.isEnabled()
        assert d.matrix_label.text() == "Range matrix" and d.column_label.text() == "Range column"
        assert not d.column_combo.isVisible()
        screenshot(d, "empty_inputs")
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.pages.currentIndex() == 0 and "tree" in d.error_label.text().lower()
        with patch("gui.dialogs.project_analysis_inputs_dialog.get_open_file_name", return_value=("", "")):
            click(d.import_tree_button)
        assert not project.objects and not project.runs
        for button, filename in ((d.import_tree_button, "invalid.tree"), (d.import_matrix_button, "empty.csv")):
            with patch("gui.dialogs.project_analysis_inputs_dialog.get_open_file_name", return_value=(str(work / filename), "")):
                click(button)
            assert "Import failed" in d.error_label.text()
            assert not project.objects
        screenshot(d, "import_error")
        import_file(d, d.import_tree_button, "Psychotria.tree")
        tree_id = d.tree_combo.currentData()
        import_file(d, d.import_matrix_button, "distribution.csv")
        matrix_id = d.matrix_combo.currentData()
        assert d.match_button.isEnabled()
        import_file(d, d.import_matrix_button, "distribution.csv")
        assert len(project.objects) == 2
        assert project.active_object_ids == active_before
        assert window.current_tree is None and window.current_matrix is None
        screenshot(d, "inputs_loaded")
        click(d.match_button)
        assert d.matching_text.height() <= 180
        click(d.buttons.button(QDialogButtonBox.Cancel))
        assert len(project.objects) == 2 and not project.runs
        passed("Empty-project entry, inline imports, invalid/empty/cancelled/duplicate imports; cancel keeps data but no run or active-input changes")

        defaults = {"tree": tree_id, "range_matrix": matrix_id}
        d = make_dialog(defaults)
        editor = parameters(d)
        assert not editor.isWindow() and not editor.ok_button.isVisible()
        expected = DECConfigDialog(area_names=editor.area_names, taxon_names=editor.taxon_names,
                                   taxon_ranges=editor.taxon_ranges, root_age=editor.root_age)
        assert editor.validated_config().to_preset_dict() == expected.validated_config().to_preset_dict()
        expected.deleteLater()
        editor.thread_spin.setValue(2)
        editor.max_areas_spin.setValue(3)
        click(d.back_button)
        d.method_combo.setCurrentText("DIVA")
        assert d.pages.count() == 2
        d.method_combo.setCurrentText("DEC")
        assert parameters(d) is editor and editor.thread_spin.value() == 2
        screenshot(d, "parameters")
        d.resize(900, 650)
        screenshot(d, "parameters_small")
        assert d.width() == 900 and d.height() == 650, (d.width(), d.height())
        assert d.parameter_scroll.horizontalScrollBar().maximum() == 0
        assert d.parameter_scroll.verticalScrollBar().maximum() == 0, (
            d.parameter_scroll.viewport().size(), editor.minimumSizeHint(),
            editor.node_editor.minimumSizeHint(), editor.time_editor.minimumSizeHint())
        assert d.buttons.geometry().bottom() <= d.height()
        for control in (editor.max_areas_spin, editor.root_age_edit, editor.thread_spin, editor.reset_button):
            in_dialog(control, d)
        editor.tabs.setCurrentIndex(1)
        editor.constraint_pages.setCurrentIndex(1)
        screenshot(d, "time_strata_small")
        for control in (editor.time_editor.periods, editor.time_editor.include_area,
                        editor.time_editor.split_button, editor.time_editor.matrix):
            in_dialog(control, d)
        editor.constraint_pages.setCurrentIndex(0)
        d.showMaximized()
        screenshot(d, "parameters_maximized")
        d.showNormal()
        click(d.back_button)
        import_file(d, d.import_matrix_button, "alternate.csv")
        alternate_id = d.matrix_combo.currentData()
        assert not d.column_combo.currentData()
        d.column_combo.setCurrentIndex(d.column_combo.findData("First"))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.pages.currentIndex() == 0 and d.dec_editor is editor
        d.matrix_combo.setCurrentIndex(d.matrix_combo.findData(matrix_id))
        assert parameters(d) is editor and editor.max_areas_spin.value() == 3
        click(d.back_button)
        d.matrix_combo.setCurrentIndex(d.matrix_combo.findData(alternate_id))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            editor = parameters(d)
        assert editor.thread_spin.value() == 1 and editor.max_areas_spin.value() == 2
        editor.time_editor.matrix.item(0, 0).setText("not-a-number")
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.isVisible() and "Invalid DEC parameters" in d.error_label.text()
        editor.time_editor.matrix.item(0, 0).setText("1")
        with patch.object(window.dec_service.runner, "resolve_engine_path", return_value=str(work / "missing.exe")):
            click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.isVisible() and "lagrange-ng.exe" in d.error_label.text()
        click(d.back_button)
        assert parameters(d) is editor
        QTest.keyClick(editor.root_age_edit, Qt.Key_Escape)
        settle()
        assert not d.isVisible(), "Escape inside the embedded parameter editor should cancel the whole configuration"
        assert not project.runs and project.active_object_ids == active_before
        passed("Unified Inputs/Parameters, unchanged scientific defaults, backtracking, explicit reset, inline parameter errors, resize, Escape")

        # Exercise the actual entry point, modal event loop and existing DEC engine.
        def configure_run(dialog):
            dialog.tree_combo.setCurrentIndex(dialog.tree_combo.findData(tree_id))
            dialog.matrix_combo.setCurrentIndex(dialog.matrix_combo.findData(matrix_id))
            editor = parameters(dialog)
            window.project_explorer.select_object(alternate_id)
            assert window.current_tree is None and window.current_matrix is None
            click(dialog.buttons.button(QDialogButtonBox.Ok))
            assert dialog.result() == QDialog.Accepted
        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings, \
             patch.object(window, "_open_dec_config_dialog", side_effect=AssertionError("A second DEC window must not open")):
            drive_entry(window.run_dec_action.trigger, configure_run)
            assert window.dec_worker is not None, (errors.call_args_list, warnings.call_args_list)
            run = project.runs[-1]
            assert run.input_object_ids == [tree_id, matrix_id]
            assert window.workspace.identity == ("run", run.run_id)
            assert "Analysis: DEC" in window.workspace.log_text.toPlainText()
            assert window._last_task_run_id == run.run_id
            assert run.started_at in window.progress_panel.label.text()
            screenshot(window, "analysis_running")
            window.project_explorer.select_object(tree_id)
            assert window._analysis_input_draft is None
            wait_run()
            assert not errors.called and not warnings.called, (errors.call_args_list, warnings.call_args_list)
        assert window.workspace.identity == ("object", tree_id)
        assert window.current_result_window is None
        window.project_explorer.select_run(run.run_id)
        screenshot(window, "analysis_completed")
        original = deepcopy(run.requested_config)
        def repeat(dialog):
            editor = parameters(dialog)
            assert editor.thread_spin.value() == run.requested_config["threads"]
            editor.max_areas_spin.setValue(3)
            click(dialog.back_button)
            assert parameters(dialog) is editor
            click(dialog.buttons.button(QDialogButtonBox.Ok))
        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            drive_entry(lambda: window.new_project_analysis(source_run_id=run.run_id), repeat)
            assert window.dec_worker is not None, (errors.call_args_list, warnings.call_args_list)
            wait_run()
            assert not errors.called and not warnings.called, (errors.call_args_list, warnings.call_args_list)
        assert len(project.runs) == 2 and run.requested_config == original
        assert project.runs[-1].requested_config["max_areas"] == 3
        assert project.runs[-1].run_id != run.run_id
        passed("Two real DEC runs through the unified entry point; inspecting other data does not replace inputs; repeat preserves the old run")

        window.project_explorer.select_run(run.run_id)
        package = work / "first_analysis.zip"
        with patch.object(window, "_choose_save_file", return_value=str(package)), \
             patch.object(QMessageBox, "information"), patch.object(QMessageBox, "critical") as errors:
            window._export_project_run_package(run.run_id)
            assert window._last_task_run_id == run.run_id
            assert run.started_at in window.progress_panel.label.text()
            window.project_explorer.select_run(project.runs[-1].run_id)
            window.task_details_button.click()
            assert window.workspace.identity == ("run", run.run_id)
            deadline = time.monotonic() + 30
            while window.project_run_package_worker is not None and time.monotonic() < deadline:
                settle(100)
            assert window.project_run_package_worker is None and not errors.called
        assert package.is_file()
        assert not window.progress_dock.isVisible()
        window._set_task_run(run)
        window.progress_panel.set_error("DEC failed")
        window.project_explorer.select_run(project.runs[-1].run_id)
        click(window.task_details_button)
        assert window.workspace.identity == ("run", run.run_id)
        assert window.workspace.run_tabs.currentWidget() is window.workspace.run_record_page
        window.workspace.show_run_record("metadata")
        click(window.task_details_button)
        assert window.workspace.record_content.currentWidget() is window.workspace.log_text
        assert window.progress_dock.isVisible()
        screenshot(window, "failed_task_log")
        click(window.dismiss_task_button)
        assert not window.progress_dock.isVisible()
        window._run_ui_task(progress_text="Checking view", done_text="View checked",
                            error_progress_text="View failed", error_title="View failed", task=lambda: None)
        assert not window.task_details_button.isVisible() and not window._last_task_run_id
        assert window.progress_panel.label.text() == "View checked"
        passed("Running export opens its source; failed analysis opens its log; completed tasks release the dock")

        # Loaded settings must retain fields not exposed in the existing form.
        config = SDECConfig.default_for_areas(["A", "B"])
        config.mode = "evaluate"
        config.use_fixed_rates = True
        config.dispersion, config.extinction = 0.025, 0.012
        config.expm_mode = "pade"
        config.extra_control_lines = ["workers = 1"]
        editor = DECConfigDialog(area_names=config.area_names, config=config)
        collected = editor.validated_config()
        for field in ("mode", "use_fixed_rates", "dispersion", "extinction", "expm_mode", "extra_control_lines"):
            assert getattr(collected, field) == getattr(config, field), field
        editor.show()
        settle()
        click(editor.reset_button)
        reset = editor.validated_config()
        defaults_config = SDECConfig.default_for_areas(config.area_names)
        for field in ("mode", "use_fixed_rates", "dispersion", "extinction", "expm_mode", "extra_control_lines"):
            assert getattr(reset, field) == getattr(defaults_config, field), field
        editor.close()
        editor.deleteLater()
        passed("Preset-only engine settings survive form collection; Reset restores visible and hidden defaults")

        d = make_dialog(defaults)
        d.method_combo.setCurrentText("S-DEC")
        import_file(d, d.import_tree_set_button, "dataset.trees")
        assert d.tree_set_combo.currentData()
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.pages.currentIndex() == 1 and d.isVisible()
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.result() == QDialog.Accepted and d.configured_dec is None
        assert d.selection()["tree_set"]
        d = make_dialog(defaults)
        d.method_combo.setCurrentText("phytools")
        assert d.matrix_label.text() == "Trait dataset" and d.column_label.text() == "Trait column"
        import_file(d, d.import_matrix_button, "alternate.csv")
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.pages.currentIndex() == 1 and d.isVisible()
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.result() == QDialog.Accepted and d.selection()["trait_dataset"]
        trait_id = d.selection()["trait_dataset"]
        passed("Tree-set and trait methods also use two pages and preserve inline-import object types")

        large_dir = root / "data/benchmarks/dore_ponerinae"
        shutil.copy2(str(large_dir / "final_inputs/Ponerinae_phylogeny_MCC_1534t.tree"), str(work / "large.tree"))
        shutil.copy2(str(large_dir / "taxa_bioregions_7areas_matrix.csv"), str(work / "large.csv"))
        active_before = deepcopy(project.active_object_ids)
        d = make_dialog()
        import_file(d, d.import_tree_button, "large.tree")
        import_file(d, d.import_matrix_button, "large.csv")
        start = time.monotonic()
        editor = parameters(d)
        timings["1534_first_parameters_seconds"] = time.monotonic() - start
        assert len(d._trees[d.tree_combo.currentData()].get_leaf_names()) == 1534
        click(d.back_button)
        start = time.monotonic()
        assert parameters(d) is editor
        timings["1534_return_parameters_seconds"] = time.monotonic() - start
        assert timings["1534_return_parameters_seconds"] < 1.0, timings
        screenshot(d, "1534_parameters")
        click(d.buttons.button(QDialogButtonBox.Cancel))
        assert project.active_object_ids == active_before and len(project.runs) == 2
        passed("1534-taxa input/parameter navigation without running a large analysis or changing the active data")

        from dataclasses import asdict
        from domain.models.sbgb_config import SBGBConfig
        from gui.dialogs.analysis_parameter_editor import CONFIG_TYPES
        from gui.widgets.project_explorer import ProjectExplorerWidget
        tree_set_id = project.objects_of_type("tree_set")[0].object_id
        all_defaults = dict(defaults, tree_set=tree_set_id, trait_dataset=trait_id)
        active_before = deepcopy(project.active_object_ids)
        for method in ProjectExplorerWidget.RANGE_METHODS + ProjectExplorerWidget.TRAIT_METHODS:
            d = ProjectAnalysisDialog(window, method=method, defaults=all_defaults)
            dialogs.append(d)
            d.show()
            settle()
            assert d.pages.count() == 2
            assert d.buttons.button(QDialogButtonBox.Ok).text() == "Parameters"
            click(d.buttons.button(QDialogButtonBox.Ok))
            assert d.pages.currentIndex() == 1, (method, d.error_label.text())
            editor = d.parameter_editor
            assert not editor.isWindow()
            assert not [button for button in editor.findChildren(QPushButton)
                        if button.isVisible() and button.text() in ("OK", "Cancel")], method
            assert isinstance(editor._collect_config(), CONFIG_TYPES[method])
            if isinstance(editor._collect_config(), SBGBConfig):
                assert editor.null_range_combo.isVisible()
                assert editor.null_range_combo.currentData() == "exclude"
                editor.null_range_combo.setCurrentIndex(editor.null_range_combo.findData("include"))
                editor.cores_spin.setValue(2)
            if method == "BayArea":
                click(d.buttons.button(QDialogButtonBox.Ok))
                assert d.isVisible() and "coordinates" in d.error_label.text()
                editor.geo_table.item(0, 1).setText("10")
                editor.geo_table.item(1, 2).setText("20")
            if method in ("BayesTraits", "S-BayesTraits"):
                from PyQt5.QtWidgets import QScrollArea
                for scroll in editor.findChildren(QScrollArea):
                    assert scroll.widget().width() <= scroll.viewport().width() or scroll.horizontalScrollBar().isVisible()
            before = asdict(editor._collect_config())
            click(d.back_button)
            assert d.pages.currentIndex() == 0
            click(d.buttons.button(QDialogButtonBox.Ok))
            assert d.parameter_editor is editor and asdict(editor._collect_config()) == before
            screenshot(d, "unified_" + method.replace(" ", "_").replace("-", "_"))
            if method == "BioGeoBEARS":
                for size in ((900, 650), (1180, 800)):
                    d.resize(*size)
                    settle()
                    in_dialog(editor.null_range_combo, d)
                    in_dialog(d.back_button, d)
                    in_dialog(d.buttons.button(QDialogButtonBox.Ok), d)
                screenshot(d, "bgb_parameters")
                click(editor.reset_button)
                assert editor.null_range_combo.currentData() == "exclude"
                screenshot(d, "bgb_default_exclude")
            click(d.buttons.button(QDialogButtonBox.Cancel))
            assert project.active_object_ids == active_before and len(project.runs) == 2
            passed(method + ": two pages, backtracking, retained edits, cancellation without active-input changes")

        cfg = SBGBConfig.default_for_areas(["A", "B"])
        assert cfg.engine_kwargs()["null_range_mode"] == "exclude"
        assert not cfg.engine_kwargs()["include_null_range"]
        assert "_" not in cfg.runtime_include_ranges()
        for payload, expected in (({"include_null_range": True}, True),
                                  ({"include_null_range": False}, False),
                                  ({"null_range_mode": "include"}, True),
                                  ({"null_range_mode": "exclude"}, False), ({}, True)):
            restored = SBGBConfig.from_preset_json_text(json.dumps(payload), area_names=["A", "B"])
            assert restored.include_null_range == expected, payload
        restored = SBGBConfig.from_preset_json_text('{"include_null_range": true}',
                                                   area_names=["A", "B"], base_config=cfg)
        assert restored.include_null_range
        legacy = SBGBConfig.from_preset_json_text('{}', area_names=["A", "B"], base_config=cfg)
        assert legacy.include_null_range
        passed("New BGB defaults exclude null range; explicit and legacy saved settings retain their original semantics")

        def configure_bgb(dialog):
            dialog.tree_combo.setCurrentIndex(dialog.tree_combo.findData(tree_id))
            dialog.matrix_combo.setCurrentIndex(dialog.matrix_combo.findData(matrix_id))
            click(dialog.buttons.button(QDialogButtonBox.Ok))
            assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
            editor = dialog.parameter_editor
            assert editor.null_range_combo.currentData() == "exclude"
            editor.max_areas_spin.setValue(2)
            click(dialog.back_button)
            click(dialog.buttons.button(QDialogButtonBox.Ok))
            click(dialog.buttons.button(QDialogButtonBox.Ok))
            assert dialog.result() == QDialog.Accepted, dialog.error_label.text()

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings, \
             patch.object(window, "_open_biogeobears_config_dialog", side_effect=AssertionError("A second BGB window must not open")):
            drive_entry(lambda: window.new_project_analysis(method="BioGeoBEARS"), configure_bgb)
            assert window.biogeobears_worker is not None, (errors.call_args_list, warnings.call_args_list)
            wait_run()
            assert not errors.called and not warnings.called, (errors.call_args_list, warnings.call_args_list)
        bgb_run = project.runs[-1]
        assert bgb_run.requested_config["include_null_range"] is False
        assert bgb_run.requested_config["null_range_mode"] == "exclude"
        passed("Real BGB-DEC run from Inputs/Parameters completes with Exclude, with no second parameter window")

        source = deepcopy(bgb_run)
        source.requested_config["include_null_range"] = True
        source.requested_config["null_range_mode"] = "include"
        d = ProjectAnalysisDialog(window, method="BioGeoBEARS", defaults=defaults, source_run=source)
        dialogs.append(d)
        d.show()
        settle()
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.parameter_editor.null_range_combo.currentData() == "include"
        assert source.requested_config["include_null_range"]
        d.reject()
        passed("New Analysis with These Settings keeps the source run's Include choice")

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings, \
             patch.object(window, "_open_biogeobears_model_test_config_dialog", side_effect=AssertionError("No second comparison window")):
            drive_entry(lambda: window.new_project_analysis(method="BioGeoBEARS Model Test"), configure_bgb)
            assert window.biogeobears_model_test_worker is not None, (errors.call_args_list, warnings.call_args_list)
            wait_run()
            assert not errors.called and not warnings.called, (errors.call_args_list, warnings.call_args_list)
        comparison = project.runs[-1]
        assert comparison.requested_config["include_null_range"] is False
        assert comparison.requested_config["null_range_mode"] == "exclude"
        assert comparison.effective_parameters["effective_model_count"] == 6
        assert comparison.effective_parameters["failed_model_count"] == 0
        passed("Real six-model BioGeoBEARS comparison from the two-page dialog uses Exclude")

        openers = {
            "DIVA": "_open_diva_config_dialog", "S-DIVA": "_open_sdiva_config_dialog",
            "DEC": "_open_dec_config_dialog", "S-DEC": "_open_sdec_config_dialog",
            "BioGeoBEARS": "_open_biogeobears_config_dialog", "S-BioGeoBEARS": "_open_sbgb_config_dialog",
            "BioGeoBEARS Model Test": "_open_biogeobears_model_test_config_dialog",
            "BayArea": "_open_bayarea_config_dialog", "BBM": "_open_bbm_config_dialog",
            "BayesTraits": "_open_bayestraits_config_dialog",
            "S-BayesTraits": "_open_bayestraits_config_dialog",
            **{method: "_open_phytools_config_dialog" for method in ("ape", "phytools", "S-ape", "S-phytools")},
        }
        saved_entries = window.current_prepared_tree_entries
        window.current_prepared_tree_entries = [object()]
        try:
            for method, opener in openers.items():
                action = QAction(method, window)
                action.triggered.connect(window._analysis_handler(method))
                with patch.object(window, opener, return_value=None) as configure, \
                     patch.object(window, "_start_analysis_worker") as start, \
                     patch.object(QMessageBox, "warning") as warning:
                    action.trigger()
                    settle()
                    assert configure.call_count == 1, (method, warning.call_args_list)
                    assert not start.called
                action.deleteLater()
        finally:
            window.current_prepared_tree_entries = saved_entries
        passed("All %s legacy QAction signals reach configuration; clicked(bool) cannot become a prepared config" % len(openers))
        (work / "report.json").write_text(json.dumps({"status": "passed", "checks": checks, "timings": timings}, indent=2), encoding="utf-8")
    finally:
        for dialog in dialogs:
            dialog.close()
            dialog.deleteLater()
        window.close()
        settle()
    print("Completed: " + str(work), flush=True)


if __name__ == "__main__":
    main()
