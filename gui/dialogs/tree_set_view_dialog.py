"""Read-only browsing of project tree collections, independent of analysis inputs."""
# Initialize Python's thread bookkeeping before scientific imports in a Qt worker.
import threading
from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QProgressBar, QSplitter, QTableView, QToolButton, QVBoxLayout, QWidget,
)

from gui.icons import icon
from gui.widgets.tree_graph_panel import TreeGraphPanel
from gui.window_behavior import configure_resizable_window
from infrastructure.tree.tree_reader import TreeReader
from visualization.renderers.diva_result_renderer import DivaResultRenderer


class _TreeSetLoader(QThread):
    loaded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, path):
        # Application ownership keeps a load alive if its preview is closed/deleted.
        super().__init__(QApplication.instance())
        self.path = str(path)
        QApplication.instance().aboutToQuit.connect(self.wait)
        self.finished.connect(self._dispose)

    def _dispose(self):
        QApplication.instance().aboutToQuit.disconnect(self.wait)
        self.deleteLater()

    def run(self):
        try:
            collection = TreeReader().read_tree_collection(self.path)
            if not collection.entries:
                raise ValueError("The file contains no trees.")
            self.loaded.emit(collection)
        except Exception as exc:
            self.failed.emit(str(exc))


class _TreeSetModel(QAbstractTableModel):
    def __init__(self, collection, parent):
        super().__init__(parent)
        self.collection = collection

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.collection.entries)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 3

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        entry = self.collection.entries[index.row()]
        if role == Qt.ToolTipRole:
            return entry.parse_error or entry.tree_name
        if role == Qt.DisplayRole:
            return (str(index.row() + 1), entry.tree_name,
                    "Parse error" if entry.parse_error else "Binary" if entry.is_bifurcating else "Non-binary")[index.column()]

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return ("#", "Tree", "Status")[section]


class TreeSetViewDialog(QDialog):
    def __init__(self, path, name, parent=None, *, branch_unit="unknown"):
        super().__init__(parent)
        self.branch_unit = branch_unit
        self.setWindowTitle("Tree Set - " + name)
        configure_resizable_window(self)
        self.resize(1040, 720)
        self.collection = None
        self.current_index = -1
        self.summary = QLabel("Loading tree set...")
        self.summary.setTextFormat(Qt.PlainText)
        self.summary.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter trees...")
        self.search.setAccessibleName("Filter trees")
        self.search.setEnabled(False)
        self.table = QTableView()
        self.table.setSelectionBehavior(QTableView.SelectRows)
        self.table.setSelectionMode(QTableView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.table.setModel(self.proxy)
        self.search.textChanged.connect(self._filter)
        self.table.selectionModel().currentRowChanged.connect(self._show_selected)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.search)
        left_layout.addWidget(self.table)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        self.graph = TreeGraphPanel()
        self.previous_button = self._button("ArrowLeft", "Previous tree", lambda: self._step(-1))
        self.next_button = self._button("ArrowRight", "Next tree", lambda: self._step(1))
        toolbar.addWidget(self.previous_button)
        toolbar.addWidget(self.next_button)
        toolbar.addStretch()
        for symbol, label, action in (("ZoomIn", "Zoom in", self.graph.zoom_in),
                                      ("ZoomOut", "Zoom out", self.graph.zoom_out),
                                      ("Scan", "Fit tree", self.graph.fit_to_view)):
            toolbar.addWidget(self._button(symbol, label, action))
        right_layout.addLayout(toolbar)
        self.tree_status = QLabel()
        self.tree_status.setTextFormat(Qt.PlainText)
        self.tree_status.setWordWrap(True)
        right_layout.addWidget(self.tree_status)
        right_layout.addWidget(self.graph, 1)
        self.graph.hide()
        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setChildrenCollapsible(False)
        splitter.setSizes([300, 740])
        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.progress)
        layout.addWidget(splitter, 1)
        self._update_navigation()
        self.worker = _TreeSetLoader(path)
        self.worker.loaded.connect(self._loaded)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _button(self, symbol, label, action):
        button = QToolButton()
        button.setIcon(icon(symbol))
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.clicked.connect(action)
        return button

    def _loaded(self, collection):
        self.worker = None
        self.collection = collection
        errors = sum(bool(entry.parse_error) for entry in collection.entries)
        binary = sum(entry.is_bifurcating for entry in collection.entries)
        self.summary.setText("%s trees | %s binary | %s parse errors" % (len(collection.entries), binary, errors))
        self.progress.hide()
        self.proxy.setSourceModel(_TreeSetModel(collection, self))
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.search.setEnabled(True)
        self.table.selectRow(0)

    def _failed(self, message):
        self.worker = None
        self.progress.hide()
        self.summary.setText("Cannot open tree set: " + message)

    def _filter(self, text):
        self.proxy.setFilterFixedString(text)
        self.table.selectRow(0)
        self._show_selected()

    def _step(self, delta):
        row = self.table.currentIndex().row() + delta
        if 0 <= row < self.proxy.rowCount():
            self.table.selectRow(row)

    def _update_navigation(self):
        row = self.table.currentIndex().row()
        self.previous_button.setEnabled(row > 0)
        self.next_button.setEnabled(0 <= row < self.proxy.rowCount() - 1)

    def _show_selected(self, *_args):
        self._update_navigation()
        index = self.proxy.mapToSource(self.table.currentIndex())
        self.graph.hide()
        self.current_index = index.row() if index.isValid() else -1
        if self.collection is None or self.current_index < 0:
            self.tree_status.setText("No matching trees.")
            return
        entry = self.collection.entries[self.current_index]
        if entry.parse_error or entry.parsed_tree is None:
            self.tree_status.setText("%s: %s" % (entry.tree_name, entry.parse_error or "Cannot parse this tree."))
            return
        try:
            tree = entry.parsed_tree.copy(method="deepcopy")
            tree._rasp_branch_unit = self.branch_unit
            tips = len(tree.get_leaf_names())
            renderer = DivaResultRenderer()
            renderer.set_tree(tree)
            renderer.set_show_branch_length(False)
            renderer.set_display_profile("auto")
            renderer.set_circular_enabled(renderer.is_large_tree())
            renderer.set_show_leaf_name(not renderer.is_large_tree())
            self.graph.set_renderer(renderer)
            self.graph.show()
            self.tree_status.setText("Tree %s / %s | %s | %s tips | %s" % (
                self.current_index + 1, len(self.collection.entries), entry.tree_name, tips,
                "Binary" if entry.is_bifurcating else "Non-binary"))
        except Exception as exc:
            self.tree_status.setText("Cannot display %s: %s" % (entry.tree_name, exc))
