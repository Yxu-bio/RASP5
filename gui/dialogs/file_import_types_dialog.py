from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHeaderView,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from gui.window_behavior import configure_resizable_window


class FileImportTypesDialog(QDialog):
    LABELS = {
        "tree": "Tree", "tree_set": "Tree set", "range_matrix": "Range matrix",
        "trait_dataset": "Trait dataset", "occurrence": "Occurrences",
        "area_definition": "Area GeoJSON",
    }

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import Files")
        self.resize(700, min(450, 160 + 32 * len(entries)))
        configure_resizable_window(self)
        self.entries = entries
        self.type_combos = []
        self.table = QTableWidget(len(entries), 2, self)
        self.table.setHorizontalHeaderLabels(["File", "Import as"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        for row, entry in enumerate(entries):
            cell = QTableWidgetItem(Path(entry["path"]).name)
            cell.setToolTip(entry["path"])
            cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, cell)
            combo = QComboBox(self.table)
            for role in entry["roles"]:
                combo.addItem(self.LABELS[role], role)
            combo.addItem("Skip", "")
            combo.currentIndexChanged.connect(self._update_button)
            self.table.setCellWidget(row, 1, combo)
            self.type_combos.append(combo)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel, self)
        self.import_button = self.buttons.addButton("Import", QDialogButtonBox.AcceptRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.buttons)

    def selected_inputs(self):
        return [{"path": entry["path"], "role": combo.currentData()}
                for entry, combo in zip(self.entries, self.type_combos) if combo.currentData()]

    def _update_button(self):
        self.import_button.setEnabled(bool(self.selected_inputs()))
