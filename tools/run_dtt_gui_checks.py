"""Standalone S-DTT and legacy DTT compatibility; linked DTT has its own GUI checks."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys
import time
import traceback
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    work.mkdir(parents=True, exist_ok=True)
    def record_exception(kind, value, trace):
        text = "".join(traceback.format_exception(kind, value, trace))
        (work / "exception.log").write_text(text, encoding="utf-8")
        sys.__excepthook__(kind, value, trace)
    sys.excepthook = record_exception
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, QTimer, Qt, QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QCheckBox, QDialogButtonBox, QMessageBox
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.dtt_config_dialog import DTTConfigDialog
    from application.services.result_table_service import ResultTableService
    from infrastructure.task_cancellation import CancellationToken
    window = MainWindow()
    window.resize(1200, 800)
    window.show()
    project = window.project_service.create(work / "\u4e2d\u6587 project", name="DTT GUI")
    window._set_current_project(project, restore=False)
    newick = "(((A:1,B:1):2,(C:1,D:1):2):4,((E:2,F:2):1,(G:2,H:2):1):4);"
    (work / "time tree.nwk").write_text(newick, encoding="utf-8")
    with (work / "traits.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Name", "Size"])
        writer.writerows(zip("ABCDEFGH", [1, 2, 3, 4, 8, 11, 17, 20]))
    (work / "dated trees.nex").write_text("#NEXUS\nBEGIN TREES;\nTREE one = " + newick +
        "\nTREE two = " + newick + "\nEND;\n", encoding="utf-8")
    checks = []
    messages = []
    retained = []
    failures = []
    heartbeat = [0]
    timer = QTimer()
    timer.setInterval(20)
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start()

    def passed(text):
        checks.append(text)
        print("PASS: " + text, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks, "messages": messages,
            "heartbeat_ticks": heartbeat[0]}, indent=2), encoding="utf-8")

    def click(button):
        assert button.isVisible() and button.isEnabled(), button.text()
        QTest.mouseClick(button, Qt.LeftButton, pos=QPoint(8, button.height() // 2)
                         if isinstance(button, QCheckBox) else button.rect().center())
        QTest.qWait(100)

    def screenshot(widget, name):
        QTest.qWait(100)
        assert widget.isVisible()
        assert widget.grab().save(str(work / (name + ".png")))

    def confirm_next(answer, name, series=False):
        def callback():
            box = app.activeModalWidget()
            try:
                assert isinstance(box, QMessageBox), type(box)
                assert box.icon() == QMessageBox.Question
                assert box.defaultButton() is box.button(QMessageBox.No)
                assert "not substitutions per site" in box.text()
                assert ("all selected trees have" if series else "the selected tree has") in box.text()
                screenshot(box, name)
                if answer == "close":
                    box.close()
                else:
                    click(box.button(answer))
            except BaseException as exc:
                failures.append(exc)
                if box is not None:
                    box.reject()
        QTimer.singleShot(100, callback)

    def wait_run():
        deadline = time.monotonic() + 120
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline, "Task timed out"
            QTest.qWait(50)
        QTest.qWait(100)

    def import_file(dialog, button, name):
        with patch("gui.dialogs.project_analysis_inputs_dialog.get_open_file_name", return_value=(str(work / name), "")):
            click(button)
        assert not dialog.error_label.text(), dialog.error_label.text()

    def configure(dialog, series=False):
        import_file(dialog, dialog.import_tree_button, "time tree.nwk")
        import_file(dialog, dialog.import_matrix_button, "traits.csv")
        if series:
            import_file(dialog, dialog.import_tree_set_button, "dated trees.nex")
        screenshot(dialog, "series_inputs" if series else "inputs")
        with patch.object(QMessageBox, "question", side_effect=AssertionError("Navigation must not ask")):
            click(dialog.buttons.button(QDialogButtonBox.Ok))
        assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
        editor = dialog.parameter_editor
        editor.step_spin.setValue(1)
        editor.bootstrap_spin.setValue(12)
        editor.seed_spin.setValue(29)
        assert not hasattr(editor, "dated_check")
        assert not editor._collect_config().dated_tree_confirmed
        for name, taxa in (("Left", set("ABCD")), ("Right", set("EFGH"))):
            index = next(i for i in range(editor.group_combo.count()) if set(editor.group_combo.itemData(i)) == taxa)
            editor.group_combo.setCurrentIndex(index)
            dialog.parameter_scroll.ensureWidgetVisible(editor.group_name)
            QTest.keyClicks(editor.group_name, name)
            click(editor.add_button)
        assert editor.groups_table.topLevelItemCount() == 2
        editor.groups_table.setCurrentItem(editor.groups_table.topLevelItem(1))
        click(editor.remove_button)
        assert editor.groups_table.topLevelItemCount() == 1
        QTest.keyClicks(editor.group_name, "Right")
        click(editor.add_button)
        screenshot(dialog, "series_parameters_groups" if series else "parameters_groups")
        with patch.object(QMessageBox, "question", side_effect=AssertionError("Back/Parameters must not ask")):
            click(dialog.back_button)
            assert dialog.pages.currentIndex() == 0
            click(dialog.buttons.button(QDialogButtonBox.Ok))
        assert dialog.parameter_editor is editor and editor.groups_table.topLevelItemCount() == 2
        dialog.parameter_scroll.verticalScrollBar().setValue(0)
        screenshot(dialog, "series_parameters_top" if series else "parameters_top")
        count = len(project.runs)
        prefix = "series_" if series else ""
        for answer, name in ((QMessageBox.No, "no"), ("close", "close")):
            confirm_next(answer, prefix + "confirmation_" + name, series)
            click(dialog.buttons.button(QDialogButtonBox.Ok))
            if failures:
                raise failures[-1]
            assert dialog.isVisible() and dialog.pages.currentIndex() == 1
            assert dialog.prepared_config is None and len(project.runs) == count
            assert not window._project_reconstruction_running()
            assert not editor._collect_config().dated_tree_confirmed
            assert editor.groups_table.topLevelItemCount() == 2 and editor.seed_spin.value() == 29
        passed(("S-DTT" if series else "DTT") + ": real default-No popup; No/close retain Parameters and start no task")
        confirm_next(QMessageBox.Yes, prefix + "confirmation_yes", series)
        click(dialog.buttons.button(QDialogButtonBox.Ok))
        if failures:
            raise failures[-1]
        assert dialog.result() == dialog.Accepted, dialog.error_label.text()
        assert dialog.prepared_config.dated_tree_confirmed

    def drive(method):
        def callback():
            dialog = next((w for w in app.topLevelWidgets() if isinstance(w, ProjectAnalysisDialog) and w.isVisible()), None)
            try:
                assert dialog is not None
                retained.append(dialog)
                configure(dialog, method == "S-DTT")
            except BaseException as exc:
                failures.append(exc)
                if dialog is not None:
                    dialog.reject()
        QTimer.singleShot(100, callback)
        window.new_project_analysis(method)
        if failures:
            raise failures[-1]
        wait_run()
        assert project.runs[-1].status == "completed", (project.runs[-1].error_message, messages)
        assert not messages, messages

    with patch.object(QMessageBox, "critical", side_effect=lambda *a: messages.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: messages.append(str(a[1:]))):
        drive("S-DTT")
        run = project.runs[-1]
        item = project.object_by_id(run.output_object_ids[0])
        assert item.object_type == "dtt_result"
        result = window._dtt_windows[item.object_id].result
        assert run.requested_config["groups"] == result.config.groups
        assert run.requested_config["dated_tree_confirmed"] is True and result.config.dated_tree_confirmed
        assert run.generated_config_path.endswith("dtt_request.json") and run.engine["rscript_executable"]["sha256"]
        assert heartbeat[0] > 10
        passed("Shown S-DTT Inputs/Parameters, groups Add/Remove, Back and responsive existing task flow")
        for series in (False, True):
            editor = DTTConfigDialog(tree=window.current_tree, trait_column=result.config.trait_column,
                                     config=result.config, tree_set=series)
            retained.append(editor)
            editor.show()
            QTest.qWait(100)
            assert not editor._collect_config().dated_tree_confirmed
            count = len(project.runs)
            for answer, name in ((QMessageBox.No, "no"), ("close", "close"), (QMessageBox.Yes, "yes")):
                confirm_next(answer, "restored_%s_%s" % ("series" if series else "single", name), series)
                click(editor.buttons.button(QDialogButtonBox.Ok))
                if failures:
                    raise failures[-1]
                assert len(project.runs) == count
                assert editor._collect_config().dated_tree_confirmed == (answer == QMessageBox.Yes)
                assert editor.isVisible() == (answer != QMessageBox.Yes)
            editor.close()
        passed("Standalone and restored DTT/S-DTT configurations prompt afresh; only Yes accepts")
        invalid = DTTConfigDialog(tree=window.current_tree, trait_column=result.config.trait_column,
                                  config=replace(result.config, dated_tree_confirmed=True))
        retained.append(invalid)
        invalid.show()
        invalid.step_spin.setValue(result.config.oldest_slice + 1)
        with patch.object(QMessageBox, "question", side_effect=AssertionError("Invalid parameters must fail first")):
            click(invalid.buttons.button(QDialogButtonBox.Ok))
        assert invalid.isVisible() and "only one" in invalid.error_label.text()
        assert not invalid._collect_config().dated_tree_confirmed
        invalid.close()
        with patch.object(window.dtt_service.runner, "resolve_rscript_path", side_effect=AssertionError("Must not run R")):
            try:
                window.dtt_service.analyze(tree=window.current_tree, matrix=window.current_matrix,
                    config=replace(result.config, dated_tree_confirmed=False), run_name="unconfirmed")
            except ValueError as exc:
                assert "Confirm" in str(exc), str(exc)
            else:
                raise AssertionError("Unconfirmed input must fail")
        passed("Invalid parameters fail before the popup; unconfirmed native requests still fail before R")
        dialog = window._dtt_windows[item.object_id]
        for index in range(dialog.view_combo.count()):
            dialog.view_combo.setCurrentIndex(index)
            screenshot(dialog, "result_" + dialog.view_combo.currentData())
            pixmap = dialog.preview.view.scene().items()[0].pixmap()
            assert not pixmap.isNull()
            image = pixmap.toImage()
            colors = {image.pixel(x, y) for x in range(0, image.width(), 10) for y in range(0, image.height(), 10)}
            assert len(colors) > 30
            for extension in ("png", "svg", "pdf", "csv"):
                dialog.export_to(work / ("%s.%s" % (dialog.view_combo.currentData(), extension)), extension)
        dialog.tabs.setCurrentIndex(1)
        screenshot(dialog, "time_slices")
        dialog.tabs.setCurrentIndex(2)
        screenshot(dialog, "method")
        passed("Four real nonblank figures, table, method and PNG/SVG/PDF/CSV exports")
        dialog.close()
        window._open_project_dtt_result(item)
        QTest.qWait(100)
        assert item.object_id in window._dtt_windows and window._dtt_windows[item.object_id].isVisible()
        passed("Immediate close/reopen keeps a live result window")
        window._close_dtt_windows()
        drive("S-DTT")
        series_run = project.runs[-1]
        series_item = project.object_by_id(series_run.output_object_ids[0])
        series = window._dtt_windows[series_item.object_id].result
        assert series.input_tree_count == 2 and series.method["threads"] == 2
        assert series_run.requested_config["dated_tree_confirmed"] is True
        assert series_run.requested_config["tree_set_profile"]["selected_source_indices"] == [1, 2]
        passed("Shown S-DTT native two-worker run with preserved tree-set selection")
        window._close_dtt_windows()
        cancel_config = replace(result.config, bootstrap_count=100000)
        window.run_dtt(prepared_config=cancel_config)
        cancel_run = project.runs[-1]
        directory = window.project_service.resolve_relative_path(project, cancel_run.run_directory)
        deadline = time.monotonic() + 15
        while not (directory / "per_tree/tree_0001/stdout.log").is_file():
            assert time.monotonic() < deadline
            QTest.qWait(50)
        QTest.qWait(1000)
        screenshot(window, "running_cancellable")
        before = heartbeat[0]
        click(window.progress_panel.cancel_button)
        wait_run()
        assert heartbeat[0] > before and cancel_run.status == "cancelled"
        assert not cancel_run.output_object_ids and not (directory / "dtt_result.json").exists()
        assert cancel_run.log_paths and cancel_run.generated_config_path
        passed("Cancel Task terminates native R, keeps request/logs and publishes no incomplete result")
        bad_script = work / "fail.R"
        bad_script.write_text('stop("Injected native R failure for DTT test")\n', encoding="utf-8")
        window.dtt_service.SCRIPT = bad_script
        window.run_dtt(prepared_config=result.config)
        wait_run()
        failed = project.runs[-1]
        assert failed.status == "failed" and not failed.output_object_ids
        assert "DTT" in messages[-1] and "Injected native R failure" in failed.error_message
        assert failed.log_paths and failed.generated_config_path
        passed("Native R failure recorded as DTT failure; partial logs retained, no result")
        del window.dtt_service.SCRIPT
        messages.clear()
        service = window.project_service
        path = service.resolve_object_path(project, item)
        table = ResultTableService().load({"path": str(path), "type": "dtt_result", "metadata": item.metadata})
        assert table["tables"][0]["rows"]
        passed("Project Results table exposes saved DTT numerical outputs")
        service.save(project)
        project_root = project.root_path
        window.close()
        QTest.qWait(100)
        reopened = MainWindow()
        reopened.show()
        import shutil
        relocated = work / "relocated project"
        shutil.copytree(str(project_root), str(relocated))
        restored_project = reopened.project_service.open(relocated)
        reopened._set_current_project(restored_project, restore=True)
        with patch.object(reopened.dtt_service, "analyze", side_effect=AssertionError("Must not recompute")):
            reopened._activate_project_object(item.object_id)
        restored = reopened._dtt_windows[item.object_id]
        assert restored.result.rows == result.rows
        assert restored.result.config.dated_tree_confirmed
        screenshot(restored, "reopened")
        assert not messages, messages
        passed("Closed and reopened MainWindow/project: saved DTT figures and rows restored without R rerun")
        reopened.close()
        QTest.qWait(100)
    timer.stop()
    for retained_dialog in retained:
        retained_dialog.close()
        retained_dialog.deleteLater()
    window.deleteLater()
    reopened.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    print("DTT GUI checks completed: %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
