from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor
from copy import deepcopy
import math

from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QCheckBox,
    QComboBox,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QShortcut,
    QSplitter,
    QSpinBox,
    QStyle,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from application.services.export_service import ExportService
from application.services.result_schema_adapter import ResultSchemaAdapterFactory
from domain.services.range_state_color_mapper import RangeStateColorMapper
from gui.widgets.node_info_panel import NodeInfoPanel
from gui.widgets.tree_graph_panel import TreeGraphPanel
from gui.window_behavior import configure_resizable_window
from gui.file_dialog_paths import get_save_file_name


LINEAGE_RANGE_DYNAMICS_ENABLED = False


class ContinuousFigureGroupDialog(QDialog):
    def __init__(self, group: dict = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Continuous Trait Figure Group")
        configure_resizable_window(self)
        self._group = dict(group or {})
        self._color = str(self._group.get("color", "") or "#6d6ab1")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit(str(self._group.get("name", "") or ""), self)
        self.short_label_edit = QLineEdit(str(self._group.get("short_label", "") or ""), self)

        self.color_button = QPushButton(self)
        self.color_button.clicked.connect(self._choose_color)
        self._sync_color_button()

        taxa = list(self._group.get("taxa", []) or [])
        clade_key = str(self._group.get("clade_key", "") or "")
        self.clade_label = QLabel("%d taxa" % len(taxa), self)
        self.clade_label.setWordWrap(True)
        self.clade_label.setToolTip(clade_key)

        self.distribution_check = QCheckBox("C panel distribution", self)
        self.distribution_check.setChecked(bool(self._group.get("show_in_distribution", True)))
        self.marker_check = QCheckBox("A panel marker", self)
        self.marker_check.setChecked(bool(self._group.get("show_marker_on_tree", True)))

        form.addRow("Name:", self.name_edit)
        form.addRow("Short label:", self.short_label_edit)
        form.addRow("Color:", self.color_button)
        form.addRow("Clade:", self.clade_label)
        form.addRow("", self.distribution_check)
        form.addRow("", self.marker_check)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self)
        if color.isValid():
            self._color = str(color.name())
            self._sync_color_button()

    def _sync_color_button(self) -> None:
        self.color_button.setText(self._color)
        self.color_button.setStyleSheet(
            "QPushButton { background-color: %s; color: %s; }"
            % (self._color, self._text_color_for_background(self._color))
        )

    def _text_color_for_background(self, color: str) -> str:
        try:
            raw = str(color or "").strip().lstrip("#")
            red = int(raw[0:2], 16)
            green = int(raw[2:4], 16)
            blue = int(raw[4:6], 16)
            luminance = (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0
            return "#111111" if luminance > 0.62 else "#ffffff"
        except Exception:
            return "#ffffff"

    def group_data(self) -> dict:
        group = dict(self._group)
        group["name"] = str(self.name_edit.text() or "").strip()
        group["short_label"] = str(self.short_label_edit.text() or "").strip()
        group["color"] = self._color
        group["show_in_distribution"] = bool(self.distribution_check.isChecked())
        group["show_marker_on_tree"] = bool(self.marker_check.isChecked())
        group.setdefault("show_regime_on_branches", False)
        return group


class ResultViewWindow(QMainWindow):
    save_to_project_requested = pyqtSignal(dict, str)
    bayarea_comparison_ready = pyqtSignal(object, str, str)
    dtt_run_requested = pyqtSignal(object, object)
    dtt_cancel_requested = pyqtSignal()
    dtt_results_requested = pyqtSignal(object)
    corhmm_histories_requested = pyqtSignal(str)
    FIGURE_FORMAT = "rasp5_tree_figure"
    FIGURE_VERSION = 1
    PALETTE_FIELDS = ("state_colors", "independent_state_colors", "area_colors")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Result View[*]")
        self.resize(1200, 800)

        self.renderer = None
        self.current_result = None
        self.current_method_name = ""
        self.current_selected_clade_key = ""
        self.current_payload = None
        self.project_source_object_id = ""
        self._clean_figure = None
        self._figure_saved = False

        self.result_adapter = None
        self.standard_node_payloads = {}
        self._updating_continuous_scale_controls = False
        self._updating_tree_display_controls = False
        self._occupancy_sources = []
        self._occupancy_loader = None
        self._occupancy_id = ""
        self._occupancy_cache = {}
        self._updating_range_color_controls = False
        self._range_color_mode = "independent"
        self._node_symbol_mode = "pie"
        self._large_tree_tip_count = 0
        self._legend_dialog = None

        self.export_service = ExportService()
        self.leaf_state_map = {}
        self.analysis_context_text = ""
        self.temporal_area_records = []
        self.temporal_range_matrix = None
        self.temporal_bsm_result = None
        self.temporal_reference_tree = None
        self._temporal_playback_dialog = None

        self.tree_panel = TreeGraphPanel()
        self.node_info_panel = NodeInfoPanel()
        self.figure_group_box = self._build_figure_group_panel()
        self.figure_group_box.setVisible(False)

        self.right_panel = QWidget()
        self.right_panel.setMinimumWidth(340)
        self.right_layout = QVBoxLayout(self.right_panel)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.right_layout.setSpacing(4)
        self.right_layout.addWidget(self.node_info_panel, 4)
        self.right_layout.addWidget(self.figure_group_box, 1)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.tree_panel)
        self.splitter.addWidget(self.right_panel)
        self.splitter.setStretchFactor(0, 5)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([840, 360])
        from gui.widgets.dtt_tree_panel import DTTTreePanel
        self.dtt_panel = DTTTreePanel(self)
        self.dtt_panel.hide()
        self.dtt_panel.run_requested.connect(lambda config: self.dtt_run_requested.emit(config, self))
        self.dtt_panel.cancel_requested.connect(self.dtt_cancel_requested)
        self.dtt_panel.highlight_requested.connect(lambda key: self._set_selected_clade(key, toggle=False))
        self.clear_node_shortcut = QShortcut("Esc", self)
        self.clear_node_shortcut.activated.connect(self._clear_node_selection)
        self.tree_panel.clear_selection_requested.connect(self._clear_node_selection)
        self.analysis_splitter = QSplitter(Qt.Vertical)
        self.analysis_splitter.addWidget(self.splitter)
        self.analysis_splitter.addWidget(self.dtt_panel)
        self.analysis_splitter.setStretchFactor(0, 1)
        self.analysis_splitter.setStretchFactor(1, 1)
        self.setCentralWidget(self.analysis_splitter)

        from gui.widgets.tree_layout_editor import TreeLayoutEditor
        self.layout_editor = TreeLayoutEditor(self)
        self.layout_editor.hide()
        self.node_info_panel.color_layout.insertWidget(0, self.layout_editor.size_controls)
        self.node_info_panel.legend_layout.insertWidget(1, self.layout_editor.node_size_controls)

        self.appearance_pages = QTabWidget()
        self.appearance_pages.tabBar().setStyleSheet("QTabBar::tab { padding-left: 6px; padding-right: 6px; }")
        self.appearance_style_page = QWidget()
        self.appearance_style_page.setLayout(self.node_info_panel.color_layout)
        appearance_layout = QVBoxLayout(self.node_info_panel.appearance_tab)
        appearance_layout.setContentsMargins(0, 0, 0, 0)
        appearance_layout.addWidget(self.appearance_pages)
        self.appearance_layout_page = QWidget()
        self.appearance_pages.addTab(self.appearance_layout_page, "Layout")
        self.appearance_pages.addTab(self.appearance_style_page, "Style")
        self.appearance_labels_page = QWidget()
        label_layout = QVBoxLayout(self.appearance_labels_page)
        label_layout.setContentsMargins(0, 0, 0, 0)
        label_layout.addWidget(self.layout_editor, 1)
        self.layout_editor.setMaximumHeight(16777215)
        self.appearance_pages.addTab(self.appearance_labels_page, "Labels")

        self.appearance_scale_page = QWidget()
        scale_layout = QVBoxLayout(self.appearance_scale_page)
        time_form = QFormLayout()
        time_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.tree_root_age = QLineEdit(self)
        self.tree_root_age.setClearButtonEnabled(True)
        self.tree_root_age.setPlaceholderText("Youngest sample at age 0")
        self.tree_root_age.setToolTip("Optional age of the root in the declared time unit. Branch durations stay unchanged.")
        self.tree_root_age.editingFinished.connect(self._commit_tree_root_age)
        self.tree_root_age.textChanged.connect(self._show_time_scale_status)
        time_form.addRow("Root age", self.tree_root_age)
        self.tree_time_status = QLabel(self)
        self.tree_time_status.setWordWrap(True)
        scale_layout.addLayout(time_form)
        scale_layout.addWidget(self.tree_time_status)
        scale_layout.addStretch()
        self.appearance_pages.addTab(self.appearance_scale_page, "Scale")

        self._build_tree_settings()
        self._build_toolbar()
        self.node_info_panel.top_tabs.currentChanged.connect(self._appearance_page_changed)
        self.appearance_pages.currentChanged.connect(self._appearance_page_changed)
        self._bind_signals()
        self.figure_status = QLabel('Figure not saved')
        self.statusBar().addPermanentWidget(self.figure_status)
        self._figure_timer = QTimer(self)
        self._figure_timer.setInterval(500)
        self._figure_timer.timeout.connect(self._update_figure_status)
        self._figure_timer.start()

        self.statusBar().showMessage("Result window ready")

    def _build_toolbar(self) -> None:
        from PyQt5.QtCore import QSize
        from gui.icons import icon
        toolbar = self.addToolBar("Tree View")
        self.tree_toolbar = toolbar
        toolbar.setIconSize(QSize(18, 18))
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)

        self.save_to_project_action = QAction(icon("Save"), "Save Figure", self)
        self.save_to_project_action.setShortcut('Ctrl+S')
        self.save_to_project_action.setObjectName("saveTreeFigureToProject")
        self.save_to_project_action.setToolTip("Save an editable figure in this project. Exporting an image does not save figure settings.")
        self.save_to_project_action.setEnabled(False)
        self.save_to_project_action.triggered.connect(self._save_to_project)
        toolbar.addAction(self.save_to_project_action)
        toolbar.addSeparator()

        self.edit_layout_action = QAction("Edit Labels", self)
        self.edit_layout_action.setIcon(icon("Move"))
        self.edit_layout_action.setCheckable(True)
        self.edit_layout_action.setToolTip("Move individual text or text groups. Branch endpoints remain fixed.")
        self.edit_layout_action.toggled.connect(self._navigate_label_editor)

        self.dtt_action = QAction(icon("ChartNetwork"), "DTT", self)
        self.dtt_action.setCheckable(True)
        self.dtt_action.setVisible(False)
        self.dtt_action.toggled.connect(self._toggle_dtt)
        toolbar.addAction(self.dtt_action)
        self.corhmm_histories_action = QAction(icon("Play"), "Generate Histories", self)
        self.corhmm_histories_action.setToolTip("Sample histories from the saved corHMM fit without re-optimization")
        self.corhmm_histories_action.setVisible(False)
        self.corhmm_histories_action.triggered.connect(
            lambda: self.corhmm_histories_requested.emit(self.project_source_object_id))
        toolbar.addAction(self.corhmm_histories_action)
        for action in (self.layout_editor.undo_action, self.layout_editor.redo_action):
            toolbar.addAction(action)
            button = toolbar.widgetForAction(action)
            button.setToolButtonStyle(Qt.ToolButtonIconOnly)
            button.setToolTip(action.text())

        fit_action = QAction("Fit", self)
        fit_action.triggered.connect(self.tree_panel.fit_to_view)
        toolbar.addAction(fit_action)

        zoom_in_action = QAction("Zoom In", self)
        zoom_in_action.triggered.connect(self.tree_panel.zoom_in)
        toolbar.addAction(zoom_in_action)

        zoom_out_action = QAction("Zoom Out", self)
        zoom_out_action.triggered.connect(self.tree_panel.zoom_out)
        toolbar.addAction(zoom_out_action)

        reset_action = QAction("Reset", self)
        reset_action.triggered.connect(self.tree_panel.reset_zoom)
        toolbar.addAction(reset_action)

        for action, name in ((fit_action, "Scan"), (zoom_in_action, "ZoomIn"),
                             (zoom_out_action, "ZoomOut"), (reset_action, "RotateCcw")):
            action.setIcon(icon(name))
            action.setToolTip(action.text())
            button = toolbar.widgetForAction(action)
            button.setToolButtonStyle(Qt.ToolButtonIconOnly)
            button.setAccessibleName(action.text())

        toolbar.addSeparator()


        self.tree_detail_label = QLabel("Tree view:", self)
        self.tree_detail_combo = QComboBox(self)
        self.tree_detail_combo.addItem("Auto", "auto")
        self.tree_detail_combo.addItem("Overview", "overview")
        self.tree_detail_combo.addItem("Detailed", "detailed")
        self.tree_detail_combo.addItem("Selected node pies", "selected")
        self.tree_detail_combo.addItem("BSM branch occupancy", "occupancy")
        for index in (3, 4):
            self.tree_detail_combo.model().item(index).setEnabled(False)
        self.tree_detail_combo.setToolTip(
            "Auto: detailed below 150 tips, overview from 150 tips. Selected node pies: select a node, then pin its pie."
        )
        self.tree_detail_combo.currentIndexChanged.connect(self._on_tree_detail_changed)
        self.tree_detail_label_action = toolbar.addWidget(self.tree_detail_label)
        self.tree_detail_combo_action = toolbar.addWidget(self.tree_detail_combo)
        self.tree_detail_label_action.setVisible(False)
        self.tree_detail_combo_action.setVisible(False)
        self.pin_pie_action = toolbar.addAction(icon("MapPin"), "Pin node pie")
        self.pin_pie_action.setCheckable(True)
        self.pin_pie_action.setVisible(False)
        self.pin_pie_action.triggered.connect(self._toggle_node_pie)

        self.addToolBarBreak()
        toolbar = self.addToolBar("Result-specific tools")
        self.result_tools_toolbar = toolbar
        toolbar.setIconSize(QSize(18, 18))
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.legend_action = QAction(icon("Table2"), "Show Legend", self)
        self.legend_action.setObjectName("generateTreeLegend")
        self.legend_action.setCheckable(True)
        self.legend_action.setEnabled(False)
        self.legend_action.setToolTip("No state colors are available. Load a matrix or a reconstruction result first.")
        self.legend_action.triggered.connect(self._toggle_canvas_legend)
        self.legend_button = QToolButton(self.node_info_panel.appearance_tab)
        self.legend_button.setDefaultAction(self.legend_action)
        self.legend_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.appearance_legend_page = QWidget()
        legend_layout = QVBoxLayout(self.appearance_legend_page)
        legend_layout.addWidget(self.legend_button)
        legend_form = QFormLayout()
        self.legend_font_size = QSpinBox()
        self.legend_font_size.setRange(6, 48)
        self.legend_font_size.setValue(12)
        self.legend_columns = QSpinBox()
        self.legend_columns.setRange(1, 12)
        self.legend_columns.setValue(1)
        legend_form.addRow("Font size", self.legend_font_size)
        legend_form.addRow("Columns", self.legend_columns)
        legend_layout.addLayout(legend_form)
        self.legend_font_size.valueChanged.connect(self._change_canvas_legend_style)
        self.legend_columns.valueChanged.connect(self._change_canvas_legend_style)
        self.legend_reset_button = QPushButton(icon("RotateCcw"), "Reset Position")
        self.legend_reset_button.clicked.connect(self._reset_canvas_legend_position)
        legend_layout.addWidget(self.legend_reset_button)
        self.legend_preview_button = QPushButton(icon("FileImage"), "Export Legend Separately...")
        self.legend_preview_button.clicked.connect(self._show_tree_legend)
        legend_layout.addWidget(self.legend_preview_button)
        legend_layout.addStretch(1)
        self.appearance_pages.addTab(self.appearance_legend_page, "Legend")

        appearance_form = QFormLayout()
        appearance_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.node_symbol_label = QLabel("Node symbols:", self)
        self.node_symbol_combo = QComboBox(self)
        self.node_symbol_combo.addItem("Probability pies", "pie")
        self.node_symbol_combo.addItem("Classic rings", "ring")
        self.node_symbol_combo.setToolTip(
            "Classic rings show the same state probabilities around the result node number. "
            "Large-tree Overview keeps compact markers; choose Detailed for full rings."
        )
        self.node_symbol_combo.currentIndexChanged.connect(self._on_node_symbol_mode_changed)
        appearance_form.addRow(self.node_symbol_label, self.node_symbol_combo)

        self.range_color_label = QLabel("Range colors:", self)
        self.range_color_combo = QComboBox(self)
        self.range_color_combo.addItem("Distinct range colors", "independent")
        self.range_color_combo.addItem("BioGeoBEARS-style mix", "biogeobears")
        self.range_color_combo.addItem("Composition stripes", "composition")
        self.range_color_combo.setToolTip(
            "Choose independent range colors, BioGeoBEARS-style solid mixes, or member-area stripes."
        )
        self.range_color_combo.currentIndexChanged.connect(
            self._on_range_color_mode_changed
        )
        appearance_form.addRow(self.range_color_label, self.range_color_combo)
        self.node_info_panel.color_layout.insertLayout(0, appearance_form)
        self.appearance_detail_note = QLabel(self.node_info_panel.appearance_tab)
        self.appearance_detail_note.setWordWrap(True)
        self.appearance_detail_note.setVisible(False)
        self.node_info_panel.color_layout.insertWidget(1, self.appearance_detail_note)

        self.continuous_display_label = QLabel("Trait value scale", self)
        self.continuous_display_combo = QComboBox(self)
        self.continuous_display_combo.addItem("Analysis", "analysis")
        self.continuous_display_combo.addItem("Original", "original")
        self.continuous_display_combo.currentIndexChanged.connect(self._on_continuous_display_scale_changed)
        self.continuous_color_label = QLabel("Trait color scale", self)
        self.continuous_color_combo = QComboBox(self)
        self.continuous_color_combo.addItem("Analysis", "analysis")
        self.continuous_color_combo.addItem("Original", "original")
        self.continuous_color_combo.currentIndexChanged.connect(self._on_continuous_plot_scale_changed)
        appearance_form.addRow(self.continuous_display_label, self.continuous_display_combo)
        appearance_form.addRow(self.continuous_color_label, self.continuous_color_combo)
        self.continuous_style_controls = (self.continuous_display_label, self.continuous_display_combo,
                                          self.continuous_color_label, self.continuous_color_combo)
        for control in self.continuous_style_controls:
            control.hide()

        export_png_action = QAction("Export PNG", self)
        export_png_action.triggered.connect(self._export_png)
        export_png_action.setToolTip("Export the tree canvas, including the legend at its current position when shown.")
        export_png_action.setIcon(icon("FileImage"))
        export_button = QToolButton(self)
        export_button.setText('Export')
        export_button.setIcon(icon('Download'))
        export_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        export_button.setPopupMode(QToolButton.InstantPopup)
        self.export_menu = QMenu(export_button)
        image_menu = self.export_menu.addMenu('Image')
        data_menu = self.export_menu.addMenu('Data')
        image_menu.addAction(export_png_action)
        export_button.setMenu(self.export_menu)
        self.tree_toolbar.addWidget(export_button)

        export_svg_action = QAction("Export SVG", self)
        export_svg_action.triggered.connect(self._export_svg)
        image_menu.addAction(export_svg_action)

        export_csv_action = QAction("Export CSV", self)
        export_csv_action.triggered.connect(self._export_csv)
        data_menu.addAction(export_csv_action)

        export_node_summary_action = QAction("Export Node Summary CSV", self)
        export_node_summary_action.triggered.connect(self._export_node_summary_csv)
        data_menu.addAction(export_node_summary_action)

        export_pdf_action = QAction("Export PDF", self)
        export_pdf_action.triggered.connect(self._export_pdf)
        image_menu.addAction(export_pdf_action)

        self.export_continuous_figure_action = QAction("Experimental Figure Export", self)
        self.export_continuous_figure_action.setToolTip(
            "Experimental publication-style A/B/C export; this is separate from ancestral-state estimation."
        )
        self.export_continuous_figure_action.triggered.connect(self._export_continuous_figure)
        image_menu.addAction(self.export_continuous_figure_action)
        self.export_continuous_figure_action.setVisible(False)

        self.bayarea_comparison_action = QAction(icon("SlidersHorizontal"), "Distance Effect", self)
        self.bayarea_comparison_action.setToolTip("BayArea Savage-Dickey comparison: distance dependence versus beta = 0")
        self.bayarea_comparison_action.triggered.connect(self._open_bayarea_comparison)
        self.bayarea_comparison_action.setVisible(False)
        toolbar.addAction(self.bayarea_comparison_action)

        if LINEAGE_RANGE_DYNAMICS_ENABLED:
            toolbar.addSeparator()
            self.temporal_playback_action = QAction("Lineage Range Dynamics", self)
            self.temporal_playback_action.setToolTip(
                "Explore active lineages through tree time and compare their range composition on a linked map."
            )
            self.temporal_playback_action.triggered.connect(self._open_temporal_playback)
            self.temporal_playback_action.setEnabled(False)
            toolbar.addAction(self.temporal_playback_action)

    def _build_tree_settings(self):
        self.show_leaf_name_action = QAction("Tip names", self)
        self.show_leaf_name_action.setCheckable(True)
        self.show_leaf_name_action.setToolTip(
            "Show tip names. Crowded names appear on zoom, not as a black ring at Fit. SVG/PDF retain fine labels."
        )
        self.show_leaf_name_action.setChecked(True)
        self.show_leaf_name_action.triggered.connect(self._toggle_leaf_name)

        self.show_branch_length_action = QAction("Branch length values", self)
        self.show_branch_length_action.setCheckable(True)
        self.show_branch_length_action.setToolTip(
            "Show input branch lengths. Fine labels become readable on zoom; hover short branches for exact values."
        )
        self.show_branch_length_action.setChecked(False)
        self.show_branch_length_action.triggered.connect(self._toggle_branch_length)

        self.show_branch_support_action = QAction("Branch support", self)
        self.show_branch_support_action.setCheckable(True)
        self.show_branch_support_action.setToolTip(
            "Show supplied numeric internal-node labels/support, without rescaling. Missing support is not inferred."
        )
        self.show_branch_support_action.setChecked(False)
        self.show_branch_support_action.triggered.connect(self._toggle_branch_support)

        self.circular_tree_action = QAction("Circular Tree", self)
        self.circular_tree_action.setCheckable(True)
        self.circular_tree_action.setChecked(False)
        self.circular_tree_action.triggered.connect(self._toggle_circular_tree)

        self.tree_shape = QComboBox()
        self.tree_shape.addItem("Rectangular", False)
        self.tree_shape.addItem("Circular", True)
        def choose_shape(i):
            if bool(self.tree_shape.itemData(i)) != self.circular_tree_action.isChecked():
                self.circular_tree_action.trigger()
        self.circular_tree_action.toggled.connect(lambda checked: self.tree_shape.setCurrentIndex(int(checked)))
        self.tree_shape.activated.connect(choose_shape)

        self.branch_positioning = QComboBox()
        self.branch_mode_group = QActionGroup(self)
        self.branch_mode_actions = {}
        for mode, title in (("cladogram", "Topology only (Cladogram)"),
                            ("phylogram", "Original branch lengths (Phylogram)"),
                            ("chronogram", "Time-scaled (Chronogram)")):
            index = self.branch_positioning.count()
            self.branch_positioning.addItem(title, mode)
            action = QAction(title, self)
            action.setCheckable(True)
            self.branch_mode_group.addAction(action)
            self.branch_mode_actions[mode] = action
            def sync(a=action, i=index):
                item = self.branch_positioning.model().item(i)
                item.setEnabled(a.isEnabled())
                item.setToolTip(a.toolTip())
                if a.isChecked():
                    self.branch_positioning.setCurrentIndex(i)
            action.changed.connect(sync)
            action.triggered.connect(lambda _, m=mode: self._choose_branch_mode(m))
        self.branch_positioning.activated.connect(
            lambda i: self.branch_mode_actions[self.branch_positioning.itemData(i)].trigger())
        form = QFormLayout(self.appearance_layout_page)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.addRow("Tree shape", self.tree_shape)
        form.addRow("Branch positioning", self.branch_positioning)

        visibility = QVBoxLayout()
        visibility.setContentsMargins(6, 6, 6, 0)
        self.annotation_checks = {}
        for action in (self.show_leaf_name_action, self.show_branch_length_action, self.show_branch_support_action):
            check = QCheckBox(action.text())
            check.setChecked(action.isChecked())
            check.setToolTip(action.toolTip())
            action.toggled.connect(check.setChecked)
            def sync_check(a=action, c=check):
                c.setEnabled(a.isEnabled())
                c.setToolTip(a.toolTip())
            action.changed.connect(sync_check)
            check.clicked.connect(action.trigger)
            visibility.addWidget(check)
            self.annotation_checks[action] = check
        self.appearance_labels_page.layout().insertLayout(0, visibility)

    def _build_figure_group_panel(self):
        box = QGroupBox("Experimental Figure Groups", self)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        self.figure_group_list = QListWidget(box)
        self.figure_group_list.itemDoubleClicked.connect(self._edit_selected_figure_group)
        self.figure_group_list.currentRowChanged.connect(self._sync_figure_group_buttons)
        layout.addWidget(self.figure_group_list, 1)

        button_layout = QHBoxLayout()
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.setSpacing(4)

        self.figure_group_add_button = QPushButton("Add Selected", box)
        self.figure_group_add_button.clicked.connect(self._add_figure_group_from_selection)
        self.figure_group_edit_button = QPushButton("Edit", box)
        self.figure_group_edit_button.clicked.connect(self._edit_selected_figure_group)
        self.figure_group_delete_button = QPushButton("Delete", box)
        self.figure_group_delete_button.clicked.connect(self._delete_selected_figure_group)

        button_layout.addWidget(self.figure_group_add_button)
        button_layout.addWidget(self.figure_group_edit_button)
        button_layout.addWidget(self.figure_group_delete_button)
        layout.addLayout(button_layout)
        return box

    def _bind_signals(self) -> None:
        self.tree_panel.node_clicked.connect(self.show_node_payload)
        self.node_info_panel.state_color_changed.connect(self._on_state_color_changed)
        self.node_info_panel.node_entry_clicked.connect(self._on_node_entry_clicked)

    def set_renderer(self, renderer) -> None:
        self._configure_renderer(renderer)
        self.tree_panel.set_renderer(renderer)
        if self.current_result is None:
            self._configure_node_symbol_controls()
            self._configure_range_color_controls()
        self._refresh_legend()

    def _configure_renderer(self, renderer):
        self.layout_editor.clear()
        self.renderer = renderer
        set_range_color_mode = getattr(renderer, "set_range_color_mode", None)
        if callable(set_range_color_mode):
            set_range_color_mode(self._range_color_mode)
        adapter = getattr(renderer, "adapter", None)
        if adapter is not None:
            adapter.set_node_symbol_mode(self._node_symbol_mode)
            self.node_info_panel.time_panel.tree_span = adapter.branch_length_span
            self._set_tree_root_age(adapter.display_root_age)
        self._configure_tree_display_for_renderer()
        self._show_time_scale_status()

    def set_project_source(self, object_id: str) -> None:
        object_id = str(object_id or "")
        if object_id != self.project_source_object_id:
            self._occupancy_cache.clear()
            self._occupancy_id = ""
            if self.renderer is not None:
                self.renderer.adapter.reset_tree_layout()
            self.layout_editor.clear()
            self._range_color_mode = "independent"
            self._node_symbol_mode = "pie"
            self.current_selected_clade_key = ""
            self.current_payload = None
        self.project_source_object_id = object_id
        self._update_corhmm_history_action()
        self.save_to_project_action.setEnabled(bool(object_id and self.current_result is not None))

    def set_occupancy_sources(self, sources, loader):
        self._occupancy_sources = list(sources)
        self._occupancy_loader = loader
        item = self.tree_detail_combo.model().item(self.tree_detail_combo.findData("occupancy"))
        item.setEnabled(bool(sources))
        item.setToolTip("Mean time spent in each area per branch." if sources else
                        "Requires completed BSM histories from this reconstruction.")

    def _load_occupancy(self, identity):
        if identity not in {key for key, _ in self._occupancy_sources}:
            raise ValueError("The BSM histories saved with this figure are unavailable for this reconstruction.")
        if identity not in self._occupancy_cache:
            from gui.dialogs.tree_occupancy_progress import load_with_progress
            data = load_with_progress(self, lambda report: self._occupancy_loader(identity, report))
            if data is None:
                return False
            self._occupancy_cache = {identity: data}
        self.renderer.adapter.branch_occupancy = self._occupancy_cache[identity]
        self._occupancy_id = identity
        return True

    def _sync_pin(self):
        adapter = getattr(self.renderer, "adapter", None)
        self.pin_pie_action.setVisible(self.tree_detail_combo.currentData() in ("selected", "occupancy"))
        key = self.current_selected_clade_key
        result = (getattr(self.current_result, "node_results", {}) or {}).get(key)
        self.pin_pie_action.setEnabled(bool(getattr(result, "pie_percents", None)))
        self.pin_pie_action.setChecked(bool(adapter and key in adapter.pinned_pies))

    def _toggle_node_pie(self, checked):
        if not self.pin_pie_action.isEnabled() or not self.current_selected_clade_key:
            return
        pins = self.renderer.adapter.pinned_pies
        (pins.add if checked else pins.discard)(self.current_selected_clade_key)
        self._refresh_legend()
        self.refresh_view()

    def _update_corhmm_history_action(self):
        from domain.models.corhmm_config import CorHMMConfig, history_unavailable_reason
        config = getattr(self.current_result, "config", None)
        is_corhmm = isinstance(config, CorHMMConfig)
        self.corhmm_histories_action.setVisible(is_corhmm)
        if is_corhmm:
            reason = history_unavailable_reason(self.current_result.model_statistics.get("backend_version"), config.fixed_nodes)
            self.corhmm_histories_action.setEnabled(bool(self.project_source_object_id) and not reason)
            self.corhmm_histories_action.setToolTip(reason or "Sample histories from the saved corHMM fit without re-optimization")

    def _save_to_project(self) -> None:
        self._commit_tree_root_age()
        if self.project_source_object_id and self.current_result is not None:
            self.save_to_project_requested.emit(self.figure_payload(), self.project_source_object_id)

    def _figure_signature(self):
        if self.renderer is None or self.current_result is None or not self.project_source_object_id:
            return None
        payload = self.figure_payload()
        # Panning, selection and panel resizing are navigation, not figure edits.
        return {key: payload[key] for key in ('source_result_object_id', 'controls', 'palettes', 'figure_groups', 'tree_layout')}

    def mark_figure_clean(self, saved=False):
        self._clean_figure = deepcopy(self._figure_signature())
        self._figure_saved = bool(saved)
        self._update_figure_status()

    def has_unsaved_figure(self):
        current = self._figure_signature()
        return current is not None and self._clean_figure is not None and current != self._clean_figure

    def _update_figure_status(self):
        dirty = self.has_unsaved_figure()
        self.setWindowModified(dirty)
        self.figure_status.setText('Figure: unsaved changes' if dirty else 'Figure: saved' if self._figure_saved else 'Figure: not saved')
        self.figure_status.setMinimumWidth(self.figure_status.sizeHint().width())

    def confirm_figure_close(self):
        self._commit_tree_root_age()
        if not self.has_unsaved_figure():
            return True
        answer = QMessageBox.question(self, 'Unsaved Figure',
            'Save the modified tree layout, labels, colors and legend before leaving?\nThe analysis result is already stored separately.',
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel)
        if answer == QMessageBox.Cancel:
            return False
        if answer == QMessageBox.Save:
            self._save_to_project()
            return not self.has_unsaved_figure()
        return True

    def figure_payload(self) -> dict:
        result = self.current_result
        return {
            "format": self.FIGURE_FORMAT,
            "version": self.FIGURE_VERSION,
            "source_result_object_id": self.project_source_object_id,
            "result_type": type(result).__name__,
            "controls": {
                "circular": self.circular_tree_action.isChecked(),
                "branch_geometry": getattr(self.renderer, "branch_geometry", "input"),
                "branch_mode": self.renderer.adapter.branch_mode,
                "branch_unit": self.renderer.adapter.branch_unit,
                "display_root_age": self.renderer.adapter.display_root_age,
                "show_names": self.show_leaf_name_action.isChecked(),
                "show_branch_lengths": self.show_branch_length_action.isChecked(),
                "show_branch_support": self.show_branch_support_action.isChecked(),
                "detail": str(self.tree_detail_combo.currentData()),
                "auto_overview_from": self.renderer.adapter.LARGE_TREE_THRESHOLD,
                "pie_diameter_basis": 24,
                "rectangular_spacing_sizes": deepcopy(self.renderer.adapter.rectangular_spacing_sizes),
                "pinned_pies": sorted(self.renderer.adapter.pinned_pies),
                "occupancy_source": self._occupancy_id if self.tree_detail_combo.currentData() == "occupancy" else "",
                "range_color_mode": self._range_color_mode,
                "node_symbol_mode": self._node_symbol_mode,
                "trait_display_scale": str(getattr(result, "trait_display_scale", "analysis")),
                "trait_plot_scale": str(getattr(result, "trait_plot_scale", "analysis")),
            },
            "palettes": {key: dict(getattr(result, key, {}) or {}) for key in self.PALETTE_FIELDS},
            "figure_groups": deepcopy(list(getattr(result, "figure_groups", []) or [])),
            "selected_clade_key": self.current_selected_clade_key,
            "splitter_sizes": getattr(self, "_dtt_previous_sizes", self.splitter.sizes())
                if self.dtt_action.isChecked() else self.splitter.sizes(),
            "viewport": self.tree_panel.capture_view_state(),
            "tree_layout": self.renderer.adapter.tree_layout(),
        }

    @classmethod
    def validate_figure_payload(cls, payload) -> None:
        if not isinstance(payload, dict) or payload.get("format") != cls.FIGURE_FORMAT or payload.get("version") != cls.FIGURE_VERSION:
            raise ValueError("Unsupported RASP5 tree figure format or version.")
        if "tree_layout" in payload:
            from infrastructure.tree.tree_figure_layout import validate_tree_layout
            validate_tree_layout(payload["tree_layout"])
        controls = payload["controls"]
        if controls.get("branch_geometry", "input") not in ("input", "fitted", "scaled_reference"):
            raise ValueError("Invalid saved branch-length source.")
        threshold = controls.get("auto_overview_from", 500)
        if type(threshold) is not int or threshold < 1:
            raise ValueError("Invalid automatic tree-view threshold.")
        if not isinstance(controls.get("topology_only", False), bool):
            raise ValueError("Invalid topology display option.")
        age = controls.get("display_root_age")
        spacing = controls.get("rectangular_spacing_sizes")
        if spacing is not None:
            from infrastructure.tree.tree_figure_layout import default_tree_layout, validate_tree_layout
            if not isinstance(spacing, dict) or set(spacing) != {"pie_scale", "tip_scale", "node_pie_scales"}:
                raise ValueError("Invalid rectangular tree spacing.")
            validate_tree_layout(dict(default_tree_layout(), **spacing))
        from domain.services.tree_branch_scale import TREE_MODES, BRANCH_UNITS
        if ("branch_mode" in controls and controls["branch_mode"] not in TREE_MODES or
                controls.get("branch_unit", "unknown") not in BRANCH_UNITS):
            raise ValueError("Invalid branch display settings.")
        if age is not None and (type(age) not in (float, int) or not math.isfinite(age) or age <= 0):
            raise ValueError("Invalid display root age.")
        for key in ("circular", "show_names", "show_branch_lengths", "show_branch_support"):
            if not isinstance(controls[key], bool):
                raise ValueError("Invalid tree display option: %s" % key)
        for key, allowed in (
            ("detail", ("auto", "overview", "detailed", "selected", "occupancy")),
            ("range_color_mode", ("independent", "composition", "biogeobears")),
            ("node_symbol_mode", ("pie", "ring")),
            ("trait_display_scale", ("analysis", "original")),
            ("trait_plot_scale", ("analysis", "original")),
        ):
            if controls.get(key, "pie" if key == "node_symbol_mode" else None) not in allowed:
                raise ValueError("Invalid tree display option: %s" % key)
        pins = controls.get("pinned_pies", [])
        if not isinstance(pins, list) or not all(isinstance(k, str) for k in pins):
            raise ValueError("Invalid pinned node list.")
        if controls["detail"] == "occupancy" and not controls.get("occupancy_source"):
            raise ValueError("Missing BSM source for branch occupancy.")
        for key in cls.PALETTE_FIELDS:
            for color in payload["palettes"][key].values():
                if not isinstance(color, str) or not QColor(color).isValid():
                    raise ValueError("Invalid tree figure color.")
        sizes = payload["splitter_sizes"]
        if len(sizes) != 2 or any(not isinstance(value, int) or value < 0 for value in sizes) or sum(sizes) <= 0:
            raise ValueError("Invalid tree figure panel sizes.")
        if not isinstance(payload["selected_clade_key"], str) or not isinstance(payload["figure_groups"], list):
            raise ValueError("Invalid tree figure selection or groups.")
        state = payload.get("viewport")
        if state is not None:
            matrix, center = state["transform"], state["center"]
            if len(matrix) != 6 or len(center) != 2 or not all(math.isfinite(value) for value in matrix + center):
                raise ValueError("Invalid tree figure viewport.")
            if matrix[0] * matrix[3] - matrix[1] * matrix[2] <= 0:
                raise ValueError("Invalid tree figure zoom.")

    @classmethod
    def validate_figure_target(cls, payload, renderer, result, source_id):
        cls.validate_figure_payload(payload)
        if payload.get("source_result_object_id") != source_id or payload.get("result_type") != type(result).__name__:
            raise ValueError("This tree figure belongs to a different analysis result.")
        controls = payload["controls"]
        adapter = renderer.adapter
        if controls.get("branch_geometry", "input") != getattr(renderer, "branch_geometry", "input"):
            raise ValueError("This figure uses a different branch-length source. Reopen it from the project.")
        from domain.services.tree_branch_scale import TIME_UNITS
        if controls.get("branch_mode") == "chronogram" and (not adapter.branch_length_span
                or controls.get("branch_unit") != adapter.branch_unit or adapter.branch_unit not in TIME_UNITS):
            raise ValueError("The input tree has no matching time declaration for this saved chronogram.")

    def apply_figure_payload(self, payload, mark_saved=True) -> None:
        result = self.current_result
        self.validate_figure_target(payload, self.renderer, result, self.project_source_object_id)
        from infrastructure.tree.tree_figure_layout import default_tree_layout
        controls = payload["controls"]
        adapter = self.renderer.adapter
        mode = controls.get("branch_mode", "cladogram" if controls.get("topology_only") else "phylogram")
        if not adapter.branch_length_span:
            mode = "cladogram"
        if controls["detail"] == "occupancy" and not self._load_occupancy(controls["occupancy_source"]):
            raise ValueError("Opening the BSM figure was cancelled.")
        self.renderer.adapter.pinned_pies = set(controls.get("pinned_pies", []))
        self.layout_editor.clear()
        self._updating_tree_display_controls = True
        try:
            adapter.set_branch_mode(mode)
            self.branch_mode_actions[mode].setChecked(True)
            for key, action, setter in (
                ("circular", self.circular_tree_action, self.renderer.set_circular_enabled),
                ("show_names", self.show_leaf_name_action, self.renderer.set_show_leaf_name),
                ("show_branch_lengths", self.show_branch_length_action, self.renderer.set_show_branch_length),
                ("show_branch_support", self.show_branch_support_action, self.renderer.set_show_branch_support),
            ):
                action.setChecked(controls[key])
                setter(controls[key])
            detail = controls["detail"]
            if detail == "auto":
                tips = self.renderer.get_leaf_count()
                saved_overview = tips >= controls.get("auto_overview_from", 500)
                if saved_overview != self.renderer.is_large_tree():
                    detail = "overview" if saved_overview else "detailed"
            self._set_combo_data(self.tree_detail_combo, detail)
            self.renderer.set_display_profile(detail)
            state = deepcopy(payload.get("tree_layout", default_tree_layout()))
            if ("pie_diameter_basis" not in controls and not self._is_continuous_result()
                    and (detail == "overview" or (detail == "auto" and self.renderer.is_large_tree()))):
                from infrastructure.tree.tree_figure_layout import convert_legacy_overview_sizes
                convert_legacy_overview_sizes(state, controls, payload["selected_clade_key"], result)
            if state.get("automatic_pie_size") and state["pie_scale"] != adapter.default_tree_layout()["pie_scale"]:
                # A saved figure keeps its original diameter, including during later label edits.
                state["automatic_pie_size"] = False
            self.renderer.adapter.set_tree_layout(state)
            self._set_combo_data(self.node_symbol_combo, controls.get("node_symbol_mode", "pie"))
        finally:
            self._updating_tree_display_controls = False
        age = controls.get("display_root_age") if controls.get("branch_unit") == adapter.branch_unit else None
        self._set_tree_root_age(age if age is not None and age >= adapter.branch_length_span else None)
        for key in self.PALETTE_FIELDS:
            setattr(result, key, dict(payload["palettes"][key]))
        self._range_color_mode = controls["range_color_mode"]
        self._node_symbol_mode = controls.get("node_symbol_mode", "pie")
        self.renderer.adapter.set_node_symbol_mode(self._node_symbol_mode)
        self.current_selected_clade_key = payload["selected_clade_key"]
        if self._is_continuous_result():
            result.trait_display_scale = controls["trait_display_scale"]
            result.trait_plot_scale = controls["trait_plot_scale"]
            self._apply_continuous_plot_scale_values()
            self._apply_continuous_display_scale_payloads()
            if payload["figure_groups"] != self._figure_groups():
                self._set_figure_groups(payload["figure_groups"], refresh=False)
        else:
            for node in result.node_results.values():
                labels = list(getattr(node, "pie_labels", []) or getattr(node, "states", []) or [])
                node.pie_colors = [result.state_colors.get(label, "#808080") for label in labels]
            self.renderer.apply_leaf_states(self.leaf_state_map, result.state_colors)
        self._configure_range_color_controls()
        self._configure_node_symbol_controls()
        self._configure_continuous_scale_controls()
        self._rebuild_standard_context()
        self._sync_node_info_panel()
        self.renderer.set_result(result)
        if self._is_range_color_result():
            self._apply_range_color_mode_to_renderer(rebuild=False)
        selected_payload = self.renderer.select_node_by_clade_key(self.current_selected_clade_key)
        adapter.rectangular_spacing_sizes = deepcopy(controls.get("rectangular_spacing_sizes"))
        self.tree_panel.set_renderer(self.renderer)
        self.splitter.setSizes(payload["splitter_sizes"])
        self.node_info_panel.select_row_by_clade_key(self.current_selected_clade_key)
        if selected_payload is not None:
            self._display_payload_only(selected_payload)
        self._sync_pin()
        self._sync_figure_group_buttons()
        self._refresh_legend()
        # A pre-axis viewport was fitted against a smaller rectangle. Fit the
        # expanded canvas once when reopening it, so the added scale is visible.
        legacy_view = ("display_root_age" not in controls and self.renderer.adapter.tree_style.rasp_metric_rectangular)
        if payload.get("viewport") is not None and not legacy_view:
            self.tree_panel.restore_view_state(payload["viewport"])
        self._update_context_status()
        if "branch_mode" not in controls and controls.get("display_root_age") is not None:
            self.statusBar().showMessage("Legacy display rescaling was not applied. Use calibrated input units for an age axis.")
        if mark_saved:
            self.mark_figure_clean(saved=True)

    def _configure_tree_display_for_renderer(self) -> None:
        renderer = self.renderer
        if renderer is None:
            return

        get_leaf_count = getattr(renderer, "get_leaf_count", None)
        is_large_tree = getattr(renderer, "is_large_tree", None)
        tip_count = int(get_leaf_count() if callable(get_leaf_count) else 0)
        from infrastructure.tree.ete_adapter import ETEAdapter
        large_tree = bool(is_large_tree() if callable(is_large_tree) else tip_count >= ETEAdapter.LARGE_TREE_THRESHOLD)
        self._large_tree_tip_count = tip_count if large_tree else 0
        from infrastructure.tree.tree_annotations import input_support
        tree = getattr(getattr(renderer, "adapter", None), "tree", None)
        has_support = tree is not None and any(input_support(node) is not None for node in tree.traverse())
        self.show_branch_support_action.setEnabled(has_support)
        self.show_branch_support_action.setToolTip(
            "Show supplied numeric internal-node labels/support, without rescaling." if has_support else
            "This tree contains no supplied branch support values. Support is not inferred.")

        self._updating_tree_display_controls = True
        try:
            set_profile = getattr(renderer, "set_display_profile", None)
            if callable(set_profile):
                set_profile("auto")
            self.tree_detail_combo.setCurrentIndex(0)
            self.tree_detail_label_action.setVisible(callable(set_profile))
            self.tree_detail_combo_action.setVisible(callable(set_profile))

            self.show_leaf_name_action.setChecked(not large_tree)
            self.show_branch_length_action.setChecked(False)
            self.show_branch_support_action.setChecked(False)
            self.circular_tree_action.setChecked(large_tree)
            self.branch_mode_actions[renderer.adapter.branch_mode].setChecked(True)
            renderer.set_show_leaf_name(not large_tree)
            renderer.set_show_branch_length(False)
            renderer.set_show_branch_support(False)
            renderer.set_circular_enabled(large_tree)
        finally:
            self._updating_tree_display_controls = False

    def show_reconstruction(self, renderer, result, method_name, leaf_states, *, figure=None, saved=False):
        self.leaf_state_map = dict(leaf_states or {})
        self._set_method_title(method_name)
        self._configure_renderer(renderer)
        self._configure_result(result, attach_renderer=True, figure=figure, saved=saved)

    def set_result(self, result) -> None:
        self._configure_result(result, attach_renderer=False)

    def _configure_result(self, result, *, attach_renderer, figure=None, saved=False) -> None:
        if self._temporal_playback_dialog is not None:
            self._temporal_playback_dialog.close()
            self._temporal_playback_dialog = None
        previous = self.current_result
        self.current_result = result
        self.tree_detail_combo.model().item(self.tree_detail_combo.findData("selected")).setEnabled(
            result is not None and not self._is_continuous_result())
        self.set_occupancy_sources(self._occupancy_sources, self._occupancy_loader)
        self._sync_pin()
        self.dtt_action.setVisible(self._is_continuous_result())
        if self.renderer is not None:
            adapter = self.renderer.adapter
            self.dtt_action.setEnabled(bool(adapter.branch_length_span and adapter.branch_unit != "non_time"))
        self._update_corhmm_history_action()
        if previous is not result:
            self.dtt_action.setChecked(False)
        self.bayarea_comparison_action.setVisible(str(getattr(result, "model_name", "")) == "BayArea")
        self.save_to_project_action.setEnabled(bool(self.project_source_object_id and result is not None))
        self._ensure_continuous_plot_values()
        if self._is_continuous_result():
            self._apply_continuous_display_scale_payloads()
        self._configure_range_color_controls()
        self._configure_node_symbol_controls()
        self._rebuild_standard_context()
        self._sync_node_info_panel()
        self._configure_continuous_scale_controls()
        self._refresh_figure_group_panel()
        self._configure_temporal_playback_action()
        self._update_context_status()
        self._refresh_legend()
        if figure is not None:
            self.apply_figure_payload(figure, mark_saved=saved)
        elif attach_renderer:
            # All result-dependent styles are now ready for the first draw.
            self.tree_panel.set_renderer(self.renderer)
        elif self.renderer is not None and self._is_range_color_result():
            self.tree_panel.refresh_tree(preserve_view=True)
        self.result_tools_toolbar.setVisible(self.bayarea_comparison_action.isVisible() or LINEAGE_RANGE_DYNAMICS_ENABLED)
        if not saved and (previous is not result or self._clean_figure is None):
            self.mark_figure_clean(saved=False)

    def _toggle_dtt(self, enabled):
        if enabled and self._is_continuous_result():
            if self.dtt_panel.source is not self.current_result:
                try:
                    self.dtt_panel.bind(self.current_result)
                    self.dtt_results_requested.emit(self)
                except (ValueError, TypeError, AttributeError) as exc:
                    self.dtt_action.setChecked(False)
                    QMessageBox.warning(self, "DTT Unavailable", str(exc))
                    return
            self.dtt_panel.show()
            self._dtt_previous_sizes = self.splitter.sizes()
            self.right_panel.hide()
            self.analysis_splitter.setOrientation(Qt.Horizontal)
            self.analysis_splitter.setSizes([420, 860])
            QTimer.singleShot(0, self.tree_panel.fit_to_view)
            self.dtt_panel.select_clade(self.current_selected_clade_key)
        else:
            self.dtt_panel.hide()
            self.right_panel.show()
            self.analysis_splitter.setOrientation(Qt.Vertical)
            self.splitter.setSizes(getattr(self, "_dtt_previous_sizes", [840, 360]))

    def show_dtt_result(self, result, restore_config=False):
        self.dtt_action.setChecked(True)
        self.dtt_panel.show_result(result, restore_config=restore_config)
        self.show()
        self.raise_()
        self.activateWindow()

    def _open_bayarea_comparison(self):
        from gui.dialogs.bayarea_comparison_dialog import BayAreaComparisonDialog
        dialog = BayAreaComparisonDialog(self.current_result, self)
        source_id = self.project_source_object_id
        project_root = str(getattr(self, "project_root_path", "") or "")
        dialog.comparison_ready.connect(lambda result: self.bayarea_comparison_ready.emit(result, source_id, project_root))
        dialog.exec_()
        dialog.deleteLater()

    def set_window_title_by_method(self, method_name: str) -> None:
        self._set_method_title(method_name)
        self._rebuild_standard_context()
        self._sync_node_info_panel()
        self._configure_continuous_scale_controls()
        self._configure_temporal_playback_action()
        self._refresh_figure_group_panel()
        self._update_context_status()

    def _set_method_title(self, method_name):
        self.current_method_name = method_name or ""
        title = "Result View" + (" - " + self.current_method_name if self.current_method_name else "")
        self.setWindowTitle(title + '[*]')

    def set_leaf_state_context(self, leaf_state_map: dict) -> None:
        self.leaf_state_map = dict(leaf_state_map or {})
        self._refresh_legend()

    def set_analysis_context(self, text: str) -> None:
        self.analysis_context_text = str(text or "")
        self._update_context_status()

    def set_temporal_playback_context(
        self,
        area_records=None,
        range_matrix=None,
        bsm_result=None,
        reference_tree=None,
    ) -> None:
        self.temporal_area_records = list(area_records or [])
        self.temporal_range_matrix = range_matrix
        self.temporal_bsm_result = bsm_result
        self.temporal_reference_tree = reference_tree
        self._configure_temporal_playback_action()

    def _configure_temporal_playback_action(self) -> None:
        if not hasattr(self, "temporal_playback_action"):
            return
        result = self.current_result
        method_name = str(self.current_method_name or getattr(result, "model_name", "") or "")
        supported_method = any(
            method_name.startswith(prefix)
            for prefix in [
                "DIVA",
                "S-DIVA",
                "DEC",
                "S-DEC",
                "BioGeoBEARS",
                "S-BioGeoBEARS",
                "S-biogeo-rs",
                "BayArea",
                "BBM",
            ]
        )
        usable = bool(
            result is not None
            and supported_method
            and type(result).__name__ != "ContinuousTraitResult"
            and (getattr(result, "reference_tree", None) is not None or self.temporal_reference_tree is not None)
            and dict(getattr(result, "node_results", {}) or {})
        )
        self.temporal_playback_action.setEnabled(usable)
        if usable and not self.temporal_area_records:
            self.temporal_playback_action.setToolTip(
                "Open lineage range dynamics. Load area polygons in Spatial Data Manager to enable map glyphs."
            )

    def _open_temporal_playback(self) -> None:
        if not LINEAGE_RANGE_DYNAMICS_ENABLED or not hasattr(self, "temporal_playback_action"):
            return
        if not self.temporal_playback_action.isEnabled():
            return
        try:
            from gui.dialogs.temporal_range_playback_dialog import TemporalRangePlaybackDialog

            dialog = TemporalRangePlaybackDialog(
                result=self.current_result,
                method_name=self.current_method_name,
                leaf_state_map=self.leaf_state_map,
                area_records=self.temporal_area_records,
                range_matrix=self.temporal_range_matrix,
                bsm_result=self.temporal_bsm_result,
                reference_tree=self.temporal_reference_tree,
                parent=self,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Lineage Range Dynamics", str(exc))
            return
        self._temporal_playback_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _update_context_status(self) -> None:
        method_text = self.current_method_name or "no method"
        adapter = getattr(self.renderer, "adapter", None)
        if adapter is None:
            self.statusBar().showMessage(self.current_method_name or "")
            return
        mode = "Circular" if self.circular_tree_action.isChecked() else "Rectangular"
        profile = str(self.tree_detail_combo.currentData() or "auto")
        overview = profile == "overview" or (profile == "auto" and self._large_tree_tip_count)
        names = "on" if self.show_leaf_name_action.isChecked() else "off"
        detail = ("BSM branch occupancy, %s histories" % adapter.branch_occupancy["samples"]
                  if profile == "occupancy" and adapter.branch_occupancy else
                  "selected node pies" if profile == "selected" else "overview" if overview else "detailed")
        if profile == "occupancy" and adapter.branch_occupancy and adapter.branch_occupancy.get("refit"):
            detail += " (branches: refitted model; pies: original fit)"
        mode += " " + adapter.branch_mode
        geometry = getattr(self.renderer, "branch_geometry", None)
        if geometry and adapter.branch_mode != "cladogram":
            mode += {"fitted": " (fitted lengths)", "scaled_reference": " (scaled reference lengths)",
                     "input": " (saved input lengths)"}[geometry]
        self.statusBar().showMessage(
            "%s | %s, %s | Tip names: %s%s"
            % (method_text, mode, detail, names, ' | Colored share: top state; white: alternatives' if overview and not self._is_continuous_result() else '')
        )

    def refresh_view(self, preserve_view: bool = True) -> None:
        self.tree_panel.refresh_tree(preserve_view=preserve_view)

    def _rebuild_standard_context(self) -> None:
        self.result_adapter = None
        self.standard_node_payloads = {}

        if self.current_result is None:
            return

        self.result_adapter = ResultSchemaAdapterFactory.create(self.current_result)
        standard_result = self.result_adapter.to_standard_result(
            self.current_result,
            method_name=self.current_method_name or getattr(self.result_adapter, "method_name", ""),
        )
        self.standard_node_payloads = dict(standard_result.node_payloads)

    def _sync_node_info_panel(self) -> None:
        payloads = list(self.standard_node_payloads.values())
        self.node_info_panel.set_standard_result(
            method_name=self.current_method_name,
            result=self.current_result,
            node_payloads=payloads,
        )
        self.node_info_panel.set_range_color_mode(self._range_color_mode)
        self._refresh_legend()

    def _is_continuous_result(self) -> bool:
        return type(self.current_result).__name__ == "ContinuousTraitResult"

    def _is_range_color_result(self) -> bool:
        if self.current_result is None or self._is_continuous_result():
            return False
        return bool(
            list(getattr(self.current_result, "area_order", []) or [])
            and dict(getattr(self.current_result, "state_area_members", {}) or {})
        )

    def _configure_node_symbol_controls(self) -> None:
        visible = self.current_result is not None and not self._is_continuous_result()
        self.node_symbol_label.setVisible(visible)
        self.node_symbol_combo.setVisible(visible)
        self.layout_editor.size_controls.setVisible(
            self.renderer is not None and getattr(self.renderer.adapter, "tree", None) is not None
        )
        self._updating_tree_display_controls = True
        try:
            self._set_combo_data(self.node_symbol_combo, self._node_symbol_mode)
        finally:
            self._updating_tree_display_controls = False
        self._update_appearance_detail_note()

    def _appearance_page_changed(self, _index=0):
        editing = (self.node_info_panel.top_tabs.currentWidget() is self.node_info_panel.appearance_tab
                   and self.appearance_pages.currentWidget() is self.appearance_labels_page)
        self.edit_layout_action.blockSignals(True)
        self.edit_layout_action.setChecked(editing)
        self.edit_layout_action.blockSignals(False)
        self.layout_editor.set_editing(editing)

    def _navigate_label_editor(self, editing):
        self.show_tree_settings(self.appearance_labels_page if editing else self.appearance_style_page)
        self._appearance_page_changed()

    def show_tree_settings(self, page):
        self.appearance_pages.setCurrentWidget(page)
        self.node_info_panel.top_tabs.setCurrentWidget(self.node_info_panel.appearance_tab)

    def _set_tree_root_age(self, value):
        self.renderer.adapter.set_display_root_age(value)
        self.tree_root_age.setText('' if value is None else str(value))
        # Legacy curves assume the youngest sample is at zero, never rescale durations.
        self.node_info_panel.time_panel.set_display_root_age(None)
        self._show_time_scale_status()

    def _entered_root_age(self):
        text = self.tree_root_age.text().strip()
        if not text:
            return None
        age = float(text)
        span = self.renderer.adapter.branch_length_span
        if not math.isfinite(age) or age < span or age - span == age:
            raise ValueError("Root age is outside the supported display range.")
        return age

    def _commit_tree_root_age(self):
        if self.renderer is None or not self.tree_root_age.isEnabled():
            return
        try:
            value = self._entered_root_age()
        except ValueError:
            return
        if value != self.renderer.adapter.display_root_age:
            self._set_tree_root_age(value)
            self._update_figure_status()

    def _show_time_scale_status(self, *_):
        if self.renderer is None:
            return
        adapter = self.renderer.adapter
        span = adapter.branch_length_span
        from domain.services.tree_branch_scale import TIME_UNITS
        dated = bool(span and adapter.branch_unit in TIME_UNITS)
        self.branch_mode_actions["phylogram"].setEnabled(bool(span))
        self.branch_mode_actions["phylogram"].setToolTip(
            "Position nodes using displayed branch lengths." if span else
            "Requires complete nonnegative branch lengths with a positive span.")
        self.branch_mode_actions["chronogram"].setEnabled(dated)
        self.branch_mode_actions["chronogram"].setToolTip(
            "Use dated branch durations." if dated else "Declare calibrated Branch units on the project input tree first.")
        self.tree_root_age.setEnabled(dated and adapter.branch_mode == "chronogram")
        curves = dated and (adapter.display_root_age in (None, span))
        self.node_info_panel.legacy_time_button.setEnabled(curves)
        self.node_info_panel.legacy_time_button.setToolTip(
            "" if curves else "Requires dated branch lengths and a youngest sample at age zero.")
        if not curves:
            self.node_info_panel.time_dialog.hide()
        if not span:
            message = "No axis: complete, nonnegative branch lengths with a positive span are required."
        elif adapter.branch_mode == "cladogram":
            message = "Aligned tips; spacing represents topology, not distance or age."
        elif adapter.branch_mode == "chronogram":
            message = "Branch durations in %s. Youngest sample age: %.6g." % (
                adapter.branch_unit, (adapter.display_root_age or span) - span)
        else:
            units = "original branch units"
            if getattr(self.renderer, "branch_geometry", None) == "fitted":
                units = ("fitted lengths; time unit unconfirmed" if adapter.branch_unit == "unknown"
                         else "fitted branch units: %s" % adapter.branch_unit)
            elif getattr(self.renderer, "branch_geometry", None) == "scaled_reference":
                units = "scaled reference units"
            message = "Root-to-farthest-tip distance: %.6g (%s)" % (span, units)
        if span:
            try:
                self._entered_root_age()
            except ValueError:
                message = "Root age must be finite, at least %.6g, and precise enough to resolve branch durations." % span
        self.tree_time_status.setText(message)

    def _update_appearance_detail_note(self) -> None:
        profile = str(self.tree_detail_combo.currentData() or "auto")
        overview = profile == "overview" or (profile == "auto" and self._large_tree_tip_count)
        self.appearance_detail_note.setVisible(bool(
            self.current_result is not None and not self._is_continuous_result() and overview
        ))
        self.appearance_detail_note.setText(
            "Overview: colored sector = top-state share; white = remaining states. DIVA sectors represent equally optimal alternatives, not probabilities. Select a node for full details."
            if overview else ""
        )

    def _on_node_symbol_mode_changed(self, *args) -> None:
        if self._updating_tree_display_controls or self.current_result is None or self._is_continuous_result():
            return
        self._node_symbol_mode = str(self.node_symbol_combo.currentData() or "pie")
        if self.renderer is None:
            return
        self.renderer.adapter.set_node_symbol_mode(self._node_symbol_mode)
        self.tree_panel.refresh_tree(preserve_view=True)

    def _configure_range_color_controls(self) -> None:
        if not hasattr(self, "range_color_combo"):
            return
        visible = self._is_range_color_result()
        self.range_color_label.setVisible(visible)
        self.range_color_combo.setVisible(visible)
        if not visible:
            return

        independent = dict(
            getattr(self.current_result, "independent_state_colors", {}) or {}
        )
        self.current_result.independent_state_colors = (
            RangeStateColorMapper.build_independent_state_colors(
                self._range_display_state_order(),
                base_colors=independent,
            )
        )

        self._updating_range_color_controls = True
        try:
            index = self.range_color_combo.findData(self._range_color_mode)
            self.range_color_combo.setCurrentIndex(max(0, index))
        finally:
            self._updating_range_color_controls = False
        self._apply_range_color_mode_to_renderer(rebuild=False)

    def _display_state_colors(self) -> dict:
        if self.current_result is None:
            return {}
        if self._range_color_mode == "composition":
            colors = dict(getattr(self.current_result, "state_colors", {}) or {})
            palette = RangeStateColorMapper.build(
                self._range_display_state_order(),
                area_order=list(getattr(self.current_result, "area_order", []) or []),
                base_colors=dict(getattr(self.current_result, "area_colors", {}) or {}),
            )
            generated = dict(palette.state_colors)
            generated.update(colors)
            return generated
        if self._range_color_mode == "biogeobears":
            colors = RangeStateColorMapper.build_biogeobears_state_colors(
                self._range_display_state_order(),
                area_order=list(getattr(self.current_result, "area_order", []) or []),
                area_colors=dict(getattr(self.current_result, "area_colors", {}) or {}),
            )
            if str(getattr(self.current_result, "model_name", "")).startswith("biogeo-rs "):
                areas = list(getattr(self.current_result, "area_order", []) or [])
                base = dict(getattr(self.current_result, "area_colors", {}) or {})
                for state, members in dict(getattr(self.current_result, "state_area_members", {}) or {}).items():
                    if not members:
                        continue
                    if len(members) == len(areas):
                        colors[state] = "#ffffff"
                    else:
                        colors[state] = RangeStateColorMapper.mix_colors(
                            [base[area] for area in members])
            self.current_result.biogeobears_state_colors = dict(colors)
            return colors
        colors = dict(
            getattr(self.current_result, "independent_state_colors", {}) or {}
        )
        colors = RangeStateColorMapper.build_independent_state_colors(
            self._range_display_state_order(),
            base_colors=colors,
        )
        self.current_result.independent_state_colors = dict(colors)
        return colors

    def _range_display_state_order(self) -> list:
        states = []
        for value in list(getattr(self.current_result, "state_order", []) or []):
            state = str(value or "").strip()
            if state and state not in states:
                states.append(state)
        for value in self.leaf_state_map.values():
            state = str(value or "").strip()
            if state and state not in states:
                states.append(state)
        return states

    def _apply_range_color_mode_to_renderer(self, rebuild: bool) -> None:
        if self.renderer is None or not self._is_range_color_result():
            return
        set_mode = getattr(self.renderer, "set_range_color_mode", None)
        if callable(set_mode):
            set_mode(self._range_color_mode)
        self.renderer.apply_leaf_states(
            self.leaf_state_map,
            self._display_state_colors(),
        )
        self.renderer.set_result(self.current_result)
        if self.current_selected_clade_key:
            self.renderer.select_node_by_clade_key(self.current_selected_clade_key)
        if rebuild:
            self.tree_panel.refresh_tree(preserve_view=True)

    def _on_range_color_mode_changed(self, *args) -> None:
        if self._updating_range_color_controls or not self._is_range_color_result():
            return
        self._range_color_mode = str(
            self.range_color_combo.currentData() or "independent"
        )
        self.node_info_panel.set_range_color_mode(self._range_color_mode)
        self._apply_range_color_mode_to_renderer(rebuild=True)
        self._refresh_legend()

    def _configure_continuous_scale_controls(self) -> None:
        if not hasattr(self, "continuous_display_combo"):
            return

        is_continuous = self._is_continuous_result()
        transform = str(getattr(self.current_result, "trait_transform", "none") or "none") if is_continuous else "none"
        enabled = bool(is_continuous and transform != "none")

        for control in self.continuous_style_controls:
            control.setVisible(is_continuous)
        if hasattr(self, "export_continuous_figure_action"):
            self.export_continuous_figure_action.setVisible(is_continuous)
        if hasattr(self, "figure_group_box"):
            self.figure_group_box.setVisible(is_continuous)
            self._sync_figure_group_buttons()

        self._updating_continuous_scale_controls = True
        try:
            self.continuous_display_combo.setEnabled(enabled)
            self.continuous_color_combo.setEnabled(enabled)
            display_scale = str(getattr(self.current_result, "trait_display_scale", "analysis") or "analysis") if is_continuous else "analysis"
            plot_scale = str(getattr(self.current_result, "trait_plot_scale", "analysis") or "analysis") if is_continuous else "analysis"
            if transform == "none":
                display_scale = "analysis"
                plot_scale = "analysis"
            self._set_combo_data(self.continuous_display_combo, display_scale)
            self._set_combo_data(self.continuous_color_combo, plot_scale)
        finally:
            self._updating_continuous_scale_controls = False

    def _set_combo_data(self, combo, value) -> None:
        value = str(value or "")
        for index in range(combo.count()):
            if str(combo.itemData(index) or "") == value:
                combo.setCurrentIndex(index)
                return

    def _figure_groups(self) -> list:
        if not self._is_continuous_result():
            return []
        groups = getattr(self.current_result, "figure_groups", None)
        if not isinstance(groups, list):
            groups = []
            self.current_result.figure_groups = groups
        return groups

    def _refresh_figure_group_panel(self) -> None:
        if not hasattr(self, "figure_group_list"):
            return
        self.figure_group_list.blockSignals(True)
        self.figure_group_list.clear()
        for index, group in enumerate(self._figure_groups()):
            group = self._normalise_figure_group(group, index)
            name = str(group.get("name", "") or "Group %d" % (index + 1))
            short_label = str(group.get("short_label", "") or "")
            taxa_count = len(list(group.get("taxa", []) or []))
            flags = []
            if group.get("show_marker_on_tree") is not False:
                flags.append("A")
            if group.get("show_in_distribution") is not False:
                flags.append("C")
            flag_text = ",".join(flags) if flags else "-"
            label = "%s%s (%d taxa; %s)" % (
                ("%s: " % short_label) if short_label else "",
                name,
                taxa_count,
                flag_text,
            )
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, index)
            self.figure_group_list.addItem(item)
        self.figure_group_list.blockSignals(False)
        self._sync_figure_group_buttons()

    def _normalise_figure_group(self, group: dict, index: int = 0) -> dict:
        group = dict(group or {})
        clade_key = str(group.get("clade_key", "") or "").strip()
        taxa = group.get("taxa")
        if not isinstance(taxa, (list, tuple)):
            taxa = clade_key.split("|") if clade_key else []
        taxa = sorted({str(taxon).strip() for taxon in taxa if str(taxon).strip()})
        if not clade_key and taxa:
            clade_key = "|".join(taxa)
        group["clade_key"] = clade_key
        group["taxa"] = taxa
        group["name"] = str(group.get("name", "") or "Group %d" % (index + 1)).strip()
        group["short_label"] = str(group.get("short_label", "") or "G%d" % (index + 1)).strip()
        group["color"] = str(group.get("color", "") or self._default_figure_group_color(index)).strip()
        group["show_in_distribution"] = bool(group.get("show_in_distribution", True))
        group["show_marker_on_tree"] = bool(group.get("show_marker_on_tree", True))
        group["show_regime_on_branches"] = bool(group.get("show_regime_on_branches", False))
        group.setdefault("id", "group_%d" % (index + 1))
        return group

    def _default_figure_group_color(self, index: int) -> str:
        palette = ["#6d6ab1", "#78b7c5", "#88c999", "#e07a5f", "#c95768", "#a17c6b", "#7f7f7f"]
        return palette[int(index) % len(palette)]

    def _selected_figure_group_index(self):
        if not hasattr(self, "figure_group_list"):
            return None
        item = self.figure_group_list.currentItem()
        if item is None:
            return None
        try:
            index = int(item.data(Qt.UserRole))
        except Exception:
            return None
        if index < 0 or index >= len(self._figure_groups()):
            return None
        return index

    def _sync_figure_group_buttons(self, *args) -> None:
        self._sync_pin()
        if not hasattr(self, "figure_group_add_button"):
            return
        is_continuous = self._is_continuous_result()
        can_add = bool(is_continuous and self._selected_taxa_from_current_clade())
        can_edit = bool(is_continuous and self._selected_figure_group_index() is not None)
        self.figure_group_add_button.setEnabled(can_add)
        self.figure_group_edit_button.setEnabled(can_edit)
        self.figure_group_delete_button.setEnabled(can_edit)
        if hasattr(self, "dtt_panel") and self.dtt_panel.isVisible():
            self.dtt_panel.select_clade(self.current_selected_clade_key)

    def _selected_taxa_from_current_clade(self) -> list:
        clade_key = str(self.current_selected_clade_key or "").strip()
        if not clade_key:
            return []
        taxa = [item for item in clade_key.split("|") if item]
        return taxa if len(taxa) > 1 else []

    def _add_figure_group_from_selection(self) -> None:
        if not self._is_continuous_result():
            return
        taxa = self._selected_taxa_from_current_clade()
        if not taxa:
            QMessageBox.warning(self, "Continuous Trait Figure Group", "Select an internal node first.")
            return
        groups = [self._normalise_figure_group(group, index) for index, group in enumerate(self._figure_groups())]
        index = len(groups)
        group = {
            "id": "group_%d" % (index + 1),
            "name": "Group %d" % (index + 1),
            "short_label": "G%d" % (index + 1),
            "color": self._default_figure_group_color(index),
            "clade_key": str(self.current_selected_clade_key or "").strip(),
            "taxa": taxa,
            "show_in_distribution": True,
            "show_marker_on_tree": True,
            "show_regime_on_branches": False,
        }
        dialog = ContinuousFigureGroupDialog(group, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        group = self._normalise_figure_group(dialog.group_data(), index)
        if not group.get("name"):
            QMessageBox.warning(self, "Continuous Trait Figure Group", "Group name is required.")
            return
        groups.append(group)
        self._set_figure_groups(groups)

    def _edit_selected_figure_group(self, *args) -> None:
        if not self._is_continuous_result():
            return
        index = self._selected_figure_group_index()
        if index is None:
            return
        groups = [self._normalise_figure_group(group, i) for i, group in enumerate(self._figure_groups())]
        dialog = ContinuousFigureGroupDialog(groups[index], self)
        if dialog.exec_() != QDialog.Accepted:
            return
        group = self._normalise_figure_group(dialog.group_data(), index)
        if not group.get("name"):
            QMessageBox.warning(self, "Continuous Trait Figure Group", "Group name is required.")
            return
        groups[index] = group
        self._set_figure_groups(groups)
        self.figure_group_list.setCurrentRow(index)

    def _delete_selected_figure_group(self) -> None:
        index = self._selected_figure_group_index()
        if index is None:
            return
        groups = [self._normalise_figure_group(group, i) for i, group in enumerate(self._figure_groups())]
        del groups[index]
        self._set_figure_groups(groups)

    def _set_figure_groups(self, groups: list, refresh: bool = True) -> None:
        if not self._is_continuous_result():
            return
        groups = [self._normalise_figure_group(group, index) for index, group in enumerate(groups or [])]
        self.current_result.figure_groups = groups
        self.current_result.figure_group_order = [
            group["name"]
            for group in groups
            if group.get("show_in_distribution") is not False
        ]
        self.current_result.figure_group_colors = {
            group["name"]: group["color"]
            for group in groups
            if group.get("name") and group.get("color")
        }
        stats = dict(getattr(self.current_result, "model_statistics", {}) or {})
        stats["figure_groups"] = groups
        stats["figure_group_order"] = list(self.current_result.figure_group_order)
        stats["figure_group_colors"] = dict(self.current_result.figure_group_colors)
        self.current_result.model_statistics = stats
        self._refresh_figure_group_panel()
        if refresh and self.renderer is not None:
            self.renderer.set_result(self.current_result)
            if self.current_selected_clade_key:
                self.renderer.select_node_by_clade_key(self.current_selected_clade_key)
            self.tree_panel.refresh_tree(preserve_view=True)

    def _continuous_scale_label(self, scale: str) -> str:
        scale = str(scale or "analysis")
        transform = str(getattr(self.current_result, "trait_transform", "none") or "none")
        if scale == "original" and transform != "none":
            return "Original scale (back-transformed)"
        if transform == "log":
            return "Natural log (ln)"
        if transform == "log10":
            return "Log10"
        return "None"

    def _ensure_continuous_plot_values(self) -> None:
        if not self._is_continuous_result():
            return

        result = self.current_result
        transform = str(getattr(result, "trait_transform", "none") or "none")
        if transform == "none":
            result.trait_display_scale = "analysis"
            result.trait_plot_scale = "analysis"
        elif not str(getattr(result, "trait_display_scale", "") or ""):
            result.trait_display_scale = "original"
        elif str(getattr(result, "trait_display_scale", "analysis") or "analysis") == "analysis":
            # New results default to readable original-scale labels while colors stay on analysis scale.
            result.trait_display_scale = "original"
        if not str(getattr(result, "trait_plot_scale", "") or ""):
            result.trait_plot_scale = "analysis"

        result.original_tip_values = self._continuous_original_tip_values(result)
        result.analysis_node_values = self._continuous_analysis_node_values(result)
        result.original_node_values = self._continuous_original_node_values(result)
        self._apply_continuous_plot_scale_values()

    def _continuous_original_tip_values(self, result) -> dict:
        values = {str(k): float(v) for k, v in dict(getattr(result, "tip_values", {}) or {}).items()}
        transform = str(getattr(result, "trait_transform", "none") or "none")
        existing = dict(getattr(result, "original_tip_values", {}) or {})
        if existing:
            return {str(k): float(v) for k, v in existing.items()}
        if transform == "log":
            return {taxon: math.exp(value) for taxon, value in values.items()}
        if transform == "log10":
            return {taxon: 10.0 ** value for taxon, value in values.items()}
        return dict(values)

    def _continuous_analysis_node_values(self, result) -> dict:
        existing = dict(getattr(result, "analysis_node_values", {}) or {})
        if existing:
            return {str(k): float(v) for k, v in existing.items()}
        metadata = dict(getattr(result, "metadata", {}) or {})
        use_median = str(metadata.get("summary_statistic", "mean") or "mean") == "median"
        return {
            str(key): float(
                getattr(node, "median" if use_median else "mean", 0.0) or 0.0
            )
            for key, node in dict(getattr(result, "node_results", {}) or {}).items()
        }

    def _continuous_original_node_values(self, result) -> dict:
        existing = dict(getattr(result, "original_node_values", {}) or {})
        if existing:
            return {str(k): float(v) for k, v in existing.items()}

        transform = str(getattr(result, "trait_transform", "none") or "none")
        metadata = dict(getattr(result, "metadata", {}) or {})
        use_median = str(metadata.get("summary_statistic", "mean") or "mean") == "median"
        original_key = "original_median" if use_median else "original_mean"
        values = {}
        for key, node in dict(getattr(result, "node_results", {}) or {}).items():
            payload = dict(getattr(node, "raw_method_payload", {}) or {})
            if original_key in payload:
                values[str(key)] = float(payload.get(original_key, 0.0) or 0.0)
                continue
            analysis_value = float(
                getattr(node, "median" if use_median else "mean", 0.0) or 0.0
            )
            if transform == "log":
                values[str(key)] = math.exp(analysis_value)
            elif transform == "log10":
                values[str(key)] = 10.0 ** analysis_value
            else:
                values[str(key)] = analysis_value
        return values

    def _apply_continuous_plot_scale_values(self) -> None:
        if not self._is_continuous_result():
            return
        result = self.current_result
        transform = str(getattr(result, "trait_transform", "none") or "none")
        plot_scale = str(getattr(result, "trait_plot_scale", "analysis") or "analysis")
        if transform == "none":
            plot_scale = "analysis"
            result.trait_plot_scale = "analysis"

        if plot_scale == "original":
            result.plot_tip_values = dict(getattr(result, "original_tip_values", {}) or {})
            result.plot_node_values = dict(getattr(result, "original_node_values", {}) or {})
        else:
            result.plot_tip_values = dict(getattr(result, "tip_values", {}) or {})
            result.plot_node_values = dict(getattr(result, "analysis_node_values", {}) or {})

        self._apply_continuous_display_scale_payloads()

        scale_values = list(result.plot_tip_values.values()) + list(result.plot_node_values.values())
        if scale_values:
            result.color_scale_min = min(float(v) for v in scale_values)
            result.color_scale_max = max(float(v) for v in scale_values)
            if result.color_scale_min == result.color_scale_max:
                result.color_scale_max = result.color_scale_min + 1.0

        stats = dict(getattr(result, "model_statistics", {}) or {})
        stats["trait_display_scale"] = str(getattr(result, "trait_display_scale", "analysis") or "analysis")
        stats["display_scale"] = self._continuous_scale_label(stats["trait_display_scale"])
        stats["trait_plot_scale"] = plot_scale
        stats["plot_scale"] = self._continuous_scale_label(plot_scale)
        stats["color_scale_min"] = float(getattr(result, "color_scale_min", 0.0) or 0.0)
        stats["color_scale_max"] = float(getattr(result, "color_scale_max", 1.0) or 1.0)
        result.model_statistics = stats
        metadata = dict(getattr(result, "metadata", {}) or {})
        metadata["display_scale_mode"] = stats["trait_display_scale"]
        metadata["display_scale"] = stats["display_scale"]
        metadata["plot_scale_mode"] = plot_scale
        metadata["plot_scale"] = stats["plot_scale"]
        result.metadata = metadata

    def _apply_continuous_display_scale_payloads(self) -> None:
        if not self._is_continuous_result():
            return
        result = self.current_result
        transform = str(getattr(result, "trait_transform", "none") or "none")
        display_scale = str(getattr(result, "trait_display_scale", "analysis") or "analysis")
        plot_scale = str(getattr(result, "trait_plot_scale", "analysis") or "analysis")
        if transform == "none":
            display_scale = "analysis"
            plot_scale = "analysis"
            result.trait_display_scale = "analysis"
            result.trait_plot_scale = "analysis"

        display_label = self._continuous_scale_label(display_scale)
        plot_label = self._continuous_scale_label(plot_scale)

        for clade_key, node in dict(getattr(result, "node_results", {}) or {}).items():
            payload = dict(getattr(node, "raw_method_payload", {}) or {})
            payload["trait_display_scale"] = display_scale
            payload["trait_plot_scale"] = plot_scale
            payload["display_scale"] = display_label
            payload["plot_scale"] = plot_label

            analysis_summary = self._continuous_node_analysis_summary(node, payload)
            original_summary = self._continuous_node_original_summary(clade_key, node, payload)
            payload.update({
                "analysis_mean": analysis_summary["mean"],
                "analysis_median": analysis_summary["median"],
                "analysis_lower95": analysis_summary["lower95"],
                "analysis_upper95": analysis_summary["upper95"],
                "original_mean": original_summary["mean"],
                "original_median": original_summary["median"],
                "original_lower95": original_summary["lower95"],
                "original_upper95": original_summary["upper95"],
            })
            if display_scale == "original" and transform != "none":
                chosen = original_summary
            else:
                chosen = analysis_summary
            payload["display_mean"] = chosen["mean"]
            payload["display_median"] = chosen["median"]
            payload["display_lower95"] = chosen["lower95"]
            payload["display_upper95"] = chosen["upper95"]

            plot_values = dict(getattr(result, "plot_node_values", {}) or {})
            if str(clade_key) in plot_values:
                payload["plot_mean"] = float(plot_values[str(clade_key)])
            elif plot_scale == "original" and transform != "none":
                payload["plot_mean"] = original_summary["mean"]
            else:
                payload["plot_mean"] = analysis_summary["mean"]
            node.raw_method_payload = payload

    def _continuous_node_analysis_summary(self, node, payload: dict) -> dict:
        return {
            "mean": float(payload.get("analysis_mean", getattr(node, "mean", 0.0)) or 0.0),
            "median": float(payload.get("analysis_median", getattr(node, "median", 0.0)) or 0.0),
            "lower95": float(payload.get("analysis_lower95", getattr(node, "lower95", 0.0)) or 0.0),
            "upper95": float(payload.get("analysis_upper95", getattr(node, "upper95", 0.0)) or 0.0),
        }

    def _continuous_node_original_summary(self, clade_key: str, node, payload: dict) -> dict:
        existing_keys = ["original_mean", "original_median", "original_lower95", "original_upper95"]
        if all(key in payload for key in existing_keys):
            return {
                "mean": float(payload.get("original_mean", 0.0) or 0.0),
                "median": float(payload.get("original_median", 0.0) or 0.0),
                "lower95": float(payload.get("original_lower95", 0.0) or 0.0),
                "upper95": float(payload.get("original_upper95", 0.0) or 0.0),
            }

        transform = str(getattr(self.current_result, "trait_transform", "none") or "none")
        samples = []
        for value in list(getattr(node, "raw_samples", []) or []):
            try:
                number = float(value)
            except Exception:
                continue
            if transform == "log":
                samples.append(math.exp(number))
            elif transform == "log10":
                samples.append(10.0 ** number)
            else:
                samples.append(number)
        if samples:
            return self._continuous_sample_summary(samples)

        values = dict(getattr(self.current_result, "original_node_values", {}) or {})
        mean = float(values.get(str(clade_key), getattr(node, "mean", 0.0)) or 0.0)
        return {"mean": mean, "median": mean, "lower95": mean, "upper95": mean}

    def _continuous_sample_summary(self, values: list) -> dict:
        clean = sorted(float(value) for value in list(values or []))
        if not clean:
            return {"mean": 0.0, "median": 0.0, "lower95": 0.0, "upper95": 0.0}
        return {
            "mean": sum(clean) / float(len(clean)),
            "median": self._continuous_quantile(clean, 0.5),
            "lower95": self._continuous_quantile(clean, 0.025),
            "upper95": self._continuous_quantile(clean, 0.975),
        }

    def _continuous_quantile(self, sorted_values: list, q: float) -> float:
        values = list(sorted_values or [])
        if not values:
            return 0.0
        if len(values) == 1:
            return float(values[0])
        q = max(0.0, min(1.0, float(q)))
        pos = q * (len(values) - 1)
        lower = int(pos)
        upper = min(lower + 1, len(values) - 1)
        fraction = pos - lower
        return float(values[lower]) * (1.0 - fraction) + float(values[upper]) * fraction

    def _refresh_result_context_preserving_selection(self) -> None:
        selected = str(self.current_selected_clade_key or "")
        payload = self.current_payload
        self._rebuild_standard_context()
        self._sync_node_info_panel()
        if selected:
            self.node_info_panel.select_row_by_clade_key(selected)
            if payload is not None:
                self._display_payload_only(payload)

    def _display_payload_only(self, payload: dict) -> None:
        self.layout_editor.sync_selection()
        self.current_payload = payload
        standard_payload = None

        if self.current_result is None or self.result_adapter is None:
            self.node_info_panel.show_basic_node_info(payload)
        else:
            standard_payload = self._build_standard_payload_from_tree_payload(payload)
            if standard_payload is None:
                self.node_info_panel.show_basic_node_info(payload)
            else:
                self.node_info_panel.show_standard_node_info(
                    tree_payload=payload,
                    standard_payload=standard_payload,
                )

        if payload and "error" not in payload:
            display_node_id = str(
                getattr(standard_payload, "display_node_id", "") or ""
            ).strip()
            if display_node_id:
                status_text = "Selected node: node %s" % display_node_id
            else:
                node_name = str(payload.get("name", "") or "").strip()
                if not node_name or node_name in ("<internal node>", "<内部节点>"):
                    node_name = "Internal node selected"
                status_text = "Selected node: %s" % node_name
            adapter = getattr(self.renderer, "adapter", None)
            if adapter and adapter.get_display_profile() == "occupancy":
                data = adapter.branch_occupancy
                key = payload.get("clade_signature")
                if key in data["edges"]:
                    shares = data["edges"][key]
                    status_text += " | Branch occupancy: " + (", ".join(
                        "%s %.1f%%" % (a, 100*v) for a, v in zip(data["areas"], shares))
                        if shares is not None else "undefined (zero branch length)")
            self.statusBar().showMessage(status_text)
        else:
            self.statusBar().showMessage(str(payload.get("error", "")) if payload else "")

    def _build_standard_payload_from_tree_payload(self, payload: dict):
        if not payload or "error" in payload or self.result_adapter is None:
            return None

        clade_key = str(payload.get("clade_signature", "") or "").strip()
        if not clade_key:
            return None

        if clade_key in self.standard_node_payloads:
            return self.standard_node_payloads[clade_key]

        node_name = str(payload.get("name", "") or "")
        return self.result_adapter.build_node_payload(clade_key, node_name=node_name)

    def _clear_node_selection(self):
        if self.layout_editor.drag is not None:
            self.layout_editor.cancel_drag()
            return
        self._set_selected_clade("", toggle=False)

    def _set_selected_clade(self, clade_key: str, payload: dict = None, toggle: bool = True) -> None:
        clade_key = str(clade_key or "").strip()

        if self.renderer is None:
            return

        if toggle and clade_key and self.current_selected_clade_key == clade_key:
            self.current_selected_clade_key = ""
            self.renderer.select_node_by_clade_key("")
            self.tree_panel.refresh_tree(preserve_view=True)
            self.node_info_panel.clear_list_selection()

            if payload:
                self.node_info_panel.show_basic_node_info(payload)
            else:
                self.node_info_panel.show_basic_node_info({})
            self.layout_editor.sync_selection()
            self._sync_figure_group_buttons()
            self.current_payload = None
            self.statusBar().showMessage("No node selected")
            return

        self.current_selected_clade_key = clade_key
        returned_payload = self.renderer.select_node_by_clade_key(clade_key)
        self.tree_panel.refresh_tree(preserve_view=True)
        self.node_info_panel.select_row_by_clade_key(clade_key)

        if payload is None:
            payload = returned_payload

        if payload is not None:
            self._display_payload_only(payload)
        self._sync_figure_group_buttons()
        if not clade_key:
            self.current_payload = None
            self.node_info_panel.show_basic_node_info({})
            self.statusBar().showMessage("No node selected")

    def show_node_payload(self, payload: dict) -> None:
        if not payload or "error" in payload:
            self.current_selected_clade_key = ""
            if self.renderer is not None:
                self.renderer.select_node_by_clade_key("")
            self.node_info_panel.clear_list_selection()
            self._display_payload_only(payload or {})
            self._sync_figure_group_buttons()
            return

        clade_key = str(payload.get("clade_signature", "") or "").strip()
        standard_payload = None
        if self.current_result is not None and clade_key:
            standard_payload = self._build_standard_payload_from_tree_payload(payload)

        if standard_payload is None:
            self.current_selected_clade_key = ""
            if self.renderer is not None:
                self.renderer.select_node_by_clade_key("")
            self.node_info_panel.clear_list_selection()
            self._display_payload_only(payload)
            self._sync_figure_group_buttons()
            return

        self._set_selected_clade(clade_key, payload=payload, toggle=True)
        if self.dtt_panel.isVisible():
            self.dtt_panel.select_clade(self.current_selected_clade_key)

    def _on_state_color_changed(self, state: str, color: str) -> None:
        if self.current_result is None:
            return

        state = str(state).strip()
        color = str(color).strip()
        if not state or not color:
            return

        if self._range_color_mode == "independent" and self._is_range_color_result():
            independent = self._display_state_colors()
            independent[state] = color
            self.current_result.independent_state_colors = independent
        else:
            state_members = dict(getattr(self.current_result, "state_area_members", {}) or {})
            members = list(state_members.get(state, []) or [])
            if not members and state in list(getattr(self.current_result, "area_order", []) or []):
                members = [state]
            if len(members) == 1:
                area_colors = dict(getattr(self.current_result, "area_colors", {}) or {})
                area_colors[members[0]] = color
                RangeStateColorMapper.apply_to_result(
                    self.current_result,
                    area_order=list(getattr(self.current_result, "area_order", []) or []),
                    base_colors=area_colors,
                )
            else:
                self.current_result.state_colors[state] = color
                for node_result in self.current_result.node_results.values():
                    labels = list(getattr(node_result, "pie_labels", []) or [])
                    if not labels:
                        labels = list(getattr(node_result, "states", []) or [])
                        node_result.pie_labels = labels
                    node_result.pie_colors = [
                        self.current_result.state_colors.get(label, "#808080")
                        for label in labels
                    ]

        self._rebuild_standard_context()
        self._sync_node_info_panel()

        if self.current_payload is not None:
            self._display_payload_only(self.current_payload)

        if self.renderer is not None:
            if self._is_range_color_result():
                self._apply_range_color_mode_to_renderer(rebuild=True)
            else:
                self.renderer.apply_leaf_states(
                    self.leaf_state_map,
                    self.current_result.state_colors,
                )
                self.renderer.set_result(self.current_result)
                self.refresh_view()
        self._refresh_legend()

    def _toggle_leaf_name(self, checked: bool) -> None:
        if self.renderer is None:
            return
        self.renderer.set_show_leaf_name(checked)
        self.tree_panel.refresh_annotations("names")
        self._update_context_status()

    def _toggle_branch_length(self, checked: bool) -> None:
        if self.renderer is None:
            return
        self.renderer.set_show_branch_length(checked)
        self.tree_panel.refresh_annotations("lengths")
        self._update_context_status()

    def _toggle_branch_support(self, checked: bool) -> None:
        if self.renderer is None:
            return
        self.renderer.set_show_branch_support(checked)
        self.tree_panel.refresh_annotations("support")
        self._update_context_status()

    def _toggle_circular_tree(self, checked: bool) -> None:
        if self.renderer is None:
            return
        self.renderer.set_circular_enabled(checked)
        self.refresh_view(preserve_view=False)
        self._show_time_scale_status()
        self._update_context_status()

    def _choose_branch_mode(self, mode) -> None:
        if self.renderer is None:
            return
        self.renderer.adapter.set_branch_mode(mode)
        self.refresh_view(preserve_view=False)
        self._show_time_scale_status()
        self._update_context_status()

    def _on_tree_detail_changed(self, *args) -> None:
        if self._updating_tree_display_controls or self.renderer is None:
            return
        set_profile = getattr(self.renderer, "set_display_profile", None)
        if not callable(set_profile):
            return
        profile = str(self.tree_detail_combo.currentData() or "auto")
        if profile == "occupancy":
            from PyQt5.QtWidgets import QInputDialog
            old = self.renderer.adapter.get_display_profile()
            ok = False
            try:
                choices = self._occupancy_sources
                if len(choices) == 1:
                    ok = self._load_occupancy(choices[0][0])
                elif choices:
                    labels = ["%d. %s" % (i+1, label) for i, (_, label) in enumerate(choices)]
                    label, accepted = QInputDialog.getItem(self, "BSM branch occupancy", "History set:", labels, editable=False)
                    if accepted:
                        ok = self._load_occupancy(choices[labels.index(label)][0])
            except Exception as exc:
                QMessageBox.warning(self, "Cannot display BSM occupancy", str(exc))
            if not ok:
                self.tree_detail_combo.blockSignals(True)
                self._set_combo_data(self.tree_detail_combo, old)
                self.tree_detail_combo.blockSignals(False)
                return
        set_profile(profile)
        self._sync_pin()
        self._refresh_legend()
        self.tree_panel.refresh_tree(preserve_view=True, anchor_branch=True)
        self._update_context_status()
        self._update_appearance_detail_note()

    def _on_continuous_display_scale_changed(self, *args) -> None:
        if self._updating_continuous_scale_controls or not self._is_continuous_result():
            return
        scale = str(self.continuous_display_combo.currentData() or "analysis")
        transform = str(getattr(self.current_result, "trait_transform", "none") or "none")
        if transform == "none":
            scale = "analysis"
        self.current_result.trait_display_scale = scale
        self._apply_continuous_plot_scale_values()
        self._refresh_result_context_preserving_selection()
        self._configure_continuous_scale_controls()

    def _on_continuous_plot_scale_changed(self, *args) -> None:
        if self._updating_continuous_scale_controls or not self._is_continuous_result():
            return
        scale = str(self.continuous_color_combo.currentData() or "analysis")
        transform = str(getattr(self.current_result, "trait_transform", "none") or "none")
        if transform == "none":
            scale = "analysis"
        self.current_result.trait_plot_scale = scale
        self._apply_continuous_plot_scale_values()
        self._refresh_result_context_preserving_selection()

        if self.renderer is not None:
            self.renderer.set_result(self.current_result)
            if self.current_selected_clade_key:
                self.renderer.select_node_by_clade_key(self.current_selected_clade_key)
            self.tree_panel.refresh_tree(preserve_view=True)
        self._configure_continuous_scale_controls()

    def _export_png(self) -> None:
        if self.renderer is None:
            QMessageBox.warning(self, "Cannot Export", "No tree is available to export.")
            return

        file_path, _ = get_save_file_name(self, "Export PNG", "", "PNG Files (*.png)")
        if not file_path:
            return
        if not file_path.lower().endswith(".png"):
            file_path += ".png"

        try:
            self.export_service.export_tree_png(self.renderer, file_path)
            self.statusBar().showMessage(f"PNG exported: {file_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _export_svg(self) -> None:
        if self.renderer is None:
            QMessageBox.warning(self, "Cannot Export", "No tree is available to export.")
            return

        file_path, _ = get_save_file_name(self, "Export SVG", "", "SVG Files (*.svg)")
        if not file_path:
            return
        if not file_path.lower().endswith(".svg"):
            file_path += ".svg"

        try:
            self.export_service.export_tree_svg(self.renderer, file_path)
            self.statusBar().showMessage(f"SVG exported: {file_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _export_csv(self) -> None:
        if self.current_result is None:
            QMessageBox.warning(self, "Cannot Export", "No result is available to export.")
            return

        file_path, _ = get_save_file_name(self, "Export CSV", "", "CSV Files (*.csv)")
        if not file_path:
            return
        if not file_path.lower().endswith(".csv"):
            file_path += ".csv"

        try:
            self.export_service.export_result_csv(
                self.current_result,
                file_path,
                method_name=self.current_method_name,
            )
            self.statusBar().showMessage(f"CSV exported: {file_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _export_node_summary_csv(self) -> None:
        if self.current_result is None:
            QMessageBox.warning(self, "Export unavailable", "No result is available for export.")
            return

        file_path, _ = get_save_file_name(
            self,
            "Export Node Summary CSV",
            "",
            "CSV Files (*.csv)",
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".csv"):
            file_path += ".csv"

        try:
            self.export_service.export_node_summary_csv(
                self.current_result,
                file_path,
                method_name=self.current_method_name,
            )
            self.statusBar().showMessage("Exported node summary CSV: %s" % file_path)
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))

    def _export_pdf(self) -> None:
        if self.renderer is None:
            QMessageBox.warning(self, "Cannot Export", "No tree is available to export.")
            return

        file_path, _ = get_save_file_name(self, "Export PDF", "", "PDF Files (*.pdf)")
        if not file_path:
            return
        if not file_path.lower().endswith(".pdf"):
            file_path += ".pdf"

        try:
            self.export_service.export_tree_pdf(self.renderer, file_path)
            self.statusBar().showMessage(f"PDF exported: {file_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _tree_legend_data(self):
        if self.renderer is None:
            return [], "State legend"
        panel = self.node_info_panel
        adapter = self.renderer.adapter
        if adapter.get_display_profile() == "occupancy" and adapter.branch_occupancy:
            palette = adapter.occupancy_palette()
            entries = [("Branch: " + a, [palette[a]]) for a in adapter.branch_occupancy["areas"]]
            pinned_states = set()
            for key in adapter.pinned_pies:
                node = self.current_result.node_results.get(key)
                if node:
                    pinned_states.update(getattr(node, "pie_labels", []) or [])
            entries.extend(("Pie: " + label, panel._range_color_segments(label) or [color])
                           for label, color in panel._legend_rows_for_result() if label in pinned_states)
            entries.extend(("Tip: " + label, colors) for label, colors in adapter.tip_state_legend())
            return entries, ("BSM branches: refitted model; pies: original fit" if adapter.branch_occupancy.get("refit")
                             else "Branch occupancy (BSM)")
        entries = [(label, panel._range_color_segments(label) or [color])
                   for label, color in panel._legend_rows_for_result()]
        if self._is_continuous_result():
            return entries, "Continuous color scale (%s labels)" % getattr(self.current_result, "trait_display_scale", "analysis")
        adapter = getattr(self.renderer, "adapter", None)
        tip_legend = getattr(adapter, "tip_state_legend", None)
        seen = {label for label, _ in entries}
        if callable(tip_legend):
            entries.extend((label, colors) for label, colors in tip_legend() if label not in seen)
        return entries, "State legend" if self.current_result is not None else "Tip states"

    def _refresh_legend(self):
        entries, title = self._tree_legend_data()
        self.legend_action.setEnabled(bool(entries))
        self.legend_action.setToolTip(
            "Show the legend on the tree canvas, then drag it to position." if entries else
            "No state colors are available. Load a matrix or a reconstruction result first."
        )
        if self._legend_dialog is not None:
            self._legend_dialog.set_legend(entries, title)
        if self.renderer is not None:
            self.renderer.adapter.set_legend_data(entries, title)
        self._sync_canvas_legend_controls()

    def _sync_canvas_legend_controls(self):
        if self.renderer is None:
            return
        state = self.renderer.adapter.tree_layout()["legend"]
        self.legend_action.setChecked(state["visible"])
        for control, value in ((self.legend_font_size, state["font_size"]), (self.legend_columns, state["columns"])):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        available = self.legend_action.isEnabled()
        for control in (self.legend_font_size, self.legend_columns, self.legend_reset_button, self.legend_preview_button):
            control.setEnabled(available)

    def _toggle_canvas_legend(self, checked):
        if self.renderer is None:
            return
        state = self.renderer.adapter.tree_layout()
        state["legend"]["visible"] = bool(checked)
        self.layout_editor.commit(state, "Show legend" if checked else "Hide legend")
        if checked:
            self.tree_panel.fit_to_view()

    def _add_canvas_legend(self):
        self.show_tree_settings(self.appearance_legend_page)
        self._toggle_canvas_legend(True)

    def _change_canvas_legend_style(self):
        if self.renderer is None:
            return
        state = self.renderer.adapter.tree_layout()
        state["legend"].update(font_size=self.legend_font_size.value(), columns=self.legend_columns.value())
        self.layout_editor.commit(state, "Style legend")

    def _reset_canvas_legend_position(self):
        if self.renderer is None:
            return
        state = self.renderer.adapter.tree_layout()
        state["legend"]["positions"].pop(self.renderer.adapter._tree_mode, None)
        self.layout_editor.commit(state, "Reset legend position")
        self.tree_panel.fit_to_view()

    def _show_tree_legend(self):
        entries, title = self._tree_legend_data()
        if not entries:
            QMessageBox.information(self, "Tree Legend", "No state colors are available. Load a matrix or a reconstruction result first.")
            return
        if self._legend_dialog is None:
            from gui.dialogs.tree_legend_dialog import TreeLegendDialog
            self._legend_dialog = TreeLegendDialog(self)
        self._legend_dialog.set_legend(entries, title)
        self._legend_dialog.show()
        self._legend_dialog.raise_()
        self._legend_dialog.activateWindow()

    def closeEvent(self, event):
        if not self.confirm_figure_close():
            event.ignore()
            return
        self.tree_panel.cancel_pending_view_updates()
        self.dtt_panel.save_view()
        if self._legend_dialog is not None:
            self._legend_dialog.close()
        self.node_info_panel.time_dialog.close()
        if self.has_unsaved_figure():
            self.mark_figure_clean(saved=False)
        super().closeEvent(event)

    def _export_png_with_legend(self) -> None:
        entries, title = self._tree_legend_data()
        if not entries:
            QMessageBox.warning(self, "Cannot Export", "No state colors are available for this tree.")
            return
        path, _ = get_save_file_name(self, "Export PNG with Global Legend", "", "PNG Files (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            from gui.tree_legend_export import export_png_with_legend
            export_png_with_legend(self.renderer, path, entries, title)
            self.statusBar().showMessage("Exported PNG with global legend: %s" % path)
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _export_continuous_figure(self) -> None:
        if not self._is_continuous_result():
            QMessageBox.warning(
                self,
                "Export unavailable",
                "Experimental publication-style export is only available for continuous-trait results.",
            )
            return

        file_path, _ = get_save_file_name(
            self,
            "Export experimental publication-style figure",
            "",
            "PNG Files (*.png);;PDF Files (*.pdf);;SVG Files (*.svg)",
        )
        if not file_path:
            return
        lower = file_path.lower()
        if not (lower.endswith(".png") or lower.endswith(".pdf") or lower.endswith(".svg")):
            file_path += ".png"

        try:
            self._apply_continuous_plot_scale_values()
            self.export_service.export_continuous_publication_figure(
                self.current_result,
                file_path,
                method_name=self.current_method_name,
            )
            self.statusBar().showMessage("Exported experimental publication-style figure: %s" % file_path)
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))

    def _on_node_entry_clicked(self, clade_key: str) -> None:
        self._set_selected_clade(clade_key, payload=None, toggle=False)
