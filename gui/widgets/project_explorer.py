import re

from gui.icons import icon, object_icon, status_icon
from gui.presentation import button_style, heading_font

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)


class ProjectExplorerWidget(QWidget):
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
    run_trait_requested = pyqtSignal(str)
    generate_bsm_requested = pyqtSignal(str)
    open_bsm_network_requested = pyqtSignal(str)
    attach_area_definition_requested = pyqtSignal(str, str)
    detach_area_definition_requested = pyqtSignal(str)
    export_run_requested = pyqtSignal(str)
    delete_run_requested = pyqtSignal(str)
    delete_object_requested = pyqtSignal(str)

    DATA_TYPES = {
        "tree",
        "tree_set",
        "range_matrix",
        "occurrence",
        "area_definition",
        "trait_dataset",
    }
    RESULT_TYPES = {
        "reconstruction_result",
        "taxon_audit",
        "spatial_assignment",
        "bsm_event_set",
        "trait_result",
        "model_comparison",
    }
    OPENABLE_TYPES = {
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
        "tree_figure",
    }
    RANGE_METHODS = ["DIVA", "S-DIVA", "DEC", "S-DEC", "BioGeoBEARS", "S-BioGeoBEARS", "BayArea", "BBM", "BioGeoBEARS Model Test"]
    TRAIT_METHODS = ["BayesTraits", "phytools", "ape", "S-phytools", "S-ape"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project = None
        self._can_run_analysis = False
        self._busy = False
        self._run_outputs = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        self.project_label = QLabel("No project open", self)
        self.project_label.setStyleSheet("font-weight: 600; padding: 3px;")
        layout.addWidget(self.project_label)

        self.new_analysis_button = QPushButton("New Analysis...", self)
        button_style(self.new_analysis_button, "Play", primary=True)
        self.new_analysis_button.setEnabled(False)
        self.new_analysis_button.setToolTip("Create or open a project first.")
        self.new_analysis_button.clicked.connect(self.new_analysis_requested.emit)
        layout.addWidget(self.new_analysis_button)

        self.tree = QTreeWidget(self)
        self.tree.setObjectName("projectObjects")
        self.tree.setHeaderLabels(["Object", "Status"])
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.setColumnWidth(1, max(112, self.fontMetrics().horizontalAdvance("interrupted") + 40))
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

    def refresh(self):
        selected_kind, selected_id = self._selected_identity()
        collapsed = {
            item.text(0) for item in self._walk_items()
            if item.childCount() and not item.isExpanded()
        }
        self.tree.blockSignals(True)
        self.tree.clear()
        project = self._project
        if project is None:
            self.project_label.setText("No project open")
            self.open_button.setEnabled(False)
            self.analysis_combo.setEnabled(False)
            self.run_analysis_button.setEnabled(False)
            self.downstream_button.setEnabled(False)
            self.export_run_button.setEnabled(False)
            self.delete_run_button.setEnabled(False)
            self.new_analysis_button.setEnabled(False)
            self.tree.blockSignals(False)
            return

        self.project_label.setText(project.name)
        groups = {
            "data": QTreeWidgetItem(["Data", ""]),
            "analyses": QTreeWidgetItem(["Analyses", ""]),
        }
        for key in ("data", "analyses"):
            group = groups[key]
            group.setIcon(0, icon("FolderTree" if key == "data" else "SlidersHorizontal"))
            group.setFont(0, heading_font())
            group.setFlags(group.flags() & ~Qt.ItemIsSelectable)
            self.tree.addTopLevelItem(group)

        categories = {}
        for title, types in (
            ("Trees", ("tree",)), ("Tree sets", ("tree_set",)),
            ("Range matrices", ("range_matrix",)),
            ("Spatial data", ("occurrence", "area_definition")),
            ("Traits", ("trait_dataset",)),
        ):
            category = QTreeWidgetItem([title, ""])
            category.setIcon(0, object_icon(types[0]))
            category.setFlags(category.flags() & ~Qt.ItemIsSelectable)
            groups["data"].addChild(category)
            category.setExpanded(title not in collapsed)
            for object_type in types:
                categories[object_type] = category

        run_items = {}
        for run in reversed(list(project.runs or [])):
            if run.method in ("Tree figure", "BSM network layout"):
                continue
            label = self.run_label(run)
            child = QTreeWidgetItem([label, run.status])
            child.setIcon(0, icon("SlidersHorizontal", "accent"))
            child.setIcon(1, status_icon(run.status))
            child.setData(0, Qt.UserRole, "run")
            child.setData(0, Qt.UserRole + 1, run.run_id)
            child.setToolTip(0, "%s\n%s\n%s" % (run.method, run.started_at, run.run_directory))
            child.setToolTip(1, run.status)
            groups["analyses"].addChild(child)
            child.setExpanded(label not in collapsed)
            run_items[run.run_id] = child

        for item in list(project.objects or []):
            if item.object_type in self.DATA_TYPES:
                parent = categories[item.object_type]
            elif item.object_type in ("tree_figure", "bsm_network_layout"):
                metadata = dict(item.metadata or {})
                source = project.object_by_id(metadata.get("source_result_object_id")
                    or metadata.get("source_bsm_event_set_object_id"))
                parent = run_items.get(getattr(source, "generated_by_run_id", ""), groups["analyses"])
            elif item.generated_by_run_id in run_items:
                # Result objects remain in the manifest; their run's Results page displays them.
                continue
            else:
                parent = groups["analyses"]
            label = self.object_label(item)
            child = QTreeWidgetItem([label, self._object_status(item)])
            child.setIcon(0, object_icon(item.object_type))
            child.setData(0, Qt.UserRole, "object")
            child.setData(0, Qt.UserRole + 1, item.object_id)
            child.setToolTip(0, "%s\n%s\n%s" % (item.name, item.relative_path, item.object_id))
            child.setToolTip(1, self._object_status(item))
            parent.addChild(child)

        for group in groups.values():
            group.setExpanded(True)
        analysis_enabled = bool(self._can_run_analysis and not self._busy)
        self.analysis_combo.setEnabled(analysis_enabled)
        self.run_analysis_button.setEnabled(analysis_enabled)
        restored = bool(
            selected_id and self._restore_selection(selected_kind, selected_id)
        )
        if not restored:
            self._configure_open_action("", "")
            self._configure_downstream_action("", "")
            self._configure_run_actions("", "")
        self.tree.blockSignals(False)
        if restored:
            self._on_selection_changed()
        self.set_analysis_available(self._can_run_analysis)

    def run_label(self, run):
        method = run.method
        if method.startswith("BioGeoBEARS-") and method.endswith("-BSM"):
            method = "BSM (%s)" % method[len("BioGeoBEARS-"):-len("-BSM")]
        elif method == "Spatial range encoding":
            method = "Spatial encoding"
        label = "%s - %s" % (method, run.started_at[11:16])
        matches = [candidate for candidate in self._project.runs
                   if candidate.method == run.method and candidate.started_at[11:16] == run.started_at[11:16]]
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

    def select_run(self, run_id):
        self._restore_selection("run", str(run_id or ""))

    def result_for_run(self, run_id):
        project = self._project
        run = project.run_by_id(run_id) if project else None
        if run is None:
            return None
        preferred = project.object_by_id(self._run_outputs.get(run_id, ""))
        if preferred is not None and preferred.object_id in run.output_object_ids:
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

    def _restore_selection(self, kind, identity):
        if not identity:
            return
        iterator = self._walk_items()
        for item in iterator:
            if str(item.data(0, Qt.UserRole) or "") != kind:
                continue
            if str(item.data(0, Qt.UserRole + 1) or "") != identity:
                continue
            already_selected = self.tree.currentItem() is item
            self.tree.setCurrentItem(item)
            if already_selected and not self.tree.signalsBlocked():
                self._on_selection_changed()
            return True
        if kind == "object" and self._project is not None:
            obj = self._project.object_by_id(identity)
            if obj is not None and obj.object_type in self.RESULT_TYPES:
                self._run_outputs[obj.generated_by_run_id] = identity
                return self._restore_selection("run", obj.generated_by_run_id)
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
                  "model_comparison": "Open Comparison", "reconstruction_result": "View Tree",
                  "trait_result": "Open Result", "range_matrix": "View Matrix",
                  "trait_dataset": "View Matrix", "tree_set": "View Tree Set",
                  "area_definition": "Open Spatial Data", "occurrence": "Open Spatial Data"}
        self.open_button.setText(labels.get(getattr(item, "object_type", ""), "Open"))
        self.open_button.setVisible(
            getattr(item, "object_type", "") not in ("range_matrix", "trait_dataset"))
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
        elif method in self.TRAIT_METHODS:
            self.run_trait_requested.emit(method)

    def _configure_downstream_action(self, kind, identity):
        self.downstream_button.setProperty("action", "")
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
            and metadata.get("method") == "BioGeoBEARS"
        ):
            self.downstream_button.setProperty("action", "generate_bsm")
            self.downstream_button.setText("Generate BSM")
            self.downstream_button.setEnabled(True)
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

        self.downstream_button.setVisible(self.downstream_button.isEnabled())
        action = self.downstream_button.property("action")
        self.downstream_button.setIcon(icon(
            "Play" if action == "generate_bsm" else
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
