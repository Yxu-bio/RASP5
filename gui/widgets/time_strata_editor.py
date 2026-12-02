"""Edit one geological interval at a time without reassigning other intervals."""
from copy import deepcopy
from math import isfinite

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from gui.presentation import button_style


class TimeStrataEditor(QWidget):
    def __init__(self, areas, kinds, import_periods, export_periods, parent=None, *, exclude_widget=None):
        super().__init__(parent)
        self.areas = list(areas)
        self._times = [0.0]
        self._drafts = {}
        self._rules = [("", "")]
        self._period = 0
        self._loading = False
        self.periods = QListWidget()
        self.periods.setAccessibleName("Time intervals, youngest first")
        self.periods.setMinimumWidth(180)
        self.kind = QComboBox()
        for key, label in kinds:
            self.kind.addItem(label, key)
        self._kind = self.kind.currentData()
        self.matrix = QTableWidget(len(self.areas), len(self.areas))
        self.matrix.setHorizontalHeaderLabels(self.areas)
        self.matrix.setVerticalHeaderLabels(self.areas)
        self.matrix.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.matrix.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        self.include_area = self.exclude_areas = None
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        if len(kinds) > 1:
            kind_row = QHBoxLayout()
            kind_row.addWidget(QLabel("Matrix used for this run:"))
            kind_row.addWidget(self.kind, 1)
            right_layout.addLayout(kind_row)
        right_layout.addWidget(self.caption)
        right_layout.addWidget(self.matrix, 1)
        if exclude_widget is not None:
            self.include_area = QComboBox()
            self.include_area.addItem("None", "")
            for area in self.areas:
                self.include_area.addItem(area, area)
            self.exclude_areas = exclude_widget(self.areas, self)
            row = QHBoxLayout()
            row.addWidget(QLabel("Require area:"))
            row.addWidget(self.include_area, 1)
            row.addWidget(QLabel("Exclude areas:"))
            row.addWidget(self.exclude_areas, 2)
            right_layout.addLayout(row)
            self.include_area.currentIndexChanged.connect(self._edited)
            self.exclude_areas.model().dataChanged.connect(self._edited)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("Time intervals"))
        left_layout.addWidget(self.periods, 1)
        buttons = QHBoxLayout()
        self.split_button = self._button(buttons, "Split...", "FolderPlus", self._split)
        self.merge_button = self._button(buttons, "Merge...", "Layers2", self._merge)
        left_layout.addLayout(buttons)
        self.boundary_button = self._button(left_layout, "Edit older boundary...", "Pencil", self._edit_boundary)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([205, 530])
        split.setChildrenCollapsible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(split, 1)
        file_row = QHBoxLayout()
        self._button(file_row, "Import...", "Upload", import_periods)
        self._button(file_row, "Export...", "Download", export_periods)
        file_row.addStretch(1)
        layout.addLayout(file_row)
        self.periods.currentRowChanged.connect(self._select)
        self.kind.currentIndexChanged.connect(self._select_kind)
        self.matrix.itemChanged.connect(self._cell_edited)

    def _button(self, layout, text, symbol, callback):
        button = QPushButton(text)
        button_style(button, symbol)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _default(self):
        return [["1" for _ in self.areas] for _ in self.areas]

    def _matrices(self, kind):
        if kind not in self._drafts:
            self._drafts[kind] = [self._default() for _ in self._rules]
        return self._drafts[kind]

    def load(self, times, matrices, *, kind=None, include=(), exclude=(), drafts=None):
        values = list(times or [0.0])
        if (values[0] != 0 or any(not isfinite(x) for x in values)
                or any(a >= b for a, b in zip(values, values[1:]))):
            raise ValueError("Time boundaries must start at 0 and increase strictly.")
        self._times = values
        self._rules = [(include[i] if i < len(include) else "", exclude[i] if i < len(exclude) else "")
                       for i in range(max(1, len(values) - 1))]
        self._kind = kind or self.kind.itemData(0)
        self._drafts = {}
        for key, data in {**(drafts or {}), self._kind: matrices}.items():
            blocks = []
            for i in range(len(self._rules)):
                matrix = data[i] if data and i < len(data) else []
                blocks.append([[str(matrix[r][c]) if r < len(matrix) and c < len(matrix[r]) else "1"
                                for c in range(len(self.areas))] for r in range(len(self.areas))])
            self._drafts[key] = blocks
        self._loading = True
        self.kind.setCurrentIndex(max(0, self.kind.findData(self._kind)))
        self._loading = False
        self._reload(0)

    def times(self):
        return list(self._times)

    def rules(self):
        self._store()
        return [row[0] for row in self._rules], [row[1] for row in self._rules]

    def values(self):
        self._store()
        binary = self._kind in ("areas_allowed", "areas_adjacency")
        data = []
        for i, matrix in enumerate(self._matrices(self._kind)):
            rows = []
            for r, row in enumerate(matrix):
                cells = []
                for c, raw in enumerate(row):
                    try:
                        value = float(raw)
                    except ValueError:
                        value = float("nan")
                    if not isfinite(value) or value < 0 or (binary and value not in (0, 1)):
                        expected = "0 or 1" if binary else "a finite nonnegative number"
                        raise ValueError("%s | %s to %s: enter %s." %
                                         (self._label(i), self.areas[r], self.areas[c], expected))
                    cells.append(value)
                rows.append(cells)
            data.append(rows)
        return data

    def drafts(self):
        self._store()
        return {kind: deepcopy(data) for kind, data in self._drafts.items() if kind != self._kind}

    def _label(self, i):
        return ("%g - %g" % (self._times[i], self._times[i + 1])
                if len(self._times) > 1 else "Entire tree")

    def _custom(self, i):
        return any(str(bits).strip("0") for bits in self._rules[i]) or any(
            cell not in ("", "1", "1.0") for data in self._drafts.values() for row in data[i] for cell in row)

    def _refresh_labels(self):
        for i in range(len(self._rules)):
            self.periods.item(i).setText(self._label(i) + ("  [custom]" if self._custom(i) else ""))

    def _reload(self, i):
        self._loading = True
        self.periods.clear()
        for _ in self._rules:
            self.periods.addItem(QListWidgetItem())
        self._refresh_labels()
        self.periods.setCurrentRow(i)
        self._period = i
        self._show()
        self._loading = False

    def _show(self):
        i = self._period
        self.caption.setText("%s | %s" % (self._label(i), self.kind.currentText()))
        self.matrix.setAccessibleName(self.caption.text())
        for r, row in enumerate(self._matrices(self._kind)[i]):
            for c, text in enumerate(row):
                self.matrix.setItem(r, c, QTableWidgetItem(text))
        if self.include_area is not None:
            include, exclude = self._rules[i]
            self.include_area.setCurrentIndex(next((j + 1 for j, bit in enumerate(include) if bit == "1"), 0))
            self.exclude_areas.set_selected_areas([a for a, b in zip(self.areas, exclude) if b == "1"])
        self.split_button.setEnabled(len(self._times) > 1)
        self.merge_button.setEnabled(len(self._rules) > 1)

    def _store(self):
        if self._loading or not self._drafts:
            return
        i = self._period
        self._matrices(self._kind)[i] = [
            [self.matrix.item(r, c).text().strip() for c in range(len(self.areas))]
            for r in range(len(self.areas))
        ]
        if self.include_area is not None:
            include = self.include_area.currentData()
            exclude = set(self.exclude_areas.selected_areas())
            self._rules[i] = tuple(
                "".join("1" if a in subset else "0" for a in self.areas) if subset else ""
                for subset in ({include} if include else set(), exclude)
            )

    def _edited(self, *_):
        if not self._loading:
            self._store()
            self._refresh_labels()

    def _cell_edited(self, item):
        if not self._loading and self._drafts:
            self._matrices(self._kind)[self._period][item.row()][item.column()] = item.text().strip()
            self._refresh_labels()

    def _select(self, i):
        if i < 0 or self._loading:
            return
        self._store()
        self._period = i
        self._loading = True
        self._show()
        self._loading = False

    def _select_kind(self, *_):
        if self._loading:
            return
        self._store()
        self._kind = self.kind.currentData()
        self._loading = True
        self._show()
        self._loading = False

    def split_at(self, age):
        i = self._period
        if len(self._times) < 2 or not self._times[i] < age < self._times[i + 1]:
            raise ValueError("The new boundary must be inside the selected interval.")
        self._store()
        self._times.insert(i + 1, age)
        self._rules.insert(i + 1, self._rules[i])
        for blocks in self._drafts.values():
            blocks.insert(i + 1, deepcopy(blocks[i]))
        self._reload(i)

    def merge_at(self, younger, keep_older=False):
        self._store()
        removed = younger if keep_older else younger + 1
        del self._times[younger + 1]
        del self._rules[removed]
        for blocks in self._drafts.values():
            del blocks[removed]
        self._reload(younger)

    def _split(self):
        lo, hi = self._times[self._period:self._period + 2]
        age, ok = QInputDialog.getDouble(self, "Split Interval", "New boundary age:", (lo + hi) / 2, lo, hi, 8)
        if ok:
            try:
                self.split_at(age)
            except ValueError as exc:
                QMessageBox.warning(self, "Invalid Boundary", str(exc))

    def _merge(self):
        self._store()
        i = min(self._period, len(self._rules) - 2)
        if (self._rules[i] == self._rules[i + 1] and
                all(blocks[i] == blocks[i + 1] for blocks in self._drafts.values())):
            self.merge_at(i)
            return
        options = [self._label(i), self._label(i + 1)]
        keep, ok = QInputDialog.getItem(self, "Merge Intervals", "Keep settings from:", options, 0, False)
        if ok:
            self.merge_at(i, keep_older=keep == options[1])

    def _edit_boundary(self):
        self._store()
        i = self._period + 1
        value = self._times[i] if i < len(self._times) else 1.0
        limit = self._times[i + 1] if i + 1 < len(self._times) else 1e12
        age, ok = QInputDialog.getDouble(self, "Edit Boundary", "Older boundary age:", value,
                                         self._times[i - 1], limit, 8)
        if not ok:
            return
        if age <= self._times[i - 1] or age >= limit:
            QMessageBox.warning(self, "Invalid Boundary", "Time boundaries must increase strictly.")
            return
        self._times[i:i + 1] = [age]
        self._reload(self._period)
