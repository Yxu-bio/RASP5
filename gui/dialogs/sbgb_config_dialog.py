from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QCheckBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from domain.models.sbgb_config import (
    SBGBConfig,
    SBGB_MODEL_DISPLAY,
    SBGB_NULL_RANGE_MODE_DISPLAY,
    normalize_sbgb_model_name,
    normalize_sbgb_null_range_mode,
)
from gui.window_behavior import configure_resizable_window
from gui.icons import icon
from gui.presentation import button_style
from gui.widgets.time_strata_editor import TimeStrataEditor
from gui.widgets.node_range_editor import NodeRangeEditor


class SBGBConfigDialog(QDialog):
    def __init__(
        self,
        area_names,
        taxon_ranges=None,
        root_age="",
        config=None,
        cores_label="Threads",
        show_cores_control=True,
        show_model_selector=True,
        show_test_j_models=False,
        parent=None,
        title="BioGeoBEARS",
        tree=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(str(title or "BioGeoBEARS"))
        self.resize(760, 520)
        configure_resizable_window(self)

        self.area_names = [str(x).strip() for x in list(area_names or []) if str(x).strip()]
        self.taxon_ranges = [str(x).strip() for x in list(taxon_ranges or []) if str(x).strip()]
        self.root_age = str(root_age or "").strip()
        self.tree = tree
        self.cores_label_text = str(cores_label or "Threads").strip() or "Threads"
        self.show_cores_control = bool(show_cores_control)
        self.show_model_selector = bool(show_model_selector)
        self.show_test_j_models = bool(show_test_j_models)

        if config is not None and list(getattr(config, "area_names", []) or []) == self.area_names:
            self._config = config
            self._config.taxon_ranges = list(self.taxon_ranges)
            if self.root_age and not str(getattr(self._config, "root_age", "") or "").strip():
                self._config.root_age = self.root_age
        else:
            self._config = SBGBConfig.default_for_areas(self.area_names, self.taxon_ranges)
            self._config.root_age = self.root_age

        self._apply_root_age_default_period(self._config)

        self._building = False
        self._build_ui()
        self._load_config(self._config)
        self.tabs.currentChanged.connect(self._refresh_basic_summary)
        self.root_age_edit.textChanged.connect(self._refresh_basic_summary)
        self.max_areas_spin.valueChanged.connect(self._refresh_basic_summary)

    def config(self):
        return self._config

    def accept(self):
        try:
            self._config = self.validated_config()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid configuration", str(exc))
            return
        super().accept()

    def validated_config(self):
        config = self._collect_config()
        config.validate()
        if config.has_time_stratified():
            age = self.root_age_edit.text().strip() or self.root_age
            if age:
                height = float(age)
                if self.tree is not None and self.root_age_edit.isReadOnly():
                    height = self.tree.get_farthest_leaf()[1]
                config.require_time_coverage(config.period_times, height)
        return config

    def _build_ui(self):
        menu_bar = QMenuBar(self)
        operation_menu = menu_bar.addMenu("Operation")
        refresh_action = operation_menu.addAction("Refresh Range List")
        save_action = operation_menu.addAction("Save Setting")
        load_action = operation_menu.addAction("Load Setting")
        save_action.setIcon(icon("Save"))
        load_action.setIcon(icon("FolderOpen"))
        refresh_action.triggered.connect(self._refresh_ranges_from_matrix)
        save_action.triggered.connect(self._save_settings)
        load_action.triggered.connect(self._load_settings)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_range_tab(), "Range constraints")
        self.tabs.addTab(self._build_time_tab(), "Geography and time")
        self.node_editor = None
        if self.tree is not None:
            self.node_editor = NodeRangeEditor(self.area_names, [], self.tree, self)
            self.tabs.addTab(self.node_editor, "Ancestral range constraints")
        basic = QWidget(self)
        basic_layout = QVBoxLayout(basic)
        self.basic_summary = QLabel()
        self.basic_summary.setWordWrap(True)
        basic_layout.addWidget(self.basic_summary)
        basic_layout.addStretch()
        self.tabs.insertTab(0, basic, 'Basic settings')
        self.tabs.setCurrentIndex(0)

        self.model_combo = QComboBox(self)
        for model in ["DEC", "DECJ", "DIVALIKE", "DIVALIKEJ", "BAYAREALIKE", "BAYAREALIKEJ"]:
            self.model_combo.addItem(SBGB_MODEL_DISPLAY[model], model)
        self.model_combo.setVisible(self.show_model_selector)

        self.test_j_models_check = QCheckBox("Test +J models", self)
        self.test_j_models_check.setChecked(True)
        self.test_j_models_check.setVisible(self.show_test_j_models)

        self.null_range_combo = QComboBox(self)
        for mode in ["include", "exclude"]:
            self.null_range_combo.addItem(SBGB_NULL_RANGE_MODE_DISPLAY[mode], mode)

        self.cores_spin = QSpinBox(self)
        self.cores_spin.setMinimum(1)
        self.cores_spin.setMaximum(256)
        self.cores_label = QLabel("Parallel workers:", self)
        self.cores_label.setVisible(self.show_cores_control)
        self.cores_spin.setVisible(self.show_cores_control)

        self.reset_button = QPushButton("Reset", self)
        self.ok_button = QPushButton("Compare Models" if self.show_test_j_models else
                                     "Run %s" % self.windowTitle(), self)
        self.ok_button.setDefault(True)
        self.cancel_button = QPushButton("Cancel", self)
        button_style(self.reset_button, "RotateCcw")
        button_style(self.ok_button, "Play", primary=True)
        button_style(self.cancel_button, "X")
        self.reset_button.clicked.connect(self._reset_config)
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)

        model_row = QHBoxLayout()
        model_label = QLabel("Model:", self)
        model_label.setVisible(self.show_model_selector)
        model_row.addWidget(model_label)
        model_row.addWidget(self.model_combo)
        model_row.addWidget(self.test_j_models_check)
        model_row.addSpacing(16)
        model_row.addWidget(QLabel("Null range:", self))
        model_row.addWidget(self.null_range_combo)
        model_row.addStretch(1)
        basic_layout.insertLayout(0, model_row)
        common = QHBoxLayout()
        common.addWidget(QLabel("Maximum areas:", self))
        common.addWidget(self.max_areas_spin)
        common.addSpacing(12)
        common.addWidget(QLabel("Root age:" if self.windowTitle() != "BioGeoBEARS" else "Root age (reference):", self))
        common.addWidget(self.root_age_edit)
        common.addStretch(1)
        common.addWidget(self.cores_label)
        common.addWidget(self.cores_spin)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(self.reset_button)
        bottom.addWidget(self.ok_button)
        bottom.addWidget(self.cancel_button)

        layout = QVBoxLayout(self)
        layout.setMenuBar(menu_bar)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addLayout(common)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(bottom)

    def _build_range_tab(self):
        page = QWidget(self)
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        self.range_table = QTableWidget(page)
        self.range_table.setRowCount(len(self.area_names))
        self.range_table.setColumnCount(len(self.area_names))
        self.range_table.setHorizontalHeaderLabels(self.area_names)
        self.range_table.setVerticalHeaderLabels(self.area_names)
        self.range_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.range_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.range_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.range_table.itemChanged.connect(self._on_range_matrix_changed)

        right = QWidget(page)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)

        header = QHBoxLayout()
        self.to_exclude_button = QPushButton("Exclude selected", right)
        self.to_include_button = QPushButton("Allow selected", right)
        self.use_pair_rules_button = QPushButton("Use pair rule", right)
        self.use_pair_rules_button.clicked.connect(self._remove_range_override)
        header.addWidget(self.to_exclude_button)
        header.addWidget(self.to_include_button)
        header.addWidget(self.use_pair_rules_button)

        lists = QHBoxLayout()
        self.include_list, self.exclude_list = QListWidget(right), QListWidget(right)
        self.allowed_heading, self.excluded_heading = QLabel("Allowed"), QLabel("Excluded")
        for label, view in ((self.allowed_heading, self.include_list), (self.excluded_heading, self.exclude_list)):
            column = QVBoxLayout()
            column.addWidget(label)
            column.addWidget(view)
            lists.addLayout(column, 1)

        controls = QHBoxLayout()
        self.max_areas_spin = QSpinBox(right)
        min_areas = max([1] + [len(x) for x in self.taxon_ranges])
        self.max_areas_spin.setMinimum(min_areas)
        self.max_areas_spin.setMaximum(max(min_areas, len(self.area_names)))
        self.max_areas_spin.valueChanged.connect(self._refresh_ranges_from_matrix)
        controls.addStretch(1)

        self.to_exclude_button.clicked.connect(self._move_selected_to_exclude)
        self.to_include_button.clicked.connect(self._move_selected_to_include)

        right_layout.addLayout(header)
        right_layout.addLayout(lists, 1)
        right_layout.addLayout(controls)

        rules = QVBoxLayout()
        rules.addWidget(QLabel("Area pairs allowed in the same range"))
        rules.addWidget(self.range_table, 1)
        layout.addLayout(rules, 2)
        layout.addWidget(right, 3)
        return page

    def _build_time_tab(self):
        self.root_age_edit = QLineEdit(self)
        self.root_age_edit.setMaximumWidth(100)
        if self.windowTitle() == "BioGeoBEARS":
            self.root_age_edit.setReadOnly(True)
            self.root_age_edit.setToolTip("Single-tree BioGeoBEARS uses the tree's original branch lengths.")
        kinds = (
            ("dispersal_multipliers", "Dispersal multipliers"), ("areas_allowed", "Areas allowed"),
            ("areas_adjacency", "Areas adjacency"), ("distances", "Distances"),
        )
        self.time_editor = TimeStrataEditor(self.area_names, kinds, self._import_period_file,
                                           self._export_period_file, self)
        return self.time_editor

    def _load_config(self, config):
        self._building = True
        self.cores_spin.setValue(1 if not self.show_cores_control else max(1, int(config.cores)))
        self.test_j_models_check.setChecked(bool(getattr(config, "test_j_models", True)))
        model_name = normalize_sbgb_model_name(config.model_name)
        model_index = self.model_combo.findData(model_name)
        if model_index >= 0:
            self.model_combo.setCurrentIndex(model_index)
        null_mode = normalize_sbgb_null_range_mode(
            getattr(config, "null_range_mode", ""),
            getattr(config, "include_null_range", True),
        )
        null_index = self.null_range_combo.findData(null_mode)
        if null_index >= 0:
            self.null_range_combo.setCurrentIndex(null_index)
        self.max_areas_spin.setValue(max(self.max_areas_spin.minimum(), min(int(config.max_areas), self.max_areas_spin.maximum())))
        self._load_range_matrix(config.range_matrix)
        automatic_include, automatic_exclude = config.build_range_lists()
        if config.manual_range_overrides is None:
            self._range_overrides = dict.fromkeys(set(config.include_ranges) & set(automatic_exclude), True)
            self._range_overrides.update(dict.fromkeys(set(config.exclude_ranges) & set(automatic_include), False))
        else:
            self._range_overrides = dict(config.manual_range_overrides)
        self._populate_list(self.include_list, config.include_ranges)
        self._populate_list(self.exclude_list, config.exclude_ranges)
        self._annotate_ranges()
        self.root_age_edit.setText(self.root_age if self.root_age_edit.isReadOnly() else str(config.root_age or ""))
        self.time_editor.load(config.period_times, config.period_matrices, kind=config.time_matrix_kind,
                              drafts=config.period_matrix_drafts)
        if self.node_editor is not None:
            self.node_editor.load(config.node_constraints)
        self._building = False
        self._refresh_basic_summary()

    def _refresh_basic_summary(self, *_):
        if self._building:
            return
        try:
            config = self._collect_config()
        except (ValueError, TypeError) as exc:
            self.basic_summary.setText('Incomplete settings: %s' % exc)
            return
        age = (self.root_age + " (original branch lengths)" if self.root_age else "Original tree scale"
               ) if self.root_age_edit.isReadOnly() else config.root_age or "Original tree scale"
        self.basic_summary.setText('Engine: BioGeoBEARS (R)\nMaximum areas: %s\nRoot age: %s\n'
            'Time boundaries: %s\nAncestral constraints: %s\n'
            'Range restrictions: %s excluded states\nRoot weights: engine-controlled (not overridden)' % (
                config.max_areas, age,
                ', '.join(str(value) for value in config.period_times),
                len(config.node_constraints), len(config.exclude_ranges)))

    def _reset_config(self):
        config = SBGBConfig.default_for_areas(self.area_names, self.taxon_ranges)
        config.root_age = self.root_age
        self._apply_root_age_default_period(config)
        self._load_config(config)

    def _apply_root_age_default_period(self, config):
        if not self.root_age:
            return
        try:
            root_age = float(self.root_age)
        except Exception:
            return
        if root_age <= 0:
            return
        times = list(getattr(config, "period_times", []) or [])
        if len(times) <= 1:
            # BioGeoBEARS requires the last boundary strictly beyond the root.
            config.period_times = [0.0, root_age * (1 + 1e-5)]

    def _load_range_matrix(self, matrix):
        self.range_table.blockSignals(True)
        for row in range(len(self.area_names)):
            for col in range(len(self.area_names)):
                item = QTableWidgetItem("")
                if row < col:
                    checked = False
                    if row < len(matrix or []) and col < len(matrix[row] or []):
                        checked = bool(matrix[row][col])
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                    item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
                else:
                    item.setFlags(Qt.NoItemFlags)
                    item.setBackground(QColor("#d8d8d8"))
                self.range_table.setItem(row, col, item)
        self.range_table.blockSignals(False)

    def _on_range_matrix_changed(self, _item):
        if not self._building:
            self._refresh_ranges_from_matrix()

    def _refresh_ranges_from_matrix(self):
        if self._building:
            return
        config = self._collect_range_config()
        include_ranges, exclude_ranges = config.build_range_lists()
        previous = set(config.include_ranges)
        allowed = set(include_ranges)
        for name in include_ranges + exclude_ranges:
            if name in self.taxon_ranges:
                allowed.add(name)
            elif name in self._range_overrides:
                (allowed.add if self._range_overrides[name] else allowed.discard)(name)
        candidates = sorted(set(include_ranges) | set(exclude_ranges))
        include_ranges = [name for name in candidates if name in allowed]
        exclude_ranges = [name for name in candidates if name not in allowed]
        self._populate_list(self.include_list, include_ranges)
        self._populate_list(self.exclude_list, exclude_ranges)
        self._annotate_ranges(previous ^ allowed)

    def _move_selected_to_exclude(self):
        item = self.include_list.currentItem()
        if item is None:
            return
        if item.text() in self.taxon_ranges:
            QMessageBox.warning(self, "Observed Range", "%s is observed at the tips and cannot be excluded." % item.text())
            return
        self._range_overrides[item.text()] = False
        self._refresh_ranges_from_matrix()

    def _move_selected_to_include(self):
        item = self.exclude_list.currentItem()
        if item is not None:
            self._range_overrides[item.text()] = True
            self._refresh_ranges_from_matrix()

    def _remove_range_override(self):
        for view in (self.include_list, self.exclude_list):
            for item in view.selectedItems():
                self._range_overrides.pop(item.text(), None)
        self._refresh_ranges_from_matrix()

    def _annotate_ranges(self, changed=()):
        self.allowed_heading.setText("Allowed (%d)" % self.include_list.count())
        self.excluded_heading.setText("Excluded (%d)" % self.exclude_list.count())
        matrix = self._collect_range_matrix()
        forbidden_pairs = [(a, b) for i, a in enumerate(self.area_names)
                           for j, b in enumerate(self.area_names) if i < j and not matrix[i][j]]
        for view in (self.include_list, self.exclude_list):
            for index in range(view.count()):
                item = view.item(index)
                name = item.text()
                pairs = [a + "+" + b for a, b in forbidden_pairs if a in name and b in name]
                if name in self.taxon_ranges:
                    reason = "Observed at tips; preserved"
                elif name in self._range_overrides:
                    reason = "Manually allowed" if self._range_overrides[name] else "Manually excluded"
                else:
                    reason = "Allowed by pair rules" if not pairs else "Excluded by pair rules"
                item.setToolTip(reason + (": " + ", ".join(pairs) if pairs else ""))
                if name in changed:
                    item.setBackground(QColor("#e3f0f1"))

    def _collect_range_matrix(self):
        matrix = []
        for row in range(len(self.area_names)):
            matrix_row = []
            for col in range(len(self.area_names)):
                item = self.range_table.item(row, col)
                matrix_row.append(bool(item and item.checkState() == Qt.Checked))
            matrix.append(matrix_row)
        return matrix

    def _collect_range_config(self):
        return SBGBConfig(
            area_names=list(self.area_names),
            range_matrix=self._collect_range_matrix(),
            include_ranges=self._list_values(self.include_list),
            exclude_ranges=self._list_values(self.exclude_list),
            taxon_ranges=list(self.taxon_ranges),
            max_areas=self.max_areas_spin.value(),
            min_max_areas=self.max_areas_spin.minimum(),
            cores=self._selected_cores(),
            model_name=self.model_combo.currentData() or "DEC",
            test_j_models=self.test_j_models_check.isChecked(),
            include_null_range=(self.null_range_combo.currentData() or "include") == "include",
            null_range_mode=self.null_range_combo.currentData() or "include",
        )

    def _import_period_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import time periods", "", "Text files (*.txt);;All files (*)")
        if not path:
            return
        try:
            matrices, times = self._read_period_file(path)
            editor = self.time_editor
            drafts = editor.drafts()
            if times != editor.times() and drafts:
                if QMessageBox.question(self, "Replace Time Boundaries",
                                        "Different boundaries clear the other matrix drafts. Continue?") != QMessageBox.Yes:
                    return
                drafts = {}
            editor.load(times, matrices, kind=editor.kind.currentData(), drafts=drafts)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Import failed", str(exc))

    def _export_period_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export time periods", "", "Text files (*.txt);;All files (*)")
        if not path:
            return
        try:
            text = self._format_period_file(self.time_editor.values(), self.time_editor.times())
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def _read_period_file(self, path):
        text = open(path, "r", encoding="utf-8-sig", errors="ignore").read()
        body, marker, tail = text.partition("#periods=")
        times = []
        if marker:
            times = [float(x) for x in tail.replace(",", " ").split() if x.strip()]
            if times and times[0] != 0.0:
                times.insert(0, 0.0)
        else:
            times = [0.0]

        rows = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            parts = stripped.replace(",", " ").split()
            if len(parts) == len(self.area_names) and all(part in self.area_names for part in parts):
                continue
            rows.append([float(x) for x in parts])

        n = len(self.area_names)
        if n <= 0 or len(rows) % n != 0:
            raise ValueError("The matrix row count does not match the number of areas.")
        matrices = []
        for start in range(0, len(rows), n):
            matrix = rows[start:start + n]
            if any(len(row) != n for row in matrix):
                raise ValueError("The matrix column count does not match the number of areas.")
            matrices.append(matrix)

        if not matrices:
            matrices = [SBGBConfig._default_matrix(n)]
        if len(matrices) != max(1, len(times) - 1):
            raise ValueError("The file must specify one matrix per time interval.")
        return matrices, times

    def _format_period_file(self, matrices, times):
        blocks = []
        for matrix in matrices:
            for row in matrix:
                blocks.append(" ".join(self._format_number(value) for value in row))
            blocks.append("")
            blocks.append("")
        exported_times = list(times[1:] if times and times[0] == 0.0 else times)
        blocks.append("#periods=" + " ".join(self._format_number(x) for x in exported_times) + " ")
        return "\n".join(blocks).rstrip() + "\n"

    def _collect_config(self):
        range_config = self._collect_range_config()
        return SBGBConfig(
            area_names=list(self.area_names),
            range_matrix=range_config.range_matrix,
            include_ranges=range_config.include_ranges,
            exclude_ranges=range_config.exclude_ranges,
            manual_range_overrides=dict(self._range_overrides),
            taxon_ranges=list(self.taxon_ranges),
            max_areas=range_config.max_areas,
            min_max_areas=self.max_areas_spin.minimum(),
            cores=self._selected_cores(),
            model_name=self.model_combo.currentData() or "DEC",
            test_j_models=self.test_j_models_check.isChecked(),
            include_null_range=(self.null_range_combo.currentData() or "include") == "include",
            null_range_mode=self.null_range_combo.currentData() or "include",
            root_age=self._config.root_age if self.root_age_edit.isReadOnly() else self.root_age_edit.text().strip(),
            period_times=self.time_editor.times(),
            time_matrix_kind=self.time_editor.kind.currentData(),
            period_matrices=self.time_editor.values(),
            period_matrix_drafts=self.time_editor.drafts(),
            node_constraints=(self.node_editor.constraints() if self.node_editor is not None
                              else list(self._config.node_constraints)),
        )

    def _selected_cores(self):
        if not self.show_cores_control:
            return 1
        return self.cores_spin.value()

    def _save_settings(self):
        method_label = str(self.windowTitle() or "BioGeoBEARS")
        path, _selected = QFileDialog.getSaveFileName(
            self,
            "Save %s Setting" % method_label,
            "",
            "JSON files (*.json);;Text files (*.txt);;All files (*)",
        )
        if not path:
            return
        if "." not in path.replace("\\", "/").split("/")[-1]:
            path += ".json"
        try:
            config = self._collect_config()
            config.validate()
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(config.to_preset_json_text())
        except Exception as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def _load_settings(self):
        method_label = str(self.windowTitle() or "BioGeoBEARS")
        path, _selected = QFileDialog.getOpenFileName(
            self,
            "Load %s Setting" % method_label,
            "",
            "JSON files (*.json);;Text files (*.txt);;All files (*)",
        )
        if not path:
            return
        try:
            text = open(path, "r", encoding="utf-8", errors="ignore").read()
            base_config = self._collect_config()
            if not str(text or "").lstrip().startswith("{"):
                raise ValueError("Only JSON BioGeoBEARS setting files are supported by this version.")
            config = SBGBConfig.from_preset_json_text(
                text,
                area_names=self.area_names,
                taxon_ranges=list(self.taxon_ranges),
                base_config=base_config,
            )
            if not self.show_cores_control:
                config.cores = 1
            self._config = config
            self._load_config(config)
        except Exception as exc:
            QMessageBox.warning(self, "Load failed", str(exc))

    def _populate_list(self, widget, values):
        widget.clear()
        for value in list(values or []):
            text = str(value).strip()
            if text:
                widget.addItem(text)
        widget.sortItems()

    def _list_values(self, widget):
        return [
            widget.item(i).text().strip()
            for i in range(widget.count())
            if widget.item(i).text().strip()
        ]

    def _format_number(self, value):
        try:
            number = float(value)
        except Exception:
            return str(value)
        if number.is_integer():
            return str(int(number))
        return "%g" % number
