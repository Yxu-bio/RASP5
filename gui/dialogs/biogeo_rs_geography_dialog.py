"""Edit biogeo-rs time-stratified geography without changing engine semantics."""
from copy import deepcopy

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
    QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from infrastructure.biogeo_rs.visual_strata import FORMAT, FIELDS, validate_visual_strata
from gui.window_behavior import configure_resizable_window


class BiogeoRSGeographyDialog(QDialog):
    LABELS = (
        ("matrix", "Dispersal multipliers"),
        ("distance_matrix", "Distance matrix"),
        ("environment_distance_matrix", "Environment distance matrix"),
        ("area_sizes", "Area sizes"),
        ("areas_allowed", "Areas allowed (0/1)"),
        ("areas_adjacency", "Areas adjacency (0/1)"),
    )

    def __init__(self, area_names, data=None, parent=None):
        super().__init__(parent)
        self.area_names = list(area_names)
        self._periods = deepcopy((data or {}).get("periods") or [{"oldest_age": ""}])
        self._period_index = -1
        self._field = "matrix"
        self._loading = False
        self.setWindowTitle("Time-stratified geography")
        self.resize(940, 600)
        configure_resizable_window(self)

        layout = QVBoxLayout(self)
        heading = QLabel("Periods are ordered from recent to old; oldest ages must increase.")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        left = QWidget(self)
        left.setFixedWidth(210)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("Oldest age by period"))
        self.period_table = QTableWidget(len(self._periods), 1, left)
        self.period_table.setHorizontalHeaderLabels(["Oldest age"])
        self.period_table.horizontalHeader().setStretchLastSection(True)
        self.period_table.verticalHeader().setVisible(False)
        self.period_table.setSelectionBehavior(QTableWidget.SelectRows)
        left_layout.addWidget(self.period_table, 1)
        period_buttons = QHBoxLayout()
        add = QPushButton("Add period", left)
        remove = QPushButton("Remove", left)
        add.clicked.connect(self._add_period)
        remove.clicked.connect(self._remove_period)
        period_buttons.addWidget(add)
        period_buttons.addWidget(remove)
        left_layout.addLayout(period_buttons)
        body.addWidget(left)

        right = QVBoxLayout()
        body.addLayout(right, 1)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Modifier"))
        self.modifier = QComboBox(self)
        for key, label in self.LABELS:
            self.modifier.addItem(label, key)
        toolbar.addWidget(self.modifier, 1)
        self.use_modifier = QCheckBox("Use in this period", self)
        toolbar.addWidget(self.use_modifier)
        right.addLayout(toolbar)
        self.table = QTableWidget(self)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setDefaultSectionSize(100)
        self.table.verticalHeader().setDefaultSectionSize(26)
        right.addWidget(self.table, 1)
        fill = QPushButton("Fill selected table with 1", self)
        fill.clicked.connect(self._fill_ones)
        right.addWidget(fill, 0, Qt.AlignRight)
        note = QLabel("Area order follows the selected range matrix. 0/1 tables constrain states, not rates.")
        note.setWordWrap(True)
        right.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, parent=self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        for index, period in enumerate(self._periods):
            self.period_table.setItem(index, 0, QTableWidgetItem(str(period.get("oldest_age", ""))))
        self.period_table.currentCellChanged.connect(self._switch_period)
        self.modifier.currentIndexChanged.connect(self._switch_field)
        self.use_modifier.toggled.connect(self.table.setEnabled)
        self.period_table.setCurrentCell(0, 0)

    def _save_current(self):
        if self._loading or self._period_index < 0:
            return
        period = self._periods[self._period_index]
        if self.use_modifier.isChecked():
            if self._field == "area_sizes":
                period[self._field] = [self._text(row, 0) for row in range(self.table.rowCount())]
            else:
                period[self._field] = [
                    [self._text(row, column) for column in range(self.table.columnCount())]
                    for row in range(self.table.rowCount())]
        else:
            period.pop(self._field, None)

    def _text(self, row, column):
        item = self.table.item(row, column)
        return item.text().strip() if item else ""

    def _load_current(self):
        self._loading = True
        try:
            field = self._field
            values = self._periods[self._period_index].get(field)
            self.use_modifier.setChecked(values is not None)
            self.table.setEnabled(values is not None)
            self.table.clear()
            self.table.setRowCount(len(self.area_names))
            self.table.setColumnCount(1 if field == "area_sizes" else len(self.area_names))
            self.table.setVerticalHeaderLabels(self.area_names)
            self.table.setHorizontalHeaderLabels(
                ["Size"] if field == "area_sizes" else self.area_names)
            if values is not None:
                for row in range(self.table.rowCount()):
                    for column in range(self.table.columnCount()):
                        try:
                            value = values[row] if field == "area_sizes" else values[row][column]
                        except (IndexError, TypeError):
                            continue
                        self.table.setItem(row, column, QTableWidgetItem(str(value)))
        finally:
            self._loading = False

    def _switch_period(self, row, _column, _previous_row, _previous_column):
        self._save_current()
        if row < 0:
            self._period_index = -1
            return
        self._period_index = row
        self._load_current()

    def _switch_field(self, _index):
        if self._period_index < 0:
            return
        self._save_current()
        self._field = self.modifier.currentData()
        self._load_current()

    def _add_period(self):
        self._save_current()
        self._periods.append({"oldest_age": ""})
        row = len(self._periods) - 1
        self.period_table.insertRow(row)
        self.period_table.setItem(row, 0, QTableWidgetItem(""))
        self.period_table.setCurrentCell(row, 0)

    def _remove_period(self):
        row = self.period_table.currentRow()
        if row < 0:
            return
        self._save_current()
        self._period_index = -1
        self.period_table.removeRow(row)
        self._periods.pop(row)
        if self._periods:
            self.period_table.setCurrentCell(min(row, len(self._periods) - 1), 0)
        else:
            self._add_period()

    def _fill_ones(self):
        if not self.use_modifier.isChecked():
            self.use_modifier.setChecked(True)
        for row in range(self.table.rowCount()):
            for column in range(self.table.columnCount()):
                self.table.setItem(row, column, QTableWidgetItem("1"))

    def visual_strata(self):
        self._save_current()
        periods = deepcopy(self._periods)
        for row, period in enumerate(periods):
            period["oldest_age"] = self._text_period(row)
        return {"format": FORMAT, "areas": list(self.area_names), "periods": periods}

    def _text_period(self, row):
        item = self.period_table.item(row, 0)
        return item.text().strip() if item else ""

    def accept(self):
        try:
            validate_visual_strata(self.visual_strata(), self.area_names)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid time strata", str(exc))
            return
        super().accept()
