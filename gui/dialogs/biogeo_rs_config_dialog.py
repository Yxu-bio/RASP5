import csv
from copy import deepcopy
from io import StringIO

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget, QCheckBox,
)

from gui.window_behavior import configure_resizable_window
from gui.dialogs.biogeo_rs_geography_dialog import BiogeoRSGeographyDialog
from gui.dialogs.biogeo_rs_modifier_dialog import BiogeoRSModifierDialog
from gui.dialogs.biogeo_rs_ranges_editor import BiogeoRSRangesEditor
from infrastructure.biogeo_rs.visual_strata import STATIC_FORMAT


class BiogeoRSConfigDialog(QDialog):
    PARAMETER_COLUMNS = ("name", "mode", "value", "min", "max", "transform", "expression")

    def __init__(self, service, area_count, config=None, parent=None, single_model=False,
                 area_names=None, tree_set=False):
        super().__init__(parent)
        self.service = service
        self._config = deepcopy(config) if config is not None else service.default_config(area_count)
        self.single_model = single_model
        self.tree_set = tree_set
        self._tables = dict(self._config.parameter_tables)
        self.area_names = list(area_names or ["Area %d" % index for index in range(1, area_count + 1)])
        self._visual_strata = deepcopy(self._config.visual_strata)
        stored_modifiers = deepcopy(self._config.visual_modifiers)
        self._visual_modifier_areas = list(stored_modifiers.get("areas", self.area_names))
        self._visual_modifier_values = dict(stored_modifiers.get("values", {}))
        self.setWindowTitle("biogeo-rs Single Model" if single_model else "biogeo-rs Model Comparison")
        self.resize(860, 600)
        configure_resizable_window(self)

        layout = QVBoxLayout(self)
        tabs = QTabWidget(self)
        layout.addWidget(tabs)
        settings = QWidget(tabs)
        form = QFormLayout(settings)
        self.max_range = QSpinBox(settings)
        if single_model:
            self.selected_model = QComboBox(settings)
            self.selected_model.addItems(list(service.PRESETS))
            self.selected_model.setCurrentText(self._config.selected_model)
            form.addRow("Model", self.selected_model)
        if tree_set:
            self.setWindowTitle("S-biogeo-rs")
            self.parallel_trees = QSpinBox(settings)
            self.parallel_trees.setRange(1, 256)
            self.parallel_trees.setValue(self._config.parallel_trees)
            self.parallel_trees.setToolTip("Independent trees fitted concurrently; each fit uses one CPU worker.")
            form.addRow("Parallel trees", self.parallel_trees)
        self.max_range.setRange(1, max(1, area_count))
        self.max_range.setValue(self._config.max_range_size)
        form.addRow("Maximum range size", self.max_range)
        self.include_null = QCheckBox("Include null range", settings)
        self.include_null.setChecked(self._config.include_null_range)
        form.addRow("", self.include_null)
        self.root_prior = QComboBox(settings)
        self.root_prior.addItems(["flat", "equal"])
        self.root_prior.setCurrentText(self._config.root_prior)
        form.addRow("Root prior", self.root_prior)
        self.root_age = QLineEdit(str(self._config.root_age), settings)
        self.root_age.setPlaceholderText("Keep original tree scale")
        self.root_age.setToolTip(
            "Fill missing lengths, then scale branches and the short-branch threshold together. "
            "Time boundaries must use the target age units. "
            "For tree sets, each tree is scaled independently.")
        form.addRow("Root age", self.root_age)
        self.criterion = QComboBox(settings)
        self.criterion.addItems(["AIC", "AICc"])
        self.criterion.setCurrentText("AICc" if self._config.comparison_criterion == "aicc" else "AIC")
        form.addRow("Comparison criterion", self.criterion)
        self.criterion.setVisible(not single_model)
        form.labelForField(self.criterion).setVisible(not single_model)
        self.min_branch = QLineEdit(str(self._config.min_branch_length), settings)
        self.missing_branch = QLineEdit(self._config.missing_branch_length_fill, settings)
        self.min_branch.setToolTip("Native biogeo-rs threshold in input branch units; short branches can identify direct ancestors. It does not lengthen edges.")
        form.addRow("Short-branch threshold", self.min_branch)
        form.addRow("Fill missing branch lengths", self.missing_branch)
        tabs.addTab(settings, "Basic settings")
        optimization = QWidget(tabs)
        optimization_form = QFormLayout(optimization)
        self.initial_step = QLineEdit(str(self._config.optimization_initial_step), settings)
        self.tolerance = QLineEdit(str(self._config.optimization_tolerance), settings)
        self.iterations = QSpinBox(settings)
        self.iterations.setRange(1, 1000000)
        self.iterations.setValue(self._config.optimization_max_iterations)
        optimization_form.addRow("Optimization initial step", self.initial_step)
        optimization_form.addRow("Optimization tolerance", self.tolerance)
        optimization_form.addRow("Maximum iterations", self.iterations)
        tabs.addTab(optimization, "Optimization and computation")

        parameters = QWidget(tabs)
        parameter_layout = QVBoxLayout(parameters)
        self.model = QComboBox(parameters)
        self.model.addItems(list(service.PRESETS))
        parameter_layout.addWidget(self.model)
        self.parameter_table = QTableWidget(parameters)
        self.parameter_table.setColumnCount(len(self.PARAMETER_COLUMNS))
        self.parameter_table.setHorizontalHeaderLabels(
            ["Parameter", "Mode", "Initial / fixed value", "Minimum", "Maximum", "Transform", "Expression"])
        self.parameter_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.parameter_table.horizontalHeader().setStretchLastSection(True)
        parameter_layout.addWidget(self.parameter_table)
        if single_model:
            self.model.setCurrentText(self._config.selected_model)
            self.model.setEnabled(False)
            self.selected_model.currentTextChanged.connect(self.model.setCurrentText)
        self.model.currentTextChanged.connect(self._switch_model)
        self._loaded_model = ""
        self._switch_model(self.model.currentText())
        tabs.addTab(parameters, "Parameter tables")

        geography = QWidget(tabs)
        geography_form = QFormLayout(geography)
        self.modifier_edits = {}
        self._strata_browse = None
        self._modifier_browses = {}
        self._static_clear_buttons = {}
        names = {
            "dispersal_strata": "Time strata",
            "dispersal_multipliers": "Dispersal multipliers",
            "distance_matrix": "Distance matrix",
            "environment_distance_matrix": "Environment distance",
            "extirpation_multipliers": "Extirpation multipliers",
            "area_sizes": "Area sizes",
        }
        for key, label in names.items():
            row = QWidget(geography)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            field = QLineEdit(self._config.modifier_paths.get(key, ""), row)
            browse = QPushButton("Browse...", row)
            browse.clicked.connect(lambda _checked=False, target=field: self._browse(target))
            row_layout.addWidget(field, 1)
            row_layout.addWidget(browse)
            if key == "dispersal_strata":
                self._strata_browse = browse
                edit = QPushButton("Edit periods...", row)
                edit.clicked.connect(self._edit_visual_strata)
                row_layout.addWidget(edit)
            else:
                self._modifier_browses[key] = browse
                edit = QPushButton("Edit...", row)
                edit.clicked.connect(lambda _checked=False, name=key, title=label:
                                     self._edit_visual_modifier(name, title))
                row_layout.addWidget(edit)
                clear = QPushButton("Clear", row)
                clear.clicked.connect(lambda _checked=False, name=key:
                                      self._clear_visual_modifier(name))
                row_layout.addWidget(clear)
                self._static_clear_buttons[key] = clear
            geography_form.addRow(label, row)
            self.modifier_edits[key] = field
        visual_row = QWidget(geography)
        visual_layout = QHBoxLayout(visual_row)
        visual_layout.setContentsMargins(0, 0, 0, 0)
        self.visual_status = QLabel(visual_row)
        visual_layout.addWidget(self.visual_status, 1)
        clear_visual = QPushButton("Clear visual periods", visual_row)
        clear_visual.clicked.connect(self._clear_visual_strata)
        visual_layout.addWidget(clear_visual)
        geography_form.addRow("Visual time strata", visual_row)
        self._update_visual_status()
        for key in self._modifier_browses:
            self._update_static_status(key)
        tabs.addTab(geography, "Geography")
        self.ranges_editor = BiogeoRSRangesEditor(
            self.area_names, self._config.range_constraints, self)
        tabs.addTab(self.ranges_editor, "Range constraints")
        self.effective_summary = QLabel(self)
        self.effective_summary.setWordWrap(True)
        layout.insertWidget(0, self.effective_summary)
        self.max_range.valueChanged.connect(self._refresh_effective_summary)
        self.include_null.toggled.connect(self._refresh_effective_summary)
        self.root_prior.currentTextChanged.connect(self._refresh_effective_summary)
        self._refresh_effective_summary()

    def _refresh_effective_summary(self, *_):
        self.effective_summary.setText('Maximum range size: %s | Null range: %s | Root prior: %s' % (
            self.max_range.value(), 'included' if self.include_null.isChecked() else 'excluded',
            self.root_prior.currentText()))

    def _update_static_status(self, key):
        active = key in self._visual_modifier_values
        field = self.modifier_edits[key]
        field.setReadOnly(active)
        field.setPlaceholderText("Edited in this analysis" if active else "")
        self._modifier_browses[key].setEnabled(not active)
        self._static_clear_buttons[key].setEnabled(active)

    def _clear_visual_modifier(self, key):
        self._visual_modifier_values.pop(key, None)
        self._update_static_status(key)

    def _edit_visual_modifier(self, key, label):
        editor = BiogeoRSModifierDialog(
            self.area_names, key, label, self._visual_modifier_values.get(key), self)
        if editor.exec_() != QDialog.Accepted:
            return
        if self.modifier_edits[key].text().strip():
            answer = QMessageBox.question(
                self, "Replace external modifier",
                "Replace the external %s file with these visual values?" % label,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self._visual_modifier_values[key] = editor.values()
        self._visual_modifier_areas = list(self.area_names)
        self.modifier_edits[key].clear()
        self._update_static_status(key)

    def _update_visual_status(self):
        count = len(self._visual_strata.get("periods", [])) if self._visual_strata else 0
        self.visual_status.setText("%d period(s) saved in this analysis" % count if count else "Not configured")
        self.modifier_edits["dispersal_strata"].setReadOnly(bool(count))
        self._strata_browse.setEnabled(not count)

    def _clear_visual_strata(self):
        self._visual_strata = {}
        self._update_visual_status()

    def _edit_visual_strata(self):
        editor = BiogeoRSGeographyDialog(self.area_names, self._visual_strata, self)
        if editor.exec_() != QDialog.Accepted:
            return
        if self.modifier_edits["dispersal_strata"].text().strip():
            answer = QMessageBox.question(
                self, "Replace external strata",
                "Replace the external time-strata file with these visual periods?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        self._visual_strata = editor.visual_strata()
        self.modifier_edits["dispersal_strata"].clear()
        self._update_visual_status()

    def _browse(self, field):
        path, _ = QFileDialog.getOpenFileName(self, "Select biogeo-rs modifier", field.text(),
                                               "TSV files (*.tsv);;All files (*)")
        if path:
            field.setText(path)

    def _save_table(self):
        if not self._loaded_model:
            return
        stream = StringIO()
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["biogeo-parameter-table-v1"])
        writer.writerow(self.PARAMETER_COLUMNS)
        for row in range(self.parameter_table.rowCount()):
            writer.writerow([
                self.parameter_table.item(row, column).text()
                if self.parameter_table.item(row, column) else ""
                for column in range(len(self.PARAMETER_COLUMNS))
            ])
        self._tables[self._loaded_model] = stream.getvalue()

    def _switch_model(self, model):
        self._save_table()
        self._loaded_model = model
        with StringIO(self._tables[model]) as stream:
            if stream.readline().strip() != "biogeo-parameter-table-v1":
                raise ValueError("Unknown engine parameter table.")
            rows = list(csv.DictReader(stream, delimiter="\t"))
        self.parameter_table.setRowCount(len(rows))
        for index, record in enumerate(rows):
            for column, key in enumerate(self.PARAMETER_COLUMNS):
                item = QTableWidgetItem(record.get(key, ""))
                if key == "name":
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.parameter_table.setItem(index, column, item)

    def _collect_config(self):
        self._save_table()
        config = deepcopy(self._config)
        if self.single_model:
            config.selected_model = self.selected_model.currentText()
        if self.tree_set:
            config.parallel_trees = self.parallel_trees.value()
        config.max_range_size = self.max_range.value()
        config.include_null_range = self.include_null.isChecked()
        config.root_prior = self.root_prior.currentText()
        config.root_age = self.root_age.text().strip()
        config.range_constraints = self.ranges_editor.constraints(config.max_range_size)
        config.comparison_criterion = self.criterion.currentText().lower()
        config.min_branch_length = float(self.min_branch.text())
        config.missing_branch_length_fill = self.missing_branch.text().strip()
        config.optimization_initial_step = float(self.initial_step.text())
        config.optimization_tolerance = float(self.tolerance.text())
        config.optimization_max_iterations = self.iterations.value()
        config.parameter_tables = dict(self._tables)
        config.modifier_paths = {key: field.text().strip() for key, field in self.modifier_edits.items()
                                 if field.text().strip()}
        config.visual_strata = deepcopy(self._visual_strata)
        config.visual_modifiers = ({
            "format": STATIC_FORMAT, "areas": list(self._visual_modifier_areas),
            "values": deepcopy(self._visual_modifier_values),
        } if self._visual_modifier_values else {})
        config.validate()
        return config
