"""Exercise real desktop windows, including abrupt owner death. Use a new workdir."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def exercise(work, child):
    os.environ["RASP5_DATA_HOME"] = str(work / ("child-app" if child else "app"))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QSettings
    from PyQt5.QtWidgets import QMessageBox
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from application.services.project_edit_lock import ProjectEditLock

    def snapshot(folder):
        return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*")
                if p.is_file() and p.name != ".rasp5-edit.lock"}

    def expect_busy(window, path):
        project = window.current_project
        with patch.object(QMessageBox, "warning") as warning, patch.object(QMessageBox, "critical") as error, \
                patch.object(window.project_service, "open", side_effect=AssertionError("read before lock")) as read:
            window._open_rasp_project_path(path)
            read.assert_not_called()
            error.assert_not_called()
            assert warning.call_count == 1 and warning.call_args[0][1] == "Project in Use"
        assert window.current_project is project

    ini = work / ("child.ini" if child else "parent.ini")
    with patch.object(file_dialog_paths, "_settings", return_value=QSettings(str(ini), QSettings.IniFormat)):
        a = MainWindow()
        a.show()
        s = a.project_service
        target = work / "project \u6d4b\u8bd5"
        manifest = target / s.MANIFEST_FILENAME
        if child:
            a._open_rasp_project_path(target)
            r = s.begin_analysis_run(a.current_project, "Crash fixture", [])
            (work / "ready").write_text(r.run_id, encoding="ascii")
            sys.stdin.read(1)
            return
        other = work / "other"
        spare = work / "spare"
        for path in (target, other, spare):
            s.create(path)
        b = MainWindow()
        b.show()
        a._open_rasp_project_path(target)
        b._open_rasp_project_path(other)
        run = s.begin_analysis_run(a.current_project, "DEC", [])
        before = snapshot(target)
        expect_busy(b, manifest)
        alias = work / "alias"
        alias.mkdir()
        try:
            (alias / manifest.name).symlink_to(manifest)
        except OSError as exc:
            if getattr(exc, "winerror", 0) != 1314 and str(exc) != "symbolic link privilege not held":
                raise
            # Python 3.6 may lack the privilege. Exercise canonical manifest lookup
            # independently, without claiming a real file symlink was created.
            link = alias / manifest.name
            link.touch()
            resolve = Path.resolve
            with patch.object(Path, "resolve", lambda path: manifest if path == link else resolve(path)):
                expect_busy(b, alias)
            print("Canonical path test passed; real file symlink unavailable on this host.")
        else:
            expect_busy(b, alias)
        a._open_rasp_project_path(manifest)
        assert snapshot(target) == before and run.status == "running"
        tree = s.import_data_object(a.current_project, ROOT / "data/benchmarks/psychotria/Psychotria.tree", "tree")
        s.complete_analysis_run(a.current_project, run.run_id)
        # A copied project has an independent lock, even if copied while in use.
        clone = work / "clone"
        shutil.copytree(str(target), str(clone))
        b._open_rasp_project_path(clone)
        assert Path(b.current_project.root_path) == clone
        a._pending_dec_project_run_id = "active"
        with patch.object(QMessageBox, "information"):
            assert not a.close()
        a._pending_dec_project_run_id = ""
        expect_busy(b, target)
        with patch.object(a, "_dispose_result_window", return_value=False):
            assert not a._set_current_project(spare, True)
            assert not a.close()
        ProjectEditLock(spare).close()
        expect_busy(b, target)
        with patch.object(a.project_service, "save", side_effect=OSError("disk full")), \
                patch.object(QMessageBox, "critical"):
            assert not a.close()
            a._open_rasp_project_path(spare)
        ProjectEditLock(spare).close()
        expect_busy(b, target)
        with patch.object(a.project_service, "recover_interrupted_runs", side_effect=OSError("record unwritable")), \
                patch.object(QMessageBox, "critical") as error:
            a._open_rasp_project_path(spare)
            assert error.call_count == 1 and Path(a.current_project.root_path) == target
        ProjectEditLock(spare).close()
        expect_busy(b, target)
        original_show = a._show_current_project

        def fail_show(project, restore, interrupted):
            original_show(project, restore, interrupted)
            if Path(project.root_path) == spare:
                raise ValueError("injected display failure")

        with patch.object(a, "_show_current_project", side_effect=fail_show), \
                patch.object(QMessageBox, "critical") as error:
            a._open_rasp_project_path(spare)
            assert error.call_count == 1 and Path(a.current_project.root_path) == target
            assert a.windowTitle().endswith(target.name)
        ProjectEditLock(spare).close()
        expect_busy(b, target)
        a._open_rasp_project_path(spare)
        assert Path(a.current_project.root_path) == spare
        a._open_rasp_project_path(other)
        b._open_rasp_project_path(target)
        assert Path(b.current_project.root_path) == target
        assert b.current_project.run_by_id(run.run_id).status == "completed"
        assert s.verify_object_path(b.current_project, b.current_project.object_by_id(tree.object_id)).is_file()
        assert b.close() and a.close()
        print("PASS: duplicate open leaves disk untouched; clone, switch, cancel and save failure preserve ownership.")

        # Stop only the test child, without allowing Qt's normal close handler.
        proc = subprocess.Popen([sys.executable, "-B", __file__, "--workdir", str(work), "--owner"],
                                stdin=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 30
            while not (work / "ready").is_file():
                assert proc.poll() is None and time.monotonic() < deadline, "owner did not start"
                time.sleep(0.05)
            fresh = MainWindow()
            crash_id = (work / "ready").read_text(encoding="ascii")
            before = snapshot(target)
            expect_busy(fresh, target)
            assert snapshot(target) == before
        finally:
            proc.kill()
            proc.wait(timeout=10)
            proc.stdin.close()
        fresh._open_rasp_project_path(target)
        crashed = fresh.current_project.run_by_id(crash_id)
        assert crashed.status == "interrupted"
        record = json.loads((target / crashed.run_directory / "run.json").read_text(encoding="utf-8"))
        assert record["status"] == "interrupted" and crashed.finished_at
        assert fresh.current_project.run_by_id(run.run_id).status == "completed"
        assert s.verify_object_path(fresh.current_project, fresh.current_project.object_by_id(tree.object_id)).is_file()
        assert fresh.close()
        print("PASS: an independent live process blocks recovery; after forced exit only its unfinished run is interrupted.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workdir", required=True, type=Path)
    p.add_argument("--owner", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    work = args.workdir.resolve()
    if not args.owner:
        work.mkdir(parents=True, exist_ok=False)
    exercise(work, args.owner)
