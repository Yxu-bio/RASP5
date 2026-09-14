"""Compact, read-only result tables with bounded background loading."""
from collections import OrderedDict
import json
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit,
    QTableView, QVBoxLayout, QWidget,
)

from application.services.result_table_service import ResultTableService


def _read_result(queue, key, request):
    # No Qt objects or global/current analysis state cross into this thread.
    try:
        queue.put((key, ResultTableService().load(request), ""))
    except Exception as exc:
        queue.put((key, None, str(exc)))


class ResultTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.headers, self.rows = [], []

    def replace(self, headers, rows):
        self.beginResetModel()
        self.headers, self.rows = headers, rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    @staticmethod
    def display(value):
        if value is None:
            return ""
        return "%.6g" % value if isinstance(value, float) else str(value)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        value = self.rows[index.row()][index.column()]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.display(value)
        if role == Qt.UserRole:
            return value if value is not None else ""
        if role == Qt.TextAlignmentRole:
            numeric = index.column() != 0 and isinstance(value, (int, float))
            return int((Qt.AlignRight if numeric else Qt.AlignLeft) | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.headers[section]
        if role == Qt.TextAlignmentRole and orientation == Qt.Horizontal:
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        return None


class ResultTableView(QTableView):
    def keyPressEvent(self, event):
        if event.key() == Qt.Key_C and event.modifiers() & Qt.ControlModifier:
            indexes = self.selectedIndexes()
            if indexes:
                cells = {(i.row(), i.column()): str(i.data() or "") for i in indexes}
                rows = sorted(set(row for row, _col in cells))
                cols = sorted(set(col for _row, col in cells))
                QApplication.clipboard().setText("\n".join(
                    "\t".join(cells.get((row, col), "") for col in cols) for row in rows))
            event.accept()
            return
        super().keyPressEvent(event)


class AnalysisResultSummary(QWidget):
    result_ready = pyqtSignal(object, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._key = None
        self._pending = None
        self._busy = False
        self._queue = Queue()
        self._cache = OrderedDict()
        self._tables = []
        self.statistics = {}
        self._message = ""
        self._warnings = []
        self._caption = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.message)
        bar = QHBoxLayout()
        self.table_title = QLabel()
        self.table_choice = QComboBox()
        self.table_choice.setMinimumContentsLength(16)
        self.table_choice.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.table_title)
        bar.addWidget(self.table_choice)
        self.caption = QLabel()
        self.caption.setTextFormat(Qt.PlainText)
        bar.addWidget(self.caption)
        bar.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter rows")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(220)
        bar.addWidget(self.search)
        layout.addLayout(bar)
        self.model = ResultTableModel(self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setSortRole(Qt.UserRole)
        self.table = ResultTableView()
        self.table.setModel(self.proxy)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.horizontalHeader().setStretchLastSection(False)
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        layout.addWidget(self.note)
        self.count = QLabel()
        layout.addWidget(self.count)
        self.search.textChanged.connect(self._filter)
        self.table_choice.currentIndexChanged.connect(self._select_table)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._poll)
        self._show_data({"tables": []})

    @property
    def loading(self):
        return self._busy or self._pending is not None

    def clear(self):
        self._key = None
        self._pending = None
        self._cache.clear()
        self._message = ""
        self._warnings = []
        self._show_data({"tables": []})

    def load_request(self, identity, request, message="", warnings=None):
        self._message, self._warnings = message, list(warnings or [])
        if request is None:
            self._key = (identity, None)
            self._pending = None
            self._show_data({"tables": []})
            return
        signatures = []
        paths = [request.get(name) for name in ("path", "tree_path", "nodes_tree_path")]
        paths.extend(str(path) for path in ResultTableService.dependency_paths(request))
        for path in paths:
            if path:
                try:
                    stat = Path(path).stat()
                    signatures.append((path, stat.st_size, stat.st_mtime_ns))
                except OSError:
                    signatures.append((path, None))
        key = (identity, json.dumps(request, sort_keys=True), tuple(signatures))
        if self._key == key:
            self._show_message()
            return
        self._key = key
        self._pending = None
        if key in self._cache:
            self._show_data(self._cache[key])
            return
        self._show_data({"tables": []}, "Loading result table...")
        self._pending = (key, request)
        self._start_pending()

    def _start_pending(self):
        if self._busy or self._pending is None:
            return
        key, request = self._pending
        self._pending = None
        self._busy = True
        Thread(target=_read_result, args=(self._queue, key, request), daemon=True).start()
        self._timer.start()

    def _poll(self):
        try:
            key, data, error = self._queue.get_nowait()
        except Empty:
            return
        self._busy = False
        self._timer.stop()
        if key == self._key:
            if error:
                self._key = None  # Explicit re-selection can retry a repaired file.
                self._show_data({"tables": []}, "Cannot read result table: " + error)
            else:
                self._cache[key] = data
                while len(self._cache) > 3:
                    self._cache.popitem(last=False)
                self._show_data(data)
        self._start_pending()

    def _show_data(self, data, notice=""):
        self._data_warnings = list(data.get("warnings", []))
        self._notice = notice
        self._show_message()
        self._tables = data.get("tables", [])
        self.statistics = data.get("statistics", {})
        self._caption = data.get("caption", "")
        self.caption.setText("| " + self._caption if self._caption else "")
        self.caption.setVisible(bool(self._caption))
        self.table_choice.blockSignals(True)
        self.table_choice.clear()
        self.table_choice.addItems([t["title"] for t in self._tables])
        self.table_choice.blockSignals(False)
        self.table_choice.setVisible(len(self._tables) > 1)
        self.table_title.setVisible(len(self._tables) == 1)
        self.search.setVisible(bool(self._tables))
        self._select_table()
        self.result_ready.emit(self._key, self.statistics)

    def _show_message(self):
        texts = [self._message, getattr(self, "_notice", "")]
        texts += list(dict.fromkeys(self._warnings + getattr(self, "_data_warnings", [])))
        self.message.setText("\n".join(str(t) for t in texts if t))
        self.message.setVisible(bool(self.message.text()))

    def _select_table(self, *_args):
        index = max(0, self.table_choice.currentIndex())
        current = self._tables[index] if self._tables else {"headers": [], "rows": []}
        self.table_title.setText(current.get("title", ""))
        self.search.clear()
        self.proxy.sort(-1)
        self.model.replace(current["headers"], current["rows"])
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        metrics = self.table.fontMetrics()
        for col, header in enumerate(current["headers"]):
            sample = [ResultTableModel.display(row[col]) for row in current["rows"][:100]]
            width = max([metrics.horizontalAdvance(header)] + [metrics.horizontalAdvance(v) for v in sample])
            self.table.setColumnWidth(col, min(360, max(105, width + 48)))
        self.table.scrollToTop()
        self.table.horizontalScrollBar().setValue(0)
        self.note.setText(current.get("note", ""))
        self.note.setVisible(bool(self.note.text()))
        self.table.setVisible(bool(self._tables))
        self._filter(self.search.text())

    def _filter(self, text):
        self.proxy.setFilterFixedString(text)
        shown, total = self.proxy.rowCount(), self.model.rowCount()
        self.count.setText("%s / %s rows" % (shown, total) if text else "%s rows" % total)
        self.count.setVisible(bool(self._tables))

    def toPlainText(self):
        lines = [self.message.text(), self._caption]
        for table in self._tables:
            lines += [table["title"], "\t".join(table["headers"])]
            lines += ["\t".join(ResultTableModel.display(v) for v in row) for row in table["rows"]]
            lines.append(table.get("note", ""))
        return "\n".join(lines)
