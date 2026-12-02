"""Compact, read-only result tables with bounded background loading."""
from collections import OrderedDict
import json
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import sleep

from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit,
    QDialog, QDialogButtonBox, QPlainTextEdit, QPushButton, QStyle,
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


def _browse_result_rows(queue, serial, rows, text, sort_column, descending):
    found = rows
    if text:
        needle = text.casefold()
        found = []
        for index, row in enumerate(rows):
            if index % 4096 == 0:
                sleep(0.001)
            if any(needle in ResultTableModel.display(value).casefold() for value in row):
                found.append(row)
    if sort_column >= 0:
        found = sorted(found, key=lambda row: row[sort_column], reverse=descending)
    queue.put((serial, found))


class AnalysisResultSummary(QWidget):
    result_ready = pyqtSignal(object, dict)
    explore = pyqtSignal(str, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._key = None
        self._reload_serial = 0
        self._pending = None
        self._busy = False
        self._queue = Queue()
        self._cache = OrderedDict()
        self._tables = []
        self.statistics = {}
        self._message = ""
        self._warnings = []
        self._display_warnings = []
        self._compact_warnings = False
        self._caption = ""
        self._browse_queue = Queue()
        self._browse_pending = None
        self._browse_serial = 0
        self._browse_busy = False
        self._browse_table = None
        self._browse_sort = -1
        self._browse_descending = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.message)
        self.warning_bar = QWidget(self)
        warning_layout = QHBoxLayout(self.warning_bar)
        warning_layout.setContentsMargins(0, 0, 0, 0)
        warning_icon = QLabel(self.warning_bar)
        icon = self.style().standardIcon(QStyle.SP_MessageBoxWarning)
        warning_icon.setPixmap(icon.pixmap(16, 16))
        self.warning_count = QLabel(self.warning_bar)
        self.warning_details = QPushButton("View warnings...", self.warning_bar)
        self.warning_details.clicked.connect(self._open_warnings)
        warning_layout.addWidget(warning_icon)
        warning_layout.addWidget(self.warning_count)
        warning_layout.addWidget(self.warning_details)
        warning_layout.addStretch()
        self.warning_bar.hide()
        layout.addWidget(self.warning_bar)
        self.explore_bar = QWidget()
        actions = QHBoxLayout(self.explore_bar)
        actions.setContentsMargins(0, 0, 0, 0)
        self.browse = QPushButton("Browse Events")
        self.network = QPushButton()
        self.allocate = QPushButton("Allocate Sources...")
        for button, operation in ((self.browse, 'events'), (self.network, 'network'), (self.allocate, 'allocate')):
            button.clicked.connect(lambda checked=False, op=operation: self._explore_action(op))
            actions.addWidget(button)
        actions.addStretch()
        self.allocate.setToolTip("Run a new analysis using these saved histories")
        layout.addWidget(self.explore_bar)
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
        self.search.setPlaceholderText("Search table")
        self.search.setAccessibleName("Search table")
        self.search.setToolTip("Match text in any column, ignoring case. Partial matches are included; this is not a numeric threshold filter.")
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
        self.table.activated.connect(self._explore_row)
        self.table.selectionModel().selectionChanged.connect(self._browse_label)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().sectionClicked.connect(self._sort_large_table)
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
        self._browse_timer = QTimer(self)
        self._browse_timer.setInterval(40)
        self._browse_timer.timeout.connect(self._poll_row_browse)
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
        self._compact_warnings = False
        self._show_data({"tables": []})

    def load_request(self, identity, request, message="", warnings=None):
        self._message, self._warnings = message, list(warnings or [])
        method = str((request or {}).get("metadata", {}).get("method", ""))
        self._compact_warnings = (method == "BayArea" or method.startswith("BayArea-")
                                  or (request or {}).get("type") in {"regional_assembly_result", "regional_study_result"})
        if request is None:
            self._key = (identity, None)
            self._pending = None
            self._show_data({"tables": []})
            return
        signatures = []
        if request["type"] == "weave_null_result":
            # A null audit can reference thousands of history files. Avoid
            # scanning them on Qt's thread, and never reuse a stale table:
            # every explicit opening performs deep validation in the worker.
            self._reload_serial += 1
            signatures.append(("uncached_null_audit", self._reload_serial))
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
        self._warning_context = data.get("warning_summary", "")
        self._notice = notice
        self._show_message()
        self._tables = data.get("tables", [])
        self.exploration = data.get("exploration", "")
        self.explore_bar.setVisible(self.exploration in ("histories", "sources"))
        self.allocate.setVisible(self.exploration == "histories")
        self.network.setText("Preview Network (equal shares)" if self.exploration == "histories" else "View Attributed Network")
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
        self._browse_label()
        compact = self.exploration == "sources"
        if compact:
            self.search.hide()
            self.count.hide()
        self.table.setMaximumHeight(self.table.horizontalHeader().height() + self.table.verticalHeader().length() + 8 if compact else 16777215)
        self.layout().setAlignment(Qt.AlignTop if compact else Qt.Alignment())
        self.result_ready.emit(self._key, self.statistics)

    def _explore_row(self, index):
        if self.exploration not in ("histories", "sources") or not index.isValid():
            return
        value = index.sibling(index.row(), 0).data(Qt.UserRole)
        options = ({"initial_sample": str(value)} if self.exploration == "histories" else
                   {"initial_status": str(value).replace(" ", "_")})
        self.explore.emit("events", options)

    def _browse_label(self, *_):
        rows = self.table.selectionModel().selectedRows()
        self.browse.setText(("Browse History #%s" % rows[0].data() if self.exploration == "histories"
                             else "Browse Selected Status") if len(rows) == 1 else "Browse Events")

    def _explore_action(self, operation):
        rows = self.table.selectionModel().selectedRows()
        if operation == "events" and len(rows) == 1:
            self._explore_row(rows[0])
        else:
            self.explore.emit(operation, {})

    def _show_message(self):
        self._display_warnings = list(dict.fromkeys(
            str(warning) for warning in self._warnings + getattr(self, "_data_warnings", [])
            if warning
        ))
        texts = [self._message, getattr(self, "_notice", "")]
        if not self._compact_warnings:
            texts.extend(self._display_warnings)
        self.message.setText("\n".join(str(t) for t in texts if t))
        self.message.setVisible(bool(self.message.text()))
        count = len(self._display_warnings)
        count_text = "1 result warning" if count == 1 else f"{count} result warnings"
        self.warning_count.setText("  |  ".join(filter(None, [self._warning_context, count_text])))
        self.warning_bar.setVisible(self._compact_warnings and bool(count))

    def _open_warnings(self):
        if not self._display_warnings:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Result Warnings")
        dialog.resize(680, 400)
        layout = QVBoxLayout(dialog)
        details = QPlainTextEdit(dialog)
        details.setAccessibleName("Result warnings")
        details.setReadOnly(True)
        details.setPlainText("\n\n".join(self._display_warnings))
        layout.addWidget(details, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close, dialog)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec_()
        dialog.deleteLater()

    def _select_table(self, *_args):
        index = max(0, self.table_choice.currentIndex())
        current = self._tables[index] if self._tables else {"headers": [], "rows": []}
        self.table_title.setText(current.get("title", ""))
        self._browse_serial += 1
        self._browse_pending = None
        self._browse_table = current if current.get("background_browse") else None
        self._browse_sort = -1
        self._browse_descending = False
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.table.setSortingEnabled(False)
        self.proxy.setFilterFixedString("")
        self.proxy.sort(-1)
        self.model.replace(current["headers"], current["rows"])
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.table.setSortingEnabled(self._browse_table is None)
        self.table.horizontalHeader().setSectionsClickable(True)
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
        if self._browse_table is not None:
            self._browse_serial += 1
            self._browse_pending = (self._browse_serial, self._browse_table["rows"], text,
                                    self._browse_sort, self._browse_descending)
            if text or self._browse_sort >= 0:
                self.count.setText("Updating table...")
            self.count.show()
            self._start_row_browse()
            return
        self.proxy.setFilterFixedString(text)
        shown, total = self.proxy.rowCount(), self.model.rowCount()
        self.count.setText("%s / %s rows" % (shown, total) if text else "%s rows" % total)
        self.count.setVisible(bool(self._tables))

    def _sort_large_table(self, column):
        if self._browse_table is None:
            return
        self._browse_descending = self._browse_sort == column and not self._browse_descending
        self._browse_sort = column
        header = self.table.horizontalHeader()
        header.setSortIndicator(column, Qt.DescendingOrder if self._browse_descending else Qt.AscendingOrder)
        header.setSortIndicatorShown(True)
        self._filter(self.search.text())

    def _start_row_browse(self):
        if self._browse_busy or self._browse_pending is None:
            return
        task, self._browse_pending = self._browse_pending, None
        if not task[2] and task[3] < 0:
            self._apply_row_browse(task[1])
            return
        self._browse_busy = True
        Thread(target=_browse_result_rows, args=(self._browse_queue,) + task, daemon=True).start()
        self._browse_timer.start()

    def _poll_row_browse(self):
        try:
            serial, found = self._browse_queue.get_nowait()
        except Empty:
            return
        self._browse_timer.stop()
        self._browse_busy = False
        if self._browse_table is not None and serial == self._browse_serial:
            self._apply_row_browse(found)
        self._start_row_browse()

    def _apply_row_browse(self, rows):
        if self.model.rows is not rows:
            self.model.replace(self._browse_table["headers"], rows)
            self.table.scrollToTop()
        if self.search.text():
            self.count.setText("%d / %d rows" % (len(rows), len(self._browse_table["rows"])))
        else:
            self.count.setText("%d rows" % len(rows))

    def toPlainText(self):
        warnings = self._display_warnings if self._compact_warnings else []
        message = "\n".join(filter(None, [self.message.text(), *warnings]))
        lines = [message, self._caption]
        for table in self._tables:
            lines += [table["title"], "\t".join(table["headers"])]
            lines += ["\t".join(ResultTableModel.display(v) for v in row) for row in table["rows"]]
            lines.append(table.get("note", ""))
        return "\n".join(lines)
