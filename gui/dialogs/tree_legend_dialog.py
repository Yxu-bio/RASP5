"""Non-modal preview of the same legend used for figure export."""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QVBoxLayout,
)

from gui.file_dialog_paths import get_save_file_name
from gui.icons import icon
from gui.tree_legend_export import render_legend, save_legend_png
from gui.window_behavior import configure_resizable_window


class TreeLegendDialog(QDialog):
    export_tree_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tree Legend")
        configure_resizable_window(self)
        self.setMinimumSize(480, 280)
        self.resize(600, 340)
        self.entries = []
        self.image = QImage()
        layout = QVBoxLayout(self)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        scroll = QScrollArea(self)
        scroll.setWidget(self.preview)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        self.export_legend_button = QPushButton(icon("FileImage"), "Export Legend PNG...", self)
        self.export_legend_button.clicked.connect(self._export_legend)
        self.export_tree_button = QPushButton(icon("FileImage"), "Tree + Legend PNG...", self)
        self.export_tree_button.clicked.connect(self.export_tree_requested)
        close = QPushButton("Close", self)
        close.clicked.connect(self.close)
        buttons.addWidget(self.export_legend_button)
        buttons.addWidget(self.export_tree_button)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def set_legend(self, entries, title):
        self.entries = list(entries)
        self.preview.clear()
        self.preview.setMinimumSize(0, 0)
        self.image = render_legend(entries, title) if entries else QImage()
        self.export_legend_button.setEnabled(bool(entries))
        self.export_tree_button.setEnabled(bool(entries))
        if not entries:
            self.preview.setText("No state colors are available for this tree.")
            return
        pixmap = QPixmap.fromImage(self.image)
        pixmap.setDevicePixelRatio(2)
        self.preview.setPixmap(pixmap)
        self.preview.setMinimumSize((pixmap.width() + 1) // 2, (pixmap.height() + 1) // 2)

    def _export_legend(self):
        if self.image.isNull():
            return
        path, _ = get_save_file_name(self, "Export Legend PNG", "", "PNG Files (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            save_legend_png(self.image, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
