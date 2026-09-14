import json
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QStackedWidget,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from gui.widgets.matrix_preview_table import MatrixPreviewTable
from gui.widgets.figure_preview import FigurePreview
from gui.widgets.analysis_result_summary import AnalysisResultSummary
from gui.presentation import heading_font, code_font, button_style
from gui.icons import icon
from gui.widgets.tree_graph_panel import TreeGraphPanel
from infrastructure.tree.ete_renderer import EteTreeRenderer
from visualization.renderers.diva_result_renderer import DivaResultRenderer


class ProjectWorkspace(QWidget):
    """Inspect project objects without loading them into the analysis workbench."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.identity = ("", "")
        self._project_id = ""
        self._matrix_pages = {}
        self._matrix_states = {}
        self._tree_pages = {}
        self._tree_windows = {}
        self._run_id = ""
        self._run_signature = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        self.title = QLabel("RASP5")
        self.title.setWordWrap(True)
        self.title.setFont(heading_font())
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        self.subtitle.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.subtitle.setObjectName("workspaceSubtitle")
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        self.context_actions = host.project_explorer.context_actions
        layout.addWidget(self.context_actions)
        self.context_actions.show()
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.project_page = QWidget()
        project_layout = QVBoxLayout(self.project_page)
        project_layout.setContentsMargins(0, 12, 0, 0)
        self.project_status = QLabel()
        self.project_status.setWordWrap(True)
        project_layout.addWidget(self.project_status)
        self.project_actions = QHBoxLayout()
        self.project_buttons = {}
        for text, callback, symbol, tone in (
            ("New Project...", host.create_rasp_project, "FolderPlus", "muted"),
            ("Open Project...", host.open_rasp_project, "FolderOpen", "muted"),
            ("Import Tree...", host.open_tree_file, "Network", "tree"),
            ("Import Range Matrix...", host.open_matrix_file, "Table2", "matrix"),
        ):
            button = QPushButton(text)
            button_style(button, symbol, tone)
            button.clicked.connect(callback)
            self.project_actions.addWidget(button)
            self.project_buttons[text] = button
        self.project_actions.addStretch()
        project_layout.addLayout(self.project_actions)
        project_layout.addStretch()
        self.stack.addWidget(self.project_page)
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
        result_layout.addWidget(self.result_text, 1)
        self.run_tabs.addTab(result_page, icon("FileText", "accent"), "Results")
        self.input_page = QWidget()
        input_layout = QVBoxLayout(self.input_page)
        input_layout.addWidget(self.repeat_button, 0, Qt.AlignLeft)
        self.source_links = QVBoxLayout()
        input_layout.addLayout(self.source_links)
        self.parameters = QTreeWidget()
        self.parameters.setHeaderLabels(["Input / parameter", "Value"])
        self.parameters.setAlternatingRowColors(True)
        self.parameters.setWordWrap(True)
        input_layout.addWidget(self.parameters, 1)
        self.run_tabs.addTab(self.input_page, icon("SlidersHorizontal"), "Inputs and Parameters")
        log_page = QWidget()
        log_layout = QVBoxLayout(log_page)
        self.log_combo = QComboBox()
        self.log_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        log_layout.addWidget(self.log_combo)
        self.log_text = QPlainTextEdit()
        self.log_text.setFont(code_font())
        self.log_text.setReadOnly(True)
        self.log_text.setLineWrapMode(QPlainTextEdit.NoWrap)
        log_layout.addWidget(self.log_text, 1)
        self.run_tabs.addTab(log_page, icon("FileText"), "Log")
        self.raw_metadata = QPlainTextEdit()
        self.raw_metadata.setFont(code_font())
        self.raw_metadata.setReadOnly(True)
        self.raw_metadata.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.run_tabs.addTab(self.raw_metadata, icon("FileCode"), "Raw Metadata")
        self.result_combo.currentIndexChanged.connect(self._result_changed)
        self.result_text.result_ready.connect(self._result_statistics_ready)
        self.log_combo.currentIndexChanged.connect(self._read_log)
        self.log_timer = QTimer(self)
        self.log_timer.setInterval(1000)
        self.log_timer.timeout.connect(self._refresh_visible_log)
        self.run_tabs.currentChanged.connect(self._refresh_visible_log)
        self.show_project(None)

    def show_project(self, project):
        project_id = getattr(project, "project_id", "")
        if project_id != self._project_id:
            self._clear_pages()
            self._project_id = project_id
        self.identity = ("", "")
        self.title.setText(project.name if project else "RASP5")
        self.subtitle.setText(project.root_path if project else "No project open")
        self.context_actions.hide()
        self.project_buttons["Import Tree..."].setVisible(True)
        self.project_buttons["Import Range Matrix..."].setVisible(True)
        self.project_buttons["New Project..."].setVisible(project is None)
        self.project_buttons["Open Project..."].setVisible(project is None)
        self.project_status.setText("No input data imported." if project else "No project open.")
        if project and project.objects:
            data_count = sum(item.object_type in self.host.project_explorer.DATA_TYPES for item in project.objects)
            figure_count = sum(item.object_type in ("tree_figure", "bsm_network_layout") for item in project.objects)
            analysis_count = sum(run.method not in ("Tree figure", "BSM network layout") for run in project.runs)
            self.project_status.setText("%s datasets | %s analyses | %s saved figures" %
                                        (data_count, analysis_count, figure_count))
        self.stack.setCurrentWidget(self.project_page)

    def _clear_pages(self):
        self.log_timer.stop()
        self._run_id = ""
        self._run_signature = None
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

    def close_tree_windows(self):
        for window in self._tree_windows.values():
            window.close()

    def selected_column(self, identity):
        table = self._matrix_pages.get(identity)
        if table is not None:
            return table.selected_trait_column()
        return self._matrix_states.get(identity, {}).get("column", "")

    def show_object(self, identity):
        project = self.host.current_project
        item = project.object_by_id(identity) if project else None
        if item is None:
            return
        if self._project_id != project.project_id:
            self.show_project(project)
        self.identity = ("object", identity)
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
                source_id = item.metadata.get("source_result_object_id") or item.metadata.get("source_bsm_event_set_object_id")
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
        QTimer.singleShot(0, lambda identity=item.object_id, project_id=self._project_id:
                          self._build_tree_preview(identity, project_id))

    def _build_tree_preview(self, identity, project_id):
        if self.identity != ("object", identity) or project_id != self._project_id:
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
            tip_count = len(tree.get_leaf_names())
            renderer = DivaResultRenderer()
            renderer.set_tree(tree)
            renderer.set_display_profile("overview" if tip_count >= 500 else "detailed")
            renderer.set_circular_enabled(tip_count >= 500)
            renderer.set_show_leaf_name(tip_count < 500)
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
        project = self.host.current_project
        run = project.run_by_id(identity) if project else None
        if run is None:
            return
        if self._project_id != project.project_id:
            self.show_project(project)
        previous = self.identity
        self.identity = ("run", identity)
        self.context_actions.show()
        self._run_id = identity
        self.repeat_button.setVisible(run.method in (self.host.project_explorer.RANGE_METHODS + self.host.project_explorer.TRAIT_METHODS))
        self.repeat_button.setEnabled(not self.host._project_reconstruction_running())
        self.title.setText(run.method)
        self.subtitle.setText("%s | %s | %s" % (run.status, run.started_at.replace("T", " ")[:19], run.run_directory))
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
            self.run_tabs.setCurrentIndex(2 if run.status in ("running", "failed", "cancelled", "interrupted") else 0)
        self._refresh_log_paths(run)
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
        raw = json.dumps({"run_id": run.run_id, "method": run.method,
                          "input_object_ids": run.input_object_ids,
                          "result_metadata": item.metadata if item else {},
                          "result_statistics": (self.result_text.statistics
                              if self.result_text._key and self.result_text._key[0] ==
                              (project.project_id, run.run_id, identity) else {}),
                          "requested_config": run.requested_config,
                          "effective_parameters": run.effective_parameters}, ensure_ascii=False, indent=2)
        if raw != self.raw_metadata.toPlainText():
            self.raw_metadata.setPlainText(raw)
        self.result_text.load_request((project.project_id, run.run_id, identity),
                                      request, message, warnings)
        self._result_statistics_ready(self.result_text._key, self.result_text.statistics)

    def _result_statistics_ready(self, key, statistics):
        project = self.host.current_project
        selected = (project.project_id, self._run_id, self.result_combo.currentData() or "") if project else None
        if not key or key[0] != selected:
            return
        raw = json.loads(self.raw_metadata.toPlainText() or "{}")
        if raw.get("result_statistics") != statistics:
            raw["result_statistics"] = statistics
            self.raw_metadata.setPlainText(json.dumps(raw, ensure_ascii=False, indent=2))

    def _result_request(self, project, run, item):
        service = self.host.project_service
        request = {"root": project.root_path, "type": item.object_type,
                   "path": str(service.resolve_object_path(project, item)),
                   "metadata": dict(item.metadata)}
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
                item.widget().deleteLater()
        self.parameters.clear()
        project = self.host.current_project
        for identity in run.input_object_ids:
            item = project.object_by_id(identity)
            if item is None:
                continue
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            name = QLabel("%s: %s" % (item.object_type.replace("_", " ").title(), item.name))
            name.setWordWrap(True)
            row_layout.addWidget(name, 1)
            button = QPushButton("Open")
            button.setToolTip(item.relative_path)
            button.clicked.connect(lambda _checked=False, value=identity: self.host.project_explorer.select_object(value))
            row_layout.addWidget(button)
            self.source_links.addWidget(row)
            self._parameter_row(item.object_type.replace("_", " ").title(), item.name)
        self.source_links.addStretch()
        if run.method == "Import BioGeoBEARS BSM":
            self._parameter_row("Source analysis", "Imported result; no reconstruction linked")
        self._parameter_row("Requested parameters", run.requested_config)
        self._parameter_row("Effective parameters", run.effective_parameters)
        for identity in run.output_object_ids:
            item = project.object_by_id(identity)
            if item and item.object_type == "taxon_audit":
                self._parameter_row("Taxon matching report", item.relative_path)
        self.parameters.expandToDepth(1)
        self.parameters.setColumnWidth(0, 260)

    def _parameter_row(self, name, value, parent=None):
        item = QTreeWidgetItem([str(name).replace("_", " "), ""])
        (parent.addChild(item) if parent is not None else self.parameters.addTopLevelItem(item))
        if isinstance(value, dict):
            for key, child in value.items():
                self._parameter_row(key, child, item)
        elif isinstance(value, (list, tuple)):
            item.setText(1, ", ".join(str(child) for child in value))
        else:
            item.setText(1, str(value))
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

    def _refresh_visible_log(self):
        if self.identity != ("run", self._run_id) or not self.isVisible():
            return
        project = self.host.current_project
        run = project.run_by_id(self._run_id) if project else None
        if run and self.run_tabs.currentIndex() == 2:
            self._refresh_log_paths(run)

    def _refresh_log_paths(self, run):
        root = Path(self.host.current_project.root_path)
        directory = self.host.project_service.resolve_relative_path(self.host.current_project, run.run_directory)
        candidates = [directory / "rasp.log"]
        for value in run.log_paths:
            path = Path(value)
            candidates.append(path if path.is_absolute() else root / path)
        if run.status == "running":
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
                self.log_combo.addItem(str(path.relative_to(root)) if root in path.parents else path.name, str(path))
            if previous in values:
                self.log_combo.setCurrentIndex(values.index(previous))
            self.log_combo.blockSignals(False)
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
