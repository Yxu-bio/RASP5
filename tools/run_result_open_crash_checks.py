"""Reproduce result activation through real native Qt mouse events on a project copy."""
import argparse
import faulthandler
import gc
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--kind", choices=("bgb", "bsm"), required=True)
    parser.add_argument("--rerun", action="store_true")
    parser.add_argument("--visible", action="store_true")
    parser.add_argument("--prime-view", action="store_true")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    work = Path(args.workdir).resolve() / args.kind
    work.mkdir(parents=True, exist_ok=True)
    (work / "runtime").mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TMP"] = os.environ["TEMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    faulthandler.enable()
    import ctypes
    ctypes.windll.kernel32.SetErrorMode(0x0002)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QSettings, Qt, QTimer, qInstallMessageHandler
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QWidget
    qInstallMessageHandler(lambda kind, context, message: print("QT:", message, flush=True))
    def unhandled(kind, value, tb):
        traceback.print_exception(kind, value, tb)
        sys.stderr.flush()
        os._exit(3)
    sys.excepthook = unhandled
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    if not args.visible:
        app.installEventFilter(hidden)
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    from gui.main_window import MainWindow
    from gui.dialogs.bsm_event_table_dialog import BSMEventTableDialog
    from PyQt5.QtWidgets import QMessageBox, QDialogButtonBox
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
    from gui.dialogs.bsm_run_config_dialog import BSMRunConfigDialog
    from unittest.mock import patch
    project_path = work / "project"
    if not project_path.exists():
        shutil.copytree(args.project, str(project_path))
    host = MainWindow()
    host.resize(1380, 920)
    host.show()
    project = host.project_service.open(project_path)
    host._set_current_project(project, restore=True)
    QTest.qWait(150)
    run = next(r for r in reversed(project.runs) if r.status == "completed" and
               (r.method.endswith("-BSM") if args.kind == "bsm" else r.method == "BioGeoBEARS-DEC"))
    errors = []
    opened = []
    def message(*args):
        errors.append(str(args[2]))
        print("DIALOG:", errors[-1], flush=True)
        return QMessageBox.Ok
    def close_modal():
        for widget in app.topLevelWidgets():
            if isinstance(widget, BSMEventTableDialog) and widget.isVisible():
                opened.append("BSM")
                widget.grab().save(str(work / "bsm.png"))
                widget.reject()
    timer = QTimer()
    timer.timeout.connect(close_modal)
    timer.start(200)
    configured = []
    def configure_dialog():
        dialog = app.activeModalWidget()
        if dialog is None or id(dialog) in configured:
            return
        if isinstance(dialog, ProjectAnalysisDialog):
            configured.append(id(dialog))
            dialog.method_combo.setCurrentText("BioGeoBEARS")
            for identity in run.input_object_ids:
                item = project.object_by_id(identity)
                combo = {"tree": dialog.tree_combo, "range_matrix": dialog.matrix_combo}.get(item.object_type)
                if combo is not None:
                    combo.setCurrentIndex(combo.findData(identity))
            QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
        elif isinstance(dialog, SBGBConfigDialog):
            configured.append(id(dialog))
            dialog.grab().save(str(work / "settings.png"))
            QTest.mouseClick(dialog.ok_button, Qt.LeftButton)
        elif isinstance(dialog, BSMRunConfigDialog):
            configured.append(id(dialog))
            dialog.maps_spin.setValue(100)
            dialog.grab().save(str(work / "settings.png"))
            QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.Ok), Qt.LeftButton)
    driver = QTimer()
    driver.timeout.connect(configure_dialog)
    driver.start(100)
    def exercise():
        nonlocal run
        try:
            with patch.object(QMessageBox, "critical", side_effect=message), patch.object(QMessageBox, "warning", side_effect=message):
                if args.rerun:
                    from dataclasses import fields
                    from domain.models.sbgb_config import SBGBConfig
                    bgb_run = next(r for r in reversed(project.runs) if r.status == "completed" and r.method == "BioGeoBEARS-DEC")
                    source = next(item for item in project.objects if item.generated_by_run_id == bgb_run.run_id and item.object_type == "reconstruction_result")
                    if args.kind == "bsm" or args.prime_view:
                        host._restore_project_reconstruction_result(source)
                    if args.prime_view:
                        host.open_result_window()
                        QTest.qWait(150)
                        host.current_result_window.close()
                    if args.kind == "bgb":
                        host.current_biogeobears_config = SBGBConfig(**{f.name: run.requested_config[f.name] for f in fields(SBGBConfig) if f.name in run.requested_config})
                        print("RUN REAL BGB-DEC THROUGH NEW ANALYSIS", flush=True)
                        host.new_project_analysis("BioGeoBEARS")
                    else:
                        print("RUN REAL BSM THROUGH GENERATE BSM", flush=True)
                        host.generate_biogeobears_bsm_events()
                    start = time.monotonic()
                    assert host._project_reconstruction_running(), errors
                    while host._project_reconstruction_running():
                        assert time.monotonic() - start < 120
                        QTest.qWait(10)
                    run = project.runs[-1]
                    assert run.status == "completed", errors
                    print("ENGINE COMPLETED", flush=True)
                for repeat in range(args.repeat):
                    if args.collect:
                        gc.collect()
                    print("SELECT", repeat, run.run_id, flush=True)
                    host.project_explorer.select_run(run.run_id)
                    tree = host.project_explorer.tree
                    item = tree.currentItem()
                    tree.scrollToItem(item)
                    QTest.qWait(80)
                    position = tree.visualItemRect(item).center()
                    print("DOUBLE CLICK", repeat, flush=True)
                    QTest.mouseClick(tree.viewport(), Qt.LeftButton, pos=position)
                    QTest.mouseDClick(tree.viewport(), Qt.LeftButton, pos=position)
                    QTest.mouseRelease(tree.viewport(), Qt.LeftButton, pos=position)
                    QTest.qWait(250)
                    print("RETURNED", repeat, flush=True)
                    if args.kind == "bgb":
                        view = host.current_result_window
                        assert view is not None and view.isVisible()
                        opened.append("BGB")
                        view.grab().save(str(work / "tree.png"))
                        view.close()
                    assert not errors, errors
                assert len(opened) == args.repeat, opened
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            timer.stop()
            driver.stop()
            for widget in app.topLevelWidgets():
                if widget.parent() is None:
                    widget.close()
                    widget.deleteLater()
            QTimer.singleShot(100, app.quit)
    QTimer.singleShot(0, exercise)
    app.exec_()
    assert not errors, errors
    (work / "report.json").write_text(json.dumps({"kind": args.kind, "fresh_calculation": args.rerun,
        "prior_tree_view": args.prime_view, "forced_garbage_collection": args.collect,
        "run_id": run.run_id, "real_double_clicks": len(opened), "errors": errors, "passed": True}, indent=2), encoding="utf-8")
    print("PASS", args.kind, flush=True)


if __name__ == "__main__":
    main()
