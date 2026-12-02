from copy import deepcopy
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from application.services.phytools_dataset_builder import PhytoolsDatasetBuilder
from application.services.dtt_analysis_service import DTTAnalysisService
from application.services.dtt_display_service import DTTDisplayService
from domain.models.dtt_config import DTTConfig
from gui.presentation import button_style
from gui.window_behavior import configure_resizable_window


class DTTConfigDialog(QDialog):
    run_requested = pyqtSignal(object)

    def __init__(self, *, tree, trait_column, config=None, tree_set=False, parent=None,
                 tree_selection=False):
        super().__init__(parent)
        self.tree = tree
        self.trait_column = trait_column
        self.tree_set = tree_set
        self.tree_selection = tree_selection
        self._selected_taxa = []
        self._dated_tree_confirmed = False
        self._auto_interval = config is None
        self.records = PhytoolsDatasetBuilder().build_node_records(tree)
        self.setWindowTitle("DTT - Disparity Through Time")
        configure_resizable_window(self)
        self.resize(820, 720)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows if tree_selection else QFormLayout.WrapLongRows)
        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Whole tree", [])
        self.group_combo = QComboBox()
        for combo in (self.scope_combo, self.group_combo):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(22)
        for record in self.records:
            taxa = record["leaf_names"]
            label = "Node %s | %s taxa | %s" % (record["display_node_id"], len(taxa), ", ".join(taxa[:3]))
            if len(taxa) < len(tree.get_leaf_names()):
                self.scope_combo.addItem(label, taxa)
                self.scope_combo.setItemData(self.scope_combo.count() - 1, "\n".join(taxa), Qt.ToolTipRole)
            self.group_combo.addItem(label, taxa)
            self.group_combo.setItemData(self.group_combo.count() - 1, "\n".join(taxa), Qt.ToolTipRole)
        self.transform_combo = QComboBox()
        for text, value in (("Original values", "none"), ("Natural log", "log"), ("Log10", "log10")):
            self.transform_combo.addItem(text, value)
        self.split_combo = QComboBox()
        self.split_combo.addItem("Gradual split (proximity weights)", "gradual_corrected")
        self.split_combo.addItem("Equal split", "equal")
        self.split_combo.addItem("Paper original (reversed weights)", "gradual")
        self.split_combo.setItemData(0, "The nearer endpoint has the higher sampling probability.", Qt.ToolTipRole)
        self.split_combo.setItemData(2, "Reproduces the deposited code: nearer the descendant gives the ancestor more weight.", Qt.ToolTipRole)
        if tree_selection:
            self.split_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.split_combo.setMinimumContentsLength(16)
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["tree units", "Ma"])
        self.unit_combo.setToolTip("Unit label only. Branch lengths are not calibrated or rescaled.")
        self.offset_spin = self._real_spin()
        self.step_spin = self._real_spin()
        self.step_spin.setMinimum(0.000000001)
        self.oldest_spin = self._real_spin()
        self.youngest_spin = self._real_spin()
        self.bootstrap_spin = QSpinBox()
        self.bootstrap_spin.setRange(1, 100000)
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(1, 2147483646)
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, 64)
        for label, widget in (("Lineage", self.scope_combo), ("Trait transform", self.transform_combo),
                ("Time slicing", self.split_combo), ("Time unit", self.unit_combo),
                ("Youngest input tip age", self.offset_spin), ("Slice interval", self.step_spin),
                ("Oldest slice", self.oldest_spin), ("Youngest slice", self.youngest_spin),
                ("Bootstrap replicates per rarefaction size", self.bootstrap_spin), ("Random seed", self.seed_spin)):
            form.addRow(label, widget)
            form.labelForField(widget).setWordWrap(True)
        self.scope_label = QLabel("Whole tree")
        self.scope_label.setWordWrap(True)
        if tree_selection:
            form.labelForField(self.scope_combo).hide()
            self.scope_combo.hide()
            form.addRow("Lineage", self.scope_label)
        if tree_set:
            form.addRow("Parallel trees", self.threads_spin)
        self.time_window_label = QLabel()
        self.time_window_label.setWordWrap(True)
        form.addRow(self.time_window_label)
        if tree_selection:
            self.section_tabs = QTabWidget()
            parameters_page = QWidget()
            QVBoxLayout(parameters_page).addLayout(form)
            self.section_tabs.addTab(parameters_page, "Parameters")
            groups_page = QWidget()
            groups_layout = QVBoxLayout(groups_page)
            self.section_tabs.addTab(groups_page, "Groups")
            self.section_tabs.setTabToolTip(1, "Variance groups")
            layout.addWidget(self.section_tabs)
        else:
            layout.addLayout(form)
            groups_layout = layout
        self.partition_check = QCheckBox("Partition variance by groups")
        if tree_selection:
            self.partition_check.setText("Decompose variance")
        self.partition_check.setToolTip(
            "Total variance = within-group variance + between-group variance.\n"
            "Clades not assigned to a named group remain in Remaining lineages.")
        groups_layout.addWidget(self.partition_check)
        self.groups_table = QTreeWidget()
        self.groups_table.setHeaderLabels(["Group", "Clade", "Taxa"])
        self.groups_table.setMinimumHeight(140)
        self.groups_table.setAlternatingRowColors(True)
        self.groups_table.setColumnWidth(0, 220)
        self.groups_table.setColumnWidth(1, 130)
        if tree_selection:
            self.groups_table.setHeaderLabels(["Group", "Taxa", "Members"])
            self.groups_table.setColumnHidden(2, True)
            self.groups_table.setMaximumHeight(180)
            self.groups_table.header().setStretchLastSection(False)
            self.groups_table.header().setSectionResizeMode(0, QHeaderView.Stretch)
            self.groups_table.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        groups_layout.addWidget(self.groups_table, 1)
        row = QHBoxLayout()
        self.group_name = QLineEdit()
        self.group_name.setPlaceholderText("Group name")
        if tree_selection:
            groups_layout.addWidget(self.group_name)
        else:
            row.addWidget(self.group_name, 1)
        row.addWidget(self.group_combo, 2)
        if tree_selection:
            self.group_combo.hide()
        self.add_button = QPushButton("Add Group")
        if tree_selection:
            self.add_button.setText("Add selected")
        self.remove_button = QPushButton("Remove")
        button_style(self.add_button, "FolderPlus")
        button_style(self.remove_button, "Trash2")
        if tree_selection:
            self.remove_button.setText("")
            self.remove_button.setToolTip("Remove group")
            self.remove_button.setAccessibleName("Remove group")
            self.remove_button.setFixedWidth(32)
        row.addWidget(self.add_button)
        row.addWidget(self.remove_button)
        groups_layout.addLayout(row)
        if tree_selection:
            groups_layout.addStretch()
        note = QLabel(("ASR: saved reference-tree estimates. " if tree_selection else
                       "ASR: full input tree, phytools::fastAnc. ") + "Bootstrap: replacement sampling.\n"
                      "Nested groups: deepest selected clade; outer groups exclude nested descendants.\n"
                      "Unassigned branches: Remaining lineages. Incoming stems retain the parent group.")
        note.setWordWrap(True)
        if not tree_selection:
            layout.addWidget(note)
        else:
            note.deleteLater()
            self.groups_table.setToolTip("Nested groups use the deepest selected clade. Unassigned branches remain separate.")
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #a52c2c;")
        layout.addWidget(self.error_label)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Run DTT")
        button_style(self.buttons.button(QDialogButtonBox.Ok), "Play", primary=True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        if tree_selection:
            self.buttons.button(QDialogButtonBox.Cancel).hide()
        layout.addWidget(self.buttons)
        initial = deepcopy(config) if config is not None else DTTConfig(trait_column=trait_column)
        self.offset_spin.setValue(initial.youngest_tip_age)
        self.step_spin.setValue(initial.time_step)
        self._reset_time_window()
        if config is not None:
            for index in range(self.scope_combo.count()):
                if set(self.scope_combo.itemData(index)) == set(config.scope_taxa):
                    self.scope_combo.setCurrentIndex(index)
                    break
            self.oldest_spin.setValue(initial.oldest_slice)
            self.youngest_spin.setValue(initial.youngest_slice)
        self.transform_combo.setCurrentIndex(self.transform_combo.findData(initial.transform))
        self.split_combo.setCurrentIndex(self.split_combo.findData(initial.split_method))
        self.unit_combo.setCurrentText(initial.time_unit)
        self.bootstrap_spin.setValue(initial.bootstrap_count)
        self.seed_spin.setValue(initial.seed)
        self.threads_spin.setValue(initial.threads)
        self.partition_check.setChecked(initial.partition)
        for group in initial.groups:
            self._append_group(group)
        self.scope_combo.currentIndexChanged.connect(self._reset_time_window)
        self.offset_spin.valueChanged.connect(self._reset_time_window)
        self.step_spin.valueChanged.connect(self._interval_changed)
        self.oldest_spin.valueChanged.connect(self._update_window_label)
        self.youngest_spin.valueChanged.connect(self._update_window_label)
        self.unit_combo.currentTextChanged.connect(self._update_window_label)
        self.partition_check.toggled.connect(self._partition_changed)
        self.add_button.clicked.connect(self._add_group)
        self.remove_button.clicked.connect(self._remove_group)
        self._partition_changed(initial.partition)
        self._lineage_window = DTTAnalysisService.lineage_time_window(
            self.tree, self.scope_combo.currentData(), self.offset_spin.value())
        self.scope_label.setText(self.scope_combo.currentText())
        self._update_window_label()

    def _real_spin(self):
        spin = QDoubleSpinBox()
        spin.setDecimals(9)
        spin.setRange(0, 1000000000)
        return spin

    def _reset_time_window(self):
        if hasattr(self, "scope_label"):
            self.scope_label.setText(self.scope_combo.currentText())
        self._lineage_window = DTTAnalysisService.lineage_time_window(
            self.tree, self.scope_combo.currentData(), self.offset_spin.value())
        self.oldest_spin.setValue(self._lineage_window["oldest"])
        self.youngest_spin.setValue(self._lineage_window["youngest"])
        if self._auto_interval:
            span = self._lineage_window["oldest"] - self._lineage_window["youngest"]
            self.step_spin.blockSignals(True)
            self.step_spin.setValue(min(DTTConfig().time_step, span / 50))
            self.step_spin.blockSignals(False)
        self._update_window_label()

    def _interval_changed(self):
        self._auto_interval = False
        self._update_window_label()

    def _update_window_label(self):
        window = self._lineage_window
        span = self.oldest_spin.value() - self.youngest_spin.value()
        count = int(span / self.step_spin.value() + 1e-10) + 1 if span >= 0 else 0
        self.time_window_label.setText("Lineage age range: %.9g to %.9g %s | Requested slices: %s" % (
            window["youngest"], window["oldest"], self.unit_combo.currentText(), count))

    def _partition_changed(self, enabled):
        for widget in (self.groups_table, self.group_name, self.group_combo, self.add_button, self.remove_button):
            widget.setEnabled(enabled)
        if self.tree_selection:
            self.add_button.setEnabled(enabled and len(self._selected_taxa) >= 2)

    def _append_group(self, group):
        taxa = list(group["taxa"])
        count = str(len(taxa)) if self.tree_selection else "%s taxa" % len(taxa)
        item = QTreeWidgetItem([group["name"], count, ", ".join(taxa[:4])])
        item.setData(0, Qt.UserRole, taxa)
        item.setToolTip(2, "\n".join(taxa))
        self.groups_table.addTopLevelItem(item)
        self._update_group_swatches()

    def _update_group_swatches(self):
        for index in range(self.groups_table.topLevelItemCount()):
            swatch = QPixmap(14, 14)
            swatch.fill(QColor(DTTDisplayService.PALETTE[(index + 1) % len(DTTDisplayService.PALETTE)]))
            self.groups_table.topLevelItem(index).setIcon(0, QIcon(swatch))

    def _add_group(self):
        name = self.group_name.text().strip()
        taxa = list(self._selected_taxa if self.tree_selection else self.group_combo.currentData() or [])
        if len(taxa) < 2:
            self.error_label.setText("Select an internal tree node.")
            return
        scope = set(self.scope_combo.currentData() or self.tree.get_leaf_names())
        if not set(taxa).issubset(scope):
            self.error_label.setText("The selected group is outside the current lineage.")
            return
        if not name:
            self.error_label.setText("Enter a group name.")
            return
        if any(name == self.groups_table.topLevelItem(i).text(0) or set(taxa) == set(self.groups_table.topLevelItem(i).data(0, Qt.UserRole))
               for i in range(self.groups_table.topLevelItemCount())):
            self.error_label.setText("That group name or clade is already selected.")
            return
        self._append_group({"name": name, "taxa": taxa})
        self.group_name.clear()
        self.error_label.clear()

    def select_tree_clade(self, clade_key):
        self._selected_taxa = [t for t in str(clade_key or "").split("|") if t]
        if self.tree_selection:
            self.add_button.setEnabled(self.partition_check.isChecked() and len(self._selected_taxa) >= 2)

    def use_tree_selection(self):
        selected = set(self._selected_taxa)
        if len(selected) < 2:
            self.error_label.setText("Select an internal tree node.")
            return
        for index in range(self.scope_combo.count()):
            taxa = set(self.scope_combo.itemData(index) or self.tree.get_leaf_names())
            if taxa == selected:
                removed = [self.groups_table.topLevelItem(i) for i in range(self.groups_table.topLevelItemCount())
                           if not set(self.groups_table.topLevelItem(i).data(0, Qt.UserRole)).issubset(selected)]
                if removed:
                    self.error_label.setText("Remove groups outside this lineage before changing the scope.")
                    return
                self.scope_combo.setCurrentIndex(index)
                self.error_label.clear()
                return
        self.error_label.setText("The selected node is not an exact clade of the saved reference tree.")

    def _remove_group(self):
        item = self.groups_table.currentItem()
        if item is not None:
            self.groups_table.takeTopLevelItem(self.groups_table.indexOfTopLevelItem(item))
            self._update_group_swatches()

    def _collect_config(self):
        return DTTConfig(trait_column=self.trait_column, transform=self.transform_combo.currentData(),
            split_method=self.split_combo.currentData(), time_unit=self.unit_combo.currentText(),
            youngest_tip_age=self.offset_spin.value(), time_step=self.step_spin.value(),
            oldest_slice=self.oldest_spin.value(), youngest_slice=self.youngest_spin.value(),
            bootstrap_count=self.bootstrap_spin.value(), seed=self.seed_spin.value(), threads=self.threads_spin.value(),
            dated_tree_confirmed=self._dated_tree_confirmed, scope_taxa=list(self.scope_combo.currentData() or []),
            scope_name=self.scope_combo.currentText(), partition=self.partition_check.isChecked(),
            groups=[{"name": self.groups_table.topLevelItem(i).text(0), "taxa": self.groups_table.topLevelItem(i).data(0, Qt.UserRole)}
                    for i in range(self.groups_table.topLevelItemCount())])

    def accept(self):
        try:
            config = self.validated_config()
            if config is None:
                return
        except ValueError as exc:
            self.error_label.setText(str(exc))
            return
        if self.tree_selection:
            self.run_requested.emit(config)
        else:
            super().accept()

    def validated_config(self):
        self._dated_tree_confirmed = False
        from domain.services.tree_branch_scale import require_time_tree
        require_time_tree(getattr(self.tree, "_rasp_branch_unit", "unknown"), self.tree, confirmed=True)
        config = self._collect_config()
        # Preflight parameters before asking; only an affirmative answer is published.
        config.dated_tree_confirmed = True
        config.validate()
        DTTAnalysisService.validate_time_window(self.tree, config, check_effective=not self.tree_set)
        self.error_label.clear()
        subject = "all selected trees have" if self.tree_set else "the selected tree has"
        answer = QMessageBox.question(
            self, "Confirm Time-Calibrated Trees" if self.tree_set else "Confirm Time-Calibrated Tree",
            "DTT interprets branch lengths as elapsed time.\n\n"
            "Confirm that %s time-calibrated branch lengths, not substitutions per site.\n\n"
            "Changing the unit label does not calibrate or rescale the tree.\n"
            "Run %s with these time durations?" % (subject, "S-DTT" if self.tree_set else "DTT"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return None
        self._dated_tree_confirmed = True
        return config
