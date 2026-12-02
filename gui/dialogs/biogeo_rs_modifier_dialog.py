"""Edit one static geographic input for a biogeo-rs analysis."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from gui.window_behavior import configure_resizable_window
from infrastructure.biogeo_rs.visual_strata import STATIC_FORMAT, validate_visual_modifiers


class BiogeoRSModifierDialog(QDialog):
    def __init__(self, area_names, field, label, values=None, parent=None):
        super().__init__(parent)
        self.area_names = list(area_names)
        self.field = field
        self.setWindowTitle(label)
        self.resize(740, 520)
        configure_resizable_window(self)
        layout = QVBoxLayout(self)
        vector = field in ("area_sizes", "extirpation_multipliers")
        description = ("Original positive area sizes; the engine applies the area exponent."
                       if field == "area_sizes" else
                       "Effective non-negative extinction multipliers, already transformed."
                       if field == "extirpation_multipliers" else
                       "Rows are source areas; columns are destination areas.")
        note = QLabel(description)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.table = QTableWidget(len(self.area_names), 1 if vector else len(self.area_names), self)
        self.table.setVerticalHeaderLabels(self.area_names)
        self.table.setHorizontalHeaderLabels(
            ["Size" if field == "area_sizes" else "Multiplier"] if vector else self.area_names)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setDefaultSectionSize(100)
        layout.addWidget(self.table, 1)
        if values is not None:
            for row in range(self.table.rowCount()):
                for column in range(self.table.columnCount()):
                    try:
                        value = values[row] if vector else values[row][column]
                    except (IndexError, TypeError):
                        continue
                    self.table.setItem(row, column, QTableWidgetItem(str(value)))
        fill = QPushButton("Fill with 1", self)
        fill.clicked.connect(self._fill_ones)
        layout.addWidget(fill, 0, Qt.AlignRight)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, parent=self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _fill_ones(self):
        for row in range(self.table.rowCount()):
            for column in range(self.table.columnCount()):
                self.table.setItem(row, column, QTableWidgetItem("1"))

    def values(self):
        rows = [[(self.table.item(row, column).text().strip()
                  if self.table.item(row, column) else "")
                 for column in range(self.table.columnCount())]
                for row in range(self.table.rowCount())]
        if self.field in ("area_sizes", "extirpation_multipliers"):
            return [row[0] for row in rows]
        return rows

    def accept(self):
        try:
            validate_visual_modifiers({
                "format": STATIC_FORMAT, "areas": self.area_names,
                "values": {self.field: self.values()},
            }, self.area_names)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid geographic modifier", str(exc))
            return
        super().accept()
