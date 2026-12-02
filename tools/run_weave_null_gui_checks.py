"""Real Qt/project lifecycle checks for research-only conditional null analyses."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-project", required=True)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a new test directory")
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QSettings, QTimer, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialogButtonBox, QMessageBox
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.result_table_service import ResultTableService
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_null_config import WeaveNullConfig
    from gui.main_window import MainWindow
    from gui.weave import WeaveConfigDialog
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    window = MainWindow()
    window.resize(1280, 900)
    window.show()
    projects = window.project_service
    source = projects.open(args.source_project)
    project = projects.create(work / "\u4e2d\u6587 null project", name="Weave null GUI checks")
    window._set_current_project(project, restore=False)
    checks, errors, unhandled = [], [], []
    def passed(label):
        checks.append(label)
        print("PASS: " + label, flush=True)
        WeaveAnalysisService.write_json(work / "report.json", dict(checks=checks, errors=errors, unhandled=unhandled))
    def hook(kind, exc, tb):
        unhandled.append("".join(traceback.format_exception(kind, exc, tb)))
        print(unhandled[-1], flush=True)
    sys.excepthook = hook
    def fixture(kind):
        src = next(item for item in source.objects if item.object_type == kind)
        src_path = projects.verify_object_path(source, src)
        run = projects.begin_analysis_run(project, kind, [], requested_config={})
        directory = projects.resolve_relative_path(project, run.run_directory)
        dest = directory / "histories"
        shutil.copytree(str(src_path.parent), str(dest))
        if kind == "biogeo_rs_bsm":
            src_run = source.run_by_id(src.generated_by_run_id)
            req = json.loads(projects.resolve_relative_path(source, src_run.generated_config_path).read_text(encoding="utf-8"))
            shutil.copytree(str(projects.resolve_relative_path(source, req["source_fit"])), str(directory / "fit"))
            WeaveAnalysisService.write_json(directory / "request.json", dict(format="rasp5_biogeo_rs_bsm_request_v1",
                source_fit=projects.relative_path(project, directory / "fit")))
        item = projects.register_result_object(project, run.run_id, object_type=kind, name=kind, result_path=dest / src_path.name)
        projects.complete_analysis_run(project, run.run_id,
            generated_config_path=directory / "request.json" if kind == "biogeo_rs_bsm" else "")
        return item
    trait, bsm = fixture("trait_history_set"), fixture("biogeo_rs_bsm")
    cfg = WeaveConfig(trait.object_id, bsm.object_id, "yes", 8, 1)
    null = WeaveNullConfig(4, 29, 2, "equal", 4)
    dialog = WeaveConfigDialog(project, projects, window)
    dialog.show()
    QTest.qWait(100)
    assert dialog.null_config is None and not dialog.replicates.isVisible()
    dialog.mode.setCurrentIndex(1)
    assert dialog.replicates.isVisible() and not dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
    dialog.simulation_root.setCurrentIndex(1)
    assert dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
    dialog.replicates.setValue(4)
    dialog.null_seed.setValue(29)
    dialog.threads.setValue(2)
    dialog.max_attempts.setValue(3)
    assert not dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
    dialog.max_attempts.setValue(4)
    assert dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
    assert dialog.null_config == null
    assert dialog.grab().save(str(work / "config-null.png"))
    dialog.mode.setCurrentIndex(0)
    assert dialog.null_config is None and dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
    dialog.close()
    passed("Research/descriptive modes preserve selections; simulation root must be explicitly selected")
    heartbeat = [0]
    timer = QTimer()
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start(25)
    def wait(failed=False):
        deadline = time.monotonic() + 300
        while window.weave_worker is not None:
            assert time.monotonic() < deadline, "Weave task timeout"
            QTest.qWait(30)
        QTest.qWait(100)
        assert not unhandled, unhandled
        if not failed:
            assert not errors, errors
    def loaded():
        deadline = time.monotonic() + 30
        view = window.workspace.result_text
        while view.loading:
            assert time.monotonic() < deadline
            QTest.qWait(30)
        return view
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[-1]))), \
            patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        before = heartbeat[0]
        window.weave.run(cfg, null)
        wait()
        assert heartbeat[0] > before + 10
        item = project.objects[-1]
        assert item.object_type == "weave_null_result"
        run = project.run_by_id(item.generated_by_run_id)
        assert run.status == "completed"
        assert item.metadata["audit_status"] == "attempt_limit_reached"
        assert item.metadata["completed_replicates"] == 3 and item.metadata["requested_replicates"] == 4
        assert "replicates" not in run.effective_parameters and "observed" not in run.effective_parameters
        view = loaded()
        assert len(view._tables) == 6
        assert "Only 3/4" in view.message.text() and "not calibrated" in view.message.text()
        assert "attempt limit reached" in view.message.text()
        view.table_choice.setCurrentIndex(1)
        assert view.model.rowCount() == 4
        assert window.grab().save(str(work / "result-null.png"))
        passed("Real GUI native simulation is responsive; incomplete 3/4 audit is prominently flagged, not reported as calibrated")
        path = projects.verify_object_path(project, item)
        packaged = projects.package_analysis_run(project, run.run_id, work / "null-run.zip")
        with zipfile.ZipFile(packaged["path"]) as archive:
            names = archive.namelist()
            assert any(name.endswith("null-audit/null-audit.json") for name in names)
            assert any(name.endswith("null-audit/null-000001/histories/fit.rds") for name in names)
            assert any(name.endswith("null-audit/simulation/attempt-000003.csv") for name in names)
        passed("Existing analysis-package export retains generating inputs, failed attempts, refits and histories")
        # Reopen after relocating the complete project. No original absolute
        # paths or native engine subprocesses may be needed for viewing.
        moved = work / "\u91cd\u5f00 relocated project"
        shutil.copytree(project.root_path, str(moved))
        reopened = projects.open(moved)
        window._set_current_project(reopened, restore=False)
        with patch("subprocess.Popen", side_effect=AssertionError("No engine call when reopening")):
            window._activate_project_object(item.object_id)
            view = loaded()
            assert len(view._tables) == 6 and view.model.rowCount() > 0
        passed("Relocated Chinese/space project reopens all research tables with native engines disabled")
        current = reopened.object_by_id(item.object_id)
        path = projects.verify_object_path(reopened, current)
        for name in ("simulation/attempt-000001.csv", "null-000001/histories/fit.json"):
            companion = path.parent / name
            original = companion.read_bytes()
            for change in ("modify", "delete"):
                try:
                    if change == "modify":
                        companion.write_bytes(original[:-1])
                    else:
                        companion.unlink()
                    window._activate_project_object(item.object_id)
                    view = loaded()
                    assert view.model.rowCount() == 0 and "Cannot read result table" in view.message.text()
                finally:
                    companion.write_bytes(original)
                window._activate_project_object(item.object_id)
                view = loaded()
                assert len(view._tables) == 6 and view.model.rowCount() > 0
        passed("Reopening never reuses stale null tables after nested simulation/refit files change or disappear")
        window.weave.run(cfg, WeaveNullConfig(4, 29, 2, "equal", 100))
        wait()
        complete_item = reopened.objects[-1]
        assert complete_item.metadata["audit_status"] == "completed" and complete_item.metadata["completed_replicates"] == 4
        view = loaded()
        assert window.workspace.result_combo.currentData() == complete_item.object_id
        assert "Both tip states observed" in str(view.model.rows)
        view.table_choice.setCurrentIndex(5)
        assert "rejected_monomorphic" in str(view.model.rows) and view.model.rowCount() > 4, (
            view.table_choice.currentIndex(), view.table_choice.count(),
            [t["title"] for t in view._tables], view.model.rows)
        assert window.grab().save(str(work / "attempts-null.png"))
        passed("GUI completes the conditioned target and displays every accepted/rejected attempt with seeds")
        prior = len(reopened.objects)
        window.weave.run(cfg, null)
        QTest.qWait(800)
        window._request_analysis_cancel(window.weave_worker)
        wait()
        assert reopened.runs[-1].status == "cancelled" and len(reopened.objects) == prior
        assert not window._pending_weave_run_id
        cancelled_dir = projects.resolve_relative_path(reopened, reopened.runs[-1].run_directory)
        assert not (cancelled_dir / "null-audit/null-audit.json").exists()
        passed("GUI cancellation uses existing task controls and publishes no successful result")
        bad = deepcopy(cfg)
        bad.state_one = "absent"
        window.weave.run(bad, null)
        wait(True)
        assert reopened.runs[-1].status == "failed" and len(reopened.objects) == prior
        assert errors and "focal state" in errors[-1]
        errors.clear()
        passed("Invalid inputs retain failed task/request without falling back to descriptive analysis")
        with patch.object(projects, "complete_analysis_run", side_effect=OSError("injected final save failure")):
            window.weave.run(cfg, WeaveNullConfig(1, 29, 2, "equal"))
            wait(True)
        assert reopened.runs[-1].status == "failed" and len(reopened.objects) == prior
        assert len(projects.open(reopened.root_path).objects) == prior
        assert errors and "injected final save failure" in errors[-1]
        errors.clear()
        passed("Final-save failure rolls back null result registration both in memory and on disk")
    timer.stop()
    window.close()
    window.deleteLater()
    QTest.qWait(150)
    assert not errors and not unhandled
    sys.excepthook = sys.__excepthook__
    passed("All null GUI/project checks completed")


if __name__ == "__main__":
    main()
