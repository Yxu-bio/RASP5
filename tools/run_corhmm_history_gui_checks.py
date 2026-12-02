"""Windows-rendered corHMM follow-up tests using a copy of an existing test project."""
import argparse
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
    parser.add_argument("--project", required=True)
    parser.add_argument("--legacy-project")
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a fresh dedicated test directory")
    work.mkdir(parents=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    (work / "runtime").mkdir()
    os.environ["QT_QPA_PLATFORM"] = "windows"
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    unhandled = []
    def exception(kind, value, trace):
        import traceback
        unhandled.append("".join(traceback.format_exception(kind, value, trace)))
        (work / "unhandled.log").write_text("\n".join(unhandled), encoding="utf-8")
    sys.excepthook = exception
    from PyQt5.QtCore import QTimer, QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    from gui.dialogs.corhmm_history_config_dialog import CorHMMHistoryConfigDialog
    from domain.models.corhmm_history_config import CorHMMHistoryConfig
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    from application.services.corhmm_history_service import CorHMMHistoryService
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(work / "runtime"))
    root = work / "\u4e2d\u6587 project copy"
    shutil.copytree(args.project, str(root))
    window = MainWindow()
    window.show()
    project = window.project_service.open(root)
    window._set_current_project(project, restore=True)
    source = next(i for i in project.objects if i.object_type == "trait_result" and i.metadata.get("method") == "corHMM")
    errors, checks = [], []
    def passed(message):
        checks.append(message)
        (work / "report.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
        print("PASS: " + message, file=sys.__stdout__, flush=True)
    def wait():
        deadline = time.monotonic()+120
        while window.trait_history_worker is not None:
            QTest.qWait(25)
            assert time.monotonic()<deadline
        QTest.qWait(150)
    def setup(dialog):
        dialog.controls["histories"].setValue(16)
        dialog.controls["threads"].setValue(2)
        QTest.qWait(100)
        dialog.grab().save(str(work / "01-settings.png"))
        dialog.accept()
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))):
        if args.legacy_project:
            archive_path = work / "archive-copy"
            shutil.copytree(args.legacy_project, str(archive_path))
            archive = window.project_service.open(archive_path)
            archived = next(i for i in archive.objects if i.object_type == "trait_result" and i.metadata.get("method") == "corHMM")
            with patch.object(CorHMMHistoryService, "_run", side_effect=AssertionError("Archive launched R")):
                window._set_current_project(archive, restore=True)
                window._refresh_project_explorer(select_object_id=archived.object_id)
                button = window.project_explorer.downstream_button
                assert not button.isEnabled() and "remains viewable" in button.toolTip()
                window._activate_project_object(archived.object_id)
                viewer = window.current_result_window
                assert viewer.current_result.node_results and not viewer.corhmm_histories_action.isEnabled()
                assert "remains viewable" in viewer.corhmm_histories_action.toolTip()
                n = len(archive.runs)
                window.corhmm_histories.run_for_result(archived.object_id, CorHMMHistoryConfig(histories=1))
                assert n == len(archive.runs) and errors and "No automatic refit" in errors.pop()
            window._set_current_project(project, restore=True)
            passed("Retired fit opens in Windows GUI; both entry points disabled and no task created")
        window._activate_project_object(source.object_id)
        original_exec = CorHMMHistoryConfigDialog.exec_
        def auto_exec(dialog):
            QTimer.singleShot(100, lambda: setup(dialog))
            return original_exec(dialog)
        with patch.object(CorHMMHistoryConfigDialog, "exec_", auto_exec):
            window.current_result_window.corhmm_histories_action.trigger()
        wait()
        assert not errors, errors
        run = project.runs[-1]
        assert run.status == "completed"
        assert "corHMM Histories Analysis" in (root / run.run_directory / "rasp.log").read_text(encoding="utf-8")
        dialog = window.corhmm_histories.dialogs[-1]
        assert dialog.width() <= 1200, dialog.width()
        QTest.qWait(100)
        dialog.grab().save(str(work / "02-observed.png"))
        dialog.view_combo.setCurrentIndex(1)
        QTest.qWait(100)
        dialog.grab().save(str(work / "03-joint.png"))
        passed("Real Windows result-tree action, parameter dialog and two history views, bounded width and correct corHMM log name")
        reader = dialog.joint_reader
        for selected, name in ((reader, "joint"), (reader.observed_view(), "observed")):
            CorHMMHistoryService.export_table(selected, "events", work / (name+".csv"))
        with (work / "observed.csv").open(encoding="utf-8-sig") as f:
            assert all(r["from_state"] in {"F", "T", "0"} for r in csv.DictReader(f))
        token = CancellationToken()
        dest = work / "protected.csv"
        dest.write_text("previous destination")
        with cancellation_scope(token):
            try:
                CorHMMHistoryService.export_table(reader, "intervals", dest, lambda *a: token.cancel())
            except AnalysisCancelled:
                pass
            else:
                raise AssertionError("Expected export cancellation")
        token.close()
        assert dest.read_text() == "previous destination"
        assert not list(work.glob(".corhmm-export-*"))
        passed("Current-view CSV and atomic cancelled export preserve state semantics and previous destination")
        window.corhmm_histories.run_for_result(source.object_id, CorHMMHistoryConfig(histories=32, threads=2, max_attempt=1))
        wait()
        failed = project.runs[-1]
        assert failed.status == "failed" and not failed.output_object_ids
        assert len(errors)==1 and "corHMM Histories Failed" in errors[0] and "no shortest-path" in errors[0].lower(), errors
        errors.clear()
        passed("GUI native limit failure has correct engine name and leaves no successful result")
        window.corhmm_histories.run_for_result(source.object_id, CorHMMHistoryConfig(histories=2048, threads=2))
        worker = window.trait_history_worker
        deadline = time.monotonic()+60
        while len(worker.cancellation._processes)<2:
            QTest.qWait(25)
            assert time.monotonic()<deadline
        window._request_analysis_cancel(worker)
        wait()
        cancelled = project.runs[-1]
        assert cancelled.status == "cancelled" and not cancelled.output_object_ids
        assert all(p.poll() is not None for p in worker.cancellation._processes)
        assert not (root / cancelled.run_directory / "corhmm-histories.json").exists()
        assert not errors, errors
        passed("Cancel after native sampling starts, with all child processes stopped and no success marker")
        source_run = project.run_by_id(source.generated_by_run_id)
        native = root / source_run.run_directory
        from copy import deepcopy
        expected = json.loads((native / "corhmm_result.json").read_text(encoding="utf-8"))
        changed = deepcopy(expected)
        changed["log_likelihood"] += 1
        try:
            window.corhmm_histories.service.analyze(source_directory=native, directory=work / "mismatch",
                config=CorHMMHistoryConfig(histories=1), expected_statistics=changed)
        except ValueError as exc:
            assert "project result" in str(exc)
        else:
            raise AssertionError("Mismatched fit was accepted")
        assert not (work / "mismatch").exists()
        passed("Mismatch between project snapshot and source fit rejected before engine launch")
        changed_source = work / "changed-label-source"
        shutil.copytree(str(native), str(changed_source))
        state_path = changed_source / "states.json"
        labels = json.loads(state_path.read_text(encoding="utf-8"))
        labels[0], labels[-1] = labels[-1], labels[0]
        state_path.write_text(json.dumps(labels), encoding="utf-8")
        snapshot = json.loads(window.project_service.verify_object_path(project, source).read_text(encoding="utf-8"))
        with patch.object(CorHMMHistoryService, "_run", side_effect=AssertionError("Changed labels must not launch R")):
            try:
                window.corhmm_histories.service.analyze(source_directory=changed_source,
                    directory=work / "mislabeled", config=CorHMMHistoryConfig(histories=1),
                    expected_statistics=snapshot["model_statistics"])
            except ValueError as exc:
                assert "state dictionary" in str(exc)
            else:
                raise AssertionError("Changed biological labels were accepted")
        assert not (work / "mislabeled").exists()
        passed("Swapped source state labels rejected against the authenticated project snapshot before sampling")
        window._close_dtt_windows()
        window.close()
        window.deleteLater()
        QTest.qWait(200)
        assert not unhandled, unhandled
    print("COMPLETED %d Windows check groups" % len(checks), file=sys.__stdout__, flush=True)


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        import traceback
        traceback.print_exc(file=sys.__stderr__)
        raise SystemExit(1)
