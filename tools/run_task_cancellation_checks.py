"""Shown GUI and real subprocess cancellation checks; artifacts stay in --workdir."""
import argparse
import importlib
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    work = parser.parse_args().workdir.resolve()
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.workers.cancellable_analysis_worker import CancellableAnalysisWorker
    from infrastructure.task_cancellation import (
        cancellable_run, CancellableThreadPoolExecutor, CancellationToken,
        cancellation_scope, AnalysisCancelled,
    )
    from infrastructure.process_launch import no_console_creationflags

    checks = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def until(predicate, timeout=30):
        deadline = time.monotonic() + timeout
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(5)
        assert predicate(), "Timed out waiting for cancellation state"

    class EngineProbe:
        def __getattr__(self, name):
            return self.execute

        def execute(self, *args, **kwargs):
            output = cancellable_run(
                [sys.executable, "-c", "import time; print('engine started', flush=True); time.sleep(60)"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                creationflags=no_console_creationflags())
            (work / "probe_partial.log").write_text(output.stdout or "", encoding="utf-8")
            return output

    names = {
        "diva_run_worker": "DivaRunWorker", "sdiva_run_worker": "SDivaRunWorker",
        "dec_run_worker": "DECRunWorker", "sdec_run_worker": "SDECRunWorker",
        "biogeobears_run_worker": "BioGeoBEARSRunWorker", "sbgb_run_worker": "SBGBRunWorker",
        "biogeobears_model_test_worker": "BioGeoBEARSModelTestWorker",
        "biogeobears_bsm_event_worker": "BioGeoBEARSBSMEventWorker",
        "biogeobears_bsm_load_worker": "BioGeoBEARSBSMLoadWorker",
        "bbm_run_worker": "BBMRunWorker", "bayestraits_run_worker": "BayesTraitsRunWorker",
        "phytools_run_worker": "PhytoolsRunWorker", "sphytools_run_worker": "SPhytoolsRunWorker",
    }
    for module, name in names.items():
        cls = getattr(importlib.import_module("gui.workers." + module), name)
        kwargs = {key: None for key, param in inspect.signature(cls).parameters.items()
                  if param.default is inspect.Parameter.empty}
        kwargs["service"] = EngineProbe()
        if "tree_entries" in kwargs:
            kwargs["tree_entries"] = []
        worker = cls(**kwargs)
        signals = [QSignalSpy(worker.succeeded), QSignalSpy(worker.failed), QSignalSpy(worker.cancelled)]
        worker.start()
        until(lambda: bool(worker.cancellation._processes))
        processes = list(worker.cancellation._processes)
        QTest.qWait(40)
        worker.cancel()
        worker.cancel()
        until(lambda: not worker.isRunning())
        app.processEvents()
        assert [len(s) for s in signals] == [0, 0, 1], name
        assert all(p.poll() is not None for p in processes), name
        worker.deleteLater()
    passed("All 13 shared analysis worker types stop real subprocesses, emit cancellation once and never succeed")

    class ParallelProbe(CancellableAnalysisWorker):
        def _analyze(self):
            with CancellableThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(EngineProbe().execute) for _ in range(12)]
                return [future.result() for future in futures]

    worker = ParallelProbe()
    worker.start()
    until(lambda: len(worker.cancellation._processes) == 2)
    running = list(worker.cancellation._processes)
    worker.cancel()
    until(lambda: not worker.isRunning())
    assert all(p.poll() is not None for p in running)
    assert len(worker.cancellation._processes) == 2
    worker.deleteLater()
    passed("Parallel engines stop together and queued tree jobs do not launch after cancellation")

    child_path = work / "descendant.pid"
    code = ("import pathlib,subprocess,sys,time; "
            "child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); "
            "pathlib.Path(sys.argv[1]).write_text(str(child.pid)); time.sleep(60)")
    token = CancellationToken()
    with cancellation_scope(token):
        process = token.popen([sys.executable, "-c", code, str(child_path)],
                              creationflags=no_console_creationflags())
    until(child_path.exists)
    child_pid = int(child_path.read_text())
    token.cancel()
    token.wait_for_cleanup()
    assert process.poll() is not None
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        handle = kernel.OpenProcess(0x100000, False, child_pid)
        if handle:
            assert kernel.WaitForSingleObject(handle, 0) == 0, "Engine descendant is still running"
            kernel.CloseHandle(handle)
    with cancellation_scope(token):
        try:
            cancellable_run([sys.executable, "-c", "raise RuntimeError('must not start')"])
        except AnalysisCancelled:
            pass
        else:
            raise AssertionError("A new subprocess started after cancellation")
    passed("Windows process-tree cancellation also terminates a spawned descendant and blocks late launches")
    token.close()

    # The original parent exits immediately; its child retains the stdout pipe.
    orphan_path = work / "exited_parent_child.pid"
    orphan_code = ("import pathlib,subprocess,sys; "
                   "child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); "
                   "pathlib.Path(sys.argv[1]).write_text(str(child.pid))")
    orphan_token = CancellationToken()
    with cancellation_scope(orphan_token):
        parent = orphan_token.popen([sys.executable, "-c", orphan_code, str(orphan_path)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    creationflags=no_console_creationflags())
    until(lambda: orphan_path.exists() and parent.poll() is not None)
    orphan_pid = int(orphan_path.read_text())
    # Starting a later command must not discard ownership of the exited parent.
    with cancellation_scope(orphan_token):
        assert cancellable_run([sys.executable, "-c", "pass"],
                               creationflags=no_console_creationflags()).returncode == 0
    orphan_token.cancel()
    orphan_token.wait_for_cleanup()
    parent.communicate(timeout=5)
    if os.name == "nt":
        handle = kernel.OpenProcess(0x100000, False, orphan_pid)
        if handle:
            assert kernel.WaitForSingleObject(handle, 0) == 0, "Exited parent's child survived cancellation"
            kernel.CloseHandle(handle)
    orphan_token.close()
    passed("An exited parent's descendant is still stopped, including after another launch; inherited output pipes close")

    host = MainWindow()
    host.resize(1180, 780)
    host.show()
    sample = root / "data/benchmarks/psychotria"
    project = host.project_service.create_with_inputs(work / "Cancellation project", [
        {"source_path": str(sample / "Psychotria.tree"), "object_type": "tree"},
        {"source_path": str(sample / "distribution.csv"), "object_type": "range_matrix"},
        {"source_path": str(sample / "dataset.trees"), "object_type": "tree_set"},
    ])
    host._set_current_project(project, restore=False)
    button = host.progress_panel.cancel_button

    class GuiProbe(CancellableAnalysisWorker):
        def __init__(self, result=None, fail=False, delay=True):
            super().__init__()
            self.result, self.fail, self.delay = result, fail, delay

        def _analyze(self):
            if self.fail:
                raise RuntimeError("Deliberate engine error")
            if self.delay:
                EngineProbe().execute()
            return self.result

    def launch_probe(worker, on_success=None, on_failed=None):
        run = host.project_service.begin_analysis_run(project, "DEC", [], requested_config={})
        host._pending_dec_project_run_id = run.run_id
        host._start_analysis_worker(
            worker_attr_name="dec_worker", worker=worker, action=host.run_dec_action,
            busy_text="Cancellation lifecycle test", on_success=on_success or (lambda result: None),
            on_failed=on_failed or host._on_dec_failed, on_finished=host._on_dec_worker_finished)
        return run

    with patch.object(QMessageBox, "critical") as errors:
        worker = GuiProbe()
        run = launch_probe(worker)
        until(lambda: bool(worker.cancellation._processes))
        assert button.isVisible() and button.isEnabled() and button.text() == "Cancel Task"
        assert host.grab().save(str(work / "task_running.png"))
        before = time.monotonic()
        QTest.mouseClick(button, Qt.LeftButton)
        assert time.monotonic() - before < 0.3
        assert button.isVisible() and not button.isEnabled() and button.text() == "Cancelling..."
        assert host.grab().save(str(work / "task_cancelling.png"))
        until(lambda: host.dec_worker is None)
        assert run.status == "cancelled" and not errors.called, errors.call_args_list
        assert not host._project_reconstruction_running()
        assert not button.isVisible() and host.new_analysis_action.isEnabled()
        reopened = host.project_service.open(project.root_path)
        assert reopened.run_by_id(run.run_id).status == "cancelled"
        assert not run.output_object_ids
        assert any(path.endswith("rasp.log") for path in run.log_paths)
        assert host.grab().save(str(work / "task_cancelled.png"))
        late = GuiProbe(result="must not register", delay=False)
        late_run = launch_probe(late, on_success=lambda result: checks.append("INVALID SUCCESS"))
        assert late.wait(5000)
        button.click()
        until(lambda: host.dec_worker is None)
        assert late_run.status == "cancelled" and "INVALID SUCCESS" not in checks
        passed("GUI cancel is responsive, preserves logs and saved Cancelled state, suppresses queued success, and unlocks New Analysis")

        failure = GuiProbe(fail=True)
        failed_run = launch_probe(failure)
        until(lambda: host.dec_worker is None)
        assert failed_run.status == "failed" and errors.call_count == 1
        errors.reset_mock()
        passed("A real worker failure is still recorded as Failed, independently of cancellation")

        class VerificationProbe(GuiProbe):
            def _analyze(self):
                raise RuntimeError("Failure while verifying a saved result")

        host._start_analysis_worker(
            worker_attr_name="dec_worker", worker=VerificationProbe(), action=host.run_dec_action,
            busy_text="Verifying saved result", on_success=lambda result: None,
            on_failed=lambda message: host.progress_panel.set_error("Verification failed"),
            on_finished=host._on_dec_worker_finished)
        until(lambda: host.dec_worker is None)
        assert host.progress_dock.isVisible() and not host._last_task_run_id
        host.task_details_button.click()
        assert host.application_log_dock.isVisible()
        assert "Failure while verifying a saved result" in host.run_log_box.toPlainText()
        host.application_log_dock.hide()
        host.dismiss_task_button.click()
        passed("Failures without a run keep the full reason accessible through Application Log")

        def start_real(method):
            dialog = ProjectAnalysisDialog(host, method=method)
            dialog.accept()
            assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
            if method == "S-DEC":
                dialog.parameter_editor.thread_spin.setValue(2)
            dialog.accept()
            assert dialog.prepared_config is not None, dialog.error_label.text()
            host._apply_analysis_input_draft(dialog.selection())
            host._analysis_handler(method)(prepared_config=dialog.prepared_config)
            host._analysis_input_draft = None
            dialog.close()
            assert not errors.called, errors.call_args_list
            return project.runs[-1]

        for method, attr in (("BioGeoBEARS Model Test", "biogeobears_model_test_worker"),
                             ("S-DEC", "sdec_worker"), ("biogeo-rs Model Test", "biogeo_rs_model_worker")):
            run = start_real(method)
            worker = getattr(host, attr)
            assert worker is not None
            if hasattr(worker, "cancellation"):
                until(lambda: bool(worker.cancellation._processes))
                processes = list(worker.cancellation._processes)
            else:
                until(lambda: worker.service.cli._process is not None)
                processes = [worker.service.cli._process]
            if method == "BioGeoBEARS Model Test":
                assert host.grab().save(str(work / "real_bgb_running.png"))
            QTest.mouseClick(button, Qt.LeftButton)
            if method == "BioGeoBEARS Model Test":
                assert host.grab().save(str(work / "real_bgb_cancelling.png"))
            until(lambda: getattr(host, attr) is None, timeout=60)
            assert run.status == "cancelled", (method, run.status, errors.call_args_list)
            assert all(p.poll() is not None for p in processes)
            assert not run.output_object_ids and not errors.called, errors.call_args_list
            assert host.project_service.open(project.root_path).run_by_id(run.run_id).status == "cancelled"
            passed("Actual %s engine task cancels through the GUI with no result registration" % method)

        run = start_real("DEC")
        until(lambda: host.dec_worker is None, timeout=90)
        assert run.status == "completed" and not errors.called, (run.status, errors.call_args_list)
        assert run.output_object_ids
        passed("A fresh real DEC run succeeds immediately after cancelled tasks")
    host.close()
    for widget in app.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    from PyQt5.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    print("Cancellation checks complete: %s" % work, flush=True)


if __name__ == "__main__":
    main()
