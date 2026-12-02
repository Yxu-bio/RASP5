from itertools import combinations
from dataclasses import replace

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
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

from domain.models.sdec_config import SDECConfig
from gui.window_behavior import configure_resizable_window
from gui.icons import icon
from gui.presentation import button_style
from gui.widgets.time_strata_editor import TimeStrataEditor
from gui.widgets.node_range_editor import NodeRangeEditor


class CheckableAreaComboBox(QComboBox):
    def __init__(self, areas, parent=None):
        super().__init__(parent)
        self._areas = [str(area).strip() for area in list(areas or []) if str(area).strip()]
        self.setEditable(True)
        self.lineEdit().setReadOnly(True)
        self.lineEdit().setPlaceholderText("")
        for area in self._areas:
            self.addItem(area, area)
            item = self.model().item(self.count() - 1, 0)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
        self.view().pressed.connect(self._toggle_item)
        self._sync_text()

    def selected_areas(self):
        values = []
        for index in range(self.count()):
            item = self.model().item(index, 0)
            if item is not None and item.checkState() == Qt.Checked:
                values.append(str(self.itemData(index) or self.itemText(index)).strip())
        return values

    def set_selected_areas(self, areas):
        wanted = set(str(area).strip() for area in list(areas or []) if str(area).strip())
        for index in range(self.count()):
            area = str(self.itemData(index) or self.itemText(index)).strip()
            item = self.model().item(index, 0)
            if item is not None:
                item.setCheckState(Qt.Checked if area in wanted else Qt.Unchecked)
        self._sync_text()

    def _toggle_item(self, model_index):
        item = self.model().itemFromIndex(model_index)
        if item is None:
            return
        item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)
        self._sync_text()

    def _sync_text(self):
        self.lineEdit().setText("".join(self.selected_areas()))


class SDECConfigDialog(QDialog):
    def __init__(
        self,
        area_names,
        taxon_names=None,
        taxon_ranges=None,
        root_age="",
        config=None,
        parent=None,
        threads_label="Threads:",
        title="S-DEC",
        tree=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(str(title or "S-DEC"))
        self.resize(1120, 660)
        configure_resizable_window(self)

        self.threads_label_text = str(threads_label or "Threads:").strip() or "Threads:"
        self.area_names = [str(x).strip() for x in list(area_names or []) if str(x).strip()]
        self.taxon_names = [str(x).strip() for x in list(taxon_names or []) if str(x).strip()]
        self.taxon_ranges = set(str(x).strip() for x in list(taxon_ranges or []) if str(x).strip())
        self.root_age = str(root_age or "").strip()
        self.tree = tree
        if config is not None and list(getattr(config, "area_names", []) or []) == self.area_names:
            self._config = config
            if self.root_age and not str(getattr(self._config, "root_age", "") or "").strip():
                self._config.root_age = self.root_age
        else:
            self._config = SDECConfig.default_for_areas(self.area_names)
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
        self._validate_root_age_periods(config)
        return config

    def _build_ui(self):
        menu_bar = QMenuBar(self)
        operation_menu = menu_bar.addMenu("Settings")
        refresh_action = operation_menu.addAction("Refresh State Preview")
        save_action = operation_menu.addAction("Save Settings...")
        load_action = operation_menu.addAction("Load Settings...")
        save_action.setIcon(icon("Save"))
        load_action.setIcon(icon("FolderOpen"))
        refresh_action.triggered.connect(self._refresh_state_preview)
        save_action.triggered.connect(self._save_settings)
        load_action.triggered.connect(self._load_settings)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_constraints_tab(), "Constraints")
        self.node_editor = NodeRangeEditor(self.area_names, self.taxon_names, self.tree, self)
        self.tabs.addTab(self.node_editor, "Ancestral range constraints")
        basic = QWidget(self)
        basic_layout = QVBoxLayout(basic)
        self.basic_summary = QLabel()
        self.basic_summary.setWordWrap(True)
        basic_layout.addWidget(self.basic_summary)
        basic_layout.addStretch()
        self.tabs.insertTab(0, basic, 'Basic settings')
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabText(1, 'Geography and time')

        self.thread_spin = QSpinBox(self)
        self.thread_spin.setMinimum(1)
        self.thread_spin.setMaximum(256)

        self.reset_button = QPushButton("Reset", self)
        self.ok_button = QPushButton("Run %s" % self.windowTitle(), self)
        self.ok_button.setDefault(True)
        self.cancel_button = QPushButton("Cancel", self)
        button_style(self.reset_button, "RotateCcw")
        button_style(self.ok_button, "Play", primary=True)
        button_style(self.cancel_button, "X")
        self.reset_button.clicked.connect(self._reset_config)
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(self.reset_button)
        bottom.addWidget(self.ok_button)
        bottom.addWidget(self.cancel_button)

        layout = QVBoxLayout(self)
        layout.setMenuBar(menu_bar)
        layout.setContentsMargins(6, 6, 6, 6)
        common = QHBoxLayout()
        common.addWidget(QLabel("Maximum areas:", self))
        common.addWidget(self.max_areas_spin)
        common.addSpacing(12)
        common.addWidget(QLabel("Root age:", self))
        common.addWidget(self.root_age_edit)
        common.addStretch(1)
        common.addSpacing(12)
        common.addWidget(QLabel("Parallel workers:", self))
        common.addWidget(self.thread_spin)
        layout.addLayout(common)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(bottom)

    def _build_constraints_tab(self):
        self.max_areas_spin = QSpinBox(self)
        self.max_areas_spin.setRange(1, max(1, len(self.area_names)))
        self.max_areas_spin.valueChanged.connect(self._refresh_state_preview)
        self.root_age_edit = QLineEdit(self)
        self.root_age_edit.setMaximumWidth(100)
        self.constraint_pages = QTabWidget(self)
        self.state_preview_table = QTableWidget(self)
        self.state_preview_table.setColumnCount(1)
        self.state_preview_table.setHorizontalHeaderLabels(["State"])
        self.state_preview_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.state_preview_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.time_editor = TimeStrataEditor(
            self.area_names, (("dispersal_multipliers", "Dispersal multipliers"),),
            self._import_period_file, self._export_period_file, self, exclude_widget=CheckableAreaComboBox)
        self.constraint_pages.addTab(self.state_preview_table, "State Preview")
        self.constraint_pages.addTab(self.time_editor, "Time Intervals")
        self.constraint_pages.setCurrentWidget(self.time_editor)
        return self.constraint_pages

    def _load_config(self, config):
        self._building = True
        self.thread_spin.setValue(max(1, int(config.threads)))
        self.max_areas_spin.setValue(max(1, min(int(config.max_areas), self.max_areas_spin.maximum())))
        self._refresh_state_preview()
        self.root_age_edit.setText(str(config.root_age or ""))
        self.time_editor.load(config.period_times, config.dispersal_matrices,
                              include=config.period_include_area_bits, exclude=config.period_exclude_area_bits)
        self.node_editor.load(config.mrca_constraints)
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
        self.basic_summary.setText('Model: DEC | Engine: Lagrange-NG\n'
            'Maximum areas: %s | Root age for branch scaling: %s\n'
            'Optimization: %s | %s rates\nTime boundaries: %s\nAncestral constraints: %s\n'
            'Range restrictions: %s excluded states\nRoot weights: engine-controlled (not overridden)' % (
                config.max_areas, config.root_age or 'Original tree scale',
                config.opt_method, 'fixed' if config.use_fixed_rates else 'estimated',
                ', '.join(str(value) for value in config.period_times), len(config.mrca_constraints), len(config.exclude_ranges)))

    def _reset_config(self):
        config = SDECConfig.default_for_areas(self.area_names)
        config.root_age = self.root_age
        self._apply_root_age_default_period(config)
        self._config = config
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
            config.period_times = [0.0, root_age]

    def _refresh_ranges_from_matrix(self):
        self._refresh_state_preview()

    def _refresh_state_preview(self):
        if not hasattr(self, "state_preview_table"):
            return
        states = self._lagrange_state_preview()
        self.state_preview_table.setRowCount(len(states))

        for idx, state in enumerate(states):
            self.state_preview_table.setItem(idx, 0, QTableWidgetItem(state))

    def _lagrange_state_preview(self):
        max_size = min(max(1, int(self.max_areas_spin.value() or 1)), len(self.area_names))
        states = ["/"]
        for size in range(1, max_size + 1):
            for combo in combinations(self.area_names, size):
                states.append("".join(combo))
        return states

    def _collect_range_matrix(self):
        return SDECConfig.default_for_areas(self.area_names).range_matrix

    def _collect_range_config(self):
        return SDECConfig(
            area_names=list(self.area_names),
            range_matrix=self._collect_range_matrix(),
            include_ranges=[],
            exclude_ranges=[],
            use_include_list=False,
            max_areas=self.max_areas_spin.value(),
            threads=self.thread_spin.value(),
        )

    def _import_period_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import time periods", "", "Text files (*.txt);;All files (*)")
        if not path:
            return
        try:
            matrices, times = self._read_period_file(path)
            editor = self.time_editor
            include, exclude = editor.rules()
            if times != editor.times():
                if (any(include + exclude) and QMessageBox.question(
                        self, "Replace Time Boundaries",
                        "Different boundaries clear the area rules. Continue?") != QMessageBox.Yes):
                    return
                include, exclude = [], []
            editor.load(times, matrices, include=include, exclude=exclude)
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
            rows.append([float(x) for x in stripped.replace(",", " ").split()])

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
            matrices = [SDECConfig._default_dispersal_matrix(n)]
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
        include, exclude = self.time_editor.rules()
        return replace(self._config,
            area_names=list(self.area_names),
            range_matrix=range_config.range_matrix,
            include_ranges=range_config.include_ranges,
            exclude_ranges=range_config.exclude_ranges,
            use_include_list=range_config.use_include_list,
            max_areas=range_config.max_areas,
            threads=self.thread_spin.value(),
            root_age=self.root_age_edit.text().strip(),
            period_times=self.time_editor.times(),
            dispersal_matrices=self.time_editor.values(),
            period_include_area_bits=include,
            period_exclude_area_bits=exclude,
            mrca_constraints=self.node_editor.constraints(),
        )

    def _validate_root_age_periods(self, config):
        try:
            root_age = float(str(config.root_age or "").strip())
        except Exception:
            return
        if root_age <= 0:
            return
        count = sum(1 for value in list(config.period_times or [])[1:] if float(value) >= root_age)
        if count > 1:
            raise ValueError("The timeperiods has to have just only one oldest time that is older than the root age of the tree.")

    def _save_settings(self):
        method_label = str(self.windowTitle() or "S-DEC")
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
        method_label = str(self.windowTitle() or "S-DEC")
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
            try:
                config = SDECConfig.from_preset_json_text(
                    text,
                    area_names=self.area_names,
                    base_config=base_config,
                )
            except ValueError as exc:
                if not str(text or "").lstrip().startswith("{"):
                    config = SDECConfig.from_legacy_config_text(
                        text,
                        area_names=self.area_names,
                        base_config=base_config,
                    )
                    config.validate()
                else:
                    raise exc
            self._config = config
            self._load_config(config)
        except Exception as exc:
            QMessageBox.warning(self, "Load failed", str(exc))

    def _format_number(self, value):
        try:
            number = float(value)
        except Exception:
            return str(value)
        if number.is_integer():
            return str(int(number))
        return ("%g" % number)
