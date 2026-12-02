"""Project/import/analysis separation checks using native Qt and real parsers."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QSettings, Qt, QTimer
    from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QWidget
    from PyQt5.QtTest import QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from gui.dialogs.file_import_types_dialog import FileImportTypesDialog
    from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
    settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    settings.clear()
    checks = []
    hosts = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)

    def host():
        window = MainWindow()
        hosts.append(window)
        window.resize(1180, 780)
        window.show()
        QTest.qWait(100)
        return window

    def shot(window, name):
        QTest.qWait(120)
        assert window.grab().save(str(work / (name + ".png")))

    def import_batch(window, paths, roles, cancel=False):
        errors = []

        def confirm():
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, FileImportTypesDialog)
                assert not dialog.import_button.isEnabled()
                for combo, role in zip(dialog.type_combos, roles):
                    combo.setCurrentIndex(combo.findData(role))
                shot(dialog, "import-types")
                dialog.reject() if cancel else dialog.accept()
            except Exception as exc:
                errors.append(exc)
                if isinstance(dialog, QDialog):
                    dialog.reject()

        with patch.object(QFileDialog, "getOpenFileNames", return_value=(paths, "")), \
                patch.object(QMessageBox, "critical") as failure:
            QTimer.singleShot(50, confirm)
            window.project_explorer.import_button.click()
            assert not failure.called, failure.call_args_list
        assert not errors, errors

    with patch.object(file_dialog_paths, "_settings", return_value=settings):
        window = host()
        assert not window.project_dock.isVisible() and not window.progress_dock.isVisible()
        assert not window.import_menu.isEnabled()
        assert set(window.workspace.project_buttons) == {"New Project...", "Open Project..."}
        assert not window.workspace.recent_list.isVisible()
        shot(window, "start")
        project = window.project_service.create(work / "project", name="Import workspace")
        window._set_current_project(project, restore=False)
        assert window.project_dock.isVisible() and window.import_menu.isEnabled()
        assert window.project_explorer.import_button.isEnabled()
        assert window.project_explorer.new_analysis_button.isEnabled()
        assert all(not b.isVisible() for b in window.workspace.project_buttons.values())
        shot(window, "empty-project")
        passed("Start screen has project actions only; project data import and analysis are separate")

        sample = root / "data/benchmarks/psychotria"
        paths = [str(sample / name) for name in ("Psychotria.tree", "distribution.csv", "dataset.trees")]
        roles = ["tree", "range_matrix", "tree_set"]
        import_batch(window, paths, roles, cancel=True)
        assert not project.objects
        import_batch(window, paths, roles)
        assert len(project.objects) == 3 and not project.active_object_ids
        assert window.current_tree is None and window.current_matrix is None
        assert window.current_tree_collection is None
        import_batch(window, paths, roles)
        assert len(project.objects) == 3
        tree, matrix = project.objects_of_type("tree")[0], project.objects_of_type("range_matrix")[0]
        window.project_explorer.select_object(matrix.object_id)
        assert window.workspace.identity == ("object", matrix.object_id)
        assert "19 taxa" in window.workspace.subtitle.text()
        shot(window, "matrix-preview")
        passed("Unified file picker supports tree/matrix/tree-set, cancellation, deduplication and preview without activation")

        draft = ProjectAnalysisInputsDialog(window, method="DEC")
        draft.accept()
        assert draft.result() == QDialog.Accepted, draft.error_label.text()
        window._apply_analysis_input_draft(draft.selection())
        draft.deleteLater()
        window._analysis_input_draft = None
        window.project_service.save(project)
        active = deepcopy(project.active_object_ids)
        loaded_tree, loaded_matrix = window.current_tree, window.current_matrix
        profile = deepcopy(window.current_matrix_profiles)
        imported = window._import_and_load_matrix(paths[1], object_type="trait_dataset")
        assert imported.object_type == "trait_dataset"
        assert window.workspace.identity == ("object", imported.object_id)
        assert project.active_object_ids == active
        assert window.current_tree is loaded_tree and window.current_matrix is loaded_matrix
        assert window.current_matrix_profiles == profile
        window._import_and_load_tree(paths[0])
        window._import_and_load_tree_collection(paths[2])
        assert project.active_object_ids == active and window.current_tree is loaded_tree
        assert window.current_tree_collection is None
        passed("Adding/inspecting traits, trees and tree sets preserves selected analysis inputs and profiles")

        for role, method in (("range_matrix", "DEC"), ("trait_dataset", "phytools")):
            dialog = ProjectAnalysisInputsDialog(window, method=method)
            before = deepcopy(project.active_object_ids)
            with patch("gui.dialogs.project_analysis_inputs_dialog.get_open_file_name", return_value=(paths[1], "")):
                dialog.import_input(role)
            assert dialog.matrix_combo.currentData() == project.objects_of_type(role)[0].object_id
            dialog.reject()
            dialog.deleteLater()
            assert project.active_object_ids == before
        passed("Analysis-inline imports choose the draft input only; cancelling leaves the running context unchanged")

        window.project_explorer.select_object(imported.object_id)
        window.resize(900, 620)
        shot(window, "workspace-small")
        for button in (window.project_explorer.import_button, window.project_explorer.new_analysis_button):
            assert window.rect().contains(button.mapTo(window, button.rect().bottomRight()))
        with patch.object(window, "_project_reconstruction_running", return_value=True):
            window._refresh_project_explorer()
            assert not window.import_menu.isEnabled()
            assert not window.project_explorer.import_button.isEnabled()
        window._refresh_project_explorer()
        passed("Narrow-window controls remain visible; imports are disabled while analysis runs")

        fresh = host()
        assert fresh.workspace.recent_list.count() == 1
        shot(fresh, "recent-projects")
        fresh.workspace.recent_list.itemActivated.emit(fresh.workspace.recent_list.item(0))
        assert fresh.current_project.project_id == project.project_id
        assert fresh.current_project.active_object_ids == active
        assert len(fresh.current_project.objects) == 4
        assert len(fresh.current_tree.get_leaf_names()) == 19
        assert fresh.current_matrix.row_count() == 19
        assert len(file_dialog_paths.recent_projects()) == 1
        assert all(fresh.project_service.verify_object_path(fresh.current_project, obj).is_file()
                   for obj in fresh.current_project.objects)
        passed("A fresh window reopens the recent project with all datasets and the original analysis selection")
        project = fresh.current_project
        project_id = project.project_id
        pointed = work / "named.nex"
        pointed.write_text("#NEXUS\nBegin trees; Translate 1 Alpha, 2 Beta; "
                           "tree first = [&R] (1:2,2:2); utree 'second draw' = (1:3,2:3); End;",
                           encoding="utf-8-sig")
        import_batch(fresh, [str(pointed)], ["individual_trees"])
        members = [o for o in project.objects if o.metadata.get("imported_from") == str(pointed)]
        assert [o.metadata["source_tree_name"] for o in members] == ["first", "second draw"]
        assert [fresh.tree_reader.read_tree(str(fresh.project_service.verify_object_path(project, o)))
                for o in members] == ["(Alpha:2,Beta:2);", "(Alpha:3,Beta:3);"]
        import_batch(fresh, [str(pointed)], ["tree_set"])
        assert project.objects[-1].metadata["tree_count"] == 2
        repeated = work / "repeated.nwk"
        repeated.write_text("(Alpha:1,Beta:1);\n(Alpha:1,Beta:1);", encoding="utf-8")
        for _ in range(2):
            import_batch(fresh, [str(repeated)], ["individual_trees"])
        assert [o.metadata["source_tree_index"] for o in project.objects
                if o.metadata.get("imported_from") == str(repeated)] == [1, 2]
        assert project.active_object_ids == active
        passed("NEXUS tree-set vs. individual choice preserves translations; identical posterior draws are not lost")
        annotated = work / "annotated.nex"
        annotated.write_text("#NEXUS\nBegin trees; Translate 1 'Alpha, east', 2 'Beta''s'; "
                             "tree t1=(1[&range={1,2}]:1,2:1); tree t2=(2:2,1:2); End;", encoding="utf-8")
        import_batch(fresh, [str(annotated)], ["individual_trees"])
        from infrastructure.tree.ete_renderer import EteTreeRenderer
        for o in [o for o in project.objects if o.metadata.get("imported_from") == str(annotated)]:
            renderer = EteTreeRenderer()
            renderer.load_tree(fresh.tree_reader.read_tree(str(fresh.project_service.verify_object_path(project, o))))
            assert sorted(renderer.get_leaf_names()) == ["Alpha, east", "Beta's"]
            assert o.metadata["tip_count"] == 2
        coll = fresh.tree_reader.read_tree_collection(str(annotated))
        assert len(coll.entries) == 2 and all(
            sorted(e.parsed_tree.get_leaf_names()) == ["Alpha, east", "Beta's"] for e in coll.entries)
        import_batch(fresh, [str(repeated)], ["tree_set"])
        coll = fresh.tree_reader.read_tree_collection(str(fresh.project_service.verify_object_path(project, project.objects[-1])))
        assert len(coll.entries) == 2 and all(e.parsed_tree for e in coll.entries)
        passed("Quoted taxon names, annotation commas and multi-Newick tree-set previews preserve original tips")

        with patch.object(FileImportTypesDialog, "exec_", side_effect=AssertionError("Unexpected second dialog")):
            fresh.file_drop_import.import_paths([paths[0], str(fresh.project_service.verify_object_path(project, members[0]))],
                                                files_only=True)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(repeated), "")) as picker:
            assert fresh._choose_file("Import Tree", "Trees (*)") == str(repeated)
            assert picker.call_count == 1 and Path(file_dialog_paths.initial_path(fresh, "import")) == work
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(Path(project.root_path) / "rasp5-project.json")], "")), \
                patch.object(QMessageBox, "critical") as error:
            fresh.import_files_action.trigger()
            assert error.called and fresh.current_project.project_id == project_id
        passed("No role dialog for two single trees; native picker remembers project folder; import cannot switch projects")

        invalid = work / "no-data.csv"
        invalid.write_text("Name\n", encoding="utf-8")
        def correct(dialog):
            for combo, role in zip(dialog.type_combos, ("tree", "range_matrix")):
                combo.setCurrentIndex(combo.findData(role))
            dialog.accept()
            assert dialog.result() != QDialog.Accepted and invalid.name in dialog.error.text()
            assert dialog.table.currentRow() == 1
            with patch.object(QFileDialog, "getOpenFileName", return_value=(paths[1], "")):
                dialog.replace_button.click()
            assert dialog.type_combos[0].currentData() == "tree"
            dialog.type_combos[1].setCurrentIndex(dialog.type_combos[1].findData("range_matrix"))
            dialog.accept()
            assert dialog.result() == QDialog.Accepted
            return dialog.result()
        with patch.object(FileImportTypesDialog, "exec_", correct):
            fresh.file_drop_import.import_paths([paths[0], str(invalid)], files_only=True)
        assert not any(o.name == invalid.stem for o in project.objects)
        passed("Validation error focuses just the failing file; replacing it preserves the other row's role")
        retry = work / "retry.nwk"
        retry.write_text("(A:10,B:10);", encoding="utf-8")
        before = len(project.objects)
        with patch.object(fresh.project_service, "save", side_effect=OSError("test disk error")):
            try:
                fresh._register_project_input(str(retry), "tree")
            except OSError:
                pass
            else:
                raise AssertionError("Save failure was ignored")
        assert len(project.objects) == before
        saved = fresh._register_project_input(str(retry), "tree")
        assert fresh.project_service.open(project.root_path).object_by_id(saved.object_id)
        passed("Manifest write failure does not create a phantom object; retry survives reopening")
        for window in hosts:
            window.close()
            window.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        app.removeEventFilter(hidden)
    (work / "report.json").write_text(json.dumps({"status": "passed", "scale": args.scale, "checks": checks}, indent=2), encoding="utf-8")
    app.quit()


if __name__ == "__main__":
    main()
