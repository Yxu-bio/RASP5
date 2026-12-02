"""Open real Weave outputs in the existing Windows GUI without engines."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", required=True)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    work.mkdir(parents=True)
    runtime = work/"runtime"
    runtime.mkdir()
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    errors, unhandled, checked = [], [], []
    def exception_hook(kind, exc, tb):
        message = "".join(traceback.format_exception(kind, exc, tb))
        unhandled.append(message)
        (work/"failure.log").write_text(message, encoding="utf-8")
        print(message, file=sys.__stderr__, flush=True)
    sys.excepthook = exception_hook
    window = MainWindow()
    window.resize(1400, 900)
    window.show()
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch("subprocess.Popen", side_effect=AssertionError("Saved Weave viewing must be offline")):
        for index, folder in enumerate(args.cases):
            source = json.loads((Path(folder)/"report.json").read_text(encoding="utf-8"))
            assert source["status"] == "passed"
            project = window.project_service.open(source["project"])
            window._set_current_project(project, restore=False)
            latest = {item.object_type: item for item in project.objects
                      if item.object_type in ("weave_result", "weave_state_state_result", "weave_null_result")}
            for item in latest.values():
                window.project_explorer.select_object(item.object_id)
                QTest.qWait(80)
                window._activate_project_object(item.object_id)
                view = window.workspace.result_text
                deadline = time.monotonic()+60
                while view.loading:
                    assert time.monotonic() < deadline, "Result-table timeout"
                    QTest.qWait(30)
                assert not errors and not unhandled, (errors, unhandled)
                expected = 6 if item.object_type == "weave_state_state_result" else 5 if item.object_type == "weave_result" else None
                assert expected is None or len(view._tables) == expected, (
                    source["dataset"]["id"], item.object_type, len(view._tables), view.message.text())
                assert view.model.rowCount() > 0, view.message.text()
                for table in range(len(view._tables)):
                    view.table_choice.setCurrentIndex(table)
                    QTest.qWait(30)
                    assert not errors and not unhandled
                view.table_choice.setCurrentIndex(4 if expected == 6 else 0)
                QTest.qWait(100)
                screenshot = "%02d-%s-%s.png" % (index, source["dataset"]["id"], item.object_id)
                assert window.grab().save(str(work/screenshot))
                checked.append(dict(dataset=source["dataset"]["id"], object_type=item.object_type,
                                    tables=len(view._tables), screenshot=screenshot))
    window._close_dtt_windows()
    window.close()
    window.deleteLater()
    QTest.qWait(100)
    report = dict(status="passed", checked=checked, errors=errors, unhandled=unhandled)
    (work/"report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS %d real-data result objects opened and all tables selected with engines disabled" % len(checked), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
