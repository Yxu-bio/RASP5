"""Send real Qt drag/drop events to shown widgets; artifacts stay in --workdir."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
from threading import Event
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    work = parser.parse_args().workdir.resolve()
    for name in ("runtime", "inputs", "projects", "screenshots"):
        (work / name).mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QMimeData, QPoint, QPointF, QSettings, QTimer, Qt, QUrl
    from PyQt5.QtGui import QDragEnterEvent, QDropEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QMessageBox
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from gui.dialogs.new_project_dialog import NewProjectDialog
    from gui.dialogs.file_import_types_dialog import FileImportTypesDialog
    from gui.dialogs.project_import_dialog import ProjectImportDialog
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog

    data = work / "inputs"
    for name in ("Psychotria.tree", "distribution.csv", "dataset.trees"):
        shutil.copy2(str(root / "data/benchmarks/psychotria" / name), str(data / name))
    for name in ("complex_antimeridian.geojson", "complex_antimeridian_occurrences.csv"):
        shutil.copy2(str(root / "data/fixtures/spatial" / name), str(data / name))
    (data / "bad.tree").write_text("not a tree", encoding="utf-8")
    (data / "notes.exe").write_text("not executable", encoding="utf-8")
    (data / "empty.geojson").write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    unicode_tree = data / ("Tree " + "\u731b\u8681" + ".tree")
    shutil.copy2(str(data / "Psychotria.tree"), str(unicode_tree))
    settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    settings.setValue("global/project_create", str(work / "projects"))
    checks, windows = [], []

    def passed(message):
        print("PASS: " + message, flush=True)
        checks.append(message)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def shot(widget, name):
        QTest.qWait(70)
        pix = widget.grab()
        assert pix.save(str(work / "screenshots" / (name + ".png")))
        pix.scaledToWidth(850, Qt.SmoothTransformation).save(str(work / "screenshots" / (name + ".jpg")))

    def new_host():
        if windows:
            windows[-1].close()
        window = MainWindow()
        windows.append(window)
        window.resize(1100, 740)
        window.show()
        QTest.qWait(60)
        return window

    def drop(target, paths=(), urls=None, accepted=True, actions=Qt.CopyAction):
        mime = QMimeData()
        mime.setUrls(urls or [QUrl.fromLocalFile(str(path)) for path in paths])
        enter = QDragEnterEvent(QPoint(20, 20), actions, mime, Qt.LeftButton, Qt.NoModifier)
        app.sendEvent(target, enter)
        assert enter.isAccepted() == accepted, (type(target).__name__, accepted)
        event = QDropEvent(QPointF(20, 20), actions, mime, Qt.LeftButton, Qt.NoModifier)
        app.sendEvent(target, event)
        assert event.isAccepted() == accepted

    def drive(window, trigger, steps):
        pending, errors = list(steps), []
        end = time.monotonic() + 40
        timer = QTimer()
        timer.setInterval(30)

        def tick():
            dialog = app.activeModalWidget()
            try:
                if time.monotonic() > end:
                    raise AssertionError("Timed out: %s" % pending)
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
            while (pending or window.file_drop_import.busy) and not errors:
                QTest.qWait(30)
        finally:
            timer.stop()
        if errors:
            raise errors[0]

    def create(dialog):
        assert dialog.create_button.isEnabled(), dialog.error_label.text()
        QTest.mouseClick(dialog.create_button, Qt.LeftButton)
        assert dialog.result() == QDialog.Accepted, dialog.error_label.text()

    def confirm(dialog):
        QTest.mouseClick(dialog.import_button, Qt.LeftButton)

    def spatial_done(dialog):
        end = time.monotonic() + 20
        while dialog._drop_import_active and time.monotonic() < end:
            QTest.qWait(30)
        assert not dialog._drop_import_active
        assert dialog.area_import_worker is None and dialog.occurrence_import_worker is None
        shot(dialog, "spatial_drop_completed")
        dialog.reject()

    with patch.object(file_dialog_paths, "_settings", return_value=settings), \
            patch.object(file_dialog_paths, "default_project_location", return_value=work / "projects"):
        window = new_host()
        with patch.object(window, "_choose_file", side_effect=AssertionError("Drop must not reopen file picker")):
            drive(window, lambda: drop(window.workspace, [unicode_tree]), [(NewProjectDialog, create)])
        project = window.current_project
        assert project.name == unicode_tree.stem and project.objects[0].metadata["tip_count"] == 19
        assert window.current_tree is None and not project.active_object_ids
        assert len(project.objects) == 1
        passed("File URLs dropped on empty workspace create/import once, including spaces and Unicode paths")

        def choose_matrix(dialog):
            combo = dialog.type_combos[0]
            assert combo.currentData() is None and not dialog.import_button.isEnabled()
            combo.setCurrentIndex(combo.findData("range_matrix"))
            shot(dialog, "choose_import_type")
            dialog.resize(440, 240)
            shot(dialog, "choose_import_type_small")
            assert dialog.rect().contains(dialog.import_button.mapTo(dialog, dialog.import_button.rect().bottomRight()))
            confirm(dialog)

        drive(window, lambda: drop(window.project_explorer, [data / "distribution.csv"]),
              [(FileImportTypesDialog, choose_matrix)])
        assert len(project.objects) == 2 and project.objects[-1].metadata["row_count"] == 19
        table = window.workspace._matrix_pages[window.workspace.identity[1]]
        before = table.item(0, 0).text()
        drive(window, lambda: drop(table.viewport(), [data / "Psychotria.tree", data / "Psychotria.tree"]), [])
        assert len(project.objects) == 2 and table.item(0, 0).text() == before
        passed("Drops on navigation and matrix viewport import data rather than inserting a path into a cell; duplicates deduplicate")

        def choose_trait(dialog):
            combo = dialog.type_combos[0]
            combo.setCurrentIndex(combo.findData("trait_dataset"))
            confirm(dialog)

        drive(window, lambda: drop(window.workspace, [data / "distribution.csv"]),
              [(FileImportTypesDialog, choose_trait)])
        assert not project.active_object_ids and len(project.objects_of_type("trait_dataset")) == 1 and len(project.objects) == 3
        count = len(project.objects)
        drive(window, lambda: drop(window.workspace, [data / "distribution.csv"]),
              [(FileImportTypesDialog, lambda d: d.reject())])
        assert len(project.objects) == count
        with patch.object(window, "_project_reconstruction_running", return_value=True):
            drop(window.workspace, [data / "Psychotria.tree"], accepted=False)
        drop(window.workspace, urls=[QUrl("https://example.org/tree.tree")], accepted=False)
        drop(window.workspace, [data / "Psychotria.tree"], accepted=False, actions=Qt.MoveAction)
        assert not window.file_drop_import.busy
        passed("Trait choice, cancellation, running-analysis guard and remote URLs leave input semantics intact")

        window = new_host()

        def choose_batch(dialog):
            assert [c.currentData() for c in dialog.type_combos] == ["tree", None, None]
            for combo, role in zip(dialog.type_combos, ("tree", "range_matrix", "tree_set")):
                combo.setCurrentIndex(combo.findData(role))
            shot(dialog, "multiple_files")
            confirm(dialog)

        files = [data / "Psychotria.tree", data / "distribution.csv", data / "dataset.trees"]
        drive(window, lambda: drop(window, files),
              [(FileImportTypesDialog, choose_batch), (NewProjectDialog, lambda d: d.reject())])
        assert window.current_project is None and window.current_tree is None
        drive(window, lambda: drop(window, files),
              [(FileImportTypesDialog, choose_batch), (NewProjectDialog, create)])
        assert len(window.current_project.objects) == 3
        assert window.current_tree_collection is None and window.current_matrix is None
        assert window.current_project.objects_of_type("tree_set")[0].metadata["tree_count"] == 1001
        project_folder = Path(window.current_project.root_path)
        passed("Tree + matrix + NEXUS tree set batch confirms once; cancelling initial project creates nothing")

        def skip_invalid(dialog):
            assert dialog.table.currentRow() == 1 and not dialog.import_button.isEnabled()
            combo = dialog.type_combos[1]
            assert dialog.replace_button.isVisible() and combo.findText("Skip") >= 0
            combo.setCurrentIndex(combo.findText("Skip"))
            confirm(dialog)
        drive(window, lambda: drop(window, [data / "Psychotria.tree", data / "notes.exe"]),
              [(FileImportTypesDialog, skip_invalid)])
        for files in ([data / "bad.tree"],
                      [data / "missing.tree"], [project_folder, data / "distribution.csv"]):
            count = len(window.current_project.objects)
            with patch.object(QMessageBox, "critical") as error:
                drive(window, lambda: drop(window, files), [])
            assert error.called and len(window.current_project.objects) == count
        passed("Unsupported, malformed, missing and mixed project/data drops report errors without importing a partial selection")

        project_id = window.current_project.project_id
        for path in (project_folder, project_folder / "rasp5-project.json"):
            window = new_host()
            drive(window, lambda: drop(window.workspace, [path]), [])
            assert window.current_project.project_id == project_id
        window = new_host()
        folder = work / "data folder"
        folder.mkdir()
        for name in ("Psychotria.tree", "distribution.csv", "dataset.trees"):
            shutil.copy2(str(data / name), str(folder / name))
        drive(window, lambda: drop(window, [folder]), [(NewProjectDialog, create)])
        assert len(window.current_project.objects) == 3
        passed("Project folder/manifest reopens the project; a data folder uses the existing folder importer")

        window = new_host()
        spatial_paths = [data / "complex_antimeridian_occurrences.csv", data / "complex_antimeridian.geojson"]

        def confirm_spatial(dialog):
            assert [c.currentData() for c in dialog.type_combos] == [None, "area_definition"]
            combo = dialog.type_combos[0]
            combo.setCurrentIndex(combo.findData("occurrence"))
            confirm(dialog)

        def create_spatial(dialog):
            QTest.qWait(200)
            manager = dialog.parent()
            assert isinstance(manager, SpatialDataManagerDialog)
            assert manager._drop_import_active and manager._drop_import_handling
            assert len(manager._dropped_inputs) == 1
            create(dialog)

        drive(window, lambda: drop(window, spatial_paths),
              [(FileImportTypesDialog, confirm_spatial), (NewProjectDialog, create_spatial),
               (SpatialDataManagerDialog, spatial_done)])
        assert {item.object_type for item in window.current_project.objects} == {"occurrence", "area_definition"}
        assert window.current_spatial_project.areas and window.current_spatial_project.occurrences
        passed("Occurrence CSV + GeoJSON use real asynchronous spatial workers and one project prompt, with no extra file picker")

        window = new_host()
        drive(window, lambda: drop(window, spatial_paths),
              [(FileImportTypesDialog, confirm_spatial), (NewProjectDialog, lambda d: d.reject()),
               (SpatialDataManagerDialog, spatial_done)])
        assert window.current_project is None
        assert not window.current_spatial_project.areas and not window.current_spatial_project.occurrences
        passed("Cancelling the first spatial project stops the remaining dropped-file queue")

        for answer_code in (QMessageBox.Yes, QMessageBox.No):
            window = new_host()
            if answer_code == QMessageBox.No:
                project = window.project_service.create(work / "close_declined", name="Close declined")
                window._set_current_project(project, restore=False)
            started, release = Event(), Event()
            original_read = window.spatial_data_service.import_occurrences_csv

            def slow_read(*args, **kwargs):
                started.set()
                if not release.wait(10):
                    raise RuntimeError("Test worker was not released")
                return original_read(*args, **kwargs)

            def close_during_read(dialog):
                limit = time.monotonic() + 3
                while not started.is_set() and time.monotonic() < limit:
                    QTest.qWait(20)
                assert started.is_set()
                failures = []

                def respond():
                    box = app.activeModalWidget()
                    try:
                        assert isinstance(box, QMessageBox)
                        release.set()
                        limit = time.monotonic() + 3
                        while dialog.occurrence_import_worker is not None and time.monotonic() < limit:
                            QTest.qWait(20)
                        assert dialog.occurrence_import_worker is None
                        assert dialog.area_import_worker is None
                        assert dialog._import_close_pending
                        assert dialog._deferred_import_result is not None
                        assert len(dialog._dropped_inputs) == 1
                        shot(box, "close_confirmation_%s" % answer_code)
                    except Exception as exc:
                        failures.append(exc)
                    finally:
                        if isinstance(box, QMessageBox):
                            QTest.mouseClick(box.button(answer_code), Qt.LeftButton)

                QTimer.singleShot(60, respond)
                dialog.reject()
                if failures:
                    raise failures[0]
                if answer_code == QMessageBox.Yes:
                    assert not dialog.isVisible() and window.current_project is None
                else:
                    assert dialog.isVisible()
                    spatial_done(dialog)

            with patch.object(window.spatial_data_service, "import_occurrences_csv", side_effect=slow_read):
                drive(window, lambda: drop(window, spatial_paths),
                      [(FileImportTypesDialog, confirm_spatial), (SpatialDataManagerDialog, close_during_read)])
            if answer_code == QMessageBox.No:
                assert len(window.current_project.objects) == 2
        passed("Actual worker finishes inside shown close confirmation: Yes cancels safely; No resumes queued import")

        window = new_host()
        large_name = "Ponerinae_phylogeny_MCC_1534t.tree"
        shutil.copy2(str(root / "data/benchmarks/dore_ponerinae/final_inputs" / large_name), str(data / large_name))
        drive(window, lambda: drop(window, [data / large_name]), [(NewProjectDialog, create)])
        assert window.current_project.objects_of_type("tree")[0].metadata["tip_count"] == 1534
        shot(window, "large_tree_drop")
        passed("Actual 1534-taxon MCC tree drops successfully through the single-tree/project flow")

        for window in windows:
            window.close()
        QTest.qWait(80)
        print("All %d drop check groups passed. Evidence: %s" % (len(checks), work), flush=True)


if __name__ == "__main__":
    main()
