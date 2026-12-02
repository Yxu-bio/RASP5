"""Non-modal preview of the same legend used for figure export."""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QScrollArea,
    QToolButton, QVBoxLayout,
)

from gui.file_dialog_paths import get_save_file_name
from gui.icons import icon
from gui.tree_legend_export import render_legend, save_legend_png, save_legend_svg
from gui.window_behavior import configure_resizable_window


class TreeLegendDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tree Legend")
        configure_resizable_window(self)
        self.setMinimumSize(480, 280)
        self.resize(600, 340)
        self.entries = []
        self.title = "State legend"
        self.image = QImage()
        layout = QVBoxLayout(self)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        scroll = QScrollArea(self)
        scroll.setWidget(self.preview)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        self.export_legend_button = QToolButton(self)
        self.export_legend_button.setIcon(icon("FileImage"))
        self.export_legend_button.setText("Export Legend PNG...")
        self.export_legend_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.export_legend_button.setPopupMode(QToolButton.MenuButtonPopup)
        export_menu = QMenu(self.export_legend_button)
        self.export_legend_svg_action = export_menu.addAction("Export Legend SVG...", self._export_legend_svg)
        self.export_legend_svg_action.setToolTip("Export editable vector labels and color swatches.")
        self.export_legend_button.setMenu(export_menu)
        self.export_legend_button.clicked.connect(self._export_legend)
        close = QPushButton("Close", self)
        close.clicked.connect(self.close)
        buttons.addWidget(self.export_legend_button)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def set_legend(self, entries, title):
        self.entries = list(entries)
        self.title = title
        self.preview.clear()
        self.preview.setMinimumSize(0, 0)
        self.image = render_legend(entries, title) if entries else QImage()
        self.export_legend_button.setEnabled(bool(entries))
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

    def _export_legend_svg(self):
        if not self.entries:
            return
        path, _ = get_save_file_name(self, "Export Legend SVG", "", "SVG Files (*.svg)")
        if not path:
            return
        if not path.lower().endswith(".svg"):
            path += ".svg"
        try:
            save_legend_svg(self.entries, self.title, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
