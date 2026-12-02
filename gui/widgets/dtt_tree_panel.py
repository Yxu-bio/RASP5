from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSplitter, QStackedWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from application.services.dtt_analysis_service import DTTAnalysisService
from application.services.dtt_workspace_service import DTTWorkspaceService as Workspace
from gui.dialogs.dtt_config_dialog import DTTConfigDialog
from gui.dialogs.dtt_result_dialog import DTTResultWidget
from gui.presentation import button_style
from gui.icons import icon


class DTTTreePanel(QWidget):
    run_requested = pyqtSignal(object)
    cancel_requested = pyqtSignal()
    highlight_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = self.result = self.editor = self.result_widget = None
        self.results = {}
        self.result_widgets = {}
        self.selected_key = ""
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel("DTT"))
        self.whole_button = QPushButton("Whole tree")
        button_style(self.whole_button, "Network")
        self.whole_button.clicked.connect(self.use_whole_tree)
        row.addWidget(self.whole_button)
        self.selected_label = QLabel("No node selected")
        self.selected_label.setTextFormat(Qt.PlainText)
        self.selected_label.setMinimumWidth(0)
        self.selected_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.selected_label, 1)
        self.settings_button = QToolButton()
        self.settings_button.setIcon(icon("SlidersHorizontal"))
        self.settings_button.setToolTip("DTT parameters and variance groups")
        self.settings_button.setCheckable(True)
        self.settings_button.setChecked(True)
        self.settings_button.toggled.connect(lambda enabled: self.scroll.setVisible(enabled))
        row.addWidget(self.settings_button)
        layout.addLayout(row)
        commands = QHBoxLayout()
        self.add_lineage_button = QPushButton("Add lineage analysis")
        self.add_lineage_button.setToolTip("Run a separate DTT for the selected clade; keep the whole-tree result.")
        button_style(self.add_lineage_button, "ChartNetwork")
        self.add_lineage_button.clicked.connect(self.add_lineage)
        self.add_group_button = QPushButton("Add clade as group")
        self.add_group_button.setToolTip(
            "Use the selected clade as a group for within-group and between-group variance.\n"
            "The analysis scope stays unchanged. Other lineages remain in Remaining lineages.\n"
            "Review Groups, then run DTT to save the decomposition.")
        button_style(self.add_group_button, "FolderPlus")
        self.add_group_button.clicked.connect(self.add_selected_group)
        commands.addWidget(self.add_lineage_button)
        commands.addWidget(self.add_group_button)
        commands.addStretch()
        self.run_button = QPushButton("Run DTT")
        button_style(self.run_button, "Play", primary=True)
        self.run_button.clicked.connect(self.run_current)
        commands.addWidget(self.run_button)
        self.cancel_button = QPushButton("Cancel")
        button_style(self.cancel_button, "X")
        self.cancel_button.clicked.connect(self.cancel_requested)
        self.cancel_button.hide()
        commands.addWidget(self.cancel_button)
        layout.addLayout(commands)
        self.results_list = QTreeWidget()
        self.results_list.setHeaderLabels(["Saved analysis", "Taxa", "Settings"])
        self.results_list.setRootIsDecorated(False)
        self.results_list.setAlternatingRowColors(True)
        self.results_list.setMinimumHeight(90)
        self.results_list.setMaximumHeight(145)
        self.results_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.results_list.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.results_list.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.results_list.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.results_list.currentItemChanged.connect(self._result_selected)
        self.results_list.hide()
        layout.addWidget(self.results_list)
        self.status = QLabel("DTT not run")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress_bar = QProgressBar()
        self.progress_bar.setAccessibleName("DTT calculation progress")
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        self.splitter = QSplitter(Qt.Horizontal)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumWidth(270)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.output = QStackedWidget()
        self.splitter.addWidget(self.scroll)
        self.splitter.addWidget(self.output)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([285, 810])
        self.output.hide()
        layout.addWidget(self.splitter, 1)

    def bind(self, reconstruction):
        self.save_view()
        self.source = reconstruction
        self.result = self.result_widget = None
        for widget in self.result_widgets.values():
            self.output.removeWidget(widget)
            widget.deleteLater()
        self.results.clear()
        self.result_widgets.clear()
        self.results_list.clear()
        self.results_list.hide()
        self.output.hide()
        self._install_editor()
        self.settings_button.setChecked(True)
        self.status.setText("DTT not run | %s | %s" % (reconstruction.trait_name, reconstruction.model_name))
        self.set_busy(False)
        self.select_clade("")

    def _install_editor(self, config=None):
        old = self.scroll.takeWidget()
        self.editor = DTTConfigDialog(tree=self.source.reference_tree, trait_column=self.source.trait_name,
            config=deepcopy(config), tree_selection=True, parent=self)
        self.editor.setWindowFlags(Qt.Widget)
        self.editor.transform_combo.setCurrentIndex(self.editor.transform_combo.findData(self.source.trait_transform))
        self.editor.transform_combo.setEnabled(False)
        self.editor.transform_combo.setToolTip("The saved reconstruction's analysis scale is preserved.")
        if config is None:
            self.editor.partition_check.setChecked(False)
        self.editor.buttons.hide()
        self.editor.select_tree_clade(self.selected_key)
        self._bind_editor()
        self.scroll.setWidget(self.editor)
        if old is not None:
            old.deleteLater()

    def _bind_editor(self):
        self.editor.run_requested.connect(self._submit)
        for name in ("offset_spin", "step_spin", "oldest_spin", "youngest_spin",
                     "bootstrap_spin", "seed_spin", "threads_spin"):
            getattr(self.editor, name).valueChanged.connect(self._changed)
        for name in ("split_combo", "unit_combo"):
            getattr(self.editor, name).currentIndexChanged.connect(self._changed)
        self.editor.partition_check.toggled.connect(self._changed)
        self.editor.groups_table.model().rowsInserted.connect(self._changed)
        self.editor.groups_table.model().rowsRemoved.connect(self._changed)
        self.editor.groups_table.itemChanged.connect(self._changed)

    def select_clade(self, clade_key, apply=False):
        # Tree selection never mutates analysis scope or group membership.
        self.selected_key = str(clade_key or "")
        if self.editor is None:
            return
        self.editor.select_tree_clade(self.selected_key)
        taxa = self.editor._selected_taxa
        node_id = self.source.reference_node_ids.get(self.selected_key, "")
        valid = len(taxa) >= 2 and bool(node_id)
        self.selected_label.setText("Selected: node %s | %s taxa" % (node_id, len(taxa))
                                   if valid else "No internal node selected")
        self.selected_label.setToolTip("\n".join(taxa))
        self.add_lineage_button.setEnabled(valid and not self.busy)
        self.add_group_button.setEnabled(valid and not self.busy)

    def _prepare_scope(self, taxa):
        config = self.editor._collect_config()
        config.groups = []
        config.partition = False
        config.scope_taxa = list(taxa)
        config.scope_name = "Whole tree"
        if taxa:
            key = "|".join(sorted(taxa))
            config.scope_name = "Node %s" % self.source.reference_node_ids[key]
        window = DTTAnalysisService.lineage_time_window(self.source.reference_tree, taxa, config.youngest_tip_age)
        config.oldest_slice, config.youngest_slice = window["oldest"], window["youngest"]
        self._install_editor(config)
        self.settings_button.setChecked(True)
        self._changed()

    def use_whole_tree(self):
        if self.editor is None or self.busy:
            return
        whole = [result for result in self.results.values() if not result.config.scope_taxa and not result.has_groups]
        if whole:
            self.show_result(whole[-1])
            return
        self._prepare_scope([])
        self.highlight_requested.emit("|".join(sorted(self.source.reference_tree.get_leaf_names())))
        self.status.setText("Whole-tree analysis not run")

    def add_lineage(self):
        if self.busy or not self.add_lineage_button.isEnabled():
            return
        taxa = list(self.editor._selected_taxa)
        if set(taxa) == set(self.source.reference_tree.get_leaf_names()):
            taxa = []
        self._prepare_scope(taxa)
        self.run_current()

    def add_selected_group(self):
        if self.busy or not self.add_group_button.isEnabled():
            return
        self.settings_button.setChecked(True)
        self.editor.section_tabs.setCurrentIndex(1)
        taxa = self.editor._selected_taxa
        scope = set(self.editor.scope_combo.currentData() or self.source.reference_tree.get_leaf_names())
        if not set(taxa).issubset(scope):
            self.editor.error_label.setText("The selected group is outside this analysis. Select the whole-tree result to group the whole tree.")
            return
        self.editor.partition_check.setChecked(True)
        for index in range(self.editor.groups_table.topLevelItemCount()):
            item = self.editor.groups_table.topLevelItem(index)
            if set(item.data(0, Qt.UserRole)) == set(taxa):
                self.editor.groups_table.setCurrentItem(item)
                return
        if not self.editor.group_name.text().strip():
            self.editor.group_name.setText("Node %s" % self.source.reference_node_ids[self.selected_key])
        self.editor._add_group()

    def _cached(self, config):
        key = Workspace.config_key(config)
        return next((result for result in reversed(list(self.results.values()))
                     if Workspace.config_key(result.config) == key), None)

    def add_linked_group(self, taxa, youngest, oldest):
        if self.editor is None or self.busy:
            raise ValueError("Wait for DTT to finish before preparing a linked group.")
        key = "|".join(sorted(taxa))
        if len(taxa) < 2 or key not in self.source.reference_node_ids:
            raise ValueError("A DTT group needs an exact internal clade with at least two taxa.")
        config = self.editor._collect_config()
        if config.youngest_tip_age != 0:
            raise ValueError("This DTT draft uses a different age-zero offset. Set youngest-tip age to zero before sharing the BSM time window.")
        if config.scope_taxa and not set(taxa).issubset(config.scope_taxa):
            raise ValueError("The event descendants are outside this DTT lineage. Select Whole tree or a containing lineage first.")
        window = DTTAnalysisService.lineage_time_window(self.source.reference_tree, config.scope_taxa)
        if youngest < window["youngest"] or oldest > window["oldest"]:
            raise ValueError("The shared time window extends beyond the current DTT lineage. Review the scope or time window.")
        config.youngest_slice, config.oldest_slice = youngest, oldest
        config.partition = True
        if not any(set(group["taxa"]) == set(taxa) for group in config.groups):
            name = "BSM descendants %s" % self.source.reference_node_ids[key]
            used = {group["name"] for group in config.groups}
            while name in used:
                name += " (BSM)"
            config.groups.append(dict(name=name, taxa=list(taxa)))
        self._install_editor(config)
        self.select_clade(key)
        self.settings_button.setChecked(True)
        self.editor.section_tabs.setCurrentIndex(1)
        self._changed()
        self.status.setText("BSM descendant group and time window prepared | Saved results unchanged | DTT not started")

    def run_current(self):
        if self.editor is None or self.busy:
            return
        cached = self._cached(self.editor._collect_config())
        if cached is not None:
            self.show_result(cached)
            self.status.setText("Saved result | %s | No recalculation" % Workspace.title(cached))
        else:
            self.editor.accept()

    def _submit(self, config):
        cached = self._cached(config)
        if cached is not None:
            self.show_result(cached)
        else:
            self.run_requested.emit(config)

    def _changed(self, *args):
        if self.busy or self.editor is None:
            return
        changed = self.result is not None and Workspace.config_key(self.editor._collect_config()) != Workspace.config_key(self.result.config)
        self.run_button.setText("Run updated DTT" if changed else "Run DTT")
        if changed:
            self.status.setText("Parameters changed | Displayed result: %s (unchanged)" % Workspace.title(self.result))

    def set_busy(self, busy, message=""):
        was_busy = self.busy
        self.busy = busy
        if busy and not was_busy:
            self.progress_bar.setRange(0, 0)
            self.progress_bar.setFormat("Sampling %p%")
            self.progress_bar.show()
        elif was_busy and not busy:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.hide()
        if self.editor is not None:
            self.editor.setEnabled(not busy)
        for control in (self.whole_button, self.run_button, self.results_list):
            control.setEnabled(not busy)
        self.select_clade(self.selected_key)
        self.cancel_button.setVisible(busy)
        self.cancel_button.setEnabled(busy)
        self.cancel_button.setText("Cancel")
        if message:
            self.status.setText(message)

    def update_progress(self, done, total, message):
        if not self.busy:
            return
        if total > 0:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(max(0, min(99, int(100 * done / total))))
        else:
            self.progress_bar.setRange(0, 0)
        self.progress_bar.setToolTip(message)
        self.progress_bar.show()
        self.status.setText(message)

    def set_cancelling(self):
        self.update_progress(0, 0, "Cancelling DTT; inputs and logs will be retained")
        self.cancel_button.setEnabled(False)
        self.cancel_button.setText("Cancelling...")

    @staticmethod
    def _identity(result):
        return str(Path(result.run_directory).resolve())

    def _add_result(self, result):
        identity = self._identity(result)
        if identity in self.results:
            return
        self.results[identity] = result
        config = result.config
        size = len(config.scope_taxa) if config.scope_taxa else len(self.source.reference_tree.get_leaf_names())
        row = QTreeWidgetItem([Workspace.title(result), str(size), "%s reps | step %.5g | seed %s" % (
            config.bootstrap_count, config.time_step, config.seed)])
        row.setData(0, Qt.UserRole, identity)
        row.setIcon(0, icon("Network" if not config.scope_taxa else "ChartNetwork"))
        detail = "%s\nAge: %.9g to %.9g %s\n%s\n%s" % (
            config.scope_name, config.youngest_slice, config.oldest_slice, config.time_unit,
            config.split_method, result.run_directory)
        for column in range(3):
            row.setToolTip(column, detail)
        self.results_list.blockSignals(True)
        if not config.scope_taxa and not result.has_groups:
            self.results_list.insertTopLevelItem(0, row)
        else:
            self.results_list.addTopLevelItem(row)
        self.results_list.blockSignals(False)
        rows = min(4, self.results_list.topLevelItemCount())
        row_height = max(self.fontMetrics().height() + 6, self.results_list.sizeHintForRow(0))
        self.results_list.setFixedHeight(self.results_list.header().sizeHint().height() + rows * row_height + 4)
        self.results_list.show()

    def load_results(self, results):
        for result in results:
            self._add_result(result)
        if self.result is None and self.results:
            whole = [r for r in self.results.values() if not r.config.scope_taxa and not r.has_groups]
            self.show_result(whole[-1] if whole else list(self.results.values())[-1])

    def _result_selected(self, item, previous):
        if item is not None:
            self.show_result(self.results[item.data(0, Qt.UserRole)])

    def show_result(self, result, restore_config=False):
        self.save_view()
        self._add_result(result)
        identity = self._identity(result)
        self.result = self.results[identity]
        self._install_editor(self.result.config)
        widget = self.result_widgets.get(identity)
        if widget is None:
            widget = DTTResultWidget(self.result, self.output)
            if self.result.has_groups and not (Path(self.result.run_directory) / "dtt_view.json").exists():
                widget.view_combo.setCurrentIndex(widget.view_combo.findData("partition"))
            self.output.addWidget(widget)
            self.result_widgets[identity] = widget
        baselines = [r for r in self.results.values() if Workspace.comparison_compatible(self.result, r)]
        widget.set_comparison_baseline(baselines[-1] if baselines else None)
        self.result_widget = widget
        self.output.setCurrentWidget(widget)
        self.output.show()
        self.results_list.blockSignals(True)
        for index in range(self.results_list.topLevelItemCount()):
            row = self.results_list.topLevelItem(index)
            if row.data(0, Qt.UserRole) == identity:
                self.results_list.setCurrentItem(row)
                self.results_list.scrollToItem(row)
                break
        self.results_list.blockSignals(False)
        self.set_busy(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.progress_bar.hide()
        self.settings_button.setChecked(False)
        self.run_button.setText("Run DTT")
        self.status.setText("Completed | %s | %s slices" % (Workspace.title(self.result), len(self.result.rows)))
        taxa = self.result.config.scope_taxa or self.source.reference_tree.get_leaf_names()
        self.highlight_requested.emit("|".join(sorted(taxa)))

    def save_view(self):
        for widget in self.result_widgets.values():
            preview = widget.preview
            if hasattr(preview, "save_view"):
                preview.save_timer.stop()
                preview.save_view()
