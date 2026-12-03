import re

from gui.icons import icon, object_icon, status_icon
from gui.presentation import COLORS, button_style, heading_font
from gui.widgets.history_run_navigation import history_navigation

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)


class _ProjectPickerButton(QPushButton):
    def __init__(self, parent):
        super().__init__(parent)
        self._project_name = "No project open"
        self.setObjectName("projectPicker")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.set_project(None)

    def set_project(self, project):
        self._project_name = project.name if project else "No project open"
        self.setAccessibleName("Switch Project: " + self._project_name)
        self.setToolTip("Switch Project\n" + project.root_path if project else "")
        self.setEnabled(project is not None)
        self._update_text()

    def _update_text(self):
        text = self.fontMetrics().elidedText(self._project_name, Qt.ElideRight,
                                            max(0, self.contentsRect().width() - 36))
        self.setText(text.replace("&", "&&"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_text()


class _ProjectTree(QTreeWidget):
    def _folder_at(self, event):
        item = self.itemAt(event.pos())
        return item if event.button() == Qt.LeftButton and item and not (item.flags() & Qt.ItemIsSelectable) else None

    def mousePressEvent(self, event):
        folder = self._folder_at(event)
        if folder is not None:
            folder.setExpanded(not folder.isExpanded())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._folder_at(event) is not None:
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class ProjectExplorerWidget(QWidget):
    import_requested = pyqtSignal()
    new_analysis_requested = pyqtSignal()
    object_selected = pyqtSignal(str)
    run_selected = pyqtSignal(str)
    object_activated = pyqtSignal(str)
    run_diva_requested = pyqtSignal()
    run_sdiva_requested = pyqtSignal()
    run_dec_requested = pyqtSignal()
    run_sdec_requested = pyqtSignal()
    run_biogeobears_requested = pyqtSignal()
    run_sbgb_requested = pyqtSignal()
    run_bayarea_requested = pyqtSignal()
    run_bbm_requested = pyqtSignal()
    run_model_comparison_requested = pyqtSignal()
    run_rust_comparison_requested = pyqtSignal()
    run_rust_single_requested = pyqtSignal()
    run_rust_series_requested = pyqtSignal()
    run_trait_requested = pyqtSignal(str)
    generate_bsm_requested = pyqtSignal(str)
    generate_corhmm_histories_requested = pyqtSignal(str)
    open_bsm_network_requested = pyqtSignal(str)
    attach_area_definition_requested = pyqtSignal(str, str)
    detach_area_definition_requested = pyqtSignal(str)
    export_run_requested = pyqtSignal(str)
    delete_run_requested = pyqtSignal(str)
    delete_object_requested = pyqtSignal(str)
    rename_run_requested = pyqtSignal(str)

    DATA_TYPES = {
        "tree",
        "tree_set",
        "range_matrix",
        "occurrence",
        "area_definition",
        "trait_dataset",
    }
    RESULT_TYPES = {
        "regional_study_result",
        "regional_assembly_result",
        "corhmm_history_set",
        "weave_result",
        "weave_state_state_result",
        "weave_null_result",
        "trait_history_set",
        "analysis_link",
        "dtt_result",
        "reconstruction_result",
        "taxon_audit",
        "spatial_assignment",
        "bsm_event_set",
        "trait_result",
        "model_comparison",
        "biogeo_rs_bsm",
        "biogeo_rs_sources",
    }
    OPENABLE_TYPES = {
        "regional_study_result",
        "regional_assembly_result",
        "corhmm_history_set",
        "weave_result",
        "weave_state_state_result",
        "weave_null_result",
        "trait_history_set",
        "analysis_link",
        "dtt_result",
        "tree",
        "tree_set",
        "range_matrix",
        "trait_dataset",
        "occurrence",
        "area_definition",
        "spatial_assignment",
        "reconstruction_result",
        "bsm_event_set",
        "bsm_network_layout",
        "trait_result",
        "model_comparison",
        "biogeo_rs_bsm",
        "biogeo_rs_sources",
        "tree_figure",
    }
    ANALYSIS_METHOD_GROUPS = (
        ("Biogeography - Single Tree",
         ("DIVA", "DEC", "BioGeoBEARS", "biogeo-rs", "BayArea", "BBM")),
        ("Biogeography - Tree Set",
         ("S-DIVA", "S-DEC", "S-BioGeoBEARS", "S-biogeo-rs")),
        ("Biogeography - Model Comparisons", ("BioGeoBEARS Model Test", "biogeo-rs Model Test")),
        ("Traits - Single Tree", ("BayesTraits", "phytools", "corHMM")),
        ("Traits - Tree Set", ("S-BayesTraits", "S-phytools")),
        ("Trait Histories - Single Tree", ("Discrete Trait Histories",)),
        ("Trait Dynamics - Tree Set", ("S-DTT",)),
    )
    RANGE_METHODS = [method for _, methods in ANALYSIS_METHOD_GROUPS[:3] for method in methods]
    TRAIT_METHODS = [method for _, methods in ANALYSIS_METHOD_GROUPS[3:] for method in methods]

    @classmethod
    def analysis_method_for_run(cls, method):
        if method == "DTT":
            return method
        if method in cls.RANGE_METHODS + cls.TRAIT_METHODS:
            return method
        if not method.endswith("-BSM"):
            for family in ("S-BioGeoBEARS", "BioGeoBEARS", "BayArea"):
                if method.startswith(family + "-"):
                    return family
        return ""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project = None
        self._can_run_analysis = False
        self._busy = False
        self._run_outputs = {}
        self._expansion = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        self.project_picker = _ProjectPickerButton(self)
        project_header = QHBoxLayout()
        project_header.addWidget(self.project_picker, 1)
        layout.addLayout(project_header)

        self.import_button = QPushButton("Import Files...", self)
        button_style(self.import_button, "Download")
        self.import_button.clicked.connect(self.import_requested.emit)
        layout.addWidget(self.import_button)

        self.new_analysis_button = QPushButton("New Analysis...", self)
        button_style(self.new_analysis_button, "Play", primary=True)
        self.new_analysis_button.setEnabled(False)
        self.new_analysis_button.setToolTip("Create or open a project first.")
        self.new_analysis_button.clicked.connect(self.new_analysis_requested.emit)
        layout.addWidget(self.new_analysis_button)

        self.tree = _ProjectTree(self)
        self.tree.setObjectName("projectObjects")
        self.tree.setHeaderLabels(["Object", "Status"])
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(18)
        self.tree.setIconSize(QSize(17, 17))
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.setColumnWidth(1, 80)
        self.tree.setSelectionMode(QTreeWidget.SingleSelection)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemDoubleClicked.connect(self._on_item_activated)
        layout.addWidget(self.tree, 1)

        self.context_actions = QWidget(self)
        actions = QHBoxLayout(self.context_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        self.open_button = QPushButton("Open", self)
        button_style(self.open_button, "FolderOpen")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self._activate_selected)
        actions.addWidget(self.open_button)

        self.analysis_combo = QComboBox(self)
        self.analysis_combo.addItems(self.RANGE_METHODS)
        self.analysis_combo.setEnabled(False)
        self.analysis_combo.hide()

        self.run_analysis_button = QPushButton("Run", self)
        self.run_analysis_button.setEnabled(False)
        self.run_analysis_button.clicked.connect(self._run_selected_analysis)
        self.run_analysis_button.hide()

        self.downstream_button = QPushButton("", self)
        self.downstream_button.setEnabled(False)
        self.downstream_button.clicked.connect(self._run_selected_downstream_action)
        actions.addWidget(self.downstream_button)
        actions.addStretch(1)

        run_actions = actions
        self.rename_run_button = QPushButton(icon('Pencil'), '', self)
        self.rename_run_button.setToolTip('Rename analysis')
        self.rename_run_button.setAccessibleName('Rename analysis')
        self.rename_run_button.clicked.connect(lambda: self.rename_run_requested.emit(str(self.rename_run_button.property('runId') or '')))
        run_actions.addWidget(self.rename_run_button)
        self.export_run_button = QPushButton("Export Run...", self)
        button_style(self.export_run_button, "Download")
        self.export_run_button.setToolTip(
            "Package this run together with its recorded upstream inputs"
        )
        self.export_run_button.setEnabled(False)
        self.export_run_button.clicked.connect(self._export_selected_run)
        run_actions.addWidget(self.export_run_button)
        self.delete_run_button = QPushButton("Delete Run...", self)
        self.delete_run_button.setProperty("danger", True)
        button_style(self.delete_run_button, "Trash2", "error")
        self.delete_run_button.setToolTip(
            "Delete this run and the output objects it generated"
        )
        self.delete_run_button.setEnabled(False)
        self.delete_run_button.clicked.connect(self._delete_selected_run)
        run_actions.addWidget(self.delete_run_button)
        self.context_actions.hide()

    def set_project(self, project):
        if getattr(project, "workspace_identity", None) != getattr(self._project, "workspace_identity", None):
            self._expansion.clear()
            self._run_outputs.clear()
            self.tree.clear()
        self._project = project
        self.refresh()

    def set_analysis_available(self, available, methods=None):
        self._can_run_analysis = bool(available)
        if methods is not None:
            previous = self.analysis_combo.currentText()
            current = [self.analysis_combo.itemText(index) for index in range(self.analysis_combo.count())]
            if current != list(methods):
                self.analysis_combo.clear()
                self.analysis_combo.addItems(methods)
                if previous in methods:
                    self.analysis_combo.setCurrentText(previous)
        enabled = bool(
            self._project is not None and self._can_run_analysis and not self._busy
        )
        self.analysis_combo.setEnabled(enabled)
        self.run_analysis_button.setEnabled(enabled)
        self.new_analysis_button.setEnabled(self._project is not None and not self._busy)
        self.import_button.setEnabled(self._project is not None and not self._busy)
        self.new_analysis_button.setToolTip(
            "Create or open a project first." if self._project is None else
            "An analysis is running." if self._busy else "Choose or import inputs and configure a new analysis.")

    def set_busy(self, busy):
        self._busy = bool(busy)
        self.set_analysis_available(self._can_run_analysis)
        kind, identity = self._selected_identity()
        self._configure_open_action(kind, identity)
        self._configure_downstream_action(kind, identity)
        self._configure_run_actions(kind, identity)

    @staticmethod
    def _style_group(item, root_icon=None):
        item.setFlags(item.flags() & ~Qt.ItemIsSelectable)
        item.setFirstColumnSpanned(True)
        font = heading_font()
        if root_icon is None:
            item.setIcon(0, icon("FolderClosed"))
            item.setForeground(0, QBrush(QColor(COLORS["muted"])))
        else:
            item.setIcon(0, icon(root_icon))
            item.setBackground(0, QBrush(QColor("#e7eef0")))
            item.setSizeHint(0, QSize(-1, 30))
        item.setFont(0, font)

    def refresh(self):
        selected_kind, selected_id = self._selected_identity()
        self._expansion.update({item.data(0, Qt.UserRole + 2): item.isExpanded()
                                for item in self._walk_items()
                                if item.childCount() and item.data(0, Qt.UserRole + 2)})
        self.tree.blockSignals(True)
        self.tree.clear()
        project = self._project
        self.project_picker.set_project(project)
        if project is None:
            self.open_button.setEnabled(False)
            self.analysis_combo.setEnabled(False)
            self.run_analysis_button.setEnabled(False)
            self.downstream_button.setEnabled(False)
            self.export_run_button.setEnabled(False)
            self.delete_run_button.setEnabled(False)
            self.new_analysis_button.setEnabled(False)
            self.tree.blockSignals(False)
            return

        groups = {
            "data": QTreeWidgetItem(["Data", ""]),
            "analyses": QTreeWidgetItem(["Analyses", ""]),
        }
        for key in ("data", "analyses"):
            group = groups[key]
            self.tree.addTopLevelItem(group)
            self._style_group(group, "FolderTree" if key == "data" else "ChartNoAxesCombined")
            group.setData(0, Qt.UserRole + 2, "root:" + key)

        categories = {}
        for title, types in (
            ("Trees", ("tree",)), ("Tree sets", ("tree_set",)),
            ("Range matrices", ("range_matrix",)),
            ("Spatial data", ("occurrence", "area_definition")),
            ("Traits", ("trait_dataset",)),
        ):
            category = QTreeWidgetItem([title, ""])
            groups["data"].addChild(category)
            self._style_group(category)
            category.setData(0, Qt.UserRole + 2, "data:" + title)
            category.setExpanded(self._expansion.get("data:" + title, True))
            for object_type in types:
                categories[object_type] = category

        run_items = {}
        analysis_groups = {}

        def analysis_group(title):
            if title not in analysis_groups:
                group = QTreeWidgetItem([title, ""])
                group.setData(0, Qt.UserRole + 2, "analysis:" + title)
                groups["analyses"].addChild(group)
                group.setExpanded(self._expansion.get("analysis:" + title, False))
                analysis_groups[title] = group
            return analysis_groups[title]

        runs = [run for run in reversed(project.runs or [])
                if run.method not in ("Tree figure", "BSM network layout")]
        presentations = {run.run_id: self._run_presentation(run) for run in runs}
        history_rows = history_navigation(project, {
            key: kind for key, (group, kind, _) in presentations.items()
            if group == "Biogeographic Histories"})
        history_labels = {key: label for key, _, label in history_rows}
        for run in runs:
            category, result_type, result_kind = presentations[run.run_id]
            label = history_labels.get(run.run_id) or self.run_label(run)
            status = {'completed': '', 'interrupted': 'Stopped', 'cancelled': 'Stopped'}.get(
                run.status, run.status.title())
            child = QTreeWidgetItem([label, status])
            child.setIcon(0, object_icon(result_type, result_kind=result_kind))
            child.setIcon(1, status_icon(run.status))
            child.setData(0, Qt.UserRole, "run")
            child.setData(0, Qt.UserRole + 1, run.run_id)
            inputs = [project.object_by_id(identity) for identity in run.input_object_ids]
            child.setToolTip(0, "%s\n%s\n%s\nInputs: %s\n%s" % (
                label, run.method, run.started_at, ", ".join(item.name for item in inputs if item), run.run_directory))
            child.setToolTip(1, run.status)
            child.setData(1, Qt.AccessibleTextRole, run.status.title())
            if run.run_id not in history_labels:
                analysis_group(category).addChild(child)
            child.setData(0, Qt.UserRole + 2, "run:" + run.run_id)
            run_items[run.run_id] = child

        for key, parent_id, _ in history_rows:
            parent = run_items[parent_id] if parent_id else analysis_group("Biogeographic Histories")
            parent.addChild(run_items[key])

        for item in list(project.objects or []):
            if item.object_type in self.DATA_TYPES:
                parent = categories[item.object_type]
            elif item.object_type in ("tree_figure", "bsm_network_layout"):
                metadata = dict(item.metadata or {})
                source = project.object_by_id(metadata.get("source_result_object_id")
                    or metadata.get("source_bsm_object_id")
                    or metadata.get("source_bsm_event_set_object_id"))
                parent = run_items.get(getattr(source, "generated_by_run_id", ""))
                if parent is None:
                    parent = analysis_group("Saved Figures")
            elif item.generated_by_run_id in run_items:
                # Result objects remain in the manifest; their run's Results page displays them.
                continue
            else:
                parent = analysis_group("Imported Results")
            label = self.object_label(item)
            child = QTreeWidgetItem([label, self._object_status(item)])
            child.setIcon(0, object_icon(item.object_type, result_kind=(item.metadata or {}).get("result_kind")))
            child.setData(0, Qt.UserRole, "object")
            child.setData(0, Qt.UserRole + 1, item.object_id)
            child.setToolTip(0, "%s\n%s\n%s" % (item.name, item.relative_path, item.object_id))
            child.setToolTip(1, self._object_status(item))
            parent.addChild(child)

        for title, group in analysis_groups.items():
            group.setText(0, "%s (%s)" % (title, group.childCount()))
            if title == "Biogeographic Histories":
                group.setToolTip(0, "%d analyses, including %d linked source analyses" % (
                    len(history_rows), sum(parent_id is not None for _, parent_id, _ in history_rows)))
        order = ("Ancestral Distributions", "Model Comparisons", "Trait Analyses",
                 "Trait Histories", "Trait Dynamics", "Biogeographic Histories",
                 "Regional Analyses", "Spatial Processing", "Other Analyses",
                 "Imported Results", "Saved Figures")
        groups["analyses"].takeChildren()
        groups["analyses"].addChildren([analysis_groups[title] for title in order if title in analysis_groups])
        for title, group in analysis_groups.items():
            self._style_group(group)
            running = any(group.child(index).text(1) == "running" for index in range(group.childCount()))
            group.setExpanded(running or self._expansion.get("analysis:" + title, False))
        for run_id, child in run_items.items():
            child.setExpanded(self._expansion.get("run:" + run_id, False))
        for key, group in groups.items():
            group.setExpanded(self._expansion.get("root:" + key, True))
        for run in runs:
            if run.status == "running":
                parent = run_items[run.run_id].parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
        analysis_enabled = bool(self._can_run_analysis and not self._busy)
        self.analysis_combo.setEnabled(analysis_enabled)
        self.run_analysis_button.setEnabled(analysis_enabled)
        expansion = [(item, item.isExpanded()) for item in self._walk_items() if item.childCount()]
        restored = bool(
            selected_id and self._restore_selection(selected_kind, selected_id, reveal=False)
        )
        # QTreeWidget may reveal ancestors when restoring the current item.
        for item, expanded in expansion:
            item.setExpanded(expanded)
        if not restored:
            self._configure_open_action("", "")
            self._configure_downstream_action("", "")
            self._configure_run_actions("", "")
        self.tree.blockSignals(False)
        if restored:
            self._on_selection_changed()
        self.set_analysis_available(self._can_run_analysis)

    def _run_presentation(self, run):
        outputs = [item for item in (self._project.object_by_id(identity)
                   for identity in run.output_object_ids) if item is not None]
        types = {item.object_type for item in outputs}
        group, result_type, result_kind = "Other Analyses", None, None
        method = run.method.lower()
        if "model_comparison" in types or "model test" in method or "comparison" in method:
            group, result_type = "Model Comparisons", "model_comparison"
        elif types.intersection({"regional_study_result", "regional_assembly_result"}) or "regional" in method:
            group, result_type = "Regional Analyses", "regional_assembly_result"
        elif "biogeo_rs_sources" in types or "source attribution" in method or method == "biogeo-rs sources":
            group, result_type = "Biogeographic Histories", "biogeo_rs_sources"
        elif (types.intersection({"biogeo_rs_bsm", "bsm_event_set"}) or "bsm" in method
              or method == "biogeo-rs stochastic histories"):
            group, result_type = "Biogeographic Histories", "bsm_event_set"
        elif types.intersection({"trait_history_set", "corhmm_history_set"}) or "histories" in method:
            group, result_type = "Trait Histories", "trait_history_set"
        elif "dtt_result" in types or "dtt" in method:
            group, result_type = "Trait Dynamics", "dtt_result"
        elif "trait_result" in types or self.analysis_method_for_run(run.method) in self.TRAIT_METHODS:
            group, result_type = "Trait Analyses", "trait_result"
            result_kind = next(((item.metadata or {}).get("result_kind") for item in outputs
                                if item.object_type == "trait_result"), None)
        elif "reconstruction_result" in types or self.analysis_method_for_run(run.method) in self.RANGE_METHODS:
            group, result_type = "Ancestral Distributions", "reconstruction_result"
        elif "spatial_assignment" in types or "spatial" in method:
            group, result_type = "Spatial Processing", "spatial_assignment"
        elif types.intersection({"analysis_link", "weave_state_state_result"}):
            result_type = "weave_state_state_result" if "weave_state_state_result" in types else "analysis_link"
        return group, result_type, result_kind

    def run_label(self, run):
        if getattr(run, 'display_name', ''):
            return run.display_name
        method = run.method
        if method.startswith("BioGeoBEARS-") and method.endswith("-BSM"):
            method = "BSM (%s)" % method[len("BioGeoBEARS-"):-len("-BSM")]
        elif method == "Spatial range encoding":
            method = "Spatial encoding"
        stamp = run.started_at[:16].replace("T", " ")
        inputs = [self._project.object_by_id(key) for key in run.input_object_ids]
        source = next((item.name for item in inputs if item and item.object_type in ('tree', 'tree_set')), '')
        model = (run.effective_parameters or run.requested_config).get('model', '')
        model = str(model) if isinstance(model, (str, int)) else ''
        label = '%s%s%s' % (method, ' / ' + model if model and model not in method else '', ' | ' + source if source else '')
        duplicates = [candidate for candidate in self._project.runs if candidate.method == run.method]
        if len(duplicates) > 1:
            label += ' | ' + stamp
        matches = [candidate for candidate in self._project.runs
                   if candidate.method == run.method and candidate.started_at[:16] == run.started_at[:16]]
        if len(matches) > 1:
            label += " #%d" % (next(index for index, candidate in enumerate(matches)
                                    if candidate.run_id == run.run_id) + 1)
        return label

    def object_label(self, item):
        name = item.name
        run = self._project.run_by_id(item.generated_by_run_id) if self._project else None
        if run is None:
            return name
        generated_name = bool(re.search(r"run_\d{8}_\d{6}_[a-zA-Z0-9]+", name))
        if item.object_type == "tree_figure" and generated_name:
            name = "Tree figure"
        elif item.object_type == "bsm_network_layout" and name.startswith("BSM network layout "):
            name = "Map network" if item.metadata.get("resolved_layout_mode") == "map" else "Circle network"
            generated_name = True
        elif generated_name:
            name = re.sub(r"\s*run_\d{8}_\d{6}_[a-zA-Z0-9]+", "", name).strip()
            if name == "Spatial range matrix":
                name = "Spatial matrix"
        if generated_name:
            name += " - " + run.started_at[11:16]
            duplicates = [candidate for candidate in self._project.objects
                          if candidate.object_type == item.object_type and candidate.generated_by_run_id
                          and self._project.run_by_id(candidate.generated_by_run_id) is not None
                          and self._project.run_by_id(candidate.generated_by_run_id).started_at[11:16] == run.started_at[11:16]]
            if len(duplicates) > 1:
                name += " #%d" % (next(index for index, candidate in enumerate(duplicates)
                                       if candidate.object_id == item.object_id) + 1)
        return name

    def select_object(self, object_id):
        self._restore_selection("object", str(object_id or ""))

    def restore_inspection(self, kind, identity):
        if kind in ("object", "run") and identity:
            return self._restore_selection(kind, identity)
        return False

    def select_run(self, run_id):
        self._restore_selection("run", str(run_id or ""))

    def result_for_run(self, run_id):
        project = self._project
        run = project.run_by_id(run_id) if project else None
        if run is None:
            return None
        preferred = project.object_by_id(self._run_outputs.get(run_id, ""))
        if (preferred is not None and preferred.object_type in self.OPENABLE_TYPES
                and preferred.object_id in run.output_object_ids):
            return preferred
        outputs = [project.object_by_id(value) for value in run.output_object_ids]
        outputs = [item for item in outputs if item is not None and item.object_type in self.OPENABLE_TYPES]
        return next((item for item in outputs if item.object_type == "model_comparison"),
                    outputs[0] if outputs else None)

    def set_run_output(self, run_id, object_id):
        self._run_outputs[run_id] = object_id
        kind, identity = self._selected_identity()
        self._configure_open_action(kind, identity)
        self._configure_downstream_action(kind, identity)

    def _action_object(self, kind, identity):
        if self._project is None:
            return None
        return self.result_for_run(identity) if kind == "run" else self._project.object_by_id(identity)

    def _object_status(self, item):
        metadata = dict(item.metadata or {})
        if item.object_type == "tree" and metadata.get("tip_count") is not None:
            return "%s tips" % metadata.get("tip_count")
        if item.object_type == "tree_set" and metadata.get("tree_count") is not None:
            return "%s trees" % metadata.get("tree_count")
        if item.object_type in ("range_matrix", "trait_dataset") and metadata.get("row_count") is not None:
            return "%s taxa" % metadata.get("row_count")
        if item.object_type == "occurrence" and metadata.get("record_count") is not None:
            return "%s rows" % metadata.get("record_count")
        if item.object_type == "area_definition" and metadata.get("area_count") is not None:
            return "%s areas" % metadata.get("area_count")
        if item.object_type == "spatial_assignment" and metadata.get("row_count") is not None:
            return "%s assignments" % metadata.get("row_count")
        if item.object_type == "bsm_event_set" and metadata.get("nummaps") is not None:
            return "%s maps" % metadata.get("nummaps")
        if item.object_type == "bsm_network_layout":
            mode = str(
                metadata.get("resolved_layout_mode", metadata.get("layout_mode", "layout"))
                or "layout"
            )
            edge_count = metadata.get("edge_count")
            return "%s edges" % edge_count if edge_count is not None else mode
        if item.generated_by_run_id:
            return "ready"
        return item.object_type.replace("_", " ")

    def _selected_identity(self):
        items = self.tree.selectedItems()
        if not items:
            return "", ""
        item = items[0]
        return str(item.data(0, Qt.UserRole) or ""), str(item.data(0, Qt.UserRole + 1) or "")

    def _restore_selection(self, kind, identity, reveal=True):
        if not identity:
            return
        iterator = self._walk_items()
        for item in iterator:
            if str(item.data(0, Qt.UserRole) or "") != kind:
                continue
            if str(item.data(0, Qt.UserRole + 1) or "") != identity:
                continue
            already_selected = self.tree.currentItem() is item
            if reveal:
                parent = item.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
            self.tree.setCurrentItem(item)
            if reveal:
                self.tree.scrollToItem(item)
            if already_selected and not self.tree.signalsBlocked():
                self._on_selection_changed()
            return True
        if kind == "object" and self._project is not None:
            obj = self._project.object_by_id(identity)
            if obj is not None and obj.object_type in self.RESULT_TYPES:
                self._run_outputs[obj.generated_by_run_id] = identity
                return self._restore_selection("run", obj.generated_by_run_id, reveal=reveal)
        return False

    def _walk_items(self):
        items = []
        pending = [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]
        while pending:
            item = pending.pop(0)
            items.append(item)
            pending[0:0] = [item.child(index) for index in range(item.childCount())]
        return items

    def _on_selection_changed(self):
        kind, identity = self._selected_identity()
        self._configure_open_action(kind, identity)
        self._configure_downstream_action(kind, identity)
        self._configure_run_actions(kind, identity)
        if kind == "object":
            self.object_selected.emit(identity)
        elif kind == "run":
            self.run_selected.emit(identity)

    def _on_item_activated(self, _item, _column):
        if self._busy:
            return
        self._activate_selected()

    def _activate_selected(self):
        if self._busy:
            return
        kind, identity = self._selected_identity()
        item = self._action_object(kind, identity)
        if item is not None:
            self.object_activated.emit(item.object_id)

    def _configure_open_action(self, kind, identity):
        item = self._action_object(kind, identity)
        labels = {"tree": "Open Tree View", "tree_figure": "Edit Figure",
                  "bsm_network_layout": "Edit Network", "bsm_event_set": "Open Events",
                  "model_comparison": "Open Comparison", "analysis_link": "Open Link",
                  "reconstruction_result": "View Tree",
                  "trait_result": "Open Result", "trait_history_set": "View Histories", "weave_result": "Open Association",
                  "corhmm_history_set": "View Histories",
                  "weave_null_result": "Open Null Simulation",
                  "weave_state_state_result": "Open State Coexistence",
                  "dtt_result": "View DTT", "range_matrix": "View Matrix",
                  "trait_dataset": "View Matrix", "tree_set": "View Tree Set",
                  "area_definition": "Open Spatial Data", "occurrence": "Open Spatial Data"}
        label = labels.get(getattr(item, "object_type", ""), "Open")
        if item is not None and item.object_type == "trait_result":
            label = ("View Model Fit" if item.metadata.get("result_kind") == "trait_model_statistics"
                     else "View Result Tree")
        self.open_button.setText(label)
        self.open_button.setVisible(
            getattr(item, "object_type", "") not in ("range_matrix", "trait_dataset", "biogeo_rs_bsm", "biogeo_rs_sources"))
        self.open_button.setIcon(object_icon(item.object_type) if item is not None else icon("FolderOpen"))
        self.open_button.setEnabled(
            bool(
                not self._busy
                and identity
                and item is not None
                and item.object_type in self.OPENABLE_TYPES
            )
        )

    def _run_selected_analysis(self):
        if self._busy or not self._can_run_analysis:
            return
        method = str(self.analysis_combo.currentText() or "")
        if method == "DIVA":
            self.run_diva_requested.emit()
        elif method == "S-DIVA":
            self.run_sdiva_requested.emit()
        elif method == "DEC":
            self.run_dec_requested.emit()
        elif method == "S-DEC":
            self.run_sdec_requested.emit()
        elif method == "BioGeoBEARS":
            self.run_biogeobears_requested.emit()
        elif method == "S-BioGeoBEARS":
            self.run_sbgb_requested.emit()
        elif method == "BayArea":
            self.run_bayarea_requested.emit()
        elif method == "BBM":
            self.run_bbm_requested.emit()
        elif method == "BioGeoBEARS Model Test":
            self.run_model_comparison_requested.emit()
        elif method == "biogeo-rs Model Test":
            self.run_rust_comparison_requested.emit()
        elif method == "S-biogeo-rs":
            self.run_rust_series_requested.emit()
        elif method == "biogeo-rs":
            self.run_rust_single_requested.emit()
        elif method in self.TRAIT_METHODS:
            self.run_trait_requested.emit(method)

    def _configure_downstream_action(self, kind, identity):
        self.downstream_button.setProperty("action", "")
        self.downstream_button.setToolTip("")
        self.downstream_button.setEnabled(False)
        self.downstream_button.setText("")
        self.downstream_button.setVisible(False)
        if self._busy or self._project is None:
            return
        item = self._action_object(kind, identity)
        if item is None:
            return
        metadata = dict(item.metadata or {})
        if (
            item.object_type == "reconstruction_result"
            and metadata.get("method") in ("BioGeoBEARS", "biogeo-rs")
        ):
            self.downstream_button.setProperty("action", "generate_bsm")
            self.downstream_button.setText("Generate BSM")
            self.downstream_button.setEnabled(True)
        elif item.object_type == "trait_result" and metadata.get("method") == "corHMM":
            from domain.models.corhmm_config import history_unavailable_reason
            run = self._project.run_by_id(item.generated_by_run_id)
            reason = history_unavailable_reason(run.effective_parameters.get("backend_version") if run else None,
                                                 run.requested_config.get("fixed_nodes") if run else None)
            self.downstream_button.setProperty("action", "generate_corhmm_histories")
            self.downstream_button.setText("Generate Histories")
            self.downstream_button.setEnabled(not reason)
            self.downstream_button.setToolTip(reason)
        elif item.object_type == "bsm_event_set":
            self.downstream_button.setProperty("action", "open_bsm_network")
            self.downstream_button.setText("Open Network")
            self.downstream_button.setEnabled(True)
        elif item.object_type == "range_matrix":
            generated_area_id = str(
                metadata.get("generated_from_area_definition_object_id", "") or ""
            )
            attached_area_id = str(
                metadata.get("attached_area_definition_object_id", "") or ""
            )
            active_area_id = str(
                self._project.active_object_ids.get("area_definition", "") or ""
            )
            if not generated_area_id and attached_area_id:
                self.downstream_button.setProperty("action", "detach_area_definition")
                self.downstream_button.setProperty("range_object_id", item.object_id)
                self.downstream_button.setText("Detach Area Map")
                self.downstream_button.setEnabled(True)

            elif not generated_area_id and active_area_id:
                self.downstream_button.setProperty("action", "attach_area_definition")
                self.downstream_button.setProperty("range_object_id", item.object_id)
                self.downstream_button.setProperty("area_object_id", active_area_id)
                self.downstream_button.setText("Attach Area Map")
                self.downstream_button.setEnabled(True)
        elif item.object_type == "area_definition":
            range_id = str(
                self._project.active_object_ids.get("range_matrix", "") or ""
            )
            range_item = self._project.object_by_id(range_id)
            range_metadata = dict(getattr(range_item, "metadata", {}) or {})
            generated_area_id = str(
                range_metadata.get("generated_from_area_definition_object_id", "") or ""
            )
            attached_area_id = str(
                range_metadata.get("attached_area_definition_object_id", "") or ""
            )
            if range_item is not None and not generated_area_id:
                self.downstream_button.setProperty("range_object_id", range_id)
                if attached_area_id == item.object_id:
                    self.downstream_button.setProperty("action", "detach_area_definition")
                    self.downstream_button.setText("Detach from Matrix")
                else:
                    self.downstream_button.setProperty("action", "attach_area_definition")
                    self.downstream_button.setProperty("area_object_id", item.object_id)
                    self.downstream_button.setText("Attach to Matrix")
                self.downstream_button.setEnabled(True)

        action = self.downstream_button.property("action")
        self.downstream_button.setVisible(self.downstream_button.isEnabled() or action == "generate_corhmm_histories")
        self.downstream_button.setIcon(icon(
            "Play" if action in ("generate_bsm", "generate_corhmm_histories") else
            "ChartNetwork" if action == "open_bsm_network" else "Map", "accent"))

    def _run_selected_downstream_action(self):
        kind, identity = self._selected_identity()
        item = self._action_object(kind, identity)
        if item is None:
            return
        identity = item.object_id
        action = str(self.downstream_button.property("action") or "")
        if action == "generate_bsm":
            self.generate_bsm_requested.emit(identity)
        elif action == "generate_corhmm_histories":
            self.generate_corhmm_histories_requested.emit(identity)
        elif action == "open_bsm_network":
            self.open_bsm_network_requested.emit(identity)
        elif action == "attach_area_definition":
            self.attach_area_definition_requested.emit(
                str(self.downstream_button.property("range_object_id") or ""),
                str(self.downstream_button.property("area_object_id") or ""),
            )
        elif action == "detach_area_definition":
            self.detach_area_definition_requested.emit(
                str(self.downstream_button.property("range_object_id") or "")
            )

    def _selected_run_id(self, kind, identity):
        if self._project is None:
            return ""
        if kind == "run":
            return identity if self._project.run_by_id(identity) is not None else ""
        if kind != "object":
            return ""
        item = self._project.object_by_id(identity)
        if item is None:
            return ""
        run_id = str(item.generated_by_run_id or "")
        return run_id if self._project.run_by_id(run_id) is not None else ""

    def _configure_run_actions(self, kind, identity):
        run_id = self._selected_run_id(kind, identity)
        run = self._project.run_by_id(run_id) if self._project is not None else None
        enabled = bool(not self._busy and run is not None and run.status != "running")
        self.rename_run_button.setProperty('runId', run_id)
        self.rename_run_button.setVisible(run is not None)
        self.rename_run_button.setEnabled(enabled)
        item = self._project.object_by_id(identity) if self._project and kind == "object" else None
        figure = item is not None and item.object_type in ("tree_figure", "bsm_network_layout")
        own_figure_run = figure and run is not None and run.method in ("Tree figure", "BSM network layout")
        self.export_run_button.setText("Export Figure Package..." if own_figure_run else
                                      "Export Source Analysis..." if figure else "Export Analysis Package...")
        data_item = item is not None and item.object_type in self.DATA_TYPES
        self.delete_run_button.setText("Delete...")
        self.export_run_button.setToolTip("Save outside the project folder. Package includes the selected outputs, linked source analyses, and input data.\n"
                                         + ("Target: %s (%s)" % (run.method, run.run_id) if run else "Select an analysis or saved figure."))
        self.delete_run_button.setToolTip(
            "Delete this imported data object and its project copy. Referenced data cannot be deleted." if data_item else
            "Remove this saved figure and its own files; keep the source analysis and input data." if own_figure_run else
            "Remove this analysis and its generated outputs. You will review the exact list before deletion.")
        self.export_run_button.setEnabled(enabled)
        self.export_run_button.setVisible(run is not None)
        self.delete_run_button.setEnabled(not self._busy and (data_item or enabled))

    def _export_selected_run(self):
        kind, identity = self._selected_identity()
        run_id = self._selected_run_id(kind, identity)
        if run_id:
            self.export_run_requested.emit(run_id)

    def _delete_selected_run(self):
        if self._busy:
            return
        kind, identity = self._selected_identity()
        item = self._project.object_by_id(identity) if self._project and kind == "object" else None
        if item is not None and item.object_type in self.DATA_TYPES:
            self.delete_object_requested.emit(identity)
            return
        run_id = self._selected_run_id(kind, identity)
        if run_id:
            self.delete_run_requested.emit(run_id)
