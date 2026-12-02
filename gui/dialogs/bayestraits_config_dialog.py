from dataclasses import replace

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from infrastructure.bayestraits.bayestraits_runner import BayesTraitsRunner
from domain.models.bayestraits_config import (
    BAYESTRAITS_ANALYSIS_METHODS,
    BAYESTRAITS_CONTINUOUS_TRANSFORMS,
    BAYESTRAITS_HYPER_PRIOR_ALL,
    BAYESTRAITS_MODELS,
    BAYESTRAITS_RESTRICT_ALL,
    BAYESTRAITS_REVJUMP_HP,
    BAYESTRAITS_STONES,
    BayesTraitsConfig,
    normalize_bayestraits_analysis_method,
    normalize_bayestraits_continuous_transform,
    normalize_bayestraits_model,
)
from gui.window_behavior import configure_resizable_window


class BayesTraitsConfigDialog(QDialog):
    result_goal_changed = pyqtSignal()

    def __init__(self, trait_columns, node_records, config=None, tree_set_available=False, parent=None, runner=None):
        super().__init__(parent)
        self.setWindowTitle("S-BayesTraits" if tree_set_available else "BayesTraits")
        self.resize(900, 620)
        self.setMinimumSize(760, 520)
        configure_resizable_window(self)

        self.trait_columns = [str(x).strip() for x in list(trait_columns or []) if str(x).strip()]
        self.node_records = list(node_records or [])
        self.tree_set_available = bool(tree_set_available)
        self.runner = runner if runner is not None else BayesTraitsRunner()
        node_ids = [str(record.get("display_node_id", "")).strip() for record in self.node_records]
        node_ids = [node_id for node_id in node_ids if node_id]
        if config is not None and list(getattr(config, "trait_columns", []) or []) == self.trait_columns:
            self._config = config
        else:
            self._config = BayesTraitsConfig.default_for_columns(self.trait_columns, node_ids=node_ids)

        self._build_ui()
        self._load_config(self._config)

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
        if config.rate_sampler == "mixed_binary" and not self.runner.mixed_sampler_installed():
            raise ValueError("The selected mixed-scale sampler is not installed. Install the optional binary "
                             "beside BayesTraits, or explicitly select BayesTraits standard.")
        config.validate()
        return config

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        left = QWidget(self)
        self.left_panel = left
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 4, 0)
        self.node_group = self._build_node_group()
        left_layout.addWidget(self.node_group, 1)

        right = QWidget(self)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)

        right_content = QWidget(right)
        right_content_layout = QVBoxLayout(right_content)
        right_content_layout.setContentsMargins(0, 0, 0, 0)
        self.model_group = self._build_model_group()
        self.runtime_group = self._build_mcmc_ml_group()
        self.prior_group = self._build_prior_group()
        self.advanced_group = self._build_advanced_group()
        right_content_layout.addWidget(self.model_group)
        self.result_summary = QLabel(right_content)
        self.result_summary.setWordWrap(True)
        self.result_summary.setTextFormat(Qt.PlainText)
        summary_font = self.result_summary.font()
        summary_font.setBold(True)
        self.result_summary.setFont(summary_font)
        right_content_layout.addWidget(self.result_summary)
        self.result_note = QLabel(right_content)
        self.result_note.setWordWrap(True)
        self.result_note.setTextFormat(Qt.PlainText)
        right_content_layout.addWidget(self.result_note)
        right_content_layout.addWidget(self.runtime_group)
        right_content_layout.addWidget(self.prior_group)
        right_content_layout.addWidget(self.advanced_group)
        right_content_layout.addStretch(1)

        right_scroll = QScrollArea(right)
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QScrollArea.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        right_scroll.setWidget(right_content)
        right_layout.addWidget(right_scroll, 1)

        buttons = QHBoxLayout()
        self.save_setting_button = QPushButton("Save Setting", self)
        self.load_setting_button = QPushButton("Load Setting", self)
        self.reset_button = QPushButton("Reset", self)
        self.ok_button = QPushButton("OK", self)
        self.cancel_button = QPushButton("Cancel", self)
        self.save_setting_button.clicked.connect(self._save_settings)
        self.load_setting_button.clicked.connect(self._load_settings)
        self.reset_button.clicked.connect(self._reset_config)
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.save_setting_button)
        buttons.addWidget(self.load_setting_button)
        buttons.addStretch(1)
        buttons.addWidget(self.reset_button)
        buttons.addWidget(self.ok_button)
        buttons.addWidget(self.cancel_button)
        right_layout.addLayout(buttons)

        layout.addWidget(left, 2)
        layout.addWidget(right, 3)
        for form in right_content.findChildren(QFormLayout):
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        for combo in right_content.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(16)

    def _build_node_group(self):
        group = QGroupBox("Node reconstruction / fossilisation", self)
        layout = QVBoxLayout(group)
        self.node_table = QTableWidget(group)
        self.node_table.setColumnCount(5)
        self.node_table.setHorizontalHeaderLabels(["Node", "Terminals", "Support", "Select", "Fossil"])
        self.node_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.node_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.node_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.node_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.node_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.node_table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.node_table.verticalHeader().setDefaultSectionSize(22)
        self.node_table.setMinimumHeight(280)
        self.node_table.setRowCount(len(self.node_records))
        for row, record in enumerate(self.node_records):
            node_id = str(record.get("display_node_id", ""))
            terminal_span = str(record.get("terminal_span", ""))
            support = float(record.get("support", 100.0) or 100.0)
            node_item = QTableWidgetItem(node_id)
            terminals_item = QTableWidgetItem(terminal_span)
            support_item = QTableWidgetItem("%.2f" % support)
            select_item = QTableWidgetItem("")
            select_item.setFlags(select_item.flags() | Qt.ItemIsUserCheckable)
            select_item.setCheckState(Qt.Checked)
            fossil_item = QTableWidgetItem("")
            for item in [node_item, terminals_item, support_item]:
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.node_table.setItem(row, 0, node_item)
            self.node_table.setItem(row, 1, terminals_item)
            self.node_table.setItem(row, 2, support_item)
            self.node_table.setItem(row, 3, select_item)
            self.node_table.setItem(row, 4, fossil_item)

        layout.addWidget(self.node_table, 1)
        return group

    def _build_model_group(self):
        group = QGroupBox("Model", self)
        layout = QVBoxLayout(group)
        form = QFormLayout()
        self.model_form = form
        self.model_combo = QComboBox(group)
        for key, spec in BAYESTRAITS_MODELS.items():
            self.model_combo.addItem(str(spec["label"]), key)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        self.analysis_combo = QComboBox(group)
        self.analysis_combo.addItem(BAYESTRAITS_ANALYSIS_METHODS["ML"], "ML")
        self.analysis_combo.addItem(BAYESTRAITS_ANALYSIS_METHODS["MCMC"], "MCMC")
        self.analysis_combo.currentIndexChanged.connect(self._update_controls)
        self.output_mode_combo = QComboBox(group)
        self.output_mode_combo.currentIndexChanged.connect(self._update_controls)
        self.trait_column_combo = QComboBox(group)
        for column in self.trait_columns:
            self.trait_column_combo.addItem(column, column)
        self.trait_column_combo.currentIndexChanged.connect(self._on_primary_trait_changed)
        self.continuous_transform_combo = QComboBox(group)
        for key, label in BAYESTRAITS_CONTINUOUS_TRANSFORMS.items():
            self.continuous_transform_combo.addItem(label, key)
        self.continuous_transform_combo.currentIndexChanged.connect(self._on_continuous_transform_changed)
        form.addRow("Model", self.model_combo)
        form.addRow("Result goal", self.output_mode_combo)
        form.addRow("Estimation", self.analysis_combo)
        form.addRow("Primary trait", self.trait_column_combo)
        form.addRow("Trait transform", self.continuous_transform_combo)
        layout.addLayout(form)

        self.trait_table = QTableWidget(group)
        self.trait_table.setColumnCount(2)
        self.trait_table.setHorizontalHeaderLabels(["Use", "Trait column"])
        self.trait_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.trait_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.trait_table.verticalHeader().setVisible(False)
        self.trait_table.setMaximumHeight(120)
        self.trait_table.setRowCount(len(self.trait_columns))
        for row, column in enumerate(self.trait_columns):
            use_item = QTableWidgetItem("")
            use_item.setFlags(use_item.flags() | Qt.ItemIsUserCheckable)
            use_item.setCheckState(Qt.Unchecked)
            column_item = QTableWidgetItem(column)
            column_item.setFlags(column_item.flags() & ~Qt.ItemIsEditable)
            self.trait_table.setItem(row, 0, use_item)
            self.trait_table.setItem(row, 1, column_item)
        self.trait_table.itemChanged.connect(self._on_trait_item_changed)
        layout.addWidget(self.trait_table)
        return group

    def _build_mcmc_ml_group(self):
        group = QGroupBox("MCMC && ML", self)
        form = QFormLayout(group)
        self.iterations_spin = QSpinBox(group)
        self.iterations_spin.setRange(1, 2147483647)
        self.iterations_spin.setSingleStep(1000)
        self.sample_spin = QSpinBox(group)
        self.sample_spin.setRange(1, 2147483647)
        self.sample_spin.setSingleStep(100)
        self.burnin_spin = QSpinBox(group)
        self.burnin_spin.setRange(0, 2147483647)
        self.burnin_spin.setSingleStep(1000)
        self.mltries_spin = QSpinBox(group)
        self.mltries_spin.setRange(1, 1000000)
        self.seed_spin = QSpinBox(group)
        self.seed_spin.setRange(0, 2147483647)
        self.seed_spin.setToolTip("0 selects a seed automatically; a positive value makes runs reproducible.")
        self.chains_spin = QSpinBox(group)
        self.chains_spin.setRange(1, 8)
        self.chains_spin.setToolTip("Compare independent runs. Node probabilities shown are from the first chain.")
        self.sampler_combo = QComboBox(group)
        self.sampler_combo.addItem("BayesTraits standard", "standard")
        self.sampler_combo.addItem("Mixed-scale (binary only)", "mixed_binary")
        if not self.tree_set_available and not self.runner.mixed_sampler_installed():
            self.sampler_combo.setItemText(1, "Mixed-scale (binary only; not installed)")
            self.sampler_combo.model().item(1).setEnabled(False)
        self.sampler_combo.setToolTip("Mixed-scale changes how two free rates are sampled, not their prior.")
        self.threads_spin = QSpinBox(group)
        self.threads_spin.setRange(1, 64)
        self.threads_spin.setToolTip("Maximum concurrent single-tree jobs; each runs both native MCMC stages.")
        form.addRow("Iterations", self.iterations_spin)
        form.addRow("Sample", self.sample_spin)
        form.addRow("BurnIn", self.burnin_spin)
        form.addRow("Seed", self.seed_spin)
        form.addRow("Independent chains", self.chains_spin)
        form.addRow("Rate sampler", self.sampler_combo)
        form.addRow("Parallel trees", self.threads_spin)
        form.addRow("MLTries", self.mltries_spin)
        self.runtime_form = form
        return group

    def _build_prior_group(self):
        group = QGroupBox("MCMC priors and rate restrictions", self)
        form = QFormLayout(group)
        self.hpall_combo = self._combo_from_values(BAYESTRAITS_HYPER_PRIOR_ALL, group)
        self.rjhp_combo = self._combo_from_values(BAYESTRAITS_REVJUMP_HP, group)
        self.resall_combo = self._combo_from_values(BAYESTRAITS_RESTRICT_ALL, group)
        self.stones_combo = self._combo_from_values(BAYESTRAITS_STONES, group)
        self.rjhp_combo.currentIndexChanged.connect(self._exclusive_rjhp_resall)
        self.resall_combo.currentIndexChanged.connect(self._exclusive_rjhp_resall)
        form.addRow("HPAll", self.hpall_combo)
        form.addRow("RJHP", self.rjhp_combo)
        form.addRow("Restrict all rates", self.resall_combo)
        form.addRow("Stone", self.stones_combo)
        self.prior_form = form
        return group

    def _build_advanced_group(self):
        group = QGroupBox("Advanced", self)
        layout = QVBoxLayout(group)
        self.auto_map_check = QCheckBox("Auto-map categorical values to BayesTraits symbols", group)
        layout.addWidget(self.auto_map_check)

        layout.addWidget(QLabel("Other commands", group))
        self.extra_commands_edit = QTextEdit(group)
        self.extra_commands_edit.setAcceptRichText(False)
        self.extra_commands_edit.setPlaceholderText("Optional BayesTraits commands, one per line.")
        self.extra_commands_edit.setMaximumHeight(80)
        layout.addWidget(self.extra_commands_edit, 1)
        return group

    def _combo_from_values(self, values, parent):
        combo = QComboBox(parent)
        combo.setEditable(True)
        for value in values:
            combo.addItem(value, value)
        return combo

    def _load_config(self, config):
        config = replace(config, use_tree_collection=self.tree_set_available)
        if config.rate_sampler == "mixed_binary":
            reason = config.mixed_sampler_limitation()
            if reason:
                raise ValueError(reason + " Load a compatible preset instead.")
        self._set_combo_data(self.model_combo, normalize_bayestraits_model(getattr(config, "model", "MULTISTATE")))
        self._set_combo_data(self.analysis_combo, normalize_bayestraits_analysis_method(config.analysis_method))
        self._set_combo_data(self.trait_column_combo, str(config.trait_column or ""))
        self._set_selected_trait_columns(list(getattr(config, "selected_trait_columns", []) or [config.trait_column]))
        self.iterations_spin.setValue(int(config.iterations))
        self.sample_spin.setValue(int(config.sample_frequency))
        self.burnin_spin.setValue(int(config.burnin))
        self.mltries_spin.setValue(int(config.ml_tries))
        self.hpall_combo.setEditText(str(config.hyper_prior_all or ""))
        self.rjhp_combo.setEditText(str(config.revjump_hp or ""))
        self.resall_combo.setEditText(str(config.restrict_all or ""))
        self.stones_combo.setEditText(str(config.stones or ""))
        self.extra_commands_edit.setPlainText(str(config.extra_commands or ""))
        self.auto_map_check.setChecked(bool(config.auto_map_categorical))
        self.seed_spin.setValue(int(getattr(config, "random_seed", 0) or 0))
        self.chains_spin.setValue(config.independent_chains)
        self._set_combo_data(self.sampler_combo, config.rate_sampler)
        self.threads_spin.setValue(int(getattr(config, "threads", 4)))
        self._refresh_output_modes(
            preferred=(
                "INTERNAL_NODES"
                if bool(getattr(config, "continuous_asr", False))
                else "MODEL_STATISTICS"
            )
        )
        self._set_combo_data(
            self.continuous_transform_combo,
            normalize_bayestraits_continuous_transform(getattr(config, "continuous_transform", "none")),
        )
        self._set_selected_node_ids(list(config.selected_node_ids or []))
        self._set_fossil_states(dict(config.fossil_states or {}))
        self._update_controls()
        self._config = config

    def _collect_config(self):
        return BayesTraitsConfig(
            trait_columns=list(self.trait_columns),
            trait_column=str(self.trait_column_combo.currentData() or self.trait_column_combo.currentText() or ""),
            model=str(self.model_combo.currentData() or "MULTISTATE"),
            selected_trait_columns=self._selected_trait_columns(),
            analysis_method=str(self.analysis_combo.currentData() or "ML"),
            ml_tries=int(self.mltries_spin.value()),
            iterations=int(self.iterations_spin.value()),
            sample_frequency=int(self.sample_spin.value()),
            burnin=int(self.burnin_spin.value()),
            hyper_prior_all=str(self.hpall_combo.currentText() or ""),
            revjump_hp=str(self.rjhp_combo.currentText() or ""),
            restrict_all=str(self.resall_combo.currentText() or ""),
            stones=str(self.stones_combo.currentText() or ""),
            extra_commands=self.extra_commands_edit.toPlainText(),
            random_seed=int(self.seed_spin.value()),
            independent_chains=int(self.chains_spin.value()),
            rate_sampler=(self.sampler_combo.currentData()
                          if self.model_combo.currentData() == "MULTISTATE"
                          and self.analysis_combo.currentData() == "MCMC" and not self.tree_set_available
                          else "standard"),
            auto_map_categorical=bool(self.auto_map_check.isChecked()),
            continuous_asr=str(self.output_mode_combo.currentData() or "") == "INTERNAL_NODES",
            continuous_transform=str(self.continuous_transform_combo.currentData() or "none"),
            selected_node_ids=self._selected_node_ids(),
            fossil_states=self._fossil_states(),
            use_tree_collection=self.tree_set_available,
            threads=int(self.threads_spin.value()),
        )

    def _update_controls(self):
        if not hasattr(self, "trait_table"):
            return
        is_mcmc = str(self.analysis_combo.currentData()) == "MCMC"
        model = str(self.model_combo.currentData() or "MULTISTATE")
        spec = BAYESTRAITS_MODELS.get(model, BAYESTRAITS_MODELS["MULTISTATE"])
        is_multistate = model == "MULTISTATE"
        supports_continuous_asr = bool(spec.get("supports_continuous_asr", False))
        continuous_asr = bool(
            supports_continuous_asr
            and str(self.output_mode_combo.currentData() or "") == "INTERNAL_NODES"
        )
        forced_method = str(spec.get("analysis_method", "") or "")
        if continuous_asr:
            forced_method = "MCMC"
        if forced_method and self.analysis_combo.currentData() != forced_method:
            self._set_combo_data(self.analysis_combo, forced_method)
            is_mcmc = str(self.analysis_combo.currentData()) == "MCMC"
        self.analysis_combo.setEnabled(not bool(forced_method))
        self.output_mode_combo.setEnabled(self.output_mode_combo.count() > 1)

        self.runtime_group.setTitle("MCMC settings" if is_mcmc else "ML settings")
        for widget in [self.iterations_spin, self.sample_spin, self.burnin_spin, self.seed_spin]:
            self._set_form_field_visible(self.runtime_form, widget, is_mcmc)
        self._set_form_field_visible(self.runtime_form, self.threads_spin, self.tree_set_available and continuous_asr)
        self._set_form_field_visible(self.runtime_form, self.chains_spin, is_mcmc and is_multistate and not self.tree_set_available)
        self._set_form_field_visible(self.runtime_form, self.sampler_combo, is_mcmc and is_multistate and not self.tree_set_available)
        self._set_form_field_visible(self.runtime_form, self.mltries_spin, not is_mcmc)
        self.prior_group.setTitle(
            "MCMC priors and rate restrictions" if is_mcmc else "Rate restrictions"
        )
        self.prior_group.setVisible(is_mcmc or is_multistate)
        self._set_form_field_visible(self.prior_form, self.hpall_combo, is_mcmc)
        self._set_form_field_visible(self.prior_form, self.rjhp_combo, is_mcmc and is_multistate)
        self._set_form_field_visible(self.prior_form, self.resall_combo, is_multistate)
        self._set_form_field_visible(self.prior_form, self.stones_combo, is_mcmc and not continuous_asr)

        supports_selected_nodes = bool(spec.get("supports_nodes", False))
        self.left_panel.setVisible(supports_selected_nodes)
        self.node_group.setVisible(supports_selected_nodes)
        self.node_table.setEnabled(supports_selected_nodes)
        is_categorical = str(spec.get("trait_kind", "")) == "categorical"
        self.auto_map_check.setVisible(is_categorical)
        is_continuous = str(spec.get("trait_kind", "")) == "continuous"
        self._set_form_field_visible(
            self.model_form,
            self.continuous_transform_combo,
            is_continuous,
        )
        if not is_continuous:
            self._set_combo_data(self.continuous_transform_combo, "none")
        max_traits = int(spec.get("max_traits", 0) or 0)
        self.trait_table.setVisible(max_traits == 0 or max_traits > 1)
        self._enforce_trait_selection_for_model()

        if is_multistate:
            summary = "Result: selected-node state probabilities"
            note = "State probabilities for the selected nodes; unselected nodes have no displayed estimate."
        elif continuous_asr:
            summary = "Result: ancestral result tree and node posterior intervals"
            note = ("Estimates and 95% posterior intervals for all internal nodes. "
                    "The root uses model-building Alpha samples; other nodes use loaded-model MCMC.")
        else:
            summary = "Result: model parameter table, not an ancestral result tree"
            note = "Model fitting only; no full ancestral-node reconstruction."
            if supports_continuous_asr:
                note += (" Alpha estimates the root value, not all internal nodes. "
                         "For a result tree, choose All internal-node reconstruction (MCMC).")
        if self.tree_set_available:
            if is_multistate:
                note = "Selected-node probabilities for exact reference clades; only valid node rows contribute. Tree coverage can differ by node."
            elif continuous_asr:
                note = ("Two native MCMC stages per sampled tree. Exact reference clades only; "
                        "each successful tree with the clade contributes equal weight to the posterior mixture. "
                        "The root uses each tree's model-building Alpha samples. Missing clades are not replaced by a larger MRCA.")
            if not continuous_asr:
                note += " MCMC: one chain across trees." if is_mcmc else " ML: one fit per tree."
        if is_mcmc:
            note += " Run completion does not establish convergence; inspect chains and effective sample sizes."
        self.result_summary.setText(summary)
        self.result_note.setText(note)
        self.analysis_combo.setToolTip(
            "Internal-node continuous reconstruction requires MCMC." if continuous_asr else
            "This model supports MCMC only." if forced_method else "")
        self.result_goal_changed.emit()

    def run_button_text(self):
        if self.output_mode_combo.currentData() == "MODEL_STATISTICS":
            return "Run Model Fit"
        return "Run Reconstruction"

    def _exclusive_rjhp_resall(self):
        sender = self.sender()
        if sender is self.rjhp_combo and self.rjhp_combo.currentText().strip():
            self.resall_combo.setCurrentIndex(0)
        elif sender is self.resall_combo and self.resall_combo.currentText().strip():
            self.rjhp_combo.setCurrentIndex(0)

    def _set_combo_data(self, combo, value):
        for index in range(combo.count()):
            if combo.itemData(index) == value:
                combo.setCurrentIndex(index)
                return
        if combo.isEditable():
            combo.setEditText(str(value or ""))

    def _refresh_output_modes(self, preferred=None):
        model = str(self.model_combo.currentData() or "MULTISTATE")
        spec = BAYESTRAITS_MODELS.get(model, BAYESTRAITS_MODELS["MULTISTATE"])
        current = str(preferred or self.output_mode_combo.currentData() or "")
        if bool(spec.get("supports_nodes", False)):
            modes = [("Selected-node reconstruction", "SELECTED_NODES")]
        elif bool(spec.get("supports_continuous_asr", False)):
            modes = [
                ("Model fitting only", "MODEL_STATISTICS"),
                ("All internal-node reconstruction (MCMC)", "INTERNAL_NODES"),
            ]
        else:
            modes = [("Model fitting only", "MODEL_STATISTICS")]

        self.output_mode_combo.blockSignals(True)
        try:
            self.output_mode_combo.clear()
            for label, value in modes:
                self.output_mode_combo.addItem(label, value)
            index = self.output_mode_combo.findData(current)
            self.output_mode_combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self.output_mode_combo.blockSignals(False)

    @staticmethod
    def _set_form_field_visible(form, widget, visible):
        widget.setVisible(bool(visible))
        label = form.labelForField(widget)
        if label is not None:
            label.setVisible(bool(visible))

    def _on_model_changed(self):
        self._refresh_output_modes()
        self._update_controls()

    def _on_continuous_transform_changed(self):
        self._update_controls()

    def _on_primary_trait_changed(self):
        primary = str(self.trait_column_combo.currentData() or self.trait_column_combo.currentText() or "").strip()
        if not primary:
            return
        self._update_controls()

    def _on_trait_item_changed(self, item):
        if item is None or item.column() != 0:
            return
        model = str(self.model_combo.currentData() or "MULTISTATE")
        spec = BAYESTRAITS_MODELS.get(model, BAYESTRAITS_MODELS["MULTISTATE"])
        max_traits = int(spec.get("max_traits", 0) or 0)
        if max_traits == 1 and item.checkState() == Qt.Checked:
            column_item = self.trait_table.item(item.row(), 1)
            if column_item is not None:
                self._set_combo_data(self.trait_column_combo, str(column_item.text()).strip())
        self._update_controls()

    def _selected_trait_columns(self):
        selected = []
        for row in range(self.trait_table.rowCount()):
            use_item = self.trait_table.item(row, 0)
            column_item = self.trait_table.item(row, 1)
            if use_item is None or column_item is None:
                continue
            if use_item.checkState() == Qt.Checked:
                selected.append(str(column_item.text()).strip())
        return [item for item in selected if item]

    def _set_selected_trait_columns(self, columns):
        selected = {str(x).strip() for x in list(columns or []) if str(x).strip()}
        if not selected:
            primary = str(self.trait_column_combo.currentData() or self.trait_column_combo.currentText() or "").strip()
            if primary:
                selected = {primary}
        self.trait_table.blockSignals(True)
        try:
            for row in range(self.trait_table.rowCount()):
                use_item = self.trait_table.item(row, 0)
                column_item = self.trait_table.item(row, 1)
                if use_item is None or column_item is None:
                    continue
                use_item.setCheckState(Qt.Checked if str(column_item.text()).strip() in selected else Qt.Unchecked)
        finally:
            self.trait_table.blockSignals(False)

    def _set_trait_checked(self, column, checked):
        column = str(column or "").strip()
        self.trait_table.blockSignals(True)
        try:
            for row in range(self.trait_table.rowCount()):
                column_item = self.trait_table.item(row, 1)
                use_item = self.trait_table.item(row, 0)
                if column_item is None or use_item is None:
                    continue
                if str(column_item.text()).strip() == column:
                    use_item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
                    break
        finally:
            self.trait_table.blockSignals(False)

    def _enforce_trait_selection_for_model(self):
        model = str(self.model_combo.currentData() or "MULTISTATE")
        spec = BAYESTRAITS_MODELS.get(model, BAYESTRAITS_MODELS["MULTISTATE"])
        max_traits = int(spec.get("max_traits", 0) or 0)
        primary = str(self.trait_column_combo.currentData() or self.trait_column_combo.currentText() or "").strip()
        selected = self._selected_trait_columns()
        if max_traits == 1:
            selected = [primary or (selected[0] if selected else "")]
        elif not selected and primary:
            selected = [primary]
        if max_traits > 0:
            selected = selected[:max_traits]
        selected = [item for item in selected if item]
        self._set_selected_trait_columns(selected)

    def _selected_node_ids(self):
        selected = []
        for row in range(self.node_table.rowCount()):
            node_item = self.node_table.item(row, 0)
            select_item = self.node_table.item(row, 3)
            if node_item is not None and select_item is not None and select_item.checkState() == Qt.Checked:
                selected.append(str(node_item.text()).strip())
        return selected

    def _set_selected_node_ids(self, node_ids):
        selected = {str(x).strip() for x in list(node_ids or []) if str(x).strip()}
        if not selected:
            selected = {
                str(self.node_table.item(row, 0).text()).strip()
                for row in range(self.node_table.rowCount())
                if self.node_table.item(row, 0) is not None
            }
        self.node_table.blockSignals(True)
        try:
            for row in range(self.node_table.rowCount()):
                node_item = self.node_table.item(row, 0)
                select_item = self.node_table.item(row, 3)
                if node_item is None or select_item is None:
                    continue
                select_item.setCheckState(Qt.Checked if str(node_item.text()).strip() in selected else Qt.Unchecked)
        finally:
            self.node_table.blockSignals(False)

    def _fossil_states(self):
        states = {}
        for row in range(self.node_table.rowCount()):
            node_item = self.node_table.item(row, 0)
            fossil_item = self.node_table.item(row, 4)
            if node_item is None or fossil_item is None:
                continue
            node_id = str(node_item.text()).strip()
            value = str(fossil_item.text() or "").strip()
            if node_id and value:
                states[node_id] = value
        return states

    def _set_fossil_states(self, fossil_states):
        fossils = dict(fossil_states or {})
        for row in range(self.node_table.rowCount()):
            node_item = self.node_table.item(row, 0)
            fossil_item = self.node_table.item(row, 4)
            if node_item is None or fossil_item is None:
                continue
            node_id = str(node_item.text()).strip()
            fossil_item.setText(str(fossils.get(node_id, "") or ""))

    def _save_settings(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save BayesTraits setting",
            "",
            "JSON files (*.json);;All files (*.*)",
        )
        if not path:
            return
        try:
            config = self._collect_config()
            open(path, "w", encoding="utf-8").write(config.to_preset_json_text())
        except Exception as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def _load_settings(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Load BayesTraits setting",
            "",
            "JSON files (*.json);;All files (*.*)",
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig") as source:
                text = source.read()
            config = BayesTraitsConfig.from_preset_json_text(
                text,
                trait_columns=self.trait_columns,
                node_ids=[
                    str(record.get("display_node_id", "")).strip()
                    for record in self.node_records
                ],
                base_config=self._collect_config(),
            )
            self._load_config(config)
        except Exception as exc:
            QMessageBox.warning(self, "Load failed", str(exc))

    def _reset_config(self):
        config = BayesTraitsConfig.default_for_columns(
            self.trait_columns,
            node_ids=[
                str(record.get("display_node_id", "")).strip()
                for record in self.node_records
            ],
        )
        self._load_config(config)
