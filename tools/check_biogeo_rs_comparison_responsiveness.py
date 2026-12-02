"""Check the lazy comparison tab against a saved RASP5 project (read only)."""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check_streaming():
    from infrastructure.biogeo_rs.cli import BiogeoProtocolError, read_sectioned_tsv, stable_file_fingerprint, stable_fingerprint
    with TemporaryDirectory() as temp:
        file_path = Path(temp) / "artifact.tsv"
        content = b"format\tcheck-v1\r\nstatus\tavailable\r\n\r\na\r\nx\ty\r\n1\t2\r\n\r\nb\r\nx\ty\r\n3\r\n"
        file_path.write_bytes(content)
        assert stable_file_fingerprint(file_path) == stable_fingerprint(content)
        try:
            read_sectioned_tsv(file_path, "check-v1", ("a", "b"), retain_sections=())
        except BiogeoProtocolError as exc:
            assert "width in b" in str(exc)
        else:
            raise AssertionError("Full validation did not check an unretained section")
        header, sections = read_sectioned_tsv(
            file_path, "check-v1", ("a", "b"), retain_sections=("a",), stop_after_retained=True)
        assert header["status"] == "available" and sections["a"][1] == [{"x": "1", "y": "2"}]
        assert sections["b"] is None
        file_path.write_bytes(content[:content.index(b"\r\n\r\nb")])
        try:
            read_sectioned_tsv(file_path, "check-v1", ("a", "b"),
                               retain_sections=("a",), stop_after_retained=True)
        except BiogeoProtocolError as exc:
            assert "Unterminated" in str(exc)
        else:
            raise AssertionError("A prematurely terminated targeted section was accepted")


def main(project_path, validate_workflow=False):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
    from PyQt5.QtWidgets import QTabWidget
    from domain.models.rasp_project import RASPProject
    from gui.main_window import MainWindow
    from gui.widgets.analysis_result_summary import AnalysisResultSummary

    check_streaming()
    app = boot.build_qt_application()
    project = RASPProject.from_dict(json.loads(
        (project_path / "rasp5-project.json").read_text(encoding="utf-8-sig")), root_path=project_path)
    item = next(item for item in reversed(project.objects)
                if item.object_type == "model_comparison" and item.metadata.get("backend") == "biogeo-rs")
    window = MainWindow()
    # MainWindow.closeEvent normally persists the active project.
    def forbid_save(*args, **kwargs):
        raise AssertionError("The saved-project responsiveness test must not write the manifest")
    window.project_service.save = forbid_save
    window.current_project = project
    started = time.monotonic()
    window._open_project_model_comparison(item)
    dialog = window._model_comparison_dialog
    assert dialog.isVisible() and len(dialog.result.rows) == 6
    tabs = next(t for t in dialog.findChildren(QTabWidget)
                if t.currentIndex() >= 0 and t.tabText(t.currentIndex()) == "Model Comparison")
    ancestral = tabs.findChild(AnalysisResultSummary, "comparisonAncestralRanges")
    open_seconds = time.monotonic() - started
    assert not ancestral.loading and not ancestral.model.rowCount()
    assert open_seconds < 2, open_seconds

    pulses = [time.monotonic()]
    timer = QTimer()
    timer.timeout.connect(lambda: pulses.append(time.monotonic()))
    timer.start(25)
    started = time.monotonic()
    loop = QEventLoop()
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    ancestral.result_ready.connect(loop.quit)
    tabs.setCurrentWidget(ancestral)
    assert ancestral.loading
    deadline.start(90000)
    loop.exec_()
    deadline.stop()
    pulses.append(time.monotonic())
    timer.stop()
    largest_gap = max(b - a for a, b in zip(pulses, pulses[1:]))
    assert largest_gap < 1, largest_gap
    assert not ancestral.loading and ancestral.model.rowCount() > 0, ancestral.message.text()
    rows = ancestral.model.rows
    assert 0 <= rows[0][3] <= 1 and "branch-top" in ancestral.note.text()
    table = ancestral.model.rows
    tabs.setCurrentIndex(0)
    tabs.setCurrentWidget(ancestral)
    assert not ancestral.loading and ancestral.model.rows is table
    print(json.dumps(dict(open_seconds=open_seconds, ancestral_seconds=time.monotonic() - started,
                          rows=len(rows), maximum_event_loop_gap=largest_gap,
                          artifact_bytes=Path(dialog.result.model_average_path).stat().st_size)), flush=True)
    if ancestral._browse_table is not None:
        browse_loop = QEventLoop()
        browse_poll = QTimer()
        browse_poll.setInterval(25)
        browse_poll.timeout.connect(lambda: browse_loop.quit() if not ancestral._browse_busy else None)
        deadline.timeout.connect(browse_loop.quit)

        def check_browse(action):
            pulses[:] = [time.monotonic()]
            timer.start(25)
            action()
            deadline.start(10000)
            browse_poll.start()
            browse_loop.exec_()
            browse_poll.stop()
            deadline.stop()
            timer.stop()
            pulses.append(time.monotonic())
            gap = max(b - a for a, b in zip(pulses, pulses[1:]))
            assert not ancestral._browse_busy and gap < 1, gap
            return gap

        filter_gap = check_browse(lambda: ancestral.search.setText("not-an-ancestral-range"))
        assert ancestral.model.rowCount() == 0
        check_browse(ancestral.search.clear)
        assert ancestral.model.rowCount() == len(rows)
        sort_gap = check_browse(lambda: ancestral._sort_large_table(3))
        assert ancestral.model.rows[0][3] == min(row[3] for row in rows)
        print(json.dumps(dict(filter_event_loop_gap=filter_gap, sort_event_loop_gap=sort_gap)), flush=True)
    if validate_workflow:
        from application.services.biogeo_rs_model_service import BiogeoRSModelService
        from domain.models.biogeo_rs_config import BiogeoRSConfig
        from gui.workers.biogeo_rs_model_worker import BiogeoRSModelWorker
        from infrastructure.biogeo_rs.cli import BiogeoCLI
        run = project.run_by_id(item.generated_by_run_id)
        cli = BiogeoCLI(run.engine["biogeo_cli"]["path"], allow_development=True)
        service = BiogeoRSModelService(cli)
        config = BiogeoRSConfig.from_preset_dict(run.requested_config)
        root = project_path / item.metadata["artifact_path"]
        service.analyze = lambda **kwargs: service._import_result(root, config)
        worker = BiogeoRSModelWorker(service=service, tree=None, matrix=None, source_tree_path=None,
                                     config=config, run_directory=None)
        result, errors = [], []
        worker.succeeded.connect(result.append)
        worker.failed.connect(errors.append)
        worker.finished.connect(loop.quit)
        pulses[:] = [time.monotonic()]
        timer.start(25)
        worker.start()
        loop.exec_()
        worker.wait()
        pulses.append(time.monotonic())
        timer.stop()
        gap = max(b - a for a, b in zip(pulses, pulses[1:]))
        assert not errors and result, errors
        assert [(r.model_name, r.log_likelihood) for r in result[0].rows] == [
            (r.model_name, r.log_likelihood) for r in dialog.result.rows]
        assert gap < 1, gap
        print(json.dumps(dict(validation_seconds=pulses[-1] - pulses[0], maximum_event_loop_gap=gap)), flush=True)
    dialog.close()
    window.current_project = None
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--validate-workflow", action="store_true")
    args = parser.parse_args()
    main(args.project.resolve(), args.validate_workflow)
