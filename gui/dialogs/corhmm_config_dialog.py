from copy import deepcopy
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                            QDoubleSpinBox, QFormLayout, QMessageBox, QSpinBox, QVBoxLayout,
                            QListWidget, QListWidgetItem, QTabWidget, QWidget, QScrollArea,
                            QLineEdit, QTableWidget, QTableWidgetItem, QPushButton, QFileDialog)
from PyQt5.QtCore import Qt
import csv
import json
from domain.models.corhmm_config import CorHMMConfig
from gui.window_behavior import configure_resizable_window
from gui.icons import icon


class CorHMMConfigDialog(QDialog):
    def __init__(self, trait_columns, config=None, parent=None, matrix=None):
        super().__init__(parent)
        self.setWindowTitle("corHMM")
        configure_resizable_window(self)
        self.resize(760, 740)
        self.matrix = matrix
        self.columns = list(trait_columns)
        config = deepcopy(config) if config else CorHMMConfig(self.columns)
        config.validate()
        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs)
        general, advanced = QWidget(), QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(general)
        tabs.addTab(scroll, "Model")
        tabs.addTab(advanced, "Constraints")
        nodes = QWidget()
        tabs.addTab(nodes, "Fixed Nodes")
        tabs.setTabToolTip(tabs.indexOf(nodes), "Fixed-node constraints require one rate category and None (fit only).")
        node_form = QFormLayout(nodes)
        self.node_rows = QSpinBox()
        self.node_rows.setRange(0,10000)
        self.node_rows.setValue(len(config.fixed_nodes))
        self.node_table = QTableWidget(len(config.fixed_nodes),2)
        self.node_table.setHorizontalHeaderLabels(["Descendant taxa (| separated)","State index"])
        self.node_table.horizontalHeader().setStretchLastSection(True)
        self.node_table.setColumnWidth(0,440)
        for i,row in enumerate(config.fixed_nodes):
            self.node_table.setItem(i,0,QTableWidgetItem("|".join(row["taxa"])))
            self.node_table.setItem(i,1,QTableWidgetItem(str(row["state"])))
        self.node_rows.valueChanged.connect(self.node_table.setRowCount)
        node_form.addRow("Constrained nodes",self.node_rows)
        node_form.addRow(self.node_table)
        form = QFormLayout()
        general.setLayout(form)
        self.traits = QListWidget()
        self.traits.setMaximumHeight(120)
        for column in self.columns:
            item = QListWidgetItem(column, self.traits)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if column in config.columns else Qt.Unchecked)
        form.addRow("Characters", self.traits)
        self.controls = {}
        self._original_numbers = {}
        for name, title, options in (
            ("model", "Transition model", [(x, x) for x in ("ER", "SYM", "ARD")]),
            ("dependence", "Character dependence", [("Dependent", "dependent"), ("Independent (ARD, one category)", "independent"), ("Custom rate indices", "custom")]),
            ("node_method", "Ancestral reconstruction", [("Marginal probabilities", "marginal"), ("Joint assignments", "joint"), ("Scaled likelihoods", "scaled"), ("None (fit only)", "none")]),
            ("root_prior", "Root prior", [("Stationary (Yang)", "yang"), ("Equal", "equal"),
                                         ("Maddison / FitzJohn", "maddfitz"), ("Custom probabilities", "custom")])):
            widget = QComboBox()
            for text, value in options:
                widget.addItem(text, value)
            widget.setCurrentIndex(widget.findData(getattr(config, name)))
            self.controls[name] = widget
            form.addRow(title, widget)
        for name, title, lo, hi in (("rate_categories", "Hidden rate categories", 1, 8),
                ("starts", "Independent random starts", 1, 128), ("threads", "Parallel workers", 1, 128),
                ("seed", "Random seed", 0, 2147483646),
                ("max_evaluations", "Maximum evaluations per start", 1, 100000000)):
            widget = QSpinBox()
            widget.setRange(lo, hi)
            widget.setValue(getattr(config, name))
            self.controls[name] = widget
            form.addRow(title, widget)
        for name, title, value, decimals in (("lower_bound", "Rate lower bound", config.lower_bound, 12),
                ("upper_bound", "Rate upper bound", config.upper_bound, 6),
                ("relative_tolerance", "Relative likelihood tolerance", config.relative_tolerance, 12)):
            widget = QDoubleSpinBox()
            widget.setDecimals(decimals)
            widget.setRange(1e-12, 1000000 if name != "relative_tolerance" else 0.999999)
            widget.setValue(value)
            self._original_numbers[name] = (widget.value(), value)
            self.controls[name] = widget
            form.addRow(title, widget)
        self.ascertainment = QCheckBox("Lewis ascertainment correction (unavailable)")
        self.ascertainment.setChecked(config.lewis_ascertainment)
        self.ascertainment.setToolTip("corHMM 2.10.5 fails the variable-tip likelihood check. An archived setting must be explicitly cleared for a new run.")
        self.ascertainment.setEnabled(bool(config.lewis_ascertainment))
        self.ascertainment.toggled.connect(self.ascertainment.setEnabled)
        form.addRow(self.ascertainment)
        def update_node_tab():
            allowed = self.controls["rate_categories"].value()==1 and self.controls["node_method"].currentData()=="none"
            # Keep existing rows accessible so users can remove obsolete constraints.
            tabs.setTabEnabled(tabs.indexOf(nodes), allowed or self.node_rows.value()>0)
        self.controls["rate_categories"].valueChanged.connect(update_node_tab)
        self.controls["node_method"].currentIndexChanged.connect(update_node_tab)
        self.node_rows.valueChanged.connect(update_node_tab)
        update_node_tab()
        self.collapse = QCheckBox("Restrict to observed state combinations")
        self.collapse.setChecked(config.collapse)
        form.addRow(self.collapse)
        advanced_form = QFormLayout(advanced)
        self.vectors = {}
        for name, title in (("initial_rates", "Initial rates (parameter order)"), ("fixed_rates", "Fixed rates (all parameters)"), ("root_weights", "Root probabilities (state order)")):
            widget = QLineEdit(", ".join(str(v) for v in getattr(config, name)))
            self.vectors[name] = widget
            advanced_form.addRow(title, widget)
        self.rate_table = QTableWidget()
        advanced_form.addRow("Rate indices (0 = forbidden)", self.rate_table)
        refresh = QPushButton("Refresh State Order")
        refresh.setIcon(icon("RotateCcw"))
        refresh.clicked.connect(self.refresh_states)
        advanced_form.addRow(refresh)
        load = QPushButton("Import Rate Indices CSV...")
        load.setIcon(icon("FolderOpen"))
        load.clicked.connect(self.import_matrix)
        advanced_form.addRow(load)
        self._set_matrix(config.rate_matrix)
        self._state_signature = self._state_key()
        if matrix is not None:
            self._label_matrix(config.rate_matrix)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def _collect_config(self, check_order=True):
        values = {name: widget.currentData() if isinstance(widget, QComboBox) else widget.value()
                  for name, widget in self.controls.items()}
        for name, (displayed, original) in self._original_numbers.items():
            if values[name] == displayed:
                values[name] = original
        selected = [self.traits.item(i).text() for i in range(self.traits.count()) if self.traits.item(i).checkState() == Qt.Checked]
        if not selected:
            raise ValueError("Select at least one character.")
        vectors = {name: [float(v) for v in widget.text().replace(",", " ").split()] for name,widget in self.vectors.items()}
        fixed_nodes=[]
        for i in range(self.node_table.rowCount()):
            if not self.node_table.item(i,0) or not self.node_table.item(i,1):
                raise ValueError("Complete each fixed node or reduce the node count.")
            fixed_nodes.append(dict(taxa=[s.strip() for s in self.node_table.item(i,0).text().split("|")],state=int(self.node_table.item(i,1).text())))
        rate_matrix = []
        if values["dependence"] == "custom":
            rate_matrix = [[int(self.rate_table.item(i,j).text()) if self.rate_table.item(i,j) else 0
                            for j in range(self.rate_table.columnCount())] for i in range(self.rate_table.rowCount())]
        if (check_order and self._state_key() != self._state_signature and
                (rate_matrix or fixed_nodes or any(vectors.values()))):
            raise ValueError("The state definition changed. Refresh State Order before entering new constraints.")
        cfg = CorHMMConfig(self.columns, trait_column=selected[0], selected_traits=selected,
            collapse=self.collapse.isChecked(), rate_matrix=rate_matrix, fixed_nodes=fixed_nodes,
            lewis_ascertainment=self.ascertainment.isChecked(), **dict(values, **vectors))
        if check_order:
            cfg.validate_for_fit()
        return cfg

    def _set_matrix(self, rows, labels=None):
        self.rate_table.clear()
        self.rate_table.setRowCount(len(rows))
        self.rate_table.setColumnCount(len(rows))
        for i,row in enumerate(rows):
            for j,value in enumerate(row):
                self.rate_table.setItem(i,j,QTableWidgetItem(str(value)))
        if labels:
            self.rate_table.setHorizontalHeaderLabels([str(i+1) for i in range(len(labels))])
            self.rate_table.setVerticalHeaderLabels(labels)
            for i, label in enumerate(labels):
                self.rate_table.horizontalHeaderItem(i).setToolTip(label)
                self.rate_table.setColumnWidth(i, 60)

    def _state_key(self):
        return ([self.traits.item(i).text() for i in range(self.traits.count())
                 if self.traits.item(i).checkState() == Qt.Checked],
                self.controls["rate_categories"].value(), self.collapse.isChecked())

    def _state_labels(self):
        from application.services.corhmm_dataset import encode
        if self.matrix is None:
            raise ValueError("Open this editor with a trait dataset to inspect state order.")
        selected, categories, collapse = self._state_key()
        if not selected:
            raise ValueError("Select at least one character.")
        cfg = CorHMMConfig(self.columns, selected[0], selected_traits=selected,
                          rate_categories=categories, collapse=collapse)
        labels = encode(self.matrix, self.matrix.taxa_names, cfg)["labels"]
        if len(selected) > 1:
            labels = ["; ".join("%s=%s" % (column, value) for column, value in json.loads(s))
                      for s in labels]
        return ["%d: %s [R%d]" % (i + 1, label, category)
                for i, (category, label) in enumerate(
                    (c, s) for c in range(1, categories + 1) for s in labels)]

    def _label_matrix(self, rows):
        try:
            labels = self._state_labels()
        except ValueError:
            return
        if not rows:
            rows = [[0] * len(labels) for _ in labels]
        if len(rows) == len(labels):
            self._set_matrix(rows, labels)

    def refresh_states(self):
        try:
            labels = self._state_labels()
            # Refresh resets constraints explicitly instead of silently remapping rates.
            if self.rate_table.rowCount() and QMessageBox.question(self,"Reset constraints", "Reset rate indices, rate vectors, root weights and fixed-node constraints for this state order?") != QMessageBox.Yes:
                return
            for widget in self.vectors.values():
                widget.clear()
            self.node_rows.setValue(0)
            self._set_matrix([[0]*len(labels) for _ in labels], labels)
            self._state_signature = self._state_key()
        except ValueError as exc:
            QMessageBox.warning(self,"State Order",str(exc))

    def import_matrix(self):
        path, _ = QFileDialog.getOpenFileName(self,"Rate indices", "", "CSV (*.csv)")
        if path:
            try:
                with open(path, encoding="utf-8-sig", newline="") as stream:
                    rows = [[int(v) for v in row] for row in csv.reader(stream)]
                if len(rows)<2 or any(len(row)!=len(rows) for row in rows):
                    raise ValueError("Expected a square numeric matrix without headers.")
                labels = self._state_labels()
                if len(rows) != len(labels):
                    raise ValueError("Matrix dimensions do not match the current observed/hidden state order.")
                if self._state_key() != self._state_signature:
                    raise ValueError("Refresh State Order before importing constraints for changed states.")
                self._set_matrix(rows, labels)
                self.controls["dependence"].setCurrentIndex(self.controls["dependence"].findData("custom"))
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,"Invalid matrix",str(exc))

    def accept(self):
        try:
            self.config = self._collect_config()
            self.config.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid corHMM Settings", str(exc))
            return
        super().accept()
