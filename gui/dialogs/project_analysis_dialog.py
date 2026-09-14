"""A single configuration window, initially covering the DEC workflow."""
import json
from copy import deepcopy
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton,
    QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from domain.models.sdec_config import SDECConfig
from gui.dialogs.dec_config_dialog import DECConfigDialog
from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
from gui.icons import icon
from gui.presentation import button_style


class ProjectAnalysisDialog(ProjectAnalysisInputsDialog):
    def __init__(self, host, method="", defaults=None, source_run=None):
        super().__init__(host, method=method, defaults=defaults)
        self.source_run = source_run
        self.configured_dec = None
        self.dec_editor = None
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
        if self.method_combo.currentText() == "DEC":
            if self.pages.count() == 1:
                self.pages.addTab(self.parameter_page, icon("SlidersHorizontal"), "Parameters")
        elif self.pages.count() > 1:
            self.pages.removeTab(1)
        self.pages.blockSignals(False)
        self._sync_buttons()

    def _sync_buttons(self):
        on_parameters = self.pages.currentIndex() == 1
        self.back_button.setVisible(on_parameters)
        text = ("Run DEC" if on_parameters else "Parameters") if self.method_combo.currentText() == "DEC" else "Configure Analysis..."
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
        return (selection["tree"], selection["range_matrix"], profile["mode"],
                tuple(profile["source_columns"]), tuple(profile["area_names"]))

    def _parameters_modified(self):
        try:
            return self.dec_editor._collect_config().to_preset_dict() != self._initial_parameters
        except (ValueError, TypeError):
            return True

    def _input_matrix(self, selection):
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
        if self.dec_editor is not None and key == self._parameter_inputs:
            return True
        if self.dec_editor is not None and self._parameters_modified():
            answer = QMessageBox.question(
                self, "Changed Analysis Inputs",
                "The tree, matrix, or area columns have changed.\n"
                "Reset DEC parameters for these inputs? Choose No to return to Inputs and keep the previous parameter edits.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return False
        matrix = self._input_matrix(selection)
        tree = self._trees[selection["tree"]]
        _leaf, distance = tree.get_farthest_leaf()
        root_age = "%g" % float(distance) if float(distance) > 0 else ""
        config = None
        if self.host._can_reuse_analysis_parameters(self.source_run, selection):
            config = SDECConfig.from_preset_json_text(
                json.dumps(self.source_run.requested_config), area_names=matrix.state_columns)
        editor = DECConfigDialog(
            area_names=matrix.state_columns, taxon_names=list(self._matrix().taxa_names),
            taxon_ranges=matrix.range_taxon_ranges, root_age=root_age,
            config=deepcopy(config), parent=self)
        editor.setWindowFlags(Qt.Widget)
        editor.setSizeGripEnabled(False)
        editor.ok_button.setDefault(False)
        editor.ok_button.setAutoDefault(False)
        editor.ok_button.hide()
        editor.cancel_button.hide()
        editor.rejected.connect(self.reject)
        initial = editor._collect_config().to_preset_dict()
        old = self.parameter_scroll.takeWidget()
        self.parameter_scroll.setWidget(editor)
        if old is not None:
            old.deleteLater()
        self.dec_editor = editor
        self._parameter_inputs = key
        self._initial_parameters = initial
        tree_item = self.project.object_by_id(selection["tree"])
        matrix_item = self.project.object_by_id(selection["range_matrix"])
        self.input_summary.setText("Tree: %s\nRange matrix: %s | Columns: %s" % (
            tree_item.name, matrix_item.name, ", ".join(selection["input_profile"]["source_columns"])))
        self.input_summary.setToolTip("Tree: %s\nMatrix: %s" % (tree_item.relative_path, matrix_item.relative_path))
        return True

    def _page_changed(self, index):
        if index == 1:
            try:
                ready = self._prepare_parameters()
            except Exception as exc:
                self.error_label.setText("Cannot configure DEC: %s" % exc)
                ready = False
            if not ready:
                self.pages.blockSignals(True)
                self.pages.setCurrentIndex(0)
                self.pages.blockSignals(False)
        self._sync_buttons()

    def accept(self):
        if self.method_combo.currentText() != "DEC":
            super().accept()
            return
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
            config = self.dec_editor.validated_config()
            if not Path(self.host.dec_service.runner.resolve_engine_path()).is_file():
                raise ValueError("lagrange-ng.exe was not found. Restore the bundled DEC engine before running.")
            report = self.host.preflight_validation_service.validate_range_analysis(
                method_name="DEC", tree=self._trees[selection["tree"]],
                matrix=self._input_matrix(selection), config=config)
            if report.blockers:
                raise ValueError("\n".join(issue.message for issue in report.blockers[:12]))
        except Exception as exc:
            self.error_label.setText("Invalid DEC parameters: %s" % exc)
            return
        self._selection = selection
        self.configured_dec = config
        QDialog.accept(self)
