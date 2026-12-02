from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from gui.window_behavior import configure_resizable_window


class FileImportTypesDialog(QDialog):
    LABELS = {
        "tree": "Tree", "tree_set": "Tree set", "range_matrix": "Range matrix",
        "trait_dataset": "Trait dataset", "occurrence": "Occurrences",
        "area_definition": "Area GeoJSON",
        "individual_trees": "Individual tree objects",
    }

    def __init__(self, entries, parent=None, *, prepare=None, describe=None):
        super().__init__(parent)
        self.setWindowTitle("Choose How to Import")
        self.resize(700, min(450, 160 + 32 * len(entries)))
        configure_resizable_window(self)
        self.entries = entries
        self.prepare = prepare
        self.describe = describe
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
            self._choices(combo, entry)
            combo.currentIndexChanged.connect(self._update_button)
            self.table.setCellWidget(row, 1, combo)
            self.type_combos.append(combo)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel, self)
        self.import_button = self.buttons.addButton("Import", QDialogButtonBox.AcceptRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        self.error = QLabel()
        self.error.setTextFormat(Qt.PlainText)
        self.error.setWordWrap(True)
        self.replace_button = QPushButton("Replace File...", self)
        self.replace_button.setAutoDefault(False)
        self.replace_button.clicked.connect(self._replace)
        layout.addWidget(self.error)
        layout.addWidget(self.replace_button, 0, Qt.AlignLeft)
        self.error.hide()
        self.replace_button.hide()
        layout.addWidget(self.buttons)
        self._update_button()
        for row, entry in enumerate(entries):
            if entry.get("error"):
                self.table.setCurrentCell(row, 0)
                self.error.setText("%s: %s" % (Path(entry["path"]).name, entry["error"]))
                self.error.show()
                self.replace_button.show()
                break

    def selected_inputs(self):
        return [{"path": entry["path"], "role": combo.currentData()}
                for entry, combo in zip(self.entries, self.type_combos) if combo.currentData()]

    def _update_button(self):
        self.import_button.setEnabled(all(combo.currentData() is not None for combo in self.type_combos)
                                      and bool(self.selected_inputs()))

    def _choices(self, combo, entry):
        combo.clear()
        if entry.get("error") or len(entry["roles"]) > 1:
            combo.addItem("Cannot read file" if entry.get("error") else "Choose how to import...", None)
        for role in entry["roles"]:
            combo.addItem(self.LABELS[role], role)
        if len(self.entries) > 1:
            combo.addItem("Skip", "")

    def accept(self):
        if not self.import_button.isEnabled():
            return
        if self.prepare:
            try:
                self.prepare(self.selected_inputs())
            except (ValueError, OSError) as exc:
                path = getattr(exc, "source_path", None)
                for i, entry in enumerate(self.entries):
                    if entry["path"] == path:
                        self.table.setCurrentCell(i, 0)
                        break
                self.error.setText(str(exc))
                self.error.show()
                self.replace_button.setVisible(self.describe is not None)
                return
        super().accept()

    def _replace(self):
        row = self.table.currentRow()
        if row < 0:
            return
        old = self.entries[row]
        path, _ = QFileDialog.getOpenFileName(self, "Replace File", str(Path(old["path"]).parent))
        if not path:
            return
        try:
            entry = self.describe(path)
        except (ValueError, OSError) as exc:
            self.error.setText("%s: %s" % (Path(path).name, exc))
            return
        self.entries[row] = entry
        self.table.item(row, 0).setText(Path(path).name)
        self.table.item(row, 0).setToolTip(path)
        self._choices(self.type_combos[row], entry)
        self.error.hide()
        self.replace_button.setVisible(any(entry.get("error") for entry in self.entries))
