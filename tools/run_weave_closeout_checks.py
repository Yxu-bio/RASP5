"""Verify retired analysis entries, offline legacy viewing and coexistence."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--state-project", type=Path, required=True)
    parser.add_argument("--event-project", type=Path, required=True)
    parser.add_argument("--null-project", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMenu, QMessageBox, QDialogButtonBox
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_null_config import WeaveNullConfig
    from domain.models.weave_state_state_config import WeaveStateStateConfig
    from gui.main_window import MainWindow
    from gui.weave import WeaveConfigDialog
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    checks, errors = [], []

    def hook(kind, exc, tb):
        message = "".join(traceback.format_exception(kind, exc, tb))
        errors.append(message)
        (work / "failure.log").write_text(message, encoding="utf-8")
        print(message, file=sys.__stderr__, flush=True)
    sys.excepthook = hook

    def passed(message):
        checks.append(message)
        print("PASS " + message, file=sys.__stdout__, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors), indent=2), encoding="utf-8")

    def view_result(window, item, expected_tables):
        window.project_explorer.select_object(item.object_id)
        window._activate_project_object(item.object_id)
        view = window.workspace.result_text
        deadline = time.monotonic() + 60
        while view.loading:
            assert time.monotonic() < deadline, "Result-table timeout"
            QTest.qWait(30)
        assert not errors, errors
        assert len(view._tables) == expected_tables, view.message.text()
        assert view.model.rowCount() > 0, view.message.text()
        window.workspace.show_run(item.generated_by_run_id)
        assert window.workspace.repeat_button.isHidden()

    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    try:
        assert not window.run_weave_action.isVisible()
        menus = window.findChildren(QMenu)
        assert all(window.run_weave_action not in menu.actions() for menu in menus)
        assert any(window.run_weave_state_state_action in menu.actions() for menu in menus)
        passed("Only state coexistence remains in the history-association menu")
        projects = window.project_service
        copied = {}
        with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
             patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))):
            for kind, source, tables in (("weave_state_state_result", args.state_project, 6),
                                         ("weave_result", args.event_project, 5),
                                         ("weave_null_result", args.null_project, 6)):
                folder = work / (kind + " copied project")
                shutil.copytree(str(source), str(folder))
                copied[kind] = folder
                project = projects.open(folder)
                item = next(i for i in project.objects if i.object_type == kind)
                path = projects.verify_object_path(project, item)
                hashes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.parent.rglob("*") if p.is_file()}
                with patch("subprocess.Popen", side_effect=AssertionError("Offline viewing started an engine")):
                    window._set_current_project(project, restore=False)
                    view_result(window, item, tables)
                    assert window.grab().save(str(work / (kind + ".png")))
                assert hashes == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in hashes}
                passed("Offline saved %s opens without changing saved files" % kind)

            project = projects.open(copied["weave_state_state_result"])
            window._set_current_project(project, restore=False)
            item = next(i for i in project.objects if i.object_type == "weave_state_state_result")
            previous = window.weave.state_state_service.read(projects.verify_object_path(project, item))
            cfg = WeaveStateStateConfig(**previous["config"])
            cfg.pairs = 4
            dialog = WeaveConfigDialog(project, projects, window)
            dialog.show()
            QTest.qWait(100)
            assert dialog.mode.count() == 1 and dialog.mode.currentData() == "state_state"
            assert dialog.mode.findData("descriptive") == dialog.mode.findData("null") == -1
            assert all(not widget.isVisible() for widget in dialog.null_fields)
            assert not dialog.state.isVisible()
            dialog.trait.setCurrentIndex(dialog.trait.findData(cfg.trait_history_id))
            dialog.bsm.setCurrentIndex(dialog.bsm.findData(cfg.bsm_history_id))
            assert dialog.buttons.button(QDialogButtonBox.Ok).isEnabled(), dialog.status.text()
            assert isinstance(dialog.config, WeaveStateStateConfig) and dialog.null_config is None
            assert dialog.grab().save(str(work / "coexistence-config.png"))
            dialog.close()
            for mode in ("descriptive", "null"):
                try:
                    WeaveConfigDialog(project, projects, window, comparison=mode)
                except ValueError:
                    pass
                else:
                    raise AssertionError("Retired dialog accepted " + mode)
            passed("Coexistence dialog has no event or null option or visible controls")

            count = len(project.runs)
            event = WeaveConfig(cfg.trait_history_id, cfg.bsm_history_id, "1", 4, 1)
            with patch.object(QMessageBox, "information") as notice, \
                 patch.object(window, "_start_analysis_worker", side_effect=AssertionError("Retired analysis started")):
                window.run_weave_action.trigger()
                window.weave.run(comparison="null")
                window.weave.run(event)
                window.weave.run(event, WeaveNullConfig())
                window.weave.run(cfg, WeaveNullConfig())
                assert notice.call_count == 5
            assert len(project.runs) == count
            passed("Stale callbacks and prepared event/null requests cannot start new GUI tasks")

            window.weave.run(deepcopy(cfg))
            deadline = time.monotonic() + 180
            while window.weave_worker is not None:
                assert time.monotonic() < deadline, "Coexistence worker timeout"
                QTest.qWait(30)
            assert not errors, errors
            run = project.runs[-1]
            assert len(project.runs) == count + 1 and run.status == "completed", run.error_message
            item = next(project.object_by_id(i) for i in run.output_object_ids
                        if project.object_by_id(i).object_type == "weave_state_state_result")
            expected = window.weave.state_state_service.read(projects.verify_object_path(project, item))
            assert len(expected["history_pairs"]) == cfg.pairs
            assert window.run_weave_state_state_action.isEnabled()
            passed("Remaining coexistence workflow completes a real saved-history calculation and restores its action")
            identity, folder = item.object_id, project.root_path
            window.close()
            window.deleteLater()
            QTest.qWait(100)
            window = MainWindow()
            window.show()
            with patch("subprocess.Popen", side_effect=AssertionError("Reopen started an engine")):
                project = window.project_service.open(folder)
                window._set_current_project(project, restore=False)
                item = project.object_by_id(identity)
                view_result(window, item, 6)
                actual = window.weave.state_state_service.read(window.project_service.verify_object_path(project, item))
                assert actual == expected
            passed("Fresh window reopens the new coexistence result offline with identical statistics")
    finally:
        window.close()
        window.deleteLater()
        QTest.qWait(100)


if __name__ == "__main__":
    main()
