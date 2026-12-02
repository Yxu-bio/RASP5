"""Shown Qt first-import checks; every generated artifact stays in --workdir."""
import argparse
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
    work = parser.parse_args().workdir.resolve()
    for name in ("inputs", "projects", "runtime", "screenshots"):
        (work / name).mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QCoreApplication, QSettings, QTimer, Qt
    # QTest can operate the Qt picker, but not the OS-owned window used in production.
    QCoreApplication.setAttribute(Qt.AA_DontUseNativeDialogs)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QLineEdit, QMessageBox
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from gui.dialogs.new_project_dialog import NewProjectDialog
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    from gui.dialogs.region_geojson_builder_dialog import RegionGeoJsonBuilderDialog
    from domain.models.spatial_data import SpatialDataProject

    source = work / "inputs"
    parent = work / "projects"
    for filename in ("Psychotria.tree", "distribution.csv", "dataset.trees"):
        shutil.copy2(str(root / "data/benchmarks/psychotria" / filename), str(source / filename))
    for filename in ("complex_antimeridian.geojson", "complex_antimeridian_occurrences.csv"):
        shutil.copy2(str(root / "data/fixtures/spatial" / filename), str(source / filename))
    (source / "invalid.tree").write_text("Not a tree", encoding="utf-8")
    (source / "empty.csv").write_text("Name,State\n", encoding="utf-8")
    (source / "empty.geojson").write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    settings.setValue("global/project_create", str(parent))
    checks, hosts = [], []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def shot(widget, name):
        QTest.qWait(50)
        pix = widget.grab()
        assert pix.save(str(work / "screenshots" / (name + ".png")))
        assert pix.scaledToWidth(850, Qt.SmoothTransformation).save(
            str(work / "screenshots" / (name + ".jpg")), quality=80)

    def host():
        if hosts:
            hosts[-1].close()
        window = MainWindow()
        hosts.append(window)
        window.resize(1100, 740)
        window.show()
        QTest.qWait(80)
        return window

    def drive(trigger, steps, finished=lambda: True):
        pending, errors = list(steps), []
        deadline = time.monotonic() + 30
        timer = QTimer()
        timer.setInterval(30)

        def tick():
            dialog = app.activeModalWidget()
            try:
                if time.monotonic() > deadline:
                    raise AssertionError("Timed out waiting for GUI step: %s" % pending)
                if pending and isinstance(dialog, pending[0][0]):
                    timer.stop()
                    _kind, action = pending.pop(0)
                    action(dialog)
                    timer.start()
            except Exception as exc:
                errors.append(exc)
                pending[:] = []
                timer.stop()
                if isinstance(dialog, QDialog):
                    dialog.reject()

        timer.timeout.connect(tick)
        timer.start()
        try:
            trigger()
            while (pending or not finished()) and not errors:
                QTest.qWait(30)
        finally:
            timer.stop()
        if errors:
            raise errors[0]

    def create(dialog):
        assert dialog.create_button.isEnabled(), dialog.error_label.text()
        assert dialog.create_button.text() == "Create and Import"
        QTest.mouseClick(dialog.create_button, Qt.LeftButton)
        assert dialog.result() == QDialog.Accepted, dialog.error_label.text()

    def cancel(dialog):
        QTest.mouseClick(dialog.button_box.button(QDialogButtonBox.Cancel), Qt.LeftButton)

    def import_file(window, method, filename, action=create):
        with patch.object(window, "_choose_file", return_value=str(source / filename)) as picker:
            drive(getattr(window, method), [(NewProjectDialog, action)])
            assert picker.call_count == 1

    with patch.object(file_dialog_paths, "_settings", return_value=settings), \
         patch.object(file_dialog_paths, "default_project_location", return_value=parent):
        window = host()
        shot(window, "empty_state")
        assert set(window.workspace.project_buttons) == {"New Project...", "Open Project..."}
        assert not window.project_dock.isVisible() and not window.progress_dock.isVisible()
        assert not window.import_menu.isEnabled()
        with patch.object(window, "_create_project_for_import") as prompt:
            drive(window.open_tree_file, [(QFileDialog, lambda d: d.reject())])
            assert not prompt.called and not list(parent.iterdir())
            for method, filename in (("open_tree_file", "invalid.tree"), ("open_matrix_file", "empty.csv")):
                with patch.object(window, "_choose_file", return_value=str(source / filename)), \
                     patch.object(QMessageBox, "critical") as error:
                    getattr(window, method)()
                assert error.called and not prompt.called
        assert window.current_project is None and window.current_tree is None
        passed("Project-only start screen; direct/drop import cancellation and invalid files do not create projects")

        def cancel_first(dialog):
            assert dialog.name_edit.text() == "Psychotria"
            source_fields = [edit for edit in dialog.findChildren(QLineEdit)
                             if edit.accessibleName() == "Import source"]
            assert source_fields[0].text() == str(source / "Psychotria.tree")
            shot(dialog, "create_for_import")
            dialog.resize(440, 260)
            shot(dialog, "create_for_import_small")
            assert dialog.width() == 440
            for widget in (dialog.name_edit, dialog.location_edit, dialog.create_button):
                assert dialog.rect().contains(widget.mapTo(dialog, widget.rect().bottomRight()))
            cancel(dialog)

        import_file(window, "open_tree_file", "Psychotria.tree", cancel_first)
        assert not list(parent.iterdir()) and window.current_project is None
        assert window.current_tree is None and window.progress_panel.label.text() == "Import cancelled"
        assert Path(settings.value("global/project_create")) == parent
        passed("Cancelling project creation leaves no input/project and reports cancellation, not success")

        def choose_tree(dialog):
            assert dialog.fileMode() == QFileDialog.ExistingFile
            edit = dialog.findChild(QLineEdit, "fileNameEdit")
            assert edit is not None
            edit.setText(str(source / "Psychotria.tree"))
            shot(dialog, "choose_tree")
            QTest.keyClick(edit, Qt.Key_Return)

        drive(window.open_tree_file,
              [(QFileDialog, choose_tree), (NewProjectDialog, create)])
        project = window.current_project
        assert project.name == "Psychotria" and len(project.objects) == 1
        assert window.current_tree is None and not project.active_object_ids
        tree_id = project.objects_of_type("tree")[0].object_id
        assert window.workspace.identity == ("object", tree_id)
        assert window.project_service.verify_object_path(project, project.object_by_id(tree_id)).is_file()
        shot(window, "tree_imported")
        with patch.object(window, "_create_project_for_import") as prompt, \
             patch.object(window, "_choose_file", return_value=str(source / "distribution.csv")):
            window.open_matrix_file()
            window.open_matrix_file()
            assert not prompt.called
        assert window.current_project is project and len(project.objects) == 2
        assert window.current_matrix is None and not project.active_object_ids
        shot(window, "matrix_imported")
        reopened = window.project_service.open(project.root_path)
        assert reopened.active_object_ids == project.active_object_ids
        assert all(window.project_service.verify_object_path(reopened, item).is_file() for item in reopened.objects)
        passed("Actual file picker -> Create and Import -> visible managed tree; subsequent matrix import reuses project and deduplicates")

        def configure(dialog):
            assert dialog.tree_combo.currentData() == tree_id
            assert dialog.matrix_combo.currentData() == project.objects_of_type("range_matrix")[0].object_id
            QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
            assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
            shot(dialog, "analysis_parameters")
            QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
            assert dialog.result() == QDialog.Accepted, dialog.error_label.text()

        with patch.object(QMessageBox, "critical") as error, patch.object(QMessageBox, "warning") as warning:
            drive(window.run_dec_action.trigger, [(ProjectAnalysisDialog, configure)],
                  lambda: window.dec_worker is None)
            assert not error.called and not warning.called, (error.call_args_list, warning.call_args_list)
        assert project.runs[-1].status == "completed", project.runs[-1].error_message
        shot(window, "analysis_completed")
        passed("Real DEC completes from inputs imported before any project existed")

        from copy import deepcopy
        active_before = deepcopy(project.active_object_ids)
        run_before = deepcopy(project.runs[-1])
        result_before = window.current_dec_result
        config_before = window.current_dec_config
        window._import_and_load_matrix(str(source / "distribution.csv"), object_type="trait_dataset")
        assert project.active_object_ids == active_before and project.runs[-1] == run_before
        assert window.current_dec_result is result_before and window.current_dec_config is config_before
        saved = window.project_service.open(project.root_path)
        assert saved.active_object_ids == active_before and saved.runs[-1] == run_before
        assert all(window.project_service.verify_object_path(saved, saved.object_by_id(identity)).is_file()
                   for identity in saved.runs[-1].output_object_ids)
        passed("Importing a trait dataset after real DEC preserves its fitted result, configuration, saved run and output files")

        for role, method, filename, attribute in (
            ("range_matrix", "open_matrix_file", "distribution.csv", "current_matrix"),
            ("trait_dataset", "open_trait_matrix_file", "distribution.csv", "current_matrix"),
            ("tree_set", "open_tree_collection_file", "dataset.trees", "current_tree_collection"),
        ):
            window = host()
            import_file(window, method, filename)
            assert getattr(window, attribute) is None
            assert not window.current_project.active_object_ids
            assert len(window.current_project.objects) == 1
            assert window.current_project.objects[0].object_type == role
        passed("Matrix-first, trait-first and tree-set-first imports add correctly typed objects without selecting analysis inputs")

        window = host()
        selected = [str(source / "Psychotria.tree"), str(source / "dataset.trees"), str(source / "distribution.csv")]
        drive(lambda: window._load_project_from_paths(*selected), [(NewProjectDialog, cancel)])
        assert window.current_project is None and window.current_tree is None
        drive(lambda: window._load_project_from_paths(*selected), [(NewProjectDialog, create)])
        assert len(window.current_project.objects) == 3
        assert window.current_tree_collection is None and window.current_matrix is None
        assert not window.current_project.active_object_ids
        passed("Multi-file folder import creates/confirms once; cancellation stops the entire import")

        window = host()

        def fail_then_retry(dialog):
            target = Path(dialog.folder_edit.text())
            with patch("application.services.project_service.shutil.copy2", side_effect=PermissionError("Test copy denied")):
                QTest.mouseClick(dialog.create_button, Qt.LeftButton)
            assert dialog.created_project is None and dialog.isVisible()
            assert not target.exists() and not list(parent.glob(".rasp-import-*"))
            assert window.current_project is None and "Test copy denied" in dialog.error_label.text()
            shot(dialog, "copy_failure")
            create(dialog)

        import_file(window, "open_tree_file", "Psychotria.tree", fail_then_retry)
        assert window.current_project.name == "Psychotria 2"
        initial_inputs = [{"source_path": str(source / "Psychotria.tree"), "object_type": "tree"}]
        for fault in ("save", "import_data_object"):
            target = parent / ("Failed " + fault)
            with patch.object(window.project_service, fault, side_effect=OSError("Test write denied")):
                try:
                    window.project_service.create_with_inputs(target, initial_inputs)
                except OSError:
                    pass
                else:
                    raise AssertionError("Write failure not surfaced")
            assert not target.exists() and not list(parent.glob(".rasp-import-*"))
        try:
            window.project_service.create_with_inputs(parent / "Psychotria", initial_inputs)
        except ValueError:
            pass
        else:
            raise AssertionError("Existing project must not be replaced")
        assert (parent / "Psychotria" / "rasp5-project.json").is_file()
        passed("Copy/save failures leave no empty project or staging debris; retry succeeds; existing project is not overwritten")

        window = host()
        large_name = "Ponerinae_phylogeny_MCC_1534t.tree"
        shutil.copy2(str(root / "data/benchmarks/dore_ponerinae/final_inputs" / large_name), str(source / large_name))
        start = time.monotonic()
        import_file(window, "open_tree_file", large_name)
        elapsed = time.monotonic() - start
        assert window.current_tree is None
        assert len(window.current_project.objects) == 1
        assert window.current_project.objects[0].metadata["tip_count"] == 1534
        shot(window, "large_tree_imported")
        passed("1534-taxon first import completes in %.2f s including project dialog; no analysis rerun" % elapsed)

        # These use real asynchronous parsers and shown spatial manager dialogs.
        for role, filename, button_name, worker_name in (
            ("occurrence", "complex_antimeridian_occurrences.csv", "load_occurrences_button", "occurrence_import_worker"),
            ("area_definition", "complex_antimeridian.geojson", "load_areas_button", "area_import_worker"),
        ):
            window = host()

            def spatial_steps(dialog):
                old = dialog.project()
                with patch.object(dialog, "_open_file_name", return_value=(str(source / filename), "")), \
                     patch.object(QMessageBox, "information") as info, patch.object(QMessageBox, "critical") as error:
                    drive(getattr(dialog, button_name).click, [(NewProjectDialog, cancel)],
                          lambda: getattr(dialog, worker_name) is None)
                    assert dialog.project() is old and window.current_project is None
                    assert not info.called and not error.called
                    drive(getattr(dialog, button_name).click, [(NewProjectDialog, create)],
                          lambda: getattr(dialog, worker_name) is None)
                    assert info.called and not error.called, error.call_args_list
                assert window.current_project.active_object_ids[role]
                shot(dialog, role + "_loaded")
                dialog.reject()

            drive(window.open_spatial_data_manager, [(SpatialDataManagerDialog, spatial_steps)])
            assert len(window.current_project.objects) == 1
            item = window.current_project.objects[0]
            assert item.object_type == role
            assert item.metadata["imported_from"] == str(source / filename)
            assert window.project_service.verify_object_path(window.current_project, item).is_file()
        passed("Occurrence/area worker imports prompt only after parsing; cancel preserves old state; manager close preserves one managed object")

        window = host()
        service = window.spatial_data_service
        occurrences, _issues = service.import_occurrences_csv(str(source / "complex_antimeridian_occurrences.csv"))
        areas, _issues = service.import_area_geojson(str(source / "complex_antimeridian.geojson"))
        bundle = SpatialDataProject(occurrences=occurrences, areas=areas)
        service.save_project_json(bundle, str(source / "bundle.rasp-spatial.json"))

        def load_bundle(dialog):
            with patch.object(dialog, "_open_file_name", return_value=(str(source / "bundle.rasp-spatial.json"), "")), \
                 patch.object(QMessageBox, "information"), patch.object(QMessageBox, "critical") as error:
                drive(dialog.load_project_button.click, [(NewProjectDialog, create)])
                assert not error.called, error.call_args_list
            dialog.reject()

        drive(window.open_spatial_data_manager, [(SpatialDataManagerDialog, load_bundle)])
        assert {item.object_type for item in window.current_project.objects} == {"occurrence", "area_definition"}
        window = host()
        with patch.object(window, "_create_project_for_import") as prompt:
            try:
                window._prepare_spatial_import(SpatialDataProject(), str(source / "empty.geojson"))
            except ValueError:
                pass
            else:
                raise AssertionError("Empty spatial data should not create a project")
            assert not prompt.called

        def builder_steps(dialog):
            dialog.output_path_edit.setText(str(source / "complex_antimeridian.geojson"))
            with patch.object(QMessageBox, "information") as info, patch.object(QMessageBox, "critical") as error:
                drive(dialog._load_output_into_project, [(NewProjectDialog, cancel)])
                assert not info.called and window.current_project is None
                drive(dialog._load_output_into_project, [(NewProjectDialog, create)])
                assert info.called and not error.called, error.call_args_list
            dialog.reject()

        drive(window.open_region_geojson_builder, [(RegionGeoJsonBuilderDialog, builder_steps)])
        assert len(window.current_project.objects) == 1
        passed("Spatial project bundle, empty spatial validation and region builder obey the same first-import rules")
        for window in hosts:
            window.close()
        QTest.qWait(100)
        assert not list(parent.glob(".rasp-import-*"))
        print("All %d checks passed. Artifacts: %s" % (len(checks), work), flush=True)


if __name__ == "__main__":
    main()
