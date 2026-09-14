"""Native Qt lifecycle checks; run each case in its own process on D:.

Controlled threads test GUI timing, not scientific computations. Engine and
data workflow tests are run separately with their existing real fixtures.
"""
import argparse
from contextlib import ExitStack
import faulthandler
import gc
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import threading
import traceback
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--case", choices=("main-close", "save-failure", "finish-save", "error-save", "error-modal", "log-save", "region-race", "spatial-race", "dialogs", "tree", "project"), required=True)
    parser.add_argument("--project")
    args = parser.parse_args()
    work = Path(args.workdir).resolve() / args.case
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    faulthandler.enable()
    import ctypes
    ctypes.windll.kernel32.SetErrorMode(0x0002)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QSettings, QThread, Qt, QTimer, pyqtSignal
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox, QTabWidget, QWidget
    from PyQt5 import sip
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    checks, errors = [], []
    def report():
        (work / "report.json").write_text(json.dumps({"case": args.case, "checks": checks, "errors": errors}, indent=2), encoding="utf-8")
    def fatal(kind, value, tb):
        errors.append("".join(traceback.format_exception(kind, value, tb)))
        report()
        traceback.print_exception(kind, value, tb)
        sys.stderr.flush()
        os._exit(80)
    sys.excepthook = fatal
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    from gui.main_window import MainWindow
    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.region_geojson_builder_dialog import RegionGeoJsonBuilderDialog
    from gui.dialogs.result_view_window import ResultViewWindow
    owned, workers = [], []
    class ControlledWorker(QThread):
        def __init__(self):
            super().__init__()
            self.release = threading.Event()
            self.cancelled = False
        def run(self):
            self.release.wait(10)
        def cancel(self):
            self.cancelled = True
            self.release.set()
    def keep(window):
        owned.append(window)
        return window
    def passed(text):
        checks.append(text)
        print("PASS:", text, flush=True)
        report()

    def main_close():
        host = keep(MainWindow())
        host.show()
        for name in ("biogeobears_worker", "biogeobears_bsm_worker", "dec_worker", "bayarea_worker",
                     "phytools_worker", "project_run_package_worker"):
            worker = ControlledWorker()
            workers.append(worker)
            setattr(host, name, worker)
            worker.start()
            QTest.qWait(30)
            with patch.object(QMessageBox, "information") as info, patch.object(QMessageBox, "warning") as warning:
                accepted = host.close()
                assert not accepted and host.isVisible(), name + ": main window closed while its worker was active"
                assert info.called or warning.called
            worker.release.set()
            assert worker.wait(1500)
            setattr(host, name, None)
            worker.deleteLater()
            QTest.qWait(20)
        assert host.close()
        passed("Main close is refused for active analysis, BSM, trait and file workers; allowed after completion")

    def region_race():
        dialog = keep(RegionGeoJsonBuilderDialog(spatial_service=SpatialDataService()))
        dialog.show()
        worker = ControlledWorker()
        workers.append(worker)
        dialog.worker = worker
        worker.finished.connect(dialog._on_build_finished)
        worker.start()
        QTest.qWait(20)
        def answer():
            box = app.activeModalWidget()
            assert isinstance(box, QMessageBox)
            worker.release.set()
            # Let the real finished signal clear dialog.worker while question.exec is active.
            QTest.qWait(150)
            assert dialog.worker is None
            box.grab().save(str(work / "cancel_question.png"))
            box.button(QMessageBox.Yes).click()
        QTimer.singleShot(50, answer)
        QTest.keyClick(dialog, Qt.Key_Escape)
        assert not dialog.isVisible()
        passed("Region task finishing while its cancellation question is open does not dereference the cleared worker")

    def save_failure():
        host = keep(MainWindow())
        project = host.project_service.create(work / "project", name="Save failure test")
        host._set_current_project(project, restore=False)
        host.show()
        path = Path(project.root_path) / host.project_service.MANIFEST_FILENAME
        original = path.read_bytes()
        path.chmod(stat.S_IREAD)
        try:
            with patch.object(QMessageBox, "critical") as message:
                assert not host.close(), "A failed project save closed the application"
                assert message.called and host.isVisible()
                assert path.read_bytes() == original
        finally:
            path.chmod(stat.S_IREAD | stat.S_IWRITE)
        project.name = "Saved after retry"
        assert host.close()
        assert json.loads(path.read_text(encoding="utf-8"))["project"]["name"] == project.name
        passed("Actual read-only manifest save failure keeps the GUI/data open; fixing permission allows retry")

    def spatial_race():
        from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
        for attribute, callback in (("occurrence_import_worker", "_on_occurrence_import_finished"),
                                    ("area_import_worker", "_on_area_import_finished"),
                                    ("encoding_worker", "_on_encoding_finished")):
            dialog = keep(SpatialDataManagerDialog(SpatialDataService()))
            dialog.show()
            worker = ControlledWorker()
            workers.append(worker)
            setattr(dialog, attribute, worker)
            worker.finished.connect(getattr(dialog, callback))
            worker.start()
            QTest.qWait(20)
            def answer():
                box = app.activeModalWidget()
                assert isinstance(box, QMessageBox)
                worker.release.set()
                QTest.qWait(150)
                assert getattr(dialog, attribute) is None
                box.button(QMessageBox.Yes).click()
            QTimer.singleShot(50, answer)
            QTest.keyClick(dialog, Qt.Key_Escape)
            assert not dialog.isVisible()
            passed(attribute + ": finish while cancellation confirmation is open")

    def finish_save():
        host = keep(MainWindow())
        project = host.project_service.create(work / "project", name="Worker completion save failure")
        host._set_current_project(project, restore=False)
        host.show()
        run = host.project_service.begin_analysis_run(project, "BioGeoBEARS-DEC", [], requested_config={})
        run.status = "completed"
        host._logging_run_id = run.run_id
        worker = ControlledWorker()
        workers.append(worker)
        host.biogeobears_worker = worker
        worker.finished.connect(host._on_biogeobears_worker_finished)
        worker.start()
        manifest = Path(project.root_path) / host.project_service.MANIFEST_FILENAME
        original = manifest.read_bytes()
        manifest.chmod(stat.S_IREAD)
        try:
            with patch.object(QMessageBox, "critical") as message:
                worker.release.set()
                QTest.qWait(200)
                assert host.biogeobears_worker is None
                assert not host._project_reconstruction_running()
                assert message.called and host.isVisible()
                assert manifest.read_bytes() == original
        finally:
            manifest.chmod(stat.S_IREAD | stat.S_IWRITE)
        assert host.close()
        passed("A finished worker is released even when its final project save fails; the error is reported")

    def project_switch():
        assert args.project, "--project is required"
        target = work / "project"
        if not target.exists():
            shutil.copytree(args.project, str(target))
        host = keep(MainWindow())
        project = host.project_service.open(target)
        host._set_current_project(project, restore=True)
        host.show()
        sources = [item for item in project.objects if item.object_type in ("reconstruction_result", "trait_result")]
        assert len(sources) >= 3
        alternate = host.project_service.create(work / "other_project", name="Other project")
        for repeat in range(3):
            for item in sources:
                host._activate_project_object(item.object_id)
                QTest.qWait(40)
                window = host.current_result_window
                assert window is not None and window.isVisible(), item.name
                window.legend_action.trigger()
                window.circular_tree_action.trigger()
                window.show_leaf_name_action.trigger()
                window.close()
            host._set_current_project(alternate, restore=True)
            QTest.qWait(40)
            assert host.current_result_window is None
            gc.collect()
            host._set_current_project(project, restore=True)
        host.grab().save(str(work / "project_after_switching.png"))
        passed("Real saved range/discrete/continuous results and empty-project switching x3, with legends and tree toggles")

    def error_save():
        class FailedWorker(ControlledWorker):
            failed = pyqtSignal(str)
            def run(self):
                self.release.wait(10)
                self.failed.emit("Test engine failure")
        host = keep(MainWindow())
        project = host.project_service.create(work / "project", name="Failure record save failure")
        host._set_current_project(project, restore=False)
        host.show()
        cases = (
                ("BioGeoBEARS-DEC", "biogeobears", "biogeobears"),
                ("BioGeoBEARS BSM", "biogeobears_bsm", "bsm"),
                ("DEC", "dec", "dec"), ("DIVA", "diva", "diva"),
                ("BayArea", "bayarea", "bayarea"), ("BBM", "bbm", "bbm"))
        modal = args.case == "error-modal"
        for method, prefix, pending in (cases[:1] if modal else cases):
            run = host.project_service.begin_analysis_run(project, method, [], requested_config={})
            host._logging_run_id = run.run_id
            setattr(host, "_pending_%s_project_run_id" % pending, run.run_id)
            worker = FailedWorker()
            workers.append(worker)
            setattr(host, prefix + "_worker", worker)
            worker.failed.connect(getattr(host, "_on_%s_failed" % prefix))
            worker.finished.connect(getattr(host, "_on_%s_worker_finished" % prefix))
            manifest = Path(project.root_path) / host.project_service.MANIFEST_FILENAME
            original = manifest.read_bytes()
            manifest.chmod(stat.S_IREAD)
            timer = None
            seen = []
            try:
                with ExitStack() as stack:
                    if modal:
                        def answer():
                            box = app.activeModalWidget()
                            if not isinstance(box, QMessageBox):
                                return
                            title = box.windowTitle()
                            if title not in seen:
                                seen.append(title)
                                box.grab().save(str(work / (title.replace(" ", "_") + ".png")))
                            # Keep the original error dialog open until the real
                            # finished callback has released the worker.
                            if title == "Cannot Save Failure Record" and getattr(host, prefix + "_worker") is not None:
                                return
                            QTest.mouseClick(box.button(QMessageBox.Ok), Qt.LeftButton)
                        timer = QTimer()
                        timer.timeout.connect(answer)
                        timer.start(20)
                        watchdog = QTimer()
                        watchdog.setSingleShot(True)
                        watchdog.timeout.connect(lambda: fatal(RuntimeError, RuntimeError("Modal failure test timed out"), None))
                        watchdog.start(10000)
                    else:
                        message = stack.enter_context(patch.object(QMessageBox, "critical"))
                    worker.start()
                    worker.release.set()
                    QTest.qWait(500)
                    assert getattr(host, prefix + "_worker") is None
                    assert not host._project_reconstruction_running()
                    assert host.isVisible()
                    if modal:
                        assert set(seen) == {"Cannot Save Run Record", "Cannot Save Failure Record", "BioGeoBEARS Run Failed"}, seen
                        assert app.activeModalWidget() is None
                    else:
                        assert message.called
                    assert run.status == "failed" and run.error_message == "Test engine failure"
                    assert manifest.read_bytes() == original
            finally:
                if timer is not None:
                    timer.stop()
                    watchdog.stop()
                manifest.chmod(stat.S_IREAD | stat.S_IWRITE)
            host.save_rasp_project()
            saved = host.project_service.open(project.root_path).run_by_id(run.run_id)
            assert saved.status == "failed" and saved.error_message == run.error_message
            passed(method + ": failure signal with an unwritable manifest reports the error and releases pending state")
            if modal:
                passed("Real nested failure dialogs accept Qt mouse events and allow the finished callback to release the worker")

    def log_save():
        host = keep(MainWindow())
        project = host.project_service.create(work / "project", name="Log write failure")
        host._set_current_project(project, restore=False)
        host.show()
        run = host.project_service.begin_analysis_run(project, "BioGeoBEARS-DEC", [], requested_config={})
        host._logging_run_id = run.run_id
        log = host.project_service.resolve_relative_path(project, run.run_directory) / "rasp.log"
        log.write_text("Previous log\n", encoding="utf-8")
        log.chmod(stat.S_IREAD)
        try:
            for index in range(3):
                QTimer.singleShot(0, lambda: host.append_run_log("Engine progress while read-only"))
                QTest.qWait(20)
            host.application_log_dock.toggleViewAction().trigger()
            assert host.application_log_dock.isVisible()
            assert "View > Application Log" in host.statusBar().currentMessage()
            assert "Engine progress while read-only" in host.run_log_box.toPlainText()
            assert host.run_log_box.toPlainText().count("WARNING: Cannot write the run log.") == 1
            assert log.read_text(encoding="utf-8") == "Previous log\n"
        finally:
            log.chmod(stat.S_IREAD | stat.S_IWRITE)
        host.append_run_log("Logging resumes after permission restored")
        assert "Logging resumes" in log.read_text(encoding="utf-8")
        with patch.object(QMessageBox, "critical") as message:
            host._finish_analysis_worker("biogeobears_worker", host.run_bgb_action)
            assert message.called, "Lost log lines must be reported even if later writes recover"
        passed("A real read-only run log retains GUI feedback, resumes later writes and reports missing disk log lines")

    def dialogs():
        from tools import run_window_behavior_checks as fixtures
        result = SimpleNamespace(events=[], raw_tables={}, summary={}, source_model_name="DEC", source_run_directory="")
        trace = work / "parameters.txt"
        trace.write_text("n\tlnL\tgain\n0\t-10\t0.1\n100\t-9\t0.2\n", encoding="utf-8")
        factories = [
            lambda: fixtures.BayAreaConfigDialog(["A", "B"]),
            lambda: fixtures.BayAreaTracerDialog(trace, 100, 100),
            lambda: fixtures.BayesTraitsConfigDialog(["Trait"], []),
            lambda: fixtures.BBMConfigDialog(["A", "B"], []),
            lambda: fixtures.BSMEventTableDialog(result),
            lambda: fixtures.BSMNetworkMapEditorDialog(result),
            lambda: fixtures.BSMRunConfigDialog(),
            lambda: fixtures.DECConfigDialog(["A", "B"]),
            lambda: fixtures.PhytoolsConfigDialog(["Trait"]),
            lambda: fixtures.ContinuousFigureGroupDialog(),
            lambda: fixtures.RegionGeoJsonBuilderDialog(spatial_service=SpatialDataService()),
            lambda: fixtures.SBGBConfigDialog(["A", "B"]),
            lambda: fixtures.SDECConfigDialog(["A", "B"]),
            lambda: fixtures.SDivaConfigDialog(["A", "B"], show_fossils=True),
            lambda: fixtures.SpatialDataManagerDialog(SpatialDataService()),
        ]
        for factory in factories:
            for repeat in range(3):
                window = factory()
                title = window.windowTitle()
                window.show()
                QTest.qWait(20)
                for tabs in window.findChildren(QTabWidget):
                    for index in range(tabs.count()):
                        tabs.setCurrentIndex(index)
                        QTest.qWait(2)
                window.resize(1000, 760)
                window.showMaximized()
                window.showNormal()
                QTest.keyClick(window, Qt.Key_Escape)
                window.show()
                window.close()
                window.deleteLater()
                QTest.qWait(20)
                assert sip.isdeleted(window), title
                gc.collect()
            passed(title + ": tabs, resize, Escape, reopen and disposal x3")

    def tree():
        from ete3 import Tree
        from tools.run_large_tree_rendering_checks import build_diva_result
        from visualization.renderers.diva_result_renderer import DivaResultRenderer
        host = keep(MainWindow())
        host.show()
        for repeat in range(12):
            window = ResultViewWindow()
            renderer = DivaResultRenderer()
            source = Tree("((a:1,b:1):1,(c:1,d:1):1);", format=1)
            result = build_diva_result(source)
            renderer.set_tree(source)
            renderer.set_result(result)
            window.set_renderer(renderer)
            window.set_result(result)
            host.current_result_window = window
            window.show()
            QTest.qWait(20)
            window.edit_layout_action.setChecked(True)
            for action in (window.circular_tree_action, window.show_leaf_name_action,
                           window.show_branch_length_action, window.show_branch_support_action):
                action.trigger()
                action.trigger()
            window.layout_editor.default_size.setValue(130)
            window.legend_action.trigger()
            if repeat % 2:
                window.tree_panel.zoom_in()
                window.tree_panel.refresh_tree(preserve_view=True)
            host._dispose_result_window()
            QTest.qWait(20)
            assert sip.isdeleted(window)
            gc.collect()
        passed("Tree view, annotation toggles, layout, legend and dispose immediately after refresh x12")

    def exercise():
        try:
            {"main-close": main_close, "save-failure": save_failure, "finish-save": finish_save, "error-save": error_save,
             "error-modal": error_save,
             "log-save": log_save, "region-race": region_race,
             "spatial-race": spatial_race, "dialogs": dialogs, "tree": tree, "project": project_switch}[args.case]()
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            for worker in workers:
                if not sip.isdeleted(worker):
                    worker.release.set()
                    worker.wait(1500)
            for window in owned:
                window.close()
                window.deleteLater()
            QTimer.singleShot(100, app.quit)
    QTimer.singleShot(0, exercise)
    app.exec_()
    report()
    assert not errors, errors


if __name__ == "__main__":
    main()
