import json
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget,
    QInputDialog, QMessageBox, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from PyQt5.QtGui import QBrush, QColor, QFont

from gui.widgets.matrix_preview_table import MatrixPreviewTable
from gui.widgets.figure_preview import FigurePreview
from gui.widgets.analysis_result_summary import AnalysisResultSummary
from gui.presentation import heading_font, code_font, button_style
from gui.icons import icon
from gui.file_dialog_paths import remember_inspection
from gui.widgets.tree_graph_panel import TreeGraphPanel
from gui.widgets.project_home import ProjectHome
from infrastructure.tree.ete_renderer import EteTreeRenderer
from visualization.renderers.diva_result_renderer import DivaResultRenderer
from gui.widgets.run_parameter_groups import (REGIONAL_ASSEMBLY_METHODS, parameter_groups,
                                             parameter_label, regional_parameter_groups)
from gui.widgets.regional_input_picker import RegionalInputPicker


class ProjectWorkspace(QWidget):
    """Inspect project objects without loading them into the analysis workbench."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        host.project_explorer.rename_run_requested.connect(self._rename_run)
        self.identity = ("", "")
        self._project_key = None
        self._matrix_pages = {}
        self._matrix_states = {}
        self._tree_pages = {}
        self._tree_windows = {}
        self._run_id = ""
        self._run_signature = None
        self._parameter_run = None
        self._log_directory = None
        self._raw_metadata_json = ""
        self._return_analysis = None
        self._opening_input = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        self.navigation = QWidget()
        navigation_layout = QHBoxLayout(self.navigation)
        navigation_layout.setContentsMargins(0, 0, 0, 0)
        self.return_button = QPushButton("Back to Analysis")
        button_style(self.return_button, "ArrowLeft", "accent")
        self.return_button.clicked.connect(self._back_to_analysis)
        navigation_layout.addWidget(self.return_button)
        navigation_layout.addStretch()
        layout.addWidget(self.navigation)
        self.title = QLabel("RASP5")
        self.title.setWordWrap(True)
        self.title.setFont(heading_font())
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        self.subtitle.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.subtitle.setObjectName("workspaceSubtitle")
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        from domain.services.tree_branch_scale import BRANCH_UNITS
        self.branch_units = QComboBox()
        for key, label in BRANCH_UNITS.items():
            self.branch_units.addItem("Branch units: " + label, key)
        self.branch_units.activated.connect(self._change_branch_units)
        layout.addWidget(self.branch_units, 0, Qt.AlignLeft)
        self.branch_units.hide()
        self.context_actions = host.project_explorer.context_actions
        layout.addWidget(self.context_actions)
        self.context_actions.show()
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.project_page = ProjectHome(host)
        self.project_buttons = self.project_page.project_buttons
        self.recent_label = self.project_page.recent_label
        self.recent_list = self.project_page.recent_list
        self.stack.addWidget(self.project_page)
        self.empty_workspace = QLabel("Select data or an analysis from the project tree.")
        self.empty_workspace.setObjectName("workspaceSubtitle")
        self.empty_workspace.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.empty_workspace)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.stack.addWidget(self.details)
        self.figure_preview = FigurePreview()
        self.figure_preview.setMinimumSize(100, 100)
        self.stack.addWidget(self.figure_preview)
        self._preview_pixmap = QPixmap()

        self.run_tabs = QTabWidget()
        self.stack.addWidget(self.run_tabs)
        result_page = QWidget()
        result_layout = QVBoxLayout(result_page)
        result_choice = QHBoxLayout()
        self.result_label = QLabel("Result")
        result_choice.addWidget(self.result_label)
        self.result_combo = QComboBox()
        self.result_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        result_choice.addWidget(self.result_combo, 1)
        result_layout.addLayout(result_choice)
        self.repeat_button = QPushButton("New Analysis with These Settings...")
        button_style(self.repeat_button, "RotateCcw", "accent")
        self.repeat_button.clicked.connect(lambda: host.new_project_analysis(source_run_id=self._run_id))
        self.result_text = AnalysisResultSummary()
        self.result_text.explore.connect(self._explore_histories)
        result_layout.addWidget(self.result_text, 1)
        self.run_tabs.addTab(result_page, icon("FileText", "accent"), "Results")
        self.input_page = QWidget()
        input_layout = QVBoxLayout(self.input_page)
        input_layout.addWidget(self.repeat_button, 0, Qt.AlignLeft)
        self.regional_inputs = RegionalInputPicker(self)
        self.regional_inputs.open_requested.connect(self._open_input)
        self.regional_inputs.hide()
        input_layout.addWidget(self.regional_inputs)
        self.source_scroll = QScrollArea()
        self.source_scroll.setFrameShape(QFrame.NoFrame)
        self.source_scroll.setWidgetResizable(True)
        self.source_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sources = QWidget()
        self.source_links = QVBoxLayout(sources)
        self.source_links.setContentsMargins(0, 0, 0, 0)
        self.source_scroll.setWidget(sources)
        input_layout.addWidget(self.source_scroll)
        parameter_toolbar = QHBoxLayout()
        parameter_label_widget = QLabel("Parameters")
        self.parameter_view = QComboBox()
        self.parameter_view.addItem("Configured settings", "configured")
        self.parameter_view.addItem("Run details", "recorded")
        self.parameter_view.setAccessibleName("Parameter view")
        parameter_label_widget.setBuddy(self.parameter_view)
        parameter_toolbar.addWidget(parameter_label_widget)
        parameter_toolbar.addWidget(self.parameter_view)
        parameter_toolbar.addStretch()
        input_layout.addLayout(parameter_toolbar)
        self.parameters = QTreeWidget()
        self.parameters.setHeaderLabels(["Parameter", "Value"])
        self.parameters.setColumnWidth(0, 280)
        input_layout.addWidget(self.parameters, 1)
        self.parameter_view.currentIndexChanged.connect(self._show_run_parameters)
        self.run_tabs.addTab(self.input_page, icon("SlidersHorizontal"), "Inputs and Parameters")
        self.run_record_page = QWidget()
        record_layout = QVBoxLayout(self.run_record_page)
        record_header = QHBoxLayout()
        self.record_details = QLabel()
        self.record_details.setWordWrap(True)
        self.record_details.setTextFormat(Qt.PlainText)
        self.record_details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        record_header.addWidget(self.record_details, 1)
        self.open_run_folder = QPushButton("Open Run Folder")
        button_style(self.open_run_folder, "FolderOpen")
        self.open_run_folder.clicked.connect(self._open_log_directory)
        record_header.addWidget(self.open_run_folder, 0, Qt.AlignTop)
        record_layout.addLayout(record_header)
        record_toolbar = QHBoxLayout()
        self.record_view = QComboBox()
        self.record_view.setAccessibleName("Run record view")
        self.record_view.addItem("Logs", "logs")
        self.record_view.addItem("Raw metadata", "metadata")
        record_toolbar.addWidget(self.record_view)
        self.log_combo = QComboBox()
        self.log_combo.setAccessibleName("Log file")
        self.log_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        record_toolbar.addWidget(self.log_combo, 1)
        self.copy_metadata = QPushButton("Copy JSON")
        button_style(self.copy_metadata, "FileCode")
        self.copy_metadata.setToolTip("Copy raw metadata as JSON")
        self.copy_metadata.clicked.connect(self._copy_raw_metadata)
        record_toolbar.addStretch()
        record_toolbar.addWidget(self.copy_metadata)
        record_layout.addLayout(record_toolbar)
        self.record_content = QStackedWidget()
        self.log_text = QPlainTextEdit()
        self.log_text.setFont(code_font())
        self.log_text.setReadOnly(True)
        self.log_text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.record_content.addWidget(self.log_text)
        self.raw_metadata = QPlainTextEdit()
        self.raw_metadata.setFont(code_font())
        self.raw_metadata.setReadOnly(True)
        self.raw_metadata.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.record_content.addWidget(self.raw_metadata)
        record_layout.addWidget(self.record_content, 1)
        self.run_tabs.addTab(self.run_record_page, icon("FileText"), "Run Record")
        self.result_combo.currentIndexChanged.connect(self._result_changed)
        self.result_text.result_ready.connect(self._result_statistics_ready)
        self.log_combo.currentIndexChanged.connect(self._read_log)
        self.log_timer = QTimer(self)
        self.log_timer.setInterval(1000)
        self.log_timer.timeout.connect(self._refresh_visible_record)
        self.run_tabs.currentChanged.connect(self._refresh_current_record)
        self.record_view.currentIndexChanged.connect(self._record_view_changed)
        self._record_view_changed()
        self.show_project(None)

    def _rename_run(self, identity):
        project = self.host.current_project
        run = project.run_by_id(identity) if project else None
        if run is None:
            return
        name, ok = QInputDialog.getText(self, 'Rename Analysis', 'Name', text=run.display_name or self.host.project_explorer.run_label(run))
        if not ok:
            return
        try:
            self.host.project_service.rename_analysis(project, identity, name)
        except Exception as exc:
            QMessageBox.warning(self, 'Cannot Rename Analysis', str(exc))
            return
        self.host._refresh_project_explorer()
        self._run_signature = None
        self.show_run(identity)

    def show_project(self, project):
        self.branch_units.hide()
        project_key = getattr(project, "workspace_identity", None)
        if project_key != self._project_key:
            self._clear_pages()
            self._project_key = project_key
        self.identity = ("", "")
        self._return_analysis = None
        self._update_return_action()
        self.title.setText(project.name if project else "RASP5")
        self.title.hide()
        self.subtitle.setText(project.root_path if project else "")
        self.subtitle.hide()
        self.context_actions.hide()
        if project is None:
            self.project_page.refresh_recent()
        self.stack.setCurrentWidget(self.empty_workspace if project else self.project_page)

    def _clear_pages(self):
        self._return_analysis = None
        self.log_timer.stop()
        self._run_id = ""
        self._run_signature = None
        self._parameter_run = None
        for page in list(self._matrix_pages.values()) + list(self._tree_pages.values()):
            self.stack.removeWidget(page)
            page.deleteLater()
        self._matrix_pages.clear()
        self._matrix_states.clear()
        self._tree_pages.clear()
        self.result_text.clear()
        for window in self._tree_windows.values():
            window.close()
            window.deleteLater()
        self._tree_windows.clear()

    def forget_object(self, identity):
        if self.identity == ("object", identity):
            self.show_project(self.host.current_project)
        for pages in (self._matrix_pages, self._tree_pages):
            page = pages.pop(identity, None)
            if page is not None:
                self.stack.removeWidget(page)
                page.deleteLater()
        self._matrix_states.pop(identity, None)
        window = self._tree_windows.pop(identity, None)
        if window is not None:
            window.close()
            window.deleteLater()

    def open_tree_window(self, item):
        from gui.dialogs.result_view_window import ResultViewWindow
        window = self._tree_windows.get(item.object_id)
        if window is None:
            path = self.host.project_service.resolve_object_path(self.host.current_project, item)
            parser = EteTreeRenderer()
            parser.load_tree(self.host.tree_reader.read_tree(str(path)))
            renderer = DivaResultRenderer()
            parser.get_tree()._rasp_branch_unit = item.metadata.get("branch_unit", "unknown")
            renderer.set_tree(parser.get_tree())
            renderer.set_show_branch_length(False)
            if renderer.is_large_tree():
                renderer.set_display_profile("overview")
                renderer.set_circular_enabled(True)
            window = ResultViewWindow()
            window.project_root_path = self.host.current_project.root_path
            window.set_renderer(renderer)
            window.setWindowTitle("Tree - %s" % item.name)
            self._tree_windows[item.object_id] = window
        window.show()
        window.raise_()

    def open_tree_set_window(self, item):
        from gui.dialogs.tree_set_view_dialog import TreeSetViewDialog
        window = self._tree_windows.get(item.object_id)
        if window is None:
            path = self.host.project_service.verify_object_path(self.host.current_project, item)
            window = TreeSetViewDialog(path, item.name, self, branch_unit=item.metadata.get("branch_unit", "unknown"))
            self._tree_windows[item.object_id] = window
        window.show()
        window.raise_()

    def close_tree_windows(self):
        for window in self._tree_windows.values():
            window.close()

    def selected_column(self, identity):
        table = self._matrix_pages.get(identity)
        if table is not None:
            return table.selected_trait_column()
        return self._matrix_states.get(identity, {}).get("column", "")

    def show_object(self, identity):
        self.title.show()
        self.subtitle.show()
        project = self.host.current_project
        item = project.object_by_id(identity) if project else None
        if item is None:
            return
        if self._project_key != project.workspace_identity:
            self.show_project(project)
        self.identity = ("object", identity)
        self.branch_units.setVisible(item.object_type in ("tree", "tree_set"))
        self.branch_units.setCurrentIndex(max(0, self.branch_units.findData(item.metadata.get("branch_unit", "unknown"))))
        remember_inspection(project, *self.identity)
        self._update_return_action()
        self.context_actions.show()
        self.log_timer.stop()
        self.title.setText(self.host.project_explorer.object_label(item))
        self.title.setToolTip(item.name)
        self.subtitle.setText(item.relative_path)
        if item.object_type in ("range_matrix", "trait_dataset"):
            self._show_matrix(item)
        elif item.object_type == "tree":
            self._show_tree(item)
        else:
            lines = ["Type: " + item.object_type.replace("_", " ")]
            lines += self._metadata_lines(item.metadata)
            if item.generated_by_run_id:
                run = project.run_by_id(item.generated_by_run_id)
                if run:
                    lines.append("Analysis: %s (%s)" % (run.method, run.status))
            if item.object_type in ("tree_figure", "bsm_network_layout"):
                source_id = (item.metadata.get("source_result_object_id") or
                             item.metadata.get("source_bsm_object_id") or
                             item.metadata.get("source_bsm_event_set_object_id"))
                source = project.object_by_id(source_id)
                lines.insert(1, "Source: %s" % (source.name if source else "Not linked"))
                preview = item.metadata.get("preview_path", "")
                if preview:
                    path = self.host.project_service.resolve_relative_path(project, preview)
                    self._preview_pixmap = QPixmap(str(path))
                    if not self._preview_pixmap.isNull():
                        self.subtitle.setText("Source: %s | %s" % (source.name if source else "Not linked", item.relative_path))
                        self.stack.setCurrentWidget(self.figure_preview)
                        self.figure_preview.setPixmap(self._preview_pixmap)
                        self._fit_preview()
                        return
                lines.append("\nNo preview was saved with this layout.")
            self.details.setPlainText("\n".join(lines))
            self.stack.setCurrentWidget(self.details)

    def _show_matrix(self, item):
        table = self._matrix_pages.get(item.object_id)
        if table is None:
            try:
                path = self.host.project_service.resolve_object_path(self.host.current_project, item)
                matrix = self.host.matrix_reader.read(str(path))
                table = MatrixPreviewTable()
                state = self._matrix_states.get(item.object_id, {})
                column = state.get("column", (matrix.state_columns or [""])[0])
                table.load_matrix(matrix, selected_trait_column=column, row_limit=None)
                self.stack.addWidget(table)
                self._matrix_pages[item.object_id] = table
                self._evict_matrix_pages(item.object_id)
                self.stack.setCurrentWidget(table)
                table.verticalScrollBar().setValue(state.get("scroll", 0))
                table.horizontalScrollBar().setValue(state.get("horizontal_scroll", 0))
            except (OSError, ValueError) as exc:
                self.details.setPlainText("Cannot load matrix: %s" % exc)
                self.stack.setCurrentWidget(self.details)
                return
        self.subtitle.setText("%s taxa | %s columns | %s" % (table.rowCount(), table.columnCount() - 2, item.relative_path))
        self.stack.setCurrentWidget(table)

    def _evict_matrix_pages(self, keep):
        while len(self._matrix_pages) > 3:
            identity = next(key for key in self._matrix_pages if key != keep)
            table = self._matrix_pages.pop(identity)
            self._matrix_states[identity] = {"column": table.selected_trait_column(),
                "scroll": table.verticalScrollBar().value(), "horizontal_scroll": table.horizontalScrollBar().value()}
            self.stack.removeWidget(table)
            table.deleteLater()

    def _show_tree(self, item):
        page = self._tree_pages.get(item.object_id)
        if page is not None:
            self.stack.setCurrentWidget(page)
            return
        self.details.setPlainText("Loading tree preview...")
        self.stack.setCurrentWidget(self.details)
        # Defer preview creation until selection/show events settle; obsolete selections never render.
        QTimer.singleShot(0, lambda identity=item.object_id, project_key=self._project_key:
                          self._build_tree_preview(identity, project_key))

    def _change_branch_units(self, _):
        project = self.host.current_project
        item = project.object_by_id(self.identity[1]) if project and self.identity[0] == "object" else None
        if not item or item.object_type not in ("tree", "tree_set"):
            return
        unit = self.branch_units.currentData()
        old_unit = item.metadata.get("branch_unit", "unknown")
        try:
            if item.object_type == "tree" and unit in ("Ma", "years"):
                from domain.services.tree_branch_scale import require_time_tree
                from infrastructure.biogeo_rs.input_settings import parse_engine_tree
                path = self.host.project_service.verify_object_path(project, item)
                require_time_tree(unit, parse_engine_tree(self.host.tree_reader.read_tree(str(path))))
            item.metadata["branch_unit"] = unit
            self.host.project_service.save(project)
        except Exception as exc:
            item.metadata["branch_unit"] = old_unit
            self.branch_units.setCurrentIndex(self.branch_units.findData(old_unit))
            QMessageBox.warning(self, "Branch Units", str(exc))
            return
        page = self._tree_pages.pop(item.object_id, None)
        if page is not None:
            self.stack.removeWidget(page)
            page.deleteLater()
        window = self._tree_windows.pop(item.object_id, None)
        if window is not None:
            window.close()
            window.deleteLater()
        self.show_object(item.object_id)

    def _build_tree_preview(self, identity, project_key):
        if self.identity != ("object", identity) or project_key != self._project_key:
            return
        if identity in self._tree_pages:
            self.stack.setCurrentWidget(self._tree_pages[identity])
            return
        try:
            project = self.host.current_project
            item = project.object_by_id(identity)
            path = self.host.project_service.resolve_object_path(project, item)
            parser = EteTreeRenderer()
            parser.load_tree(self.host.tree_reader.read_tree(str(path)))
            tree = parser.get_tree()
            tree._rasp_branch_unit = item.metadata.get("branch_unit", "unknown")
            tip_count = len(tree.get_leaf_names())
            renderer = DivaResultRenderer()
            renderer.set_tree(tree)
            renderer.set_display_profile("auto")
            renderer.set_circular_enabled(renderer.is_large_tree())
            renderer.set_show_leaf_name(not renderer.is_large_tree())
            renderer.set_show_branch_length(False)
            renderer.set_show_branch_support(False)
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 0, 0)
            bar = QHBoxLayout()
            bar.addWidget(QLabel("%s tips" % tip_count))
            bar.addStretch()
            graph = TreeGraphPanel()
            for text, handler in (("+", graph.zoom_in), ("-", graph.zoom_out), ("Fit", graph.fit_to_view)):
                button = QPushButton(text)
                button.setToolTip({"+": "Zoom in", "-": "Zoom out", "Fit": "Fit tree"}[text])
                button.clicked.connect(handler)
                bar.addWidget(button)
            layout.addLayout(bar)
            layout.addWidget(graph, 1)
            self.stack.addWidget(page)
            self._tree_pages[identity] = page
            self.stack.setCurrentWidget(page)
            graph.set_renderer(renderer)
            while len(self._tree_pages) > 2:
                old = next(key for key in self._tree_pages if key != identity)
                old_page = self._tree_pages.pop(old)
                self.stack.removeWidget(old_page)
                old_page.deleteLater()
        except Exception as exc:
            self.details.setPlainText("Cannot preview tree: %s" % exc)
            self.stack.setCurrentWidget(self.details)

    def show_run(self, identity):
        self.branch_units.hide()
        self.title.show()
        project = self.host.current_project
        run = project.run_by_id(identity) if project else None
        if run is None:
            return
        if self._project_key != project.workspace_identity:
            self.show_project(project)
        previous = self.identity
        self.identity = ("run", identity)
        remember_inspection(project, *self.identity)
        if not self._opening_input and previous != self.identity:
            self._return_analysis = None
        self._update_return_action()
        self.context_actions.show()
        new_run = self._run_id != identity
        self._run_id = identity
        self.repeat_button.setVisible(bool(self.host.project_explorer.analysis_method_for_run(run.method)))
        self.repeat_button.setEnabled(not self.host._project_reconstruction_running())
        self.title.setText(run.display_name or self.host.project_explorer.run_label(run))
        self.subtitle.setText("" if run.status == "completed" else self._run_status_label(run))
        self.subtitle.setVisible(bool(self.subtitle.text()))
        signature = (identity, run.status, tuple(run.output_object_ids), json.dumps(run.requested_config, sort_keys=True),
                     json.dumps(run.effective_parameters, sort_keys=True), run.error_message)
        if signature != self._run_signature:
            self._run_signature = signature
            self.result_combo.blockSignals(True)
            selected = self.host.project_explorer.result_for_run(identity)
            self.result_combo.clear()
            for result_id in run.output_object_ids:
                item = project.object_by_id(result_id)
                if item and item.object_type in self.host.project_explorer.OPENABLE_TYPES:
                    self.result_combo.addItem(self.host.project_explorer.object_label(item), result_id)
                    self.result_combo.setItemData(self.result_combo.count() - 1, item.name, Qt.ToolTipRole)
            if selected:
                self.result_combo.setCurrentIndex(max(0, self.result_combo.findData(selected.object_id)))
            self.result_combo.blockSignals(False)
            self.result_combo.setVisible(self.result_combo.count() > 1)
            self.result_label.setVisible(self.result_combo.count() > 1)
            self._fill_run_inputs(run)
        self.stack.setCurrentWidget(self.run_tabs)
        preferred = self.host.project_explorer.result_for_run(identity)
        if preferred is not None:
            index = self.result_combo.findData(preferred.object_id)
            if index >= 0 and index != self.result_combo.currentIndex():
                self.result_combo.blockSignals(True)
                self.result_combo.setCurrentIndex(index)
                self.result_combo.blockSignals(False)
        self._result_changed()
        if previous != self.identity:
            if run.status in ("running", "failed", "cancelled", "interrupted"):
                self.show_run_record()
            else:
                self.run_tabs.setCurrentIndex(0)
                if new_run:
                    self.record_view.setCurrentIndex(0)
        self._refresh_current_record()
        self.log_timer.start()

    def _result_changed(self):
        project = self.host.current_project
        run = project.run_by_id(self._run_id) if project else None
        if run is None:
            return
        identity = self.result_combo.currentData() or ""
        item = project.object_by_id(identity)
        self.host.project_explorer.set_run_output(run.run_id, identity)
        message = run.error_message
        request, warnings = None, []
        if item:
            for source in (item.metadata, run.effective_parameters):
                values = source.get("warnings") or []
                warnings.extend([values] if isinstance(values, str) else values)
            try:
                request = self._result_request(project, run, item)
            except (OSError, ValueError) as exc:
                message = "Cannot read result table: %s" % exc
        elif not message:
            message = ("Analysis in progress." if run.status == "running" else
                       "No result was produced.")
        self._set_raw_metadata({"run_id": run.run_id, "method": run.method,
                                "input_object_ids": run.input_object_ids,
                                "result_metadata": item.metadata if item else {},
                                "result_statistics": (self.result_text.statistics
                                    if self.result_text._key and self.result_text._key[0] ==
                                    (project.project_id, run.run_id, identity) else {}),
                                "requested_config": run.requested_config,
                                "effective_parameters": run.effective_parameters})
        self.result_text.load_request((project.project_id, run.run_id, identity),
                                      request, message, warnings)
        self._result_statistics_ready(self.result_text._key, self.result_text.statistics)

    def _explore_histories(self, operation, options):
        project = self.host.current_project
        identity = self.result_combo.currentData()
        key = self.result_text._key
        if (not project or not key or key[0] != (project.project_id, self._run_id, identity)
                or self.host._analysis_input_change_blocked()):
            return
        item = project.object_by_id(identity)
        if item is None or item.object_type not in ('biogeo_rs_bsm', 'biogeo_rs_sources'):
            return
        if operation == 'events':
            self.host._open_project_biogeo_rs_bsm_events(item, **options)
        elif operation == 'network':
            self.host._open_project_bsm_network(identity)
        elif operation == 'allocate' and item.object_type == 'biogeo_rs_bsm':
            self.host._start_biogeo_rs_sources(item)

    def _result_statistics_ready(self, key, statistics):
        project = self.host.current_project
        selected = (project.project_id, self._run_id, self.result_combo.currentData() or "") if project else None
        if not key or key[0] != selected:
            return
        raw = json.loads(self._raw_metadata_json or "{}")
        if raw.get("result_statistics") != statistics:
            raw["result_statistics"] = statistics
            self._set_raw_metadata(raw)

    def _set_raw_metadata(self, payload):
        raw = json.dumps(payload, ensure_ascii=False, indent=2)
        # Keep JSON valid and lossless when Qt normalizes these characters in text selections.
        raw = raw.replace("\u00a0", r"\u00a0").replace("\u2028", r"\u2028").replace("\u2029", r"\u2029")
        if raw != self._raw_metadata_json:
            self._raw_metadata_json = raw
            self.raw_metadata.setPlainText(raw)

    def _result_request(self, project, run, item):
        service = self.host.project_service
        request = {"root": project.root_path, "type": item.object_type,
                   "path": str(service.resolve_object_path(project, item)),
                   "metadata": dict(item.metadata)}
        if item.object_type == "regional_assembly_result":
            request["registered_sha256"] = item.sha256
        for identity in run.input_object_ids:
            source = project.object_by_id(identity)
            if source and source.object_type == "tree":
                request["tree_path"] = str(service.resolve_object_path(project, source))
                break
        nodes_path = item.metadata.get("nodes_tree_path")
        if nodes_path:
            request["nodes_tree_path"] = str(service.resolve_relative_path(project, nodes_path))
        if item.object_type == "bsm_event_set" and item.metadata.get("source_output_json_path"):
            request["bsm_output_path"] = str(service.resolve_relative_path(
                project, item.metadata["source_output_json_path"]))
        return request

    def _fill_run_inputs(self, run):
        while self.source_links.count():
            item = self.source_links.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        project = self.host.current_project
        inputs = [project.object_by_id(identity) for identity in run.input_object_ids]
        inputs = [item for item in inputs if item is not None]
        regional = run.method in REGIONAL_ASSEMBLY_METHODS
        self.regional_inputs.set_inputs(inputs if regional else [])
        for item in ([] if regional else inputs):
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            name = QLabel("%s: %s" % (item.object_type.replace("_", " ").title(), item.name))
            name.setTextFormat(Qt.PlainText)
            name.setWordWrap(True)
            row_layout.addWidget(name, 1)
            button = QPushButton("Open")
            button.setAccessibleName("Open %s" % item.name)
            button.setToolTip(item.relative_path)
            button.clicked.connect(lambda _checked=False, value=item.object_id: self._open_input(value))
            row_layout.addWidget(button)
            self.source_links.addWidget(row)
        if run.method == "Import BioGeoBEARS BSM":
            self.source_links.addWidget(QLabel("Imported result; no reconstruction linked"))
        has_sources = bool(self.source_links.count())
        self.source_links.addStretch()
        self.source_scroll.setVisible(has_sources)
        self.source_scroll.setFixedHeight(min(self.source_links.sizeHint().height(), 132))
        self.source_scroll.verticalScrollBar().setValue(0)
        changed_run = self._parameter_run is None or self._parameter_run.run_id != run.run_id
        self._parameter_run = run
        if changed_run:
            self.parameter_view.blockSignals(True)
            self.parameter_view.setCurrentIndex(0 if run.requested_config or not run.effective_parameters else 1)
            self.parameter_view.blockSignals(False)
        self._show_run_parameters()

    def _show_run_parameters(self):
        self.parameters.clear()
        run = self._parameter_run
        if run is None:
            return
        recorded = self.parameter_view.currentData() == "recorded"
        values = run.effective_parameters if recorded else run.requested_config
        groups = (regional_parameter_groups(values) if run.method in REGIONAL_ASSEMBLY_METHODS
                  else parameter_groups(values))
        for title, entries in groups:
            group = QTreeWidgetItem([title, ""])
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            self.parameters.addTopLevelItem(group)
            group.setFirstColumnSpanned(True)
            group.setBackground(0, QBrush(QColor("#e7eef0")))
            for key, value in entries:
                self._parameter_row(key, value, group)
            group.setExpanded(title != "Per-clade settings" and (title != "Additional fields" or len(groups) == 1))
        if recorded:
            project = self.host.current_project
            for identity in run.output_object_ids:
                item = project.object_by_id(identity)
                if item and item.object_type == "taxon_audit":
                    self._parameter_row("Taxon matching report", item.relative_path)
        if not self.parameters.topLevelItemCount():
            text = "No run details saved" if recorded else "No configured settings saved"
            item = QTreeWidgetItem([text, ""])
            self.parameters.addTopLevelItem(item)
            item.setFirstColumnSpanned(True)

    def _open_input(self, identity):
        if self._return_analysis is None:
            self._return_analysis = (self._project_key, self._run_id,
                                     self.run_tabs.currentIndex(), self.parameters.verticalScrollBar().value(),
                                     self.parameter_view.currentIndex(), identity)
        self._opening_input = True
        try:
            self.host.project_explorer.select_object(identity)
        finally:
            self._opening_input = False

    def _update_return_action(self):
        saved = self._return_analysis
        project = self.host.current_project
        run = project.run_by_id(saved[1]) if saved and project and saved[0] == project.workspace_identity else None
        self.return_button.setVisible(run is not None)
        self.navigation.setVisible(run is not None)
        if run:
            self.return_button.setToolTip("Return to %s - %s" % (run.method, run.started_at))
        else:
            self._return_analysis = None

    def _back_to_analysis(self):
        self._update_return_action()
        saved = self._return_analysis
        if saved is None:
            return
        self.host.project_explorer.select_run(saved[1])
        self.run_tabs.setCurrentIndex(saved[2])
        self.parameter_view.setCurrentIndex(saved[4])
        self.regional_inputs.select_input(saved[5])
        self.parameters.verticalScrollBar().setValue(saved[3])

    def _parameter_row(self, name, value, parent=None, *, nested=False):
        label = str(name) if nested else parameter_label(name)
        item = QTreeWidgetItem([label, ""])
        item.setToolTip(0, "%s (%s)" % (label, name) if label != name else label)
        # Stripe siblings, not visible rows: expanding a branch must not recolor its neighbors.
        if parent is not None and parent.childCount() % 2:
            stripe = self.parameters.palette().alternateBase()
            for column in range(self.parameters.columnCount()):
                item.setBackground(column, stripe)
        (parent.addChild(item) if parent is not None else self.parameters.addTopLevelItem(item))
        if isinstance(value, (dict, list, tuple)) and not value:
            item.setText(1, "0 entries")
        elif isinstance(value, (dict, list, tuple)) and len(value) > 100:
            item.setText(1, "%s entries (Run Record > Raw metadata)" % len(value))
        elif isinstance(value, dict):
            item.setText(1, "%s entries" % len(value))
            for key, child in value.items():
                self._parameter_row(key, child, item, nested=True)
        elif isinstance(value, (list, tuple)) and (
            len(value) > 12 or any(isinstance(child, (dict, list, tuple))
                                   or isinstance(child, str) and len(child) > 60 for child in value)
        ):
            item.setText(1, "%s entries" % len(value))
            for index, child in enumerate(value, 1):
                entry = str(index)
                if name in {"Input history pools", "Tree and matrix pairs"} and isinstance(child, dict) and child.get("clade"):
                    entry += ". " + str(child["clade"])
                self._parameter_row(entry, child, item, nested=True)
        elif isinstance(value, (list, tuple)):
            item.setText(1, ", ".join(str(child) for child in value))
        elif isinstance(value, bool):
            item.setText(1, "Yes" if value else "No")
        else:
            item.setText(1, str(value))
        if item.childCount():
            font = item.font(0)
            font.setWeight(QFont.DemiBold)
            item.setFont(0, font)
        item.setToolTip(1, item.text(1))

    def _metadata_lines(self, metadata):
        lines = []
        for key, value in dict(metadata or {}).items():
            if any(word in key for word in ("object_id", "sha256", "path", "manifest", "directory")) or key in (
                    "imported_from", "generated", "layout_format", "layout_version"):
                continue
            label = str(key).replace("_", " ").title()
            if isinstance(value, dict):
                lines.extend("%s / %s" % (label, line) for line in self._metadata_lines(value))
            elif isinstance(value, (list, tuple)):
                if all(not isinstance(child, (dict, list, tuple)) for child in value):
                    lines.append("%s: %s" % (label, ", ".join(str(child) for child in value)))
                else:
                    for index, child in enumerate(value):
                        if isinstance(child, dict):
                            lines.extend("%s %s / %s" % (label, index + 1, line) for line in self._metadata_lines(child))
            else:
                lines.append("%s: %s" % (label, value))
        return lines

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_preview()

    def _fit_preview(self):
        if not self._preview_pixmap.isNull() and self.figure_preview.view.auto_fit:
            self.figure_preview.view.fit_image()

    def show_run_record(self, view="logs"):
        self.record_view.setCurrentIndex(self.record_view.findData(view))
        self.run_tabs.setCurrentWidget(self.run_record_page)

    def _copy_raw_metadata(self):
        QApplication.clipboard().setText(self._raw_metadata_json)
        self.host._set_status_message("Raw metadata copied")

    def _record_view_changed(self):
        logs = self.record_view.currentData() == "logs"
        self.record_content.setCurrentWidget(self.log_text if logs else self.raw_metadata)
        self.log_combo.setVisible(logs and self.log_combo.count() > 0)
        self.copy_metadata.setVisible(not logs)
        self._refresh_current_record()

    def _refresh_visible_record(self):
        if self.run_record_page.isVisible():
            self._refresh_current_record()

    def _refresh_current_record(self):
        if (self.identity != ("run", self._run_id) or self.stack.currentWidget() is not self.run_tabs
                or self.run_tabs.currentWidget() is not self.run_record_page):
            return
        project = self.host.current_project
        run = project.run_by_id(self._run_id) if project else None
        if run is None:
            return
        self._refresh_record_details(project, run)
        if self.record_view.currentData() == "logs":
            self._refresh_log_paths(project, run)

    @staticmethod
    def _run_status_label(run):
        return run.status.replace("_", " ").capitalize()

    def _open_log_directory(self):
        directory = self._log_directory
        if not directory or not directory.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory))):
            QMessageBox.warning(self, "Run Folder Unavailable", "Could not open the analysis run folder.")

    def _refresh_record_details(self, project, run):
        directory = self.host.project_service.resolve_relative_path(project, run.run_directory) if run.run_directory else None
        self._log_directory = directory
        info = [self._run_status_label(run)]
        for label, timestamp in (("Started", run.started_at), ("Finished", run.finished_at)):
            if timestamp:
                info.append("%s: %s" % (label, timestamp.replace("T", " ", 1)))
        details = " | ".join(filter(None, info))
        if run.run_directory:
            details += "\nRun folder: " + run.run_directory
        self.record_details.setText(details)
        self.open_run_folder.setVisible(directory is not None)
        self.open_run_folder.setEnabled(bool(directory and directory.is_dir()))
        self.open_run_folder.setToolTip(str(directory) if directory else "")

    def _refresh_log_paths(self, project, run):
        root = Path(project.root_path)
        directory = self._log_directory
        candidates = [directory / "rasp.log"] if directory else []
        for value in run.log_paths:
            path = Path(value)
            candidates.append(path if path.is_absolute() else root / path)
        if directory and run.status == "running":
            candidates.extend(directory.rglob("*.log"))
        paths = []
        for path in candidates:
            if path.is_file() and path not in paths:
                paths.append(path)
        previous = self.log_combo.currentData()
        values = [str(path) for path in paths]
        if values != [self.log_combo.itemData(index) for index in range(self.log_combo.count())]:
            self.log_combo.blockSignals(True)
            self.log_combo.clear()
            for path in paths:
                base = directory if directory in path.parents else root
                label = str(path.relative_to(base)) if base in path.parents else path.name
                self.log_combo.addItem(label, str(path))
                self.log_combo.setItemData(self.log_combo.count() - 1, str(path), Qt.ToolTipRole)
            if previous in values:
                self.log_combo.setCurrentIndex(values.index(previous))
            self.log_combo.blockSignals(False)
        self.log_combo.setVisible(bool(paths))
        self._read_log()

    def _read_log(self):
        path = self.log_combo.currentData()
        text = "No log file is available for this analysis."
        if path:
            try:
                with Path(path).open("rb") as stream:
                    stream.seek(0, 2)
                    length = stream.tell()
                    stream.seek(max(0, length - 262144))
                    text = stream.read().decode("utf-8", errors="replace")
                if length > 262144:
                    text = "[Showing the last 256 KiB]\n" + text
            except OSError as exc:
                text = "Cannot read log: %s" % exc
        if self.log_text.toPlainText() != text:
            bar = self.log_text.verticalScrollBar()
            old = bar.value()
            following = old == bar.maximum()
            self.log_text.setPlainText(text)
            bar.setValue(bar.maximum() if following else old)
