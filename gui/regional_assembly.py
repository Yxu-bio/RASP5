"""Cross-clade regional assembly on the existing cancellable project lifecycle."""
import csv
import json
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

from PyQt5.QtCore import QAbstractTableModel, QByteArray, QMarginsF, QModelIndex, QObject, QRectF, QSize, QSizeF, Qt
from PyQt5.QtGui import QImage, QPainter, QPdfWriter
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTabWidget, QTableWidget,
    QTableView, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from application.services.regional_assembly_service import EVENT_COLUMNS, SUMMARY_COLUMNS, RegionalAssemblyService, read_events
from domain.models.regional_assembly_config import METHOD, OBJECT_TYPE, RegionalAssemblyConfig
from gui.file_dialog_paths import get_open_file_name, get_save_file_name
from gui.icons import icon
from gui.widgets.regional_figure_preview import RegionalFigurePreview
from gui.widgets.regional_assembly_plot import LABELS, render_regional_series, render_regional_panels
from gui.workers.trait_history_worker import TraitHistoryWorker


class RegionalAssemblyConfigDialog(QDialog):
    def __init__(self, project, projects, parent=None):
        super().__init__(parent)
        self.project, self.projects = project, projects
        self.setWindowTitle("Regional Assembly")
        self.resize(1000, 750)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        history_page, event_page = QWidget(), QWidget()
        self.tabs.addTab(history_page, "Saved stochastic histories")
        self.tabs.addTab(event_page, "Dated events")
        history = QVBoxLayout(history_page)
        self.source_table = QTableWidget(0, 8)
        self.source_table.setHorizontalHeaderLabels(["Use", "Saved result", "Clade", "Group", "Ma / tree unit", "Pool weight", "Shared areas", "Present tolerance (Ma)"])
        self.source_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        history.addWidget(self.source_table)
        self.sources = []
        for item in project.objects:
            run = project.run_by_id(item.generated_by_run_id)
            if item.object_type not in ("bsm_event_set", "biogeo_rs_bsm", "biogeo_rs_sources") or not run or run.status != "completed":
                continue
            base = item
            if item.object_type == "biogeo_rs_sources":
                base = project.object_by_id(item.metadata.get("source_bsm_object_id", ""))
            if base is None:
                continue
            try:
                path = projects.resolve_object_path(project, base)
                if base.object_type == "biogeo_rs_bsm":
                    from infrastructure.biogeo_rs.bsm import _decode
                    with (path.parent / "areas.tsv").open(encoding="utf-8-sig", newline="") as stream:
                        areas = [_decode(r["area"]) for r in csv.DictReader(stream, delimiter="\t")]
                else:
                    root = projects.resolve_relative_path(project, base.metadata["bsm_directory"])
                    areas = json.loads((root / "bsm_summary.json").read_text(encoding="utf-8"))["area_names"]
            except (OSError, KeyError, ValueError):
                continue
            row = len(self.sources)
            self.sources.append(dict(object_id=item.object_id, area_mapping={a: a for a in areas}))
            self.source_table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Unchecked)
            self.source_table.setItem(row, 0, check)
            name = QTableWidgetItem(item.name)
            name.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.source_table.setItem(row, 1, name)
            self.source_table.setItem(row, 2, QTableWidgetItem("Clade %s" % (row+1)))
            self.source_table.item(row, 2).setToolTip("Alternative trees with the same taxa share one clade name. Each clade contributes once per joint history.")
            self.source_table.setItem(row, 3, QTableWidgetItem(""))
            scale = QDoubleSpinBox()
            scale.setDecimals(8)
            scale.setRange(.00000001, 1000000)
            scale.setValue(1)
            self.source_table.setCellWidget(row, 4, scale)
            weight = QDoubleSpinBox()
            weight.setDecimals(6)
            weight.setRange(.000001, 1000000)
            weight.setValue(1)
            weight.setToolTip("Relative weight within this clade; equal weights treat selected pools equally, regardless of their history counts.")
            self.source_table.setCellWidget(row, 5, weight)
            button = QPushButton(icon("Map"), "Areas...")
            button.clicked.connect(lambda checked=False, r=row: self.edit_mapping(r))
            self.source_table.setCellWidget(row, 6, button)
            tolerance = QDoubleSpinBox()
            tolerance.setDecimals(8)
            tolerance.setRange(0, 1000000)
            tolerance.setSpecialValueText("Off")
            tolerance.setToolTip("Explicitly keep tips this close to 0 Ma resident to the present. Use only for known rounding errors, not genuinely older tips. Original tree and fit are unchanged.")
            self.source_table.setCellWidget(row, 7, tolerance)
        self.source_table.setColumnWidth(7, 170)
        self.source_table.setColumnWidth(0, 42)
        for column, width in ((2, 180), (3, 90), (4, 135), (5, 110), (6, 105)):
            self.source_table.setColumnWidth(column, width)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Regions"))
        bar.addStretch()
        for symbol, tip, callback in (("FolderPlus", "Add region", self.add_region), ("Trash2", "Remove selected region", self.remove_region)):
            button = QToolButton()
            button.setIcon(icon(symbol))
            button.setToolTip(tip)
            button.clicked.connect(callback)
            bar.addWidget(button)
        history.addLayout(bar)
        self.region_table = QTableWidget(0, 2)
        self.region_table.setHorizontalHeaderLabels(["Region", "Shared area members (separated by |)"])
        self.region_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.region_table.setMaximumHeight(180)
        history.addWidget(self.region_table)
        self.source_table.itemChanged.connect(self.selection_changed)
        event_layout = QVBoxLayout(event_page)
        event_bar = QHBoxLayout()
        self.event_file = QLineEdit()
        self.event_file.setReadOnly(True)
        event_bar.addWidget(self.event_file, 1)
        browse = QPushButton(icon("FolderOpen"), "Import CSV...")
        browse.clicked.connect(self.choose_events)
        event_bar.addWidget(browse)
        template = QPushButton(icon("Download"), "CSV template...")
        template.clicked.connect(self.save_template)
        event_bar.addWidget(template)
        event_layout.addLayout(event_bar)
        self.event_status = QLabel("No event catalogue selected")
        self.event_status.setWordWrap(True)
        self.event_status.setTextFormat(Qt.PlainText)
        event_layout.addWidget(self.event_status)
        self.event_preview = QTableWidget(0, len(EVENT_COLUMNS))
        self.event_preview.setHorizontalHeaderLabels(["Event ID", "Clade", "Group", "Event type", "Region", "Age (Ma)", "Younger (Ma)", "Older (Ma)"])
        self.event_preview.setEditTriggers(QTableWidget.NoEditTriggers)
        self.event_preview.setAlternatingRowColors(True)
        self.event_preview.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.event_preview.horizontalHeader().setStretchLastSection(True)
        event_layout.addWidget(self.event_preview, 1)
        layout.addWidget(self.tabs, 1)
        form = QFormLayout()
        self.bin_width, self.max_age = QDoubleSpinBox(), QDoubleSpinBox()
        self.bin_width.setDecimals(4)
        self.bin_width.setRange(.0001, 100000)
        self.bin_width.setValue(1)
        self.max_age.setRange(0, 10000000)
        self.max_age.setSpecialValueText("Full input span")
        self.replicates, self.seed, self.smoothing = QSpinBox(), QSpinBox(), QSpinBox()
        self.replicates.setRange(1, 10000)
        self.replicates.setValue(20)
        self.seed.setRange(0, 2147483646)
        self.seed.setValue(1)
        self.smoothing.setRange(1, 101)
        self.smoothing.setSingleStep(2)
        self.smoothing.setValue(5)
        for name, widget in (("Time bin (Ma)", self.bin_width), ("Oldest displayed age (Ma)", self.max_age),
                             ("Joint histories (without replacement)", self.replicates), ("Pairing seed", self.seed),
                             ("Interval smoothing (odd number of bins)", self.smoothing)):
            form.addRow(name, widget)
        layout.addLayout(form)
        def change_mode():
            native = self.tabs.currentIndex() == 0
            for widget in (self.replicates, self.seed):
                widget.setEnabled(native)
            self.smoothing.setEnabled(not native)
        self.tabs.currentChanged.connect(change_mode)
        change_mode()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Analyze")
        buttons.button(QDialogButtonBox.Ok).setIcon(icon("Play"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_region(self, name="", members=None):
        if not isinstance(name, str):
            name = ""
        row = self.region_table.rowCount()
        self.region_table.insertRow(row)
        self.region_table.setItem(row, 0, QTableWidgetItem(name))
        self.region_table.setItem(row, 1, QTableWidgetItem("|".join(members or [])))

    def remove_region(self):
        if self.region_table.currentRow() >= 0:
            self.region_table.removeRow(self.region_table.currentRow())

    def selection_changed(self, item):
        if item.column() == 0 and item.checkState() == Qt.Checked:
            for area in self.sources[item.row()]["area_mapping"].values():
                if all(self.region_table.item(i, 0).text() != area for i in range(self.region_table.rowCount())):
                    self.add_region(area, [area])

    def edit_mapping(self, row):
        dialog = QDialog(self)
        dialog.setWindowTitle("Shared geographic areas")
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        controls = {}
        for native, shared in self.sources[row]["area_mapping"].items():
            edit = QLineEdit(shared)
            form.addRow(native, edit)
            controls[native] = edit
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec_():
            self.sources[row]["area_mapping"] = {key: edit.text().strip() for key, edit in controls.items()}
            for shared in self.sources[row]["area_mapping"].values():
                if shared and all(self.region_table.item(i, 0).text() != shared for i in range(self.region_table.rowCount())):
                    self.add_region(shared, [shared])

    def choose_events(self):
        path, _ = get_open_file_name(self, "Import dated regional events", "", "CSV files (*.csv)")
        if path:
            try:
                events = read_events(path)
                self.event_file.setText(path)
                preview = events[:200]
                self.event_status.setText("%s regional records | %s original event IDs | %s | Preview: %s / %s records" % (
                    len(events), len({r["event_id"] for r in events}), ", ".join(sorted({r["region"] for r in events})), len(preview), len(events)))
                self.event_preview.setRowCount(len(preview))
                for i, row in enumerate(preview):
                    for j, field in enumerate(EVENT_COLUMNS):
                        value = row[field]
                        self.event_preview.setItem(i, j, QTableWidgetItem("" if value is None else str(value)))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Event Import Failed", str(exc))

    def save_template(self):
        path, _ = get_save_file_name(self, "Dated-event template", "regional-events.csv", "CSV files (*.csv)")
        if path:
            try:
                with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(EVENT_COLUMNS)
            except OSError as exc:
                QMessageBox.warning(self, "Template Export Failed", str(exc))

    @property
    def config(self):
        cfg = RegionalAssemblyConfig(mode="histories" if self.tabs.currentIndex() == 0 else "dated_events",
            bin_width=self.bin_width.value(), max_age=self.max_age.value(), replicates=self.replicates.value(),
            seed=self.seed.value(), smoothing_bins=self.smoothing.value())
        if cfg.mode == "dated_events":
            cfg.event_file = self.event_file.text()
        else:
            for row, source in enumerate(self.sources):
                if self.source_table.item(row, 0).checkState() == Qt.Checked:
                    cfg.sources.append(dict(source, clade=self.source_table.item(row, 2).text().strip(),
                        group=self.source_table.item(row, 3).text().strip(), ma_per_unit=self.source_table.cellWidget(row, 4).value(),
                        weight=self.source_table.cellWidget(row, 5).value()))
                    tolerance = self.source_table.cellWidget(row, 7).value()
                    if tolerance:
                        cfg.sources[-1]["present_day_tolerance_ma"] = tolerance
            for row in range(self.region_table.rowCount()):
                name = self.region_table.item(row, 0).text().strip()
                members = [s.strip() for s in self.region_table.item(row, 1).text().split("|") if s.strip()]
                if name in cfg.regions:
                    raise ValueError("Duplicate region name: " + name)
                cfg.regions[name] = members
        cfg.validate()
        return cfg

    def accept(self):
        try:
            config = self.config
            if config.mode == "histories" and QMessageBox.question(self, "Confirm geography and time",
                    "Are these dated trees, with the Ma conversion factors shown above?\n\n"
                    "The youngest sampled tip of every tree must represent the present (0 Ma). Fossil-only trees need an absolute time offset and are not supported here.\n\n"
                    "If a present-day tolerance is enabled, confirm that ALL tips within it are extant tips affected by rounding, not genuinely older samples.\n\n"
                    "Identical shared-area names must mean the same geographic region in every clade. Confirm the area mappings before combining histories.",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        except ValueError as exc:
            QMessageBox.warning(self, "Regional Assembly Inputs", str(exc))
            return
        super().accept()


class _RegionalValuesModel(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows, self.fields = [], ()

    def replace(self, rows, fields):
        self.beginResetModel()
        self.rows, self.fields = rows, fields
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.fields)

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and index.isValid():
            value = self.rows[index.row()][self.fields[index.column()]]
            return 'NA' if value is None else str(value)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return self.fields[section] if orientation == Qt.Horizontal else str(section+1)


class RegionalAssemblyResultDialog(QDialog):
    def __init__(self, result, path, parent=None, plot_data=None):
        super().__init__(parent)
        self.result, self.path = result, Path(path)
        self.history_view = result['config']['mode'] == 'histories'
        self.view_settings = None
        self.focus_series = None
        self.chart_options = None
        self.selected_columns = SUMMARY_COLUMNS
        self.labels = dict(LABELS)
        if result["config"]["mode"] == "dated_events":
            self.labels.update(unresolved="Undetermined regional direction",
                cumulative_unresolved="Cumulative undetermined regional direction",
                interval_support_unresolved="Interval support: undetermined regional direction")
        self.setWindowTitle("Regional Assembly")
        self.resize(1130, 800)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMinMaxButtonsHint)
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.group, self.region, self.metric = QComboBox(), QComboBox(), QComboBox()
        self.group.addItems(sorted({r["group"] for r in result["summary"]}, key=lambda s: (s != "All clades", s)))
        self.region.addItem("Compare regions", None)
        for region in sorted({r["region"] for r in result["summary"]}):
            self.region.addItem(region, region)
        for metric in dict.fromkeys(r["metric"] for r in result["summary"]):
            self.metric.addItem(self.labels.get(metric, metric), metric)
        if self.history_view:
            self.metric.addItem(LABELS['immigration_per_resident_ma'], 'immigration_per_resident_ma')
        initial = "interval_support_in_situ" if not self.history_view else "residents_end"
        self.metric.setCurrentIndex(max(0, self.metric.findData(initial)))
        for name, widget in (("Group", self.group), ("Region", self.region)):
            toolbar.addWidget(QLabel(name))
            toolbar.addWidget(widget, 1)
            widget.currentIndexChanged.connect(self.refresh)
        self.metric.hide()
        self.metric.currentIndexChanged.connect(self.refresh)
        self.settings_panel = QWidget()
        settings = QVBoxLayout(self.settings_panel)
        settings.setContentsMargins(0, 0, 0, 0)
        self.settings_toggle = QToolButton()
        self.settings_toggle.setIcon(icon("SlidersHorizontal"))
        self.settings_toggle.setText("View options")
        self.settings_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.settings_toggle.setCheckable(True)
        self.settings_toggle.toggled.connect(self.settings_panel.setVisible)
        toolbar.addWidget(self.settings_toggle)
        if self.history_view:
            from application.services.regional_plot_data import RegionalPlotData
            self.plot_data = plot_data if plot_data is not None else RegionalPlotData(result)
            self.process_measure = QComboBox()
            for label, value in (('Cumulative contributions', 'cumulative'), ('Events per time bin', 'events'), ('Events / resident / Ma', 'rates')):
                self.process_measure.addItem(label, value)
            self.process_measure.setCurrentIndex(1)
            self.process_measure.hide()
            self.process_measure.currentIndexChanged.connect(self.refresh)
        self.export_format = QComboBox()
        self.export_format.addItems(["SVG", "PDF", "PNG", "CSV"])
        toolbar.addWidget(self.export_format)
        export = QToolButton()
        export.setIcon(icon("Download"))
        export.setToolTip("Export displayed figure or table")
        export.clicked.connect(self.export)
        toolbar.addWidget(export)
        layout.addLayout(toolbar)
        layout.addWidget(self.settings_panel)
        self.settings_panel.hide()
        if self.history_view:
            controls = QHBoxLayout()
            self.view_mode, self.smooth, self.band, self.scale_mode = QComboBox(), QComboBox(), QComboBox(), QComboBox()
            self.view_mode.addItem('Processes by region', 'processes')
            self.view_mode.addItem('Compare regions', 'regions')
            self.view_mode.setCurrentIndex(1)
            self.oldest = QDoubleSpinBox()
            self.oldest.setDecimals(4)
            span = max(r['older_ma'] for r in result['summary'])
            self.oldest.setRange(.0001, max(.0001, span))
            self.oldest.setValue(min(40., span))
            self.oldest.setToolTip('Display 0 to this age in Ma. Earlier events remain included in cumulative totals.')
            for value in (1, 2, 5, 10):
                self.smooth.addItem('Off' if value == 1 else '%s bins' % value, value)
            self.smooth.setToolTip('Trailing window in each history: mean bin counts, or summed events / summed resident-time exposure. Not an average of plotted medians.')
            for value in (90, 50):
                self.band.addItem('%s%%' % value, value)
            for value in ('Linear', 'Log10'):
                self.scale_mode.addItem(value)
            self.view_mode.hide()
            self.view_mode.currentIndexChanged.connect(self.refresh)
            for label, widget in (('Oldest (Ma)', self.oldest), ('Smooth', self.smooth),
                                  ('Band', self.band), ('Y scale', self.scale_mode)):
                controls.addWidget(QLabel(label))
                controls.addWidget(widget, 1)
                (widget.valueChanged if widget is self.oldest else widget.currentIndexChanged).connect(self.refresh)
            settings.addLayout(controls)
            support_bar = QHBoxLayout()
            self.advanced = QToolButton()
            self.advanced.setText("Advanced")
            self.advanced.setCheckable(True)
            support_bar.addWidget(self.advanced)
            threshold_label = QLabel('Minimum valid histories')
            support_bar.addWidget(threshold_label)
            self.support = QSpinBox()
            self.support.setRange(0, 100)
            self.support.setValue(80)
            self.support.setSuffix('%')
            self.support.setToolTip('Below this display threshold: hollow markers only, no connecting line or band. This is not a significance test.')
            self.support.valueChanged.connect(self.refresh)
            support_bar.addWidget(self.support)
            self.shared_axes = QCheckBox('Shared Y axis')
            self.shared_axes.setChecked(True)
            self.shared_axes.toggled.connect(self.refresh)
            support_bar.addWidget(self.shared_axes)
            support_bar.addStretch()
            settings.addLayout(support_bar)
            self.view_status = QLabel()
            self.view_status.setWordWrap(True)
            settings.addWidget(self.view_status)
            for control in (threshold_label, self.support, self.view_status):
                self.advanced.toggled.connect(control.setVisible)
                control.hide()
        self.tabs = QTabWidget()
        self.preview = RegionalFigurePreview()
        self.preview.series_clicked.connect(self._focus_series)
        self.preview.canvas_resized.connect(self._draw_chart)
        for i, name in enumerate(("ZoomIn", "ZoomOut", "Scan")):
            button = self.preview.layout().itemAt(0).layout().itemAt(i).widget()
            button.setText("")
            button.setIcon(icon(name))
        self.tabs.addTab(self.preview, "Figure")
        self.table = QTableView()
        self.values_model = _RegionalValuesModel(self.table)
        self.table.setModel(self.values_model)
        self.table.setEditTriggers(QTableView.NoEditTriggers)
        self.table.horizontalHeader().setResizeContentsPrecision(40)
        self.tabs.addTab(self.table, "Values")
        self.tabs.currentChanged.connect(lambda _: self.table.resizeColumnsToContents() if self.tabs.currentWidget() is self.table else None)
        self.pool_table = None
        if "pool_allocations" in result:
            self.pool_table = QTableWidget()
            self.pool_table.setEditTriggers(QTableWidget.NoEditTriggers)
            allocations = result["pool_allocations"]
            self.pool_fields = ("clade", "pool_name", "normalized_weight", "selected_histories", "available_histories", "realized_weight")
            self.pool_table.setColumnCount(len(self.pool_fields))
            self.pool_table.setHorizontalHeaderLabels(["Clade", "Saved pool", "Requested share", "Selected", "Available", "Actual share"])
            self.pool_table.setRowCount(len(allocations))
            for i, row in enumerate(allocations):
                for j, field in enumerate(self.pool_fields):
                    self.pool_table.setItem(i, j, QTableWidgetItem(str(row[field])))
            self.pool_table.resizeColumnsToContents()
            self.pool_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
            self.tabs.addTab(self.pool_table, "History pools")
        method = QLabel("\n\n".join(result["warnings"]))
        method.setWordWrap(True)
        method.setTextFormat(Qt.PlainText)
        method.setTextInteractionFlags(Qt.TextSelectableByMouse)
        method.setAlignment(Qt.AlignTop)
        interpretation = QScrollArea()
        interpretation.setWidgetResizable(True)
        interpretation_body = QWidget()
        notes = QVBoxLayout(interpretation_body)
        interpretation.setWidget(interpretation_body)
        self.tabs.addTab(interpretation, "Interpretation")
        layout.addWidget(self.tabs, 1)
        from gui.widgets.regional_measure_selector import RegionalMeasureSelector
        from domain.models.regional_analysis_definition import assembly_definition
        self.analysis_definition = assembly_definition(result)
        self.measure_selector = RegionalMeasureSelector(self)
        layout.insertWidget(0, self.measure_selector)
        settings.insertWidget(0, self.measure_selector.options)
        notes.addWidget(self.measure_selector.definition)
        notes.addWidget(method)
        notes.addStretch()
        self.refresh()

    def refresh(self):
        if not hasattr(self, "preview"):
            return
        self.focus_series = None
        if self.history_view:
            self.refresh_histories()
        else:
            metric, region = self.metric.currentData(), self.region.currentData()
            self.selected = [r for r in self.result["summary"] if r["group"] == self.group.currentText() and r["metric"] == metric and (region is None or r["region"] == region)]
            regions = sorted({r["region"] for r in self.selected})
            series = [(name, [r for r in self.selected if r["region"] == name]) for name in regions]
            note = 'Interval overlap; not event probability or rate' if metric.startswith('interval_support_') else 'Counts based on supplied central event ages'
            span = self.result['config'].get('smoothing_bins')
            if metric.startswith('interval_support_') and span and span > 1:
                note = '%d-bin centered mean of interval overlaps; not event probability or rate' % span
            if not metric.startswith('interval_support_') and any('central-age counts are incomplete' in w for w in self.result['warnings']):
                note += ' | Incomplete central ages'
            self.chart_renderer = render_regional_series
            from domain.models.regional_analysis_definition import metric_definition
            entry = metric_definition(metric, 'dated_events', span)
            self.chart_options = dict(series=series, title=entry['quantity_label'] + ' | ' + self.group.currentText(),
                                      ylabel=('Mean overlapping intervals' if span and span > 1 else 'Overlapping event intervals') if entry['summary'] == 'interval' else ('Cumulative event count' if entry['summary'] == 'cumulative' else 'Events per time bin'),
                                      note=note, color_order=sorted({r['region'] for r in self.result['summary']}))
            self.series_notes = {r: r + ': ' + entry['quantity_label'] + '. ' + note for r in regions}
            self.view_settings = dict(format='rasp5_regional_plot_v1', group=self.group.currentText(), region=region,
                metrics=[metric], definitions=note, statistical_definitions=[entry])
        self._draw_chart()
        self.values_model.replace(self.selected, self.selected_columns)
        if self.tabs.currentWidget() is self.table:
            self.table.resizeColumnsToContents()

    def _focus_series(self, name):
        self.focus_series = None if name == self.focus_series else name
        self._draw_chart()

    def _draw_chart(self):
        if self.chart_options is None:
            return
        options = dict(self.chart_options)
        if self.history_view:
            viewport = self.preview.view.viewport()
            if self.preview.isVisible():
                self._last_figure_size = QSize(viewport.width()-8, viewport.height()-8)
            options['canvas_size'] = getattr(self, '_last_figure_size', QSize(1040, 545))
        hits = []
        self.svg, self.svg_size = self.chart_renderer(focus=self.focus_series, legend_hits=hits, **options)
        self.view_settings['highlighted_series'] = self.focus_series
        self.preview.display(self.svg, self.svg_size, hits, self.series_notes, self.focus_series)

    def refresh_histories(self):
        from application.services.regional_plot_data import PROCESS_NAMES, RATE_NAMES, VIEW_COLUMNS
        processes = self.view_mode.currentData() == 'processes'
        family = self.process_measure.currentData()
        metrics = (tuple('cumulative_'+m for m in PROCESS_NAMES) if family == 'cumulative' else
                   RATE_NAMES if family == 'rates' else PROCESS_NAMES) if processes else (self.metric.currentData(),)
        can_smooth = all(m in PROCESS_NAMES + RATE_NAMES for m in metrics)
        self.smooth.setEnabled(can_smooth)
        smoothing = self.smooth.currentData() if can_smooth else 1
        rows = self.plot_data.summarize(self.group.currentText(), metrics, smoothing, self.band.currentData(), self.support.value())
        rows = self.plot_data.crop(rows, self.oldest.value())
        region = self.region.currentData()
        self.selected = [r for r in rows if region is None or r['region'] == region]
        self.selected_columns = VIEW_COLUMNS
        regions = sorted({r['region'] for r in self.selected})
        names = dict(zip(metrics, ('Local lineage gain', 'Immigration', 'Known outgoing contribution'))) if processes else {}
        definitions = self.result['config']['regions']
        def combined(name):
            return any(set(other) < set(definitions[name]) for other in definitions.values())
        regions.sort(key=lambda name: (combined(name), name))
        def region_label(name):
            return name + (' (combined region)' if combined(name) else '')
        if processes:
            panels = [(region_label(r), [(names[m], [v for v in self.selected if v['region'] == r and v['metric'] == m]) for m in metrics]) for r in regions]
            ylabel = {'cumulative': 'Cumulative event contributions', 'events': 'Event contributions per time bin',
                      'rates': 'Event contributions / resident / Ma'}[family]
        else:
            panels = [(self.group.currentText(), [(region_label(r), [v for v in self.selected if v['region'] == r]) for r in regions])]
            ylabel = {'residents_end': 'Sampled lineages at the end of each time bin',
                      'residents_start': 'Sampled lineages at the start of each time bin'}.get(metrics[0], self.labels.get(metrics[0], metrics[0]))
        if not self.selected:
            panels = []
        low = sum(r['low_support'] and r['median'] is not None for r in self.selected)
        missing = sum(r['median'] is None for r in self.selected)
        log_y = self.scale_mode.currentText() == 'Log10'
        zeros = sum(r['median'] is not None and r['median'] <= 0 for r in self.selected)
        lower = (100-self.band.currentData())/2
        note = 'Median and %g%%-%g%% of joint histories. %s-bin trailing window. Hollow markers: fewer than %s%% valid histories; no line or band.' % (
            lower, 100-lower, smoothing, self.support.value())
        if any(m in RATE_NAMES for m in metrics):
            note += ' Rates use starting residents x bin duration; smoothing pools events and exposure.'
        if any('emigration' in m for m in metrics):
            note += ' Emigration is outgoing, not an addition; undetermined routes are excluded (rate unavailable).'
        if log_y:
            note += ' Log10 axis: nonpositive values and bounds omitted, never replaced with a pseudocount.'
        self.view_status.setText('%s low-support cells | %s unavailable cells%s' % (low, missing, ' | %s nonpositive medians omitted on Log10' % zeros if log_y else ''))
        self.view_settings = dict(format='rasp5_regional_plot_v1', group=self.group.currentText(), region=region,
            mode=self.view_mode.currentData(), metrics=list(metrics), oldest_ma=self.oldest.value(), youngest_ma=0,
            smoothing_bins=smoothing, band_percent=self.band.currentData(), min_valid_percent=self.support.value(),
            log_y=log_y, shared_y=self.shared_axes.isChecked(), definitions=note)
        from domain.models.regional_analysis_definition import metric_definition
        self.view_settings['statistical_definitions'] = [metric_definition(m, 'histories') for m in metrics]
        self.chart_renderer = render_regional_panels
        footer = 'Median and %s%% interval across joint histories' % self.band.currentData()
        if can_smooth and smoothing > 1:
            footer += '  |  %s-bin trailing window' % smoothing
        if any(m in PROCESS_NAMES for m in metrics):
            footer += '  |  Counts per bin, not fitted rates'
        if any(m in RATE_NAMES for m in metrics):
            footer += '  |  Per starting resident per Ma, not fitted rates'
        if low:
            footer += '  |  Hollow: <%d%% valid' % self.support.value()
        if processes:
            footer += '  |  Outgoing is not a local gain'
        if log_y:
            footer += '  |  Log10: nonpositive values omitted'
        self.shared_axes.setEnabled(processes and len(panels) > 1)
        self.chart_options = dict(panels=panels, title='Regional assembly | '+self.group.currentText(), ylabel=ylabel,
            note=note, oldest=self.oldest.value(), log_y=log_y, shared_y=self.shared_axes.isChecked(), footer=footer,
            group_label=self.group.currentText() if processes else None,
            color_order=list(names.values()) if processes else [region_label(r) for r in sorted(definitions, key=lambda r: (combined(r), r))])
        if processes:
            self.series_notes = dict(zip(names.values(), (
                'Local lineage gain: a split increases the number of sampled lineages in the region.',
                'Immigration: a lineage enters a region it did not previously occupy.',
                'Outgoing contribution: dispersal attributed to this source; the lineage can remain there.')))
        else:
            self.series_notes = {region_label(r): '%s (%s): %s.' % (r, ', '.join(definitions[r]), ylabel) for r in regions}

    def export_to(self, path, extension):
        target = Path(path).resolve()
        if target == self.path.resolve().parent or self.path.resolve().parent in target.parents:
            raise ValueError("Exports cannot overwrite the saved analysis directory.")
        if extension == "csv":
            allocation_view = self.pool_table is not None and self.tabs.currentWidget() is self.pool_table
            rows = self.result["pool_allocations"] if allocation_view else self.selected
            fields = tuple(rows[0]) if allocation_view else self.selected_columns
            with target.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                for row in rows:
                    writer.writerow({k: "NA" if v is None else v for k, v in row.items()})
        elif extension == "svg":
            target.write_bytes(self.svg)
        elif extension in ("pdf", "png"):
            if extension == "png":
                device = QImage(self.svg_size, QImage.Format_ARGB32)
                device.fill(Qt.white)
            else:
                device = QPdfWriter(str(target))
                device.setResolution(150)
                device.setPageSizeMM(QSizeF(self.svg_size.width()/72*25.4, self.svg_size.height()/72*25.4))
                device.setPageMargins(QMarginsF(0, 0, 0, 0))
            painter = QPainter(device)
            if not painter.isActive():
                raise ValueError("Could not open figure export.")
            QSvgRenderer(QByteArray(self.svg)).render(painter, QRectF(0, 0, device.width(), device.height()))
            painter.end()
            if extension == "png" and not device.save(str(target)):
                raise ValueError("Could not write PNG.")
        else:
            raise ValueError("Unknown regional export format.")
        if self.view_settings is not None:
            from application.services.regional_assembly_service import digest, write_json
            write_json(target.with_name(target.name+'.view.json'), dict(self.view_settings,
                source_result=str(self.path), source_sha256=digest(self.path),
                exported_table='pool_allocations' if extension == 'csv' and allocation_view else 'display_summary'))

    def export(self):
        extension = self.export_format.currentText().lower()
        path, _ = get_save_file_name(self, "Export regional assembly", "regional-assembly."+extension, extension.upper()+" (*."+extension+")")
        if path:
            try:
                if Path(path).suffix.lower() != "."+extension:
                    path += "."+extension
                self.export_to(path, extension)
            except (OSError, ValueError) as exc:
                QMessageBox.critical(self, "Regional Export Failed", str(exc))


class RegionalAssemblyController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window, self.dialogs = window, []
        self.workspace = None
        self.service = RegionalAssemblyService(window.project_service, window.phytools_service.runner.resolve_rscript_path,
                                               window.phytools_service.runner.resolve_site_library_path)

    def open_workspace(self, stage=0):
        from gui.dialogs.regional_workspace_dialog import RegionalWorkspaceDialog
        if self.workspace is None:
            self.workspace = RegionalWorkspaceDialog(self)
        self.workspace.refresh()
        self.workspace.steps.setCurrentRow(stage)
        self.workspace.show()
        self.workspace.raise_()
        self.workspace.activateWindow()

    def run_extended(self, kind, prepared_config=None, source_object_id=None):
        from gui.regional_workflows import RegionalBatchDialog, RegionalStudyConfigDialog
        from application.services.regional_study_service import read_study
        host = self.window
        if host.current_project is None:
            QMessageBox.information(host, METHOD, "Create or open a project first.")
            return
        if host._analysis_input_change_blocked():
            return
        prior_runs = {r.run_id for r in host.current_project.runs}
        names = {"batch": "Regional Assembly Batch", "node_randomization": "Regional Node Randomization",
                 "geographic_predictors": "Regional Geographic Predictors"}
        try:
            method = names[kind]
            config = deepcopy(prepared_config)
            if config is None:
                dialog = RegionalBatchDialog(host) if kind == "batch" else RegionalStudyConfigDialog(kind, host)
                if kind == "batch":
                    from application.services.regional_example import ding2020_batch_config
                    example = ding2020_batch_config(host.current_project, host.biogeo_rs_single_service.default_config)
                    if example is not None:
                        dialog.restore_config(example)
                        dialog.setWindowTitle("Regional Assembly: Ding2020 Example")
                if source_object_id and kind != 'batch':
                    source = host.current_project.object_by_id(source_object_id)
                    if source is None or source.object_type != OBJECT_TYPE:
                        raise ValueError('The related regional assembly result is unavailable.')
                    context = QLabel('Related assembly: %s' % source.name, dialog)
                    context.setWordWrap(True)
                    context.setToolTip('Recorded as study provenance. The test or model still uses its explicitly supplied study tables.')
                    dialog.layout().insertWidget(0, context)
                if not dialog.exec_():
                    return
                config = dialog.config
            project = host.current_project
            input_ids = list(dict.fromkeys(row[key] for row in config["clades"] for key in ("tree_object_id", "matrix_object_id"))) if kind == "batch" else []
            related = source_object_id or config.get('related_assembly', {}).get('object_id')
            if related and kind != 'batch':
                source = project.object_by_id(related)
                if source is None or source.object_type != OBJECT_TYPE:
                    raise ValueError('The related regional assembly result is unavailable.')
                source_path = host.project_service.verify_object_path(project, source)
                fingerprint = host.project_service.sha256(source_path)
                previous_hash = config.get('related_assembly', {}).get('sha256')
                if previous_hash and previous_hash != fingerprint:
                    raise ValueError('The related assembly differs from the recorded study source.')
                config['related_assembly'] = dict(object_id=related, sha256=fingerprint)
                input_ids.append(related)
            run = host.project_service.begin_analysis_run(project, method, input_ids, requested_config=config)
            host._pending_regional_assembly_run_id = run.run_id
            directory = host.project_service.resolve_relative_path(project, run.run_directory)
            def operation(progress):
                if kind == "batch":
                    from application.services.regional_batch_service import RegionalBatchService
                    path = RegionalBatchService(host.project_service).analyze(project, run.run_id, config, progress)
                    result = self.service.read(path)
                elif kind == "node_randomization":
                    from application.services.regional_node_service import analyze
                    path = analyze(config, directory, progress)
                    result = read_study(path)
                else:
                    from application.services.regional_predictor_service import analyze
                    path = analyze(config, directory, host.phytools_service.runner.resolve_rscript_path(),
                                   host.phytools_service.runner.resolve_site_library_path(), progress)
                    result = read_study(path)
                return dict(path=path, result=result, sha256=host.project_service.sha256(path),
                            method=method, object_type=OBJECT_TYPE if kind == "batch" else "regional_study_result")
            self.start(operation, self.completed)
        except Exception as exc:
            if not host._pending_regional_assembly_run_id:
                added = [r for r in host.current_project.runs if r.run_id not in prior_runs and r.method in names.values()]
                if added:
                    host._pending_regional_assembly_run_id = added[-1].run_id
            self.failed(str(exc))

    def run(self, prepared_config=None, source_mode=None):
        host = self.window
        if host.current_project is None:
            QMessageBox.information(host, METHOD, "Create or open a project first.")
            return
        if host._analysis_input_change_blocked():
            return
        prior_runs = {r.run_id for r in host.current_project.runs}
        try:
            config = deepcopy(prepared_config)
            if config is None:
                dialog = RegionalAssemblyConfigDialog(host.current_project, host.project_service, host)
                if source_mode:
                    dialog.tabs.setCurrentIndex(1 if source_mode == 'dated_events' else 0)
                if not dialog.exec_():
                    return
                config = dialog.config
            config.validate()
            run = host.project_service.begin_analysis_run(host.current_project, METHOD, [s["object_id"] for s in config.sources], requested_config=asdict(config))
            host._pending_regional_assembly_run_id = run.run_id
            project = host.current_project
            directory = host.project_service.resolve_relative_path(project, run.run_directory)
            def operation(progress):
                path = self.service.analyze(project, config, directory, progress)
                return dict(path=path, result=self.service.read(path), sha256=host.project_service.sha256(path))
            self.start(operation, self.completed)
        except Exception as exc:
            if not host._pending_regional_assembly_run_id:
                added = [r for r in host.current_project.runs if r.run_id not in prior_runs and r.method == METHOD]
                if added:
                    host._pending_regional_assembly_run_id = added[-1].run_id
            self.failed(str(exc))

    def start(self, operation, callback, busy_text="Regional assembly...", bind_running_run=True):
        host = self.window
        host._start_analysis_worker(worker_attr_name="regional_assembly_worker", worker=TraitHistoryWorker(operation),
            action=host.run_regional_assembly_action, busy_text=busy_text, on_success=callback, on_failed=self.failed,
            bind_running_run=bind_running_run,
            on_progress=lambda done, total, message: host.progress_panel.set_progress(int(95*done/max(1,total)), message),
            on_finished=lambda: host._finish_analysis_worker("regional_assembly_worker", host.run_regional_assembly_action))
        if self.workspace is not None:
            self.workspace.refresh()
            worker = getattr(host, 'regional_assembly_worker', None)
            if worker is not None:
                worker.finished.connect(self.workspace.refresh)

    def completed(self, payload):
        host, projects = self.window, self.window.project_service
        project = host.current_project
        run = project.run_by_id(host._pending_regional_assembly_run_id)
        previous, state, active = list(project.objects), deepcopy(vars(run)), deepcopy(project.active_object_ids)
        try:
            result = payload["result"]
            study = "study_type" in result
            from domain.models.regional_analysis_definition import assembly_definition
            method = payload.get("method", METHOD)
            item = projects.register_result_object(project, run.run_id, object_type=payload.get("object_type", OBJECT_TYPE), name=method,
                result_path=payload["path"], metadata=dict(method=method, mode=result.get("study_type") if study else result["config"]["mode"],
                    regional_analysis=result.get('definition') if study else assembly_definition(result)))
            if item.sha256 != payload["sha256"]:
                raise ValueError("The regional result changed before registration.")
            projects.complete_analysis_run(project, run.run_id, generated_config_path=payload["path"].parent / "request.json",
                effective_parameters=payload["result"]["config"], log_paths=list(payload["path"].parent.rglob("*.log")),
                engine=result.get("engine", {}) if study else dict(backend="RASP5 regional assembly v%s" % result["version"], source_mode=result["config"]["mode"]))
        except Exception as exc:
            project.objects[:], project.active_object_ids = previous, active
            vars(run).clear()
            vars(run).update(state)
            self.failed(str(exc))
            return
        host._pending_regional_assembly_run_id = ""
        host._refresh_project_explorer(select_object_id=item.object_id)
        host.project_explorer.select_object(item.object_id)
        host.workspace.show_run(run.run_id)
        host.progress_panel.set_done("Regional assembly saved")
        self.show(payload)

    def show(self, payload):
        if self.workspace is not None:
            self.workspace.refresh()
        self.window.progress_panel.set_done("Regional assembly loaded")
        if "study_type" in payload["result"]:
            from gui.regional_workflows import RegionalStudyResultDialog
            dialog = RegionalStudyResultDialog(payload["result"], payload["path"], self.window)
        else:
            dialog = RegionalAssemblyResultDialog(payload["result"], payload["path"], self.window, plot_data=payload.get("plot_data"))
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        self.dialogs.append(dialog)
        dialog.finished.connect(lambda result: self.dialogs.remove(dialog) if dialog in self.dialogs else None)
        dialog.show()

    def open_saved(self, item):
        host = self.window
        project = host.current_project
        if not project or host._project_reconstruction_running():
            return
        def load(progress):
            progress(0, 1, "Opening saved regional result...")
            if item.object_type == "regional_study_result":
                from application.services.regional_study_service import read_study
                path = host.project_service.verify_object_path(project, item)
                return dict(path=path, result=read_study(path))
            path = host.project_service.resolve_object_path(project, item)
            result = self.service.read(path, registered_sha256=item.sha256, progress=progress)
            data = None
            if result['config']['mode'] == 'histories':
                from application.services.regional_plot_data import RegionalPlotData
                progress(9, 10, "Preparing regional figure...")
                data = RegionalPlotData(result)
                group = min((r['group'] for r in result['summary']), key=lambda s: (s != 'All clades', s))
                data.summarize(group, ('residents_end',))
            return dict(path=path, result=result, plot_data=data)
        self.start(load, lambda payload: self.show(payload) if host.current_project is project else None,
                   busy_text="Opening saved regional result...", bind_running_run=False)

    def failed(self, message):
        host = self.window
        pending = host._pending_regional_assembly_run_id
        host._pending_regional_assembly_run_id = ""
        if pending and host.current_project:
            try:
                host.project_service.fail_analysis_run(host.current_project, pending, message)
            except Exception as exc:
                message += "\n\nThe failure could not be saved to the project: " + str(exc)
            try:
                host._refresh_project_explorer()
            except Exception as exc:
                message += "\n\nProject display could not refresh: " + str(exc)
        host.progress_panel.set_error("Regional assembly failed")
        QMessageBox.critical(host, "Regional Assembly Failed", message)
