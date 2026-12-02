from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QFileDialog, QLabel

from gui.window_behavior import configure_resizable_window


def containing_project(folder, manifest):
    folder = Path(folder).resolve()
    if folder.is_dir():
        for root in (folder, *folder.parents):
            if (root / manifest).is_file():
                if root == folder or folder.relative_to(root).parts[0].casefold() in (
                        "cache", "data", "derived", "runs", "exports"):
                    return root
                break
    return None


class WorkspaceFolderDialog(QFileDialog):
    """A resizable folder picker whose initial geometry is controlled by RASP."""

    def __init__(self, parent, title, directory, manifest=None):
        super().__init__(parent)
        self.setOption(QFileDialog.DontUseNativeDialog, True)
        self.setFileMode(QFileDialog.Directory)
        self.setOption(QFileDialog.ShowDirsOnly, True)
        self.setWindowTitle(title)
        self.setDirectory(directory)
        configure_resizable_window(self)
        self.manifest = manifest
        self.folder = ""
        self.error = QLabel(self)
        self.error.setWordWrap(True)
        self.error.hide()
        grid = self.layout()
        grid.addWidget(self.error, grid.rowCount(), 0, 1, grid.columnCount())
        self.directoryEntered.connect(self.error.hide)
        screen = QApplication.desktop().availableGeometry(parent)
        self.setWindowState(self.windowState() & ~(Qt.WindowMaximized | Qt.WindowFullScreen))
        self.resize(min(860, int(screen.width() * .82)), min(560, int(screen.height() * .82)))

    def accept(self):
        selected = self.selectedFiles()
        if not selected:
            return
        folder = Path(selected[0])
        if self.manifest:
            folder = containing_project(folder, self.manifest)
            if folder is None:
                self.error.setText("No RASP5 project here. Select the project folder containing %s." % self.manifest)
                self.error.show()
                return
        self.folder = str(folder)
        super().accept()
