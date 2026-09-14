from copy import deepcopy

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from gui.widgets.project_explorer import ProjectExplorerWidget
from gui.window_behavior import configure_resizable_window
from gui.file_dialog_paths import get_open_file_name
from infrastructure.tree.ete_renderer import EteTreeRenderer
from gui.icons import object_icon
from gui.presentation import button_style


class ProjectAnalysisInputsDialog(QDialog):
    """An input draft, independent of the objects currently being inspected."""

    TRAIT_PURPOSES = {
        "ape": "Discrete ancestral states on one tree: ER, SYM or ARD transition rates.",
        "phytools": "Continuous ancestral values on one tree: point estimates, confidence intervals or MCMC.",
        "BayesTraits": "Discrete node reconstruction, continuous Model A/B reconstruction, or model-level statistics.",
        "S-ape": "Discrete ancestral states across sampled trees, matched to reference-tree clades.",
        "S-phytools": "Continuous ancestral values across sampled trees. Intervals describe variation among tree-specific estimates.",
    }

    def __init__(self, host, method="", defaults=None):
        super().__init__(host)
        self.host = host
        self.project = host.current_project
        self.defaults = deepcopy(defaults or {})
        self._matrices = {}
        self._trees = {}
        self._matching_reports = {}
        self.matching_report = None
        self._matrix_role = None
        self._selection = None
        self.setWindowTitle("New Analysis - Inputs")
        self.resize(780, 700)
        configure_resizable_window(self)
        outer = QVBoxLayout(self)
        self.input_page = QWidget(self)
        layout = QVBoxLayout(self.input_page)
        layout.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.input_page, 1)
        form = QFormLayout()
        self.method_combo = QComboBox()
        self.method_combo.addItems(ProjectExplorerWidget.RANGE_METHODS + ProjectExplorerWidget.TRAIT_METHODS)
        self.tree_combo = QComboBox()
        self.matrix_combo = QComboBox()
        self.tree_set_combo = QComboBox()
        self.column_combo = QComboBox()
        for widget in (self.method_combo, self.tree_combo, self.matrix_combo, self.tree_set_combo, self.column_combo):
            widget.setMinimumWidth(200)
            widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        form.addRow("Analysis", self.method_combo)
        self.method_note = QLabel(self)
        self.method_note.setTextFormat(Qt.PlainText)
        self.method_note.setWordWrap(True)
        form.addRow(self.method_note)
        for index in range(self.method_combo.count()):
            purpose = self.TRAIT_PURPOSES.get(self.method_combo.itemText(index), "")
            if purpose:
                self.method_combo.setItemData(index, purpose, Qt.ToolTipRole)
        self.import_tree_button = QPushButton("Import...", self)
        self.import_matrix_button = QPushButton("Import...", self)
        self.import_tree_set_button = QPushButton("Import...", self)
        for button in (self.import_tree_button, self.import_matrix_button, self.import_tree_set_button):
            button_style(button, "FolderOpen")
        self.import_tree_button.clicked.connect(lambda: self.import_input("tree"))
        self.import_matrix_button.clicked.connect(lambda: self.import_input(self._matrix_role))
        self.import_tree_set_button.clicked.connect(lambda: self.import_input("tree_set"))
        form.addRow("Reference tree", self._import_row(self.tree_combo, self.import_tree_button))
        self.matrix_label = QLabel("Range matrix")
        self.column_label = QLabel("Range representation")
        form.addRow(self.matrix_label, self._import_row(self.matrix_combo, self.import_matrix_button))
        form.addRow(self.column_label, self.column_combo)
        self.area_list = QListWidget()
        self.area_list.setMaximumHeight(120)
        form.addRow("Area columns", self.area_list)
        self.area_label = form.labelForField(self.area_list)
        self.tree_set_row = self._import_row(self.tree_set_combo, self.import_tree_set_button)
        form.addRow("Tree set", self.tree_set_row)
        self.tree_set_label = form.labelForField(self.tree_set_row)
        layout.addLayout(form)

        self.sampling_widget = QWidget()
        sampling = QFormLayout(self.sampling_widget)
        sampling.setContentsMargins(0, 0, 0, 0)
        self.pre_burnin = QSpinBox()
        self.post_burnin = QSpinBox()
        self.sample_size = QSpinBox()
        for spin in (self.pre_burnin, self.post_burnin, self.sample_size):
            spin.setRange(0, 10 ** 9)
        self.sample_size.setMinimum(1)
        self.sample_size.setValue(100)
        self.sample_enabled = QCheckBox("Random sample")
        self.sample_enabled.toggled.connect(self.sample_size.setEnabled)
        self.sample_size.setEnabled(False)
        sampling.addRow("Discard before loading (trees)", self.pre_burnin)
        sampling.addRow("Discard after loading (trees)", self.post_burnin)
        sampling.addRow(self.sample_enabled, self.sample_size)
        layout.addWidget(self.sampling_widget)

        self.input_status = QLabel()
        self.input_status.setWordWrap(True)
        layout.addWidget(self.input_status)

        matching = QHBoxLayout()
        matching.addWidget(QLabel("Taxon matching"))
        matching.addStretch()
        self.match_button = QPushButton("Check Matching")
        button_style(self.match_button, "Check", "accent")
        self.match_button.clicked.connect(self.check_matching)
        matching.addWidget(self.match_button)
        layout.addLayout(matching)
        self.matching_text = QPlainTextEdit()
        self.matching_text.setReadOnly(True)
        self.matching_text.setPlaceholderText("Not checked. Select inputs, then Check Matching.")
        self.matching_text.setMinimumHeight(90)
        self.matching_text.setMaximumHeight(180)
        layout.addWidget(self.matching_text)
        layout.addStretch(1)
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #a52c2c;")
        outer.addWidget(self.error_label)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Configure Analysis...")
        button_style(self.buttons.button(QDialogButtonBox.Ok), "ArrowRight", primary=True)
        button_style(self.buttons.button(QDialogButtonBox.Cancel), "X")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        outer.addWidget(self.buttons)

        self._fill_objects(self.tree_combo, ("tree",), self.defaults.get("tree"))
        self._fill_objects(self.tree_set_combo, ("tree_set",), self.defaults.get("tree_set"))
        self.method_combo.setCurrentText(method or self.defaults.get("method", "DEC"))
        self.method_combo.currentTextChanged.connect(self._method_changed)
        self.matrix_combo.currentIndexChanged.connect(self._matrix_changed)
        self.column_combo.currentIndexChanged.connect(self._columns_changed)
        self.tree_combo.currentIndexChanged.connect(self._invalidate_matching)
        self.area_list.itemChanged.connect(self._invalidate_matching)
        options = self.defaults.get("tree_set_options", {})
        self.pre_burnin.setValue(int(options.get("pre_burnin", 0)))
        self.post_burnin.setValue(int(options.get("post_burnin", 0)))
        self.sample_enabled.setChecked(bool(options.get("enable_random_sampling", False)))
        self.sample_size.setValue(int(options.get("random_sample_size", 100)))
        self._method_changed()

    def _fill_objects(self, combo, types, selected=None):
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Select...", "")
        for item in self.project.objects_of_type(*types):
            combo.addItem(object_icon(item.object_type), item.name, item.object_id)
            combo.setItemData(combo.count() - 1, item.relative_path, Qt.ToolTipRole)
        if selected:
            combo.setCurrentIndex(max(0, combo.findData(selected)))
        elif combo.count() == 2:
            combo.setCurrentIndex(1)
        combo.blockSignals(False)

    def _import_row(self, combo, button):
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(combo, 1)
        layout.addWidget(button)
        return row

    def import_input(self, role):
        filters = {
            "tree": "Tree Files (*.tre *.tree *.nwk *.newick *.nex *.nexus *.txt);;All Files (*)",
            "tree_set": "Tree Sets (*.nex *.nexus);;All Files (*)",
            "range_matrix": "Table Files (*.csv *.tsv *.txt *.xlsx);;All Files (*)",
            "trait_dataset": "Table Files (*.csv *.tsv *.txt *.xlsx);;All Files (*)",
        }
        path, _ = get_open_file_name(self, "Import " + role.replace("_", " ").title(), name_filter=filters[role])
        if not path:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            item = self.host._register_project_input(path, role)
            combo = {"tree": self.tree_combo, "tree_set": self.tree_set_combo}.get(role, self.matrix_combo)
            self._fill_objects(combo, (role,), item.object_id)
            if role in ("range_matrix", "trait_dataset"):
                self._matrix_changed()
            self._invalidate_matching()
            self.error_label.clear()
            self.host._refresh_project_explorer()
        except Exception as exc:
            self.error_label.setText("Import failed: %s" % exc)
        finally:
            QApplication.restoreOverrideCursor()

    def _method_changed(self):
        trait = self.method_combo.currentText() in ProjectExplorerWidget.TRAIT_METHODS
        self.method_note.setText(self.TRAIT_PURPOSES.get(self.method_combo.currentText(), ""))
        self.method_note.setVisible(trait)
        self.matrix_label.setText("Trait dataset" if trait else "Range matrix")
        self.column_label.setText("Trait column" if trait else "Range representation")
        role = "trait_dataset" if trait else "range_matrix"
        role_changed = role != self._matrix_role
        if role_changed:
            selected = self.defaults.get(role) if self._matrix_role is None else None
            self._fill_objects(self.matrix_combo, (role,), selected)
            self._matrix_role = role
        series = self.method_combo.currentText().startswith("S-")
        self.tree_set_row.setVisible(series)
        self.tree_set_label.setVisible(series)
        self.sampling_widget.setVisible(series)
        if role_changed:
            self._matrix_changed()
        else:
            self._invalidate_matching()

    def _matrix(self):
        identity = self.matrix_combo.currentData()
        item = self.project.object_by_id(identity)
        if item is None:
            raise ValueError("Select a matrix or trait dataset.")
        if identity not in self._matrices:
            path = self.host.project_service.verify_object_path(self.project, item)
            self._matrices[identity] = self.host.matrix_reader.read(str(path))
        return self._matrices[identity]

    def _matrix_changed(self):
        self.column_combo.blockSignals(True)
        self.column_combo.clear()
        self.area_list.blockSignals(True)
        self.area_list.clear()
        try:
            matrix = self._matrix() if self.matrix_combo.currentData() else None
            trait = self.method_combo.currentText() in ProjectExplorerWidget.TRAIT_METHODS
            columns = list(matrix.state_columns) if matrix is not None else []
            binary = []
            if not trait:
                builder = self.host.dec_service.dataset_builder
                binary = [col for col in columns if matrix.rows and all(
                    builder._is_binary_like(str(row.get(col, "") or "")) for row in matrix.rows)]
            if binary:
                self.column_combo.addItem("Binary area columns", "__binary__")
            for col in columns:
                if trait or col not in binary:
                    self.column_combo.addItem(col, col)
            profile = (self.defaults.get("input_profile", {})
                       if self.matrix_combo.currentData() == self.defaults.get(self._matrix_role) else {})
            source_columns = profile.get("source_columns", [])
            for col in binary:
                item = QListWidgetItem(col, self.area_list)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if not source_columns or col in source_columns else Qt.Unchecked)
            preferred = profile.get("preferred_column", "")
            if preferred in columns and preferred not in binary:
                self.column_combo.setCurrentIndex(self.column_combo.findData(preferred))
            self.error_label.clear()
        except (OSError, ValueError) as exc:
            self.error_label.setText(str(exc))
        self.area_list.blockSignals(False)
        self.column_combo.blockSignals(False)
        self._columns_changed()

    def _columns_changed(self):
        self.column_combo.setEnabled(self.column_combo.count() > 0)
        binary = self.column_combo.currentData() == "__binary__"
        self.area_list.setVisible(binary)
        self.area_label.setVisible(binary)
        self._invalidate_matching()

    def _invalidate_matching(self):
        self.matching_report = None
        self.matching_text.clear()
        self.matching_text.setMaximumHeight(180)
        missing = []
        if not self.tree_combo.currentData():
            missing.append("reference tree")
        if not self.matrix_combo.currentData():
            missing.append("trait dataset" if self._matrix_role == "trait_dataset" else "range matrix")
        if self.matrix_combo.currentData() and not self.column_combo.currentData():
            missing.append("columns")
        elif self.column_combo.currentData() == "__binary__" and not any(
                self.area_list.item(i).checkState() == Qt.Checked for i in range(self.area_list.count())):
            missing.append("area columns")
        self.match_button.setEnabled(not missing)
        self.input_status.setText("Required: %s." % ", ".join(missing) if missing else "Inputs selected; taxon matching not checked.")

    def _collect(self):
        method = self.method_combo.currentText()
        tree_id = self.tree_combo.currentData()
        tree_item = self.project.object_by_id(tree_id)
        if tree_item is None:
            self.tree_combo.setFocus()
            raise ValueError("Select a reference tree.")
        self.host.project_service.verify_object_path(self.project, tree_item)
        matrix = self._matrix()
        column = self.column_combo.currentData()
        if not column:
            raise ValueError("Select the columns to use.")
        trait = method in ProjectExplorerWidget.TRAIT_METHODS
        profile = {}
        if column == "__binary__":
            columns = [self.area_list.item(index).text() for index in range(self.area_list.count())
                       if self.area_list.item(index).checkState() == Qt.Checked]
            if not columns:
                raise ValueError("Select at least one area column.")
            profile = self.host._binary_range_profile(matrix.rows, columns)
            column = columns[0]
        elif not trait:
            profile = self.host._detect_range_profile(matrix, preferred_column=column)
        profile["preferred_column"] = column
        if trait:
            profile.update(mode="trait", source_columns=[column])
        selection = {"method": method, "tree": tree_id,
                     "trait_dataset" if trait else "range_matrix": self.matrix_combo.currentData(),
                     "input_profile": profile}
        if method.startswith("S-"):
            tree_set_id = self.tree_set_combo.currentData()
            item = self.project.object_by_id(tree_set_id)
            if item is None:
                raise ValueError("Select a tree set for %s." % method)
            self.host.project_service.verify_object_path(self.project, item)
            selection["tree_set"] = tree_set_id
            selection["tree_set_options"] = {
                "pre_burnin": self.pre_burnin.value(), "post_burnin": self.post_burnin.value(),
                "enable_random_sampling": self.sample_enabled.isChecked(),
                "random_sample_size": self.sample_size.value(),
            }
        return selection

    def check_matching(self):
        try:
            range_summary = ""
            if self.column_combo.currentData() == "__binary__":
                matrix = self._matrix()
                columns = [self.area_list.item(index).text() for index in range(self.area_list.count())
                           if self.area_list.item(index).checkState() == Qt.Checked]
                if columns:
                    normalize = self.host.dec_service.dataset_builder._normalize_presence_value
                    empty = [str(row.get("Name", "")) for row in matrix.rows
                             if "1" not in [normalize(row.get(col, "")) for col in columns]]
                    range_summary = "Range check: %d non-empty taxa; %d empty ranges." % (len(matrix.rows) - len(empty), len(empty))
                    if empty:
                        range_summary += "\n\nEmpty ranges:\n" + "\n".join(empty[:100])
                    self.matching_text.setPlainText(range_summary)
            selection = self._collect()
            identity = selection["tree"]
            if identity not in self._trees:
                item = self.project.object_by_id(identity)
                path = self.host.project_service.resolve_object_path(self.project, item)
                renderer = EteTreeRenderer()
                renderer.load_tree(self.host.tree_reader.read_tree(str(path)))
                self._trees[identity] = renderer.get_tree()
            match_key = (identity, self.matrix_combo.currentData())
            if match_key not in self._matching_reports:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                self.matching_text.setPlainText("Checking taxon matching...")
                self.matching_text.repaint()
                try:
                    self._matching_reports[match_key] = self.host.taxon_match_service.match(
                        self._trees[identity].get_leaf_names(), self._matrix().taxa_names)
                finally:
                    QApplication.restoreOverrideCursor()
            report = self._matching_reports[match_key]
            self.matching_report = report
            text = "Matched: %s\nMissing / ambiguous in matrix: %s\nExtra matrix taxa: %s" % (
                report["matched_count"], report["only_in_tree_count"], report["only_in_matrix_count"])
            if report["only_in_tree"]:
                text += "\n\nMissing / ambiguous:\n" + "\n".join(report["only_in_tree"][:100])
            self.matching_text.setPlainText(text + ("\n\n" + range_summary if range_summary else ""))
            lines = self.matching_text.document().blockCount()
            self.matching_text.setMaximumHeight(max(90, min(180, lines * self.fontMetrics().lineSpacing() + 20)))
            self.input_status.setText("Taxon matching checked.")
            self.error_label.clear()
            return selection
        except (OSError, ValueError) as exc:
            self.error_label.setText(str(exc))
            return None

    def accept(self):
        selection = self.check_matching()
        if selection is None:
            return
        selection["matching_summary"] = self.matching_text.toPlainText()
        self._selection = selection
        super().accept()

    def selection(self):
        return deepcopy(self._selection)
