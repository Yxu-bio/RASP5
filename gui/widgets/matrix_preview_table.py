from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem


class MatrixPreviewTable(QTableWidget):
    trait_column_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self._headers = []
        self._selected_trait_column = ""
        self._column_widths = []
        self._fitting_columns = False
        self._manual_columns = set()
        self.setWordWrap(False)
        self.verticalHeader().setMinimumSectionSize(18)
        self.verticalHeader().setDefaultSectionSize(max(24, self.fontMetrics().height() + 4))
        self.verticalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().sectionResized.connect(self._remember_column_width)
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.timeout.connect(self._fit_columns)
        self.horizontalHeader().sectionClicked.connect(self._on_header_clicked)
        self.cellClicked.connect(self._on_cell_clicked)

    def load_matrix(self, matrix, selected_trait_column="", row_limit=100):
        headers = ["ID", "Name"] + list(matrix.state_columns)
        self._headers = list(headers)
        rows = matrix.preview_rows(limit=row_limit)

        self.clear()
        self.setRowCount(len(rows))
        self.setColumnCount(len(headers))
        self.setHorizontalHeaderLabels(headers)
        self._manual_columns.clear()
        self._column_widths = [max(44, self.fontMetrics().horizontalAdvance(header) + 24) for header in headers]
        for index, header in enumerate(headers):
            self.horizontalHeaderItem(index).setToolTip(header)

        for row_idx, row in enumerate(rows):
            for col_idx, header in enumerate(headers):
                value = row.get(header, "")
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                if col_idx != 1:
                    item.setTextAlignment(Qt.AlignCenter)
                self.setItem(row_idx, col_idx, item)
                self._column_widths[col_idx] = max(
                    self._column_widths[col_idx], self.fontMetrics().horizontalAdvance(str(value)) + 24)

        self._fit_columns()
        self.set_selected_trait_column(selected_trait_column)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_timer.start(0)

    def _remember_column_width(self, column, old, new):
        if not self._fitting_columns:
            self._manual_columns.add(column)

    def _fit_columns(self):
        if len(self._column_widths) != self.columnCount() or self.columnCount() < 2:
            return
        self._fitting_columns = True
        try:
            for column, width in enumerate(self._column_widths):
                if column != 1 and column not in self._manual_columns:
                    self.setColumnWidth(column, min(140, max(56, width)))
            remaining = self.viewport().width() - sum(
                self.columnWidth(column) for column in range(self.columnCount()) if column != 1)
            if 1 not in self._manual_columns:
                natural = self._column_widths[1]
                self.setColumnWidth(1, max(220, min(natural, max(220, remaining))))
        finally:
            self._fitting_columns = False

    def set_selected_trait_column(self, column_name):
        column = str(column_name or "").strip()
        if column and column not in self._headers[2:]:
            column = ""
        self._selected_trait_column = column
        self._refresh_trait_column_style()

    def selected_trait_column(self):
        return self._selected_trait_column

    def _on_header_clicked(self, column_index):
        self._select_trait_column_index(column_index)

    def _on_cell_clicked(self, row_index, column_index):
        self._select_trait_column_index(column_index)

    def _select_trait_column_index(self, column_index):
        if column_index < 2 or column_index >= len(self._headers):
            return
        column = self._headers[column_index]
        self.set_selected_trait_column(column)
        self.trait_column_selected.emit(column)

    def _refresh_trait_column_style(self):
        selected_color = QColor("#dceef0")
        normal_color = QColor(255, 255, 255)
        for row in range(self.rowCount()):
            for col in range(2, self.columnCount()):
                item = self.item(row, col)
                if item is None:
                    continue
                column_name = self._headers[col] if col < len(self._headers) else ""
                item.setBackground(selected_color if column_name == self._selected_trait_column else normal_color)
