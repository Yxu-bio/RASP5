"""Crash the persistence step of a real completed DEC fixture; only modify new copies."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.bootstrap import ApplicationBootstrap
boot = ApplicationBootstrap()
boot.inject_vendor_packages()
from dataclasses import replace
from application.services.project_service import ProjectService

EXIT = 86


def dec(project):
    return next(r for r in project.runs if r.method == "DEC" and r.output_object_ids)


def crash(folder, phase, status):
    if not (folder / ".test-finalization-copy").is_file():
        raise ValueError("Refusing to interrupt anything other than a generated test copy.")
    service = ProjectService()
    p = service.open(folder)
    r = dec(p)
    assert r.status == "completed"
    original = replace(r)
    r.finished_at = r.generated_config_path = ""
    r.log_paths, r.effective_parameters, r.engine, r.status = [], {}, {}, "running"
    service._save_run_record(p, r)
    service._write_run_summary(p, r)
    service.save(p)
    write = service._atomic_write

    def checkpoint(path, data):
        if phase == "mid-record" and path.name == "run.json":
            from tempfile import NamedTemporaryFile

            class Partial:
                def __init__(self, *args, **kwargs):
                    self.tmp = NamedTemporaryFile(*args, **kwargs)
                    self.name = self.tmp.name

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    self.tmp.close()

                def write(self, payload):
                    self.tmp.write(payload[:len(payload) // 2])
                    self.tmp.flush()
                    os._exit(EXIT)

            with patch("application.services.project_service.NamedTemporaryFile", Partial):
                write(path, data)
        write(path, data)
        if phase == {"summary.txt": "summary", "run.json": "record",
                     service.MANIFEST_FILENAME: "manifest"}.get(path.name):
            os._exit(EXIT)

    with patch.object(service, "_atomic_write", side_effect=checkpoint):
        args = dict(effective_parameters=original.effective_parameters, engine=original.engine,
                    generated_config_path=str(folder / original.generated_config_path),
                    log_paths=[folder / path for path in original.log_paths])
        if status == "completed":
            service.complete_analysis_run(p, r.run_id, **args)
        elif status == "failed":
            service.fail_analysis_run(p, r.run_id, "engine failed", **args)
        else:
            service.cancel_analysis_run(p, r.run_id, "user cancelled", **args)
    raise AssertionError("Checkpoint not reached")


def check(source, work):
    if source == work or source in work.parents:
        raise ValueError("Use a new work directory outside the source project.")
    work.mkdir(parents=True, exist_ok=False)
    s = ProjectService()
    for phase, status, damage in (
            ("summary", "completed", ""), ("mid-record", "completed", ""),
            ("record", "completed", ""), ("manifest", "completed", ""),
            ("record", "failed", ""), ("record", "cancelled", ""),
            ("record", "completed", "result"), ("record", "completed", "node-tree"),
            ("record", "completed", "wrong-run"), ("record", "completed", "truncated")):
        folder = work / ("\u9879\u76ee-%s-%s-%s" % (phase, status, damage))
        shutil.copytree(str(source), str(folder))
        (folder / ".test-finalization-copy").touch()
        p = s.open(folder)
        original = dec(p)
        result = p.object_by_id(original.output_object_ids[0])
        result_path = s.verify_object_path(p, result)
        assert result.metadata.get("nodes_tree_sha256"), "Use a native DEC fixture with its companion node tree."
        native = result_path.read_bytes()
        rc = subprocess.call([sys.executable, "-B", __file__, "--project", str(folder),
                              "--crash", phase, "--status", status])
        assert rc == EXIT, (phase, rc)
        record = folder / original.run_directory / "run.json"
        summary = record.with_name("summary.txt")
        if phase == "mid-record":
            assert list(record.parent.glob(".rasp5-write-*.tmp"))
        if damage == "result":
            result_path.write_bytes(native[:len(native) // 2])
        elif damage == "node-tree":
            (folder / result.metadata["nodes_tree_path"]).write_bytes(b"changed")
        elif damage == "wrong-run":
            data = json.loads(record.read_text(encoding="utf-8"))
            data["id"] += "_other"
            record.write_text(json.dumps(data), encoding="utf-8")
        elif damage == "truncated":
            record.write_bytes(record.read_bytes()[:47])
        before = record.read_bytes()
        p = s.open(folder)
        if phase != "manifest":
            assert dec(p).status == "running"
        if phase == "record" and not damage:
            # A prior version wrote run.json before summary.txt. Also exercise
            # a failed first recovery and retry with the very same project object.
            summary.write_bytes(b"incomplete")
            with patch.object(s, "save", side_effect=OSError("manifest unavailable")):
                try:
                    s.recover_interrupted_runs(p)
                except OSError:
                    pass
                else:
                    raise AssertionError("Save error hidden")
            assert dec(p).status == "running"
        s.recover_interrupted_runs(p)
        restored = s.open(folder)
        final = dec(restored)
        expected = "interrupted" if damage or phase in ("summary", "mid-record") else status
        assert final.status == expected, (phase, status, damage, final)
        assert json.loads(record.read_text(encoding="utf-8")) == final.to_dict()
        assert "Status: %s\n" % expected in summary.read_text(encoding="utf-8")
        assert final.output_object_ids == original.output_object_ids
        if expected == "interrupted":
            output = restored.object_by_id(result.object_id)
            assert output.object_type == "unverified_output"
            assert output.metadata["unverified_original_type"] == result.object_type
            assert output.object_id not in restored.active_object_ids.values()
        assert damage == "result" or result_path.read_bytes() == native
        if expected != "interrupted":
            assert json.loads(before.decode("utf-8")) == final.to_dict()
            assert final.engine == original.engine and final.effective_parameters == original.effective_parameters
        if damage:
            assert "could not be verified" in final.error_message
            assert next(record.parent.glob("run-before-recovery-*.json")).read_bytes() == before
        assert not s.recover_interrupted_runs(s.open(folder))
        print("PASS:", phase, status, damage or "intact", "=>", expected, flush=True)
    check_desktop(work)


def check_desktop(work):
    import time
    from PyQt5.QtCore import QEvent, QSettings, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui import file_dialog_paths
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["RASP5_DATA_HOME"] = str(work / "ui")
    app = boot.build_qt_application()
    from gui.main_window import MainWindow
    settings = QSettings(str(work / "test.ini"), QSettings.IniFormat)
    with patch.object(file_dialog_paths, "_settings", return_value=settings):
        host = MainWindow()
        host.show()
        sets = []
        for case in ("manifest-completed-", "record-completed-", "record-completed-result"):
            host._open_rasp_project_path(work / ("\u9879\u76ee-" + case))
            p = host.current_project
            run = dec(p)
            host.project_explorer.select_run(run.run_id)
            view = host.workspace.result_text
            deadline = time.monotonic() + 30
            while view.loading:
                assert time.monotonic() < deadline
                QTest.qWait(20)
            if case.endswith("result"):
                assert host.workspace.result_combo.count() == 0
                assert host.project_explorer.result_for_run(run.run_id) is None
            else:
                model = view.table.model()
                sets.append([[model.data(model.index(i, j), Qt.DisplayRole) for j in range(model.columnCount())]
                             for i in range(model.rowCount())])
        assert sets[0] and sets[0] == sets[1]
        print("PASS: %d native DEC table rows unchanged; damaged result unavailable in GUI." % len(sets[0]))

        host._open_rasp_project_path(work / "\u9879\u76ee-record-completed-")
        p = host.current_project
        run = dec(p)
        s = host.project_service
        write = s._atomic_write
        original = replace(run)
        for block, intended in ((s.MANIFEST_FILENAME, "completed"), ("summary.txt", "failed"), ("run.json", "failed")):
            run.status, run.finished_at = "running", ""
            s._save_run_record(p, run)
            s.save(p)

            def locked(path, data):
                if path.name == block:
                    raise PermissionError("injected file in use")
                write(path, data)

            def finish(result):
                return s.complete_analysis_run(p, run.run_id, effective_parameters=original.effective_parameters,
                                               engine=original.engine)

            with patch.object(s, "_atomic_write", side_effect=locked), patch.object(QMessageBox, "critical") as warning:
                if intended == "completed":
                    host._pending_dec_project_run_id = run.run_id
                    with patch.object(host, "_apply_dec_result", side_effect=finish):
                        host._on_dec_finished(None)
                else:
                    host._record_project_run_failure(p, run.run_id, "real failure reason")
                assert warning.called and run.status == intended
            host.save_rasp_project()
            assert dec(s.open(p.root_path)).to_dict() == run.to_dict()
            record = Path(p.root_path) / run.run_directory / "run.json"
            assert json.loads(record.read_text(encoding="utf-8")) == run.to_dict()
            assert run.error_message == ("real failure reason" if intended == "failed" else "")
            if intended == "completed":
                s.fail_analysis_run(p, run.run_id, "late view failure")
                assert run.status == "completed"
        pending = s.begin_analysis_run(p, "Registration fixture", [])
        output = Path(p.root_path) / pending.run_directory / "partial.txt"
        output.write_bytes(b"partial fixture")
        with patch.object(s, "save", side_effect=PermissionError("manifest unavailable")):
            try:
                s.register_result_object(p, pending.run_id, name="partial", object_type="trait_result",
                                         result_path=output)
            except PermissionError:
                pass
            else:
                raise AssertionError("Registration failure hidden")
        assert not pending.output_object_ids and not any(i.generated_by_run_id == pending.run_id for i in p.objects)
        assert output.read_bytes() == b"partial fixture"
        s.fail_analysis_run(p, pending.run_id, "not registered")
        assert host.close()
        host.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        print("PASS: DEC completion/error callbacks preserve the intended outcome across save failures and retry.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--workdir", type=Path)
    parser.add_argument("--crash", help=argparse.SUPPRESS)
    parser.add_argument("--status", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.crash:
        crash(args.project.resolve(), args.crash, args.status)
    elif args.workdir:
        boot.inject_conda_dll_paths()
        check(args.project.resolve(), args.workdir.resolve())
    else:
        parser.error("--workdir is required")
