"""Pick an ancestral clade and specify its geographic evidence."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QCompleter, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from domain.models.node_range_constraint import NodeRangeConstraint
from gui.presentation import button_style
from gui.widgets.tree_graph_panel import TreeGraphPanel
from visualization.renderers.diva_result_renderer import DivaResultRenderer


class NodeRangeEditor(QWidget):
    def __init__(self, areas, taxa, tree, parent=None):
        super().__init__(parent)
        self._tree = tree
        self._picked = None
        self._rows = []
        self._graph = self._renderer = None
        self._areas = list(areas)
        names = sorted(set(tree.get_leaf_names() if tree is not None else taxa))
        form = QWidget()
        form_layout = QVBoxLayout(form)
        form_layout.setContentsMargins(0, 0, 0, 0)
        self.selection = QLabel("No node selected" if tree is not None else "Select two reference taxa")
        self.selection.setWordWrap(True)
        form_layout.addWidget(self.selection)
        pair_row = QWidget()
        pair_layout = QVBoxLayout(pair_row)
        pair_layout.setContentsMargins(0, 0, 0, 0)
        self.taxon1, self.taxon2 = QComboBox(), QComboBox()
        for combo in (self.taxon1, self.taxon2):
            combo.addItem("")
            combo.addItems(names)
            combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.NoInsert)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLength)
            combo.setMinimumContentsLength(14)
            combo.completer().setCompletionMode(QCompleter.PopupCompletion)
            combo.completer().setFilterMode(Qt.MatchContains)
            combo.setCurrentIndex(0)
            pair_layout.addWidget(combo)
        self.taxon1.setAccessibleName("First reference taxon")
        self.taxon2.setAccessibleName("Second reference taxon")

        self.use_pair = QCheckBox("Locate by two taxa")
        self.use_pair.setChecked(tree is None)
        self.use_pair.setVisible(tree is not None)
        self.use_pair.toggled.connect(pair_row.setVisible)
        pair_row.setVisible(tree is None)
        form_layout.addWidget(self.use_pair)
        form_layout.addWidget(pair_row)
        self.mode = QComboBox()
        self.mode.addItem("Must include selected areas", "include")
        self.mode.addItem("Exactly the selected range", "fixed")
        form_layout.addWidget(self.mode)
        area_controls = QHBoxLayout()
        area_controls.addWidget(QLabel("Areas:"))
        areas_row = QGridLayout()
        self.area_checks = {}
        for i, area in enumerate(self._areas):
            check = QCheckBox(area)
            self.area_checks[area] = check
            areas_row.addWidget(check, i // 8, i % 8)
        areas_row.setColumnStretch(8, 1)
        area_controls.addLayout(areas_row, 1)
        form_layout.addLayout(area_controls)
        commands = QHBoxLayout()
        self.add_button = QPushButton("Add Constraint")
        self.remove_button = QPushButton("Remove")
        button_style(self.add_button, "FolderPlus")
        button_style(self.remove_button, "Trash2", "error")
        self.add_button.clicked.connect(self.add_constraint)
        self.remove_button.clicked.connect(self._remove)
        commands.addWidget(self.add_button)
        commands.addWidget(self.remove_button)
        form_layout.addLayout(commands)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Clade", "Rule", "Range"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._review_row)
        form_layout.addWidget(self.table, 1)
        self.remove_button.setEnabled(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        if tree is None:
            layout.addWidget(form)
            return
        self._graph = TreeGraphPanel()
        self._graph.node_clicked.connect(self._pick)
        pane = QWidget()
        left = QVBoxLayout(pane)
        left.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("Reference tree"))
        tools.addStretch(1)
        for name, accessible, callback in (
            ("ZoomIn", "Zoom in", self._graph.zoom_in), ("ZoomOut", "Zoom out", self._graph.zoom_out),
            ("Focus", "Fit tree", self._graph.fit_to_view),
        ):
            button = QPushButton()
            button_style(button, name)
            button.setAccessibleName(accessible)
            button.setToolTip(accessible)
            button.clicked.connect(callback)
            tools.addWidget(button)
        left.addLayout(tools)
        left.addWidget(self._graph, 1)
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(pane)
        splitter.addWidget(form)
        splitter.setSizes([500, 360])
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)

    def showEvent(self, event):
        super().showEvent(event)
        if self._graph is not None and self._renderer is None:
            self._renderer = DivaResultRenderer()
            self._renderer.set_tree(self._tree.copy("deepcopy"))
            self._renderer.adapter.set_picker_clade([])
            self._renderer.set_show_branch_length(False)
            self._renderer.set_show_branch_support(False)
            if len(self._tree.get_leaf_names()) >= 500:
                self._renderer.set_display_profile("overview")
                self._renderer.set_show_leaf_name(False)
            self._graph.set_renderer(self._renderer)

    def _highlight(self, tips):
        if self._renderer is not None:
            self._renderer.adapter.set_picker_clade(tips)
            self._graph.refresh_tree(preserve_view=True)

    def _pick(self, payload):
        if payload.get("error") or payload.get("is_leaf"):
            return
        tips = list(payload.get("tip_names") or [])
        if len(tips) < 2:
            return
        node = self._tree.get_common_ancestor(tips)
        if len(node.children) < 2:
            return
        pair = NodeRangeConstraint.representative_pair(node)
        self._picked = (pair, sorted(node.get_leaf_names()))
        self.use_pair.setChecked(False)
        self.selection.setText("Selected clade: %d tips" % len(tips))
        self.selection.setToolTip(", ".join(tips))
        self._highlight(tips)

    def constraints(self):
        return list(self._rows)

    def load(self, constraints):
        self._rows = list(constraints or [])
        self._picked = None
        self.selection.setText("No node selected" if self._tree is not None else "Select two reference taxa")
        self.selection.setToolTip("")
        if self._tree is not None:
            self.use_pair.setChecked(False)
        self._highlight([])
        self._refresh()

    def _refresh(self):
        self.table.setRowCount(0)
        for constraint in self._rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            pair = "%s / %s" % (constraint.taxon1, constraint.taxon2)
            label = "%d tips | %s" % (len(constraint.clade_tips), pair) if constraint.clade_tips else pair
            for col, value in enumerate((label, "Includes" if constraint.mode == "include" else "Fixed",
                                         constraint.range_name)):
                item = QTableWidgetItem(value)
                item.setToolTip(", ".join(constraint.clade_tips) if col == 0 and constraint.clade_tips else value)
                self.table.setItem(row, col, item)
        self.remove_button.setEnabled(False)

    def add_constraint(self):
        try:
            if self.use_pair.isChecked():
                pair = tuple(combo.currentText().strip() for combo in (self.taxon1, self.taxon2))
                tips = []
                if any(combo.findText(name) <= 0 for combo, name in zip((self.taxon1, self.taxon2), pair)):
                    raise ValueError("Choose two taxa from the reference tree.")
            elif self._picked is not None:
                pair, tips = self._picked
            else:
                raise ValueError("Select an internal node.")
            area = "".join(name for name, checkbox in self.area_checks.items() if checkbox.isChecked())
            constraint = NodeRangeConstraint(*pair, area, self.mode.currentData(), list(tips))
            constraint.validate(self._areas)
            if self._tree is not None:
                node = constraint.resolve(self._tree)
                constraint.clade_tips = sorted(node.get_leaf_names())
                duplicate = any(existing.resolve(self._tree) is node for existing in self._rows)
            else:
                duplicate = any({existing.taxon1, existing.taxon2} == set(pair) for existing in self._rows)
            if duplicate:
                raise ValueError("This node already has a constraint. Remove it before replacing it.")
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot Add Constraint", str(exc))
            return
        self._rows.append(constraint)
        self._refresh()
        self.table.selectRow(len(self._rows) - 1)

    def _remove(self):
        for row in sorted({item.row() for item in self.table.selectedItems()}, reverse=True):
            del self._rows[row]
        self._refresh()

    def _review_row(self):
        rows = self.table.selectionModel().selectedRows()
        self.remove_button.setEnabled(bool(rows))
        if rows and self._tree is not None:
            try:
                node = self._rows[rows[0].row()].resolve(self._tree)
                self._highlight(node.get_leaf_names())
            except ValueError:
                self._highlight([])
