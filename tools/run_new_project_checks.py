"""Exercise the shown New Project workflow; keep all generated files in --workdir."""
import argparse
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    for folder in ("runtime", "screenshots", "projects", "other location"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    from app.bootstrap import ApplicationBootstrap
    bootstrap = ApplicationBootstrap()
    bootstrap.inject_conda_dll_paths()
    bootstrap.inject_vendor_packages()
    app = bootstrap.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QSettings, QTimer, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QLineEdit
    from gui import file_dialog_paths
    from gui.dialogs.new_project_dialog import NewProjectDialog
    from gui.main_window import MainWindow

    report = {"checks": [], "screenshots": [], "scale": os.environ.get("QT_SCALE_FACTOR", "1")}
    settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    parent = work / "projects"
    settings.setValue("global/project_create", str(parent))

    def shot(widget, name):
        QTest.qWait(120)
        path = work / "screenshots" / (name + ".png")
        assert widget.grab().save(str(path))
        report["screenshots"].append(str(path))

    def modal(trigger, action, expected_type=NewProjectDialog):
        errors = []

        def interact():
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, expected_type), type(dialog)
                action(dialog)
            except Exception as exc:
                errors.append(exc)
                if isinstance(dialog, QDialog):
                    dialog.reject()

        QTimer.singleShot(200, interact)
        trigger()
        if errors:
            raise errors[0]

    def click_create(dialog):
        assert dialog.create_button.isEnabled(), dialog.error_label.text()
        QTest.mouseClick(dialog.create_button, Qt.LeftButton)

    with patch.object(file_dialog_paths, "_settings", return_value=settings), \
         patch.object(file_dialog_paths, "default_project_location", return_value=parent):
        host = MainWindow()
        host.resize(1100, 740)
        host.show()
        shot(host, "main_before")

        def cancel(dialog):
            assert dialog.name_edit.text() == "New Project"
            assert Path(dialog.folder_edit.text()) == parent / "New Project"
            shot(dialog, "new_project_normal")
            dialog.resize(410, 220)
            shot(dialog, "new_project_small")
            for widget in (dialog.name_edit, dialog.location_edit, dialog.folder_edit,
                           dialog.create_button, dialog.button_box.button(QDialogButtonBox.Cancel)):
                point = widget.mapTo(dialog, widget.rect().bottomRight())
                assert dialog.rect().contains(point), (widget, point)
            dialog.showMaximized()
            shot(dialog, "new_project_maximized")
            assert dialog.isMaximized()
            dialog.showNormal()
            before = dialog.location_edit.text()
            modal(dialog.browse_button.click, lambda browser: browser.reject(), QFileDialog)
            assert dialog.location_edit.text() == before
            dialog.name_edit.setText("Cancelled")
            dialog.location_edit.setText(str(work / "other location"))
            QTest.mouseClick(dialog.button_box.button(QDialogButtonBox.Cancel), Qt.LeftButton)

        modal(host.workspace.project_buttons["New Project..."].click, cancel)
        assert host.current_project is None
        assert not list(parent.iterdir()) and not list((work / "other location").iterdir())
        assert settings.value("global/project_create") == str(parent)
        report["checks"].append("Shown empty-state button, preview, resize/maximize, cancel and browse-cancel")

        modal(host.workspace.project_buttons["New Project..."].click, click_create)
        first = host.current_project
        assert first.name == "New Project" and Path(first.root_path) == parent / "New Project"
        assert not (parent / "rasp5-project.json").exists()
        for folder in list(host.project_service.DATA_DIRECTORIES.values()) + ["runs", "derived", "cache"]:
            assert (Path(first.root_path) / folder).is_dir(), folder
        assert host.project_service.open(first.root_path).project_id == first.project_id
        shot(host, "main_project_created")
        report["checks"].append("Create makes and opens a named child folder with the existing project format")

        def create_second(dialog):
            assert dialog.name_edit.text() == "New Project 2"
            assert Path(dialog.location_edit.text()) == parent
            click_create(dialog)

        modal(host.new_rasp_project_action.trigger, create_second)
        second = host.current_project
        assert Path(second.root_path) == parent / "New Project 2"
        settings.remove("global/project_create")
        assert Path(file_dialog_paths.initial_path(host, "project_create")) == parent
        settings.setValue("global/project_create", str(parent))
        report["checks"].append("File menu creation suggests a unique name in the default Projects location")

        custom_name = "Study " + "\u731b\u8681"

        def create_custom(dialog):
            dialog.name_edit.setText(custom_name)

            def browse(browser):
                assert browser.testOption(QFileDialog.DontUseNativeDialog)
                browser.findChild(QLineEdit, "fileNameEdit").setText(str(work / "other location"))
                shot(browser, "choose_location")
                browser.accept()

            modal(dialog.browse_button.click, browse, QFileDialog)
            assert dialog.name_edit.text() == custom_name
            assert Path(dialog.folder_edit.text()) == work / "other location" / custom_name
            click_create(dialog)

        modal(host.new_rasp_project_action.trigger, create_custom)
        custom = host.current_project
        assert custom.name == custom_name
        assert host.project_service.open(custom.root_path).name == custom_name
        assert Path(settings.value("global/project_create")) == work / "other location"
        assert Path(file_dialog_paths.initial_path(host, "project_create")) == parent
        def default_again(dialog):
            assert Path(dialog.location_edit.text()) == parent
            dialog.reject()

        modal(host.new_rasp_project_action.trigger, default_again)
        report["checks"].append("Actual folder browser, Unicode name and spaces; next creation resets to Projects")

        existing = parent / "Existing"
        existing.mkdir()
        (existing / "keep.txt").write_text("keep", encoding="utf-8")
        (parent / "File").write_text("keep file", encoding="utf-8")

        def invalid(dialog):
            dialog.location_edit.setText(str(parent))
            for name in ("", " ", ".", "..", "../escape", "a/b", "a\\b", "a:b", "a?b", "a.",
                         "CON", "nul.txt", "COM1", "LPT9.txt", "Existing", "File", "New Project"):
                dialog.name_edit.setText(name)
                assert not dialog.create_button.isEnabled(), name
                assert dialog.error_label.text(), name
                dialog.accept()
                assert dialog.created_project is None
            shot(dialog, "existing_destination")
            dialog.name_edit.setText("Valid")
            for location in ("", "relative", "~invalid-user", str(work / "missing"), str(parent / "File")):
                dialog.location_edit.setText(location)
                assert not dialog.create_button.isEnabled(), location
                assert not dialog.folder_edit.text(), location
            dialog.reject()

        modal(host.new_rasp_project_action.trigger, invalid)
        assert host.current_project is custom
        assert (existing / "keep.txt").read_text(encoding="utf-8") == "keep"
        assert (parent / "File").read_text(encoding="utf-8") == "keep file"
        assert Path(settings.value("global/project_create")) == work / "other location"
        report["checks"].append("Invalid names/locations and occupied destinations rejected; old project/files unchanged")

        def fail(dialog):
            dialog.name_edit.setText("Write Failure")
            with patch.object(host.project_service, "save", side_effect=PermissionError("Test write denied")):
                click_create(dialog)
            assert dialog.created_project is None and dialog.isVisible()
            assert "Could not create project" in dialog.error_label.text()
            assert "incomplete" in dialog.error_label.text()
            assert host.current_project is custom
            shot(dialog, "creation_failure")
            dialog.reject()

        modal(host.new_rasp_project_action.trigger, fail)
        assert host.current_project is custom
        assert Path(settings.value("global/project_create")) == work / "other location"
        report["checks"].append("Manifest write failure remains in dialog and does not replace the open project")

        dialog = NewProjectDialog(host.project_service, parent)
        dialog.name_edit.setText("Race")
        create = host.project_service.create

        def occupy_then_create(root, **kwargs):
            Path(root).mkdir()
            (Path(root) / "keep.txt").write_text("other owner", encoding="utf-8")
            return create(root, **kwargs)

        with patch.object(host.project_service, "create", side_effect=occupy_then_create):
            dialog.accept()
        assert dialog.created_project is None
        assert (parent / "Race/keep.txt").read_text(encoding="utf-8") == "other owner"
        assert not (parent / "Race/rasp5-project.json").exists()
        dialog.close()
        empty = parent / "Empty"
        empty.mkdir()
        try:
            create(empty, require_new_directory=True)
        except FileExistsError:
            pass
        else:
            raise AssertionError("Exclusive creation accepted an existing empty directory")
        legacy = create(empty)
        assert host.project_service.open(legacy.root_path).project_id == legacy.project_id
        report["checks"].append("Exclusive creation protects destination races; legacy service callers remain compatible")

        with patch.object(host, "_project_switch_blocked", return_value=True), \
             patch("gui.main_window.NewProjectDialog") as blocked:
            host.new_rasp_project_action.trigger()
            assert not blocked.called
        with patch.object(host, "_choose_directory", return_value=first.root_path):
            host.open_rasp_project_action.trigger()
        assert host.current_project.project_id == first.project_id
        report["checks"].append("Running-analysis guard preserved and Open Project reopens the saved project")
        host.close()
        app.processEvents()

    (work / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("New Project checks passed: %d groups. Evidence: %s" % (len(report["checks"]), work), flush=True)


if __name__ == "__main__":
    main()
