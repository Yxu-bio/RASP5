"""A reversible Inputs / Parameters draft for project analyses."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton,
    QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from gui.dialogs.analysis_parameter_editor import build_parameter_editor, collect_parameter_config
from gui.dialogs.bayarea_config_dialog import BayAreaConfigDialog
from gui.dialogs.bayestraits_config_dialog import BayesTraitsConfigDialog
from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
from gui.icons import icon
from gui.presentation import button_style


class ProjectAnalysisDialog(ProjectAnalysisInputsDialog):
    def __init__(self, host, method="", defaults=None, source_run=None):
        super().__init__(host, method=method, defaults=defaults)
        self.source_run = source_run
        self.configured_dec = None
        self.prepared_config = None
        self.dec_editor = None
        self.parameter_editor = None
        self._editors = {}
        self._parameter_inputs = None
        self._initial_parameters = None
        self.setWindowTitle("New Analysis")
        self.resize(940, 660)
        self.layout().removeWidget(self.input_page)
        self.pages = QTabWidget(self)
        self.pages.addTab(self.input_page, icon("FolderOpen"), "Inputs")
        self.parameter_page = QWidget(self)
        self.parameter_layout = parameter_layout = QVBoxLayout(self.parameter_page)
        parameter_layout.setContentsMargins(0, 6, 0, 0)
        self.input_summary = QLabel(self.parameter_page)
        self.input_summary.setWordWrap(True)
        self.input_summary.setTextFormat(Qt.PlainText)
        self.input_summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        parameter_layout.addWidget(self.input_summary)
        self.parameter_scroll = QScrollArea(self.parameter_page)
        self.parameter_scroll.setWidgetResizable(True)
        self.parameter_scroll.setFrameShape(QScrollArea.NoFrame)
        parameter_layout.addWidget(self.parameter_scroll, 1)
        self.pages.addTab(self.parameter_page, icon("SlidersHorizontal"), "Parameters")
        self.layout().insertWidget(0, self.pages, 1)
        self.back_button = QPushButton("Back to Inputs", self)
        button_style(self.back_button, "ArrowLeft")
        self.buttons.addButton(self.back_button, QDialogButtonBox.ActionRole)
        self.back_button.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        self.pages.currentChanged.connect(self._page_changed)
        self.method_combo.currentTextChanged.connect(self._method_page_changed)
        self._method_page_changed()

    def _method_page_changed(self):
        self.pages.blockSignals(True)
        self.pages.setCurrentIndex(0)
        self.pages.blockSignals(False)
        self._sync_buttons()

    def _sync_buttons(self):
        on_parameters = self.pages.currentIndex() == 1
        self.back_button.setVisible(on_parameters)
        method = self.method_combo.currentText()
        text = ("Compare Models" if method in ("BioGeoBEARS Model Test", "biogeo-rs Model Test")
                else "Run " + method) if on_parameters else "Parameters"
        if (on_parameters and method in ("BayesTraits", "S-BayesTraits")
                and isinstance(self.parameter_editor, BayesTraitsConfigDialog)):
            text = self.parameter_editor.run_button_text()
        self.buttons.button(QDialogButtonBox.Ok).setText(text)
        self.buttons.button(QDialogButtonBox.Ok).setIcon(icon("Play" if on_parameters else "ArrowRight", "white"))

    def _validated_inputs(self):
        selection = self.check_matching()
        if selection is None:
            return None
        report = self.matching_report
        if report["only_in_tree_count"]:
            self.error_label.setText("Some tree taxa are missing or ambiguous in the matrix. Review Taxon matching before continuing.")
            return None
        selection["matching_summary"] = self.matching_text.toPlainText()
        return selection

    def _input_key(self, selection):
        profile = selection["input_profile"]
        return (selection["tree"], selection.get("range_matrix") or selection.get("trait_dataset"),
                profile["mode"], tuple(profile["source_columns"]), tuple(profile.get("area_names", [])),
                selection.get("tree_set"), tuple(sorted(selection.get("tree_set_options", {}).items())))

    def _parameters_modified(self, editor, initial):
        try:
            return asdict(editor._collect_config()) != initial
        except (ValueError, TypeError):
            return True

    def _input_matrix(self, selection):
        if selection.get("trait_dataset"):
            return deepcopy(self._matrix())
        profile = dict(selection["input_profile"])
        bits = dict(profile["rows"])
        matched = {row["source_taxon"]: row["matched_taxon"] for row in self.matching_report["mapping_rows"]}
        profile["rows"] = [(name, bits[matched[name]]) for name in self._trees[selection["tree"]].get_leaf_names()]
        return self.host._make_coded_range_matrix(profile, source_matrix=self._matrix())

    def _prepare_parameters(self):
        selection = self._validated_inputs()
        if selection is None:
            return False
        key = self._input_key(selection)
        method = selection["method"]
        cached = self._editors.get(method)
        if cached is not None and key == cached[0]:
            self._show_editor(*cached)
            return True
        if cached is not None and self._parameters_modified(cached[1], cached[2]):
            answer = QMessageBox.question(
                self, "Changed Analysis Inputs",
                "The tree, matrix, or area columns have changed.\n"
                "Reset %s parameters for these inputs? Choose No to return to Inputs and keep the previous parameter edits." % method,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return False
        matrix = self._input_matrix(selection)
        tree = self._trees[selection["tree"]]
        tree._rasp_branch_unit = self.project.object_by_id(selection["tree"]).metadata.get("branch_unit", "unknown")
        source = self.source_run if self.host._can_reuse_analysis_parameters(self.source_run, selection) else None
        editor = build_parameter_editor(self.host, selection, tree, matrix, source, self)
        editor.setWindowFlags(Qt.Widget)
        editor.setSizeGripEnabled(False)
        editor.setMinimumSize(0, 0)
        for button in editor.findChildren(QPushButton):
            button.setDefault(False)
            button.setAutoDefault(False)
        for name in ("ok_button", "cancel_button"):
            button = getattr(editor, name, None)
            if button is not None:
                button.hide()
        for box in editor.findChildren(QDialogButtonBox):
            for role in (QDialogButtonBox.Ok, QDialogButtonBox.Cancel):
                button = box.button(role)
                if button is not None:
                    box.removeButton(button)
                    button.hide()
        editor.rejected.connect(self.reject)
        if isinstance(editor, BayesTraitsConfigDialog):
            editor.result_goal_changed.connect(self._sync_buttons)
        initial = asdict(editor._collect_config())
        self._editors[method] = (key, editor, initial)
        self._show_editor(key, editor, initial)
        if cached is not None:
            cached[1].deleteLater()
        tree_item = self.project.object_by_id(selection["tree"])
        matrix_item = self.project.object_by_id(selection.get("range_matrix") or selection.get("trait_dataset"))
        lines = ["Tree: %s" % tree_item.name, "%s: %s | Columns: %s" % (
            "Trait dataset" if selection.get("trait_dataset") else "Range matrix",
            matrix_item.name, ", ".join(selection["input_profile"]["source_columns"]))]
        if selection.get("tree_set"):
            options = selection["tree_set_options"]
            lines.append("Tree set: %s | Discard: %s before / %s after | Sample: %s" % (
                self.project.object_by_id(selection["tree_set"]).name,
                options["pre_burnin"], options["post_burnin"],
                options["random_sample_size"] if options["enable_random_sampling"] else "all"))
        editor.setProperty("inputSummary", "\n".join(lines))
        self.input_summary.setText("\n".join(lines))
        self.error_label.clear()
        return True

    def _show_editor(self, key, editor, initial):
        old = self.parameter_scroll.takeWidget()
        if old is not None:
            old.hide()
            old.setParent(self)
        self.parameter_scroll.setWidget(editor)
        editor.show()
        self.parameter_editor = editor
        if self.method_combo.currentText() == "DEC":
            self.dec_editor = editor
        self._parameter_inputs = key
        self._initial_parameters = initial
        self.input_summary.setText(editor.property("inputSummary") or "")

    def _page_changed(self, index):
        if index == 1:
            try:
                ready = self._prepare_parameters()
            except Exception as exc:
                self.error_label.setText("Cannot configure %s: %s" % (self.method_combo.currentText(), exc))
                ready = False
            if not ready:
                self.pages.blockSignals(True)
                self.pages.setCurrentIndex(0)
                self.pages.blockSignals(False)
        self._sync_buttons()

    def accept(self):
        if self.pages.currentIndex() == 0:
            self.pages.setCurrentIndex(1)
            return
        selection = self._validated_inputs()
        if selection is None:
            self.pages.setCurrentIndex(0)
            return
        try:
            if self._input_key(selection) != self._parameter_inputs:
                self.pages.setCurrentIndex(0)
                return
            config = collect_parameter_config(self.parameter_editor)
            if config is None:
                self.error_label.clear()
                return
            from domain.services.tree_branch_scale import require_time_tree, has_time_periods
            dtt = selection["method"] in ("DTT", "S-DTT")
            stratified = has_time_periods(config)
            if dtt or stratified:
                units = set()
                for role in ("tree", "tree_set"):
                    if selection.get(role):
                        unit = self.project.object_by_id(selection[role]).metadata.get("branch_unit", "unknown")
                        require_time_tree(unit, self._trees[selection["tree"]] if role == "tree" else None,
                                          confirmed=dtt and config.dated_tree_confirmed)
                        units.add(unit)
                if {"Ma", "years"}.issubset(units) or (dtt and "years" in units and config.time_unit == "Ma"):
                    raise ValueError("The selected inputs and analysis must use the same time unit.")
            if selection["method"] == "DEC":
                if not Path(self.host.dec_service.runner.resolve_engine_path()).is_file():
                    raise ValueError("lagrange-ng.exe was not found. Restore the bundled DEC engine before running.")
                report = self.host.preflight_validation_service.validate_range_analysis(
                    method_name="DEC", tree=self._trees[selection["tree"]],
                    matrix=self._input_matrix(selection), config=config)
                if report.blockers:
                    raise ValueError("\n".join(issue.message for issue in report.blockers[:12]))
            if isinstance(self.parameter_editor, BayAreaConfigDialog):
                if not self.parameter_editor._confirm_independence_usage(config):
                    return
                if not self.parameter_editor._confirm_distance_coordinates(config):
                    return
            self._save_range_choice(selection)
        except Exception as exc:
            self.error_label.setText("Invalid %s parameters: %s" % (selection["method"], exc))
            return
        self._selection = selection
        self.prepared_config = config
        if selection["method"] == "DEC":
            self.configured_dec = config
        QDialog.accept(self)
