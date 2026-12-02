"""Explicit geographic range lists; no exponential table of all possible states."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView,
                             QLabel, QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)
from gui.icons import icon
from infrastructure.biogeo_rs.input_settings import RANGE_FORMAT, validate_range_constraints


class BiogeoRSRangesEditor(QWidget):
    def __init__(self, areas, payload=None, parent=None):
        super().__init__(parent)
        self.areas = list(areas)
        payload = payload or {}
        # Preserve mismatched stored areas until the user explicitly clears the restriction.
        self.stored_areas = list(payload.get("areas", areas))
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Non-empty ranges", self))
        self.mode = QComboBox(self)
        for label, value in (("Unrestricted", ""), ("Allow only listed ranges", "allow"),
                             ("Exclude listed ranges", "exclude")):
            self.mode.addItem(label, value)
        self.mode.setCurrentIndex(max(0, self.mode.findData(payload.get("mode", ""))))
        self.mode.setToolTip("Applies in every time period, intersected with existing geographic constraints. "
                             "Include null range remains a separate setting.")
        toolbar.addWidget(self.mode, 1)
        self.add_button = QPushButton("Add range", self)
        self.remove_button = QPushButton(icon("Trash2"), "Remove", self)
        self.remove_button.setToolTip("Remove selected range rows")
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.remove_button)
        layout.addLayout(toolbar)
        self.table = QTableWidget(0, len(self.stored_areas), self)
        self.table.setHorizontalHeaderLabels(self.stored_areas)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setDefaultSectionSize(90)
        layout.addWidget(self.table, 1)
        for members in payload.get("ranges", []):
            self.add_range(members)
        self.mode.currentIndexChanged.connect(self._update_enabled)
        self.table.itemSelectionChanged.connect(self._update_enabled)
        self.add_button.clicked.connect(lambda: self.add_range())
        self.remove_button.clicked.connect(self._remove_selected)
        self._update_enabled()

    def add_range(self, members=None):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column, area in enumerate(self.stored_areas):
            item = QTableWidgetItem()
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if area in (members or []) else Qt.Unchecked)
            self.table.setItem(row, column, item)
        self.table.selectRow(row)

    def _remove_selected(self):
        for row in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)

    def _update_enabled(self):
        enabled = bool(self.mode.currentData())
        self.table.setEnabled(enabled)
        self.add_button.setEnabled(enabled)
        self.remove_button.setEnabled(enabled and bool(self.table.selectedIndexes()))
        if not enabled and self.stored_areas != self.areas:
            self.table.setRowCount(0)
            self.stored_areas = list(self.areas)
            self.table.setColumnCount(len(self.areas))
            self.table.setHorizontalHeaderLabels(self.areas)

    def constraints(self, maximum):
        if not self.mode.currentData():
            return {}
        payload = {"format": RANGE_FORMAT, "mode": self.mode.currentData(),
                   "areas": list(self.stored_areas),
                   "ranges": [[area for col, area in enumerate(self.stored_areas)
                               if self.table.item(row, col).checkState() == Qt.Checked]
                              for row in range(self.table.rowCount())]}
        validate_range_constraints(payload, maximum, self.areas)
        return payload
