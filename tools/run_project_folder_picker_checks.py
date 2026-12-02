"""Open the actual Qt picker on a disposable project, including its derived directory."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(exist_ok=True, parents=True)
    os.environ.update(TMP=str(work), TEMP=str(work), RASP5_DATA_HOME=str(work))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    sys.excepthook = sys.__excepthook__
    from gui.main_window import MainWindow
    from gui import file_dialog_paths as paths
    from gui.dialogs.workspace_folder_dialog import WorkspaceFolderDialog
    from PyQt5.QtCore import Qt, QSettings, QTimer
    from PyQt5.QtWidgets import QFileDialog

    with TemporaryDirectory(dir=str(work)) as directory:
        base = Path(directory)
        settings = QSettings(str(base / "settings.ini"), QSettings.IniFormat)
        with patch.object(paths, "_settings", return_value=settings):
            window = MainWindow()
            window.setAttribute(Qt.WA_DontShowOnScreen)
            window.showMaximized()
            project = window.project_service.create(base / "02-project", name="Test")
            inside = Path(project.root_path) / "derived"
            settings.setValue("standalone/project", str(inside))
            observed = []

            def choose():
                dialog = app.activeModalWidget()
                if not isinstance(dialog, WorkspaceFolderDialog):
                    return
                screen = app.desktop().availableGeometry(window)
                observed.append((Path(dialog.directory().absolutePath()), dialog.width(), dialog.height(),
                                 screen.width(), screen.height(), dialog.isMaximized() or dialog.isFullScreen()))
                dialog.setDirectory(str(base))
                dialog.accept()
                observed.append(dialog.isVisible() and dialog.error.isVisible())
                dialog.setDirectory(str(inside))
                dialog.accept()
                if dialog.isVisible():
                    dialog.reject()

            QTimer.singleShot(100, choose)
            window.open_rasp_project()
            initial, width, height, sw, sh, maximized = observed[0]
            assert initial != inside and width < sw and height < sh and not maximized, observed
            assert observed[1] and window.current_project.project_id == project.project_id
            assert Path(paths.initial_path(window, "project")) == base
            assert Path(paths.initial_path(None, "project")) == base
            QTimer.singleShot(100, lambda: app.activeModalWidget().reject())
            assert not window._choose_directory("Open RASP5 Project Folder")
            assert Path(paths.initial_path(None, "project")) == base
            with patch.object(QFileDialog, "getExistingDirectory", side_effect=AssertionError("native helper")):
                QTimer.singleShot(100, lambda: app.activeModalWidget().reject())
                assert not window._choose_directory("Import Data Folder", "import")
            window.close()
            settings.sync()
            from PyQt5 import sip
            sip.delete(settings)
            print("PASS: picker %dx%d on %dx%d, invalid folder correction, derived -> project, parent memory, cancel" %
                  (width, height, sw, sh))


if __name__ == "__main__":
    main()
