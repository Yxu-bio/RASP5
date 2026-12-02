from pathlib import Path
import shutil
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from application.services.dtt_analysis_service import DTTAnalysisService
from gui.file_dialog_paths import get_save_file_name
from gui.presentation import button_style
from gui.widgets.figure_preview import FigurePreview
from gui.window_behavior import configure_resizable_window


class DTTResultWidget(QWidget):
    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.result = result
        self.comparison_baseline = None
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.view_combo = QComboBox()
        for name, mode in (("Total disparity", "total"), ("Variance decomposition", "partition"),
                           ("Contribution fractions", "fractions"), ("Within-group contributions", "groups")):
            if mode in result.figure_modes and mode in result.method["figures"]:
                self.view_combo.addItem(name, mode)
        bar.addWidget(self.view_combo, 1)
        self.export_combo = QComboBox()
        for label in ("SVG", "PDF", "PNG", "CSV"):
            self.export_combo.addItem(label, label.lower())
        if result.method.get("figure_format") in (DTTAnalysisService.SAMPLE_FIGURE_FORMAT, DTTAnalysisService.FIGURE_FORMAT):
            self.export_combo.addItem("Slice Samples CSV", "samples")
        if result.method.get("interactive_plot"):
            self.export_combo.addItem("Historical Estimates CSV", "estimates")
        bar.addWidget(self.export_combo)
        self.export_button = QPushButton("Export...")
        button_style(self.export_button, "Download")
        self.export_button.clicked.connect(self._export)
        bar.addWidget(self.export_button)
        layout.addLayout(bar)
        self.comparison_check = QCheckBox("Compare with whole tree")
        self.comparison_check.setEnabled(False)
        self.comparison_check.setToolTip("No whole-tree result with matching source and sampling settings.")
        self.comparison_check.setVisible(bool(result.config.scope_taxa and result.method.get("interactive_plot")))
        layout.addWidget(self.comparison_check)
        self.tabs = QTabWidget()
        if result.method.get("interactive_plot"):
            from gui.widgets.dtt_figure_preview import DTTFigurePreview
            self.preview = DTTFigurePreview(result)
            self.view_combo.setCurrentIndex(self.view_combo.findData(self.preview.mode))
            self.comparison_check.setChecked(self.preview.comparison_preference)
        else:
            self.preview = FigurePreview()
        self.tabs.addTab(self.preview, "Figure")
        self.table = QTableWidget()
        self.table.setColumnCount(len(result.summary_columns))
        self.table.setHorizontalHeaderLabels([name for name, field in result.summary_columns])
        self.table.setRowCount(len(result.rows))
        self.table.setAlternatingRowColors(True)
        fields = [field for name, field in result.summary_columns]
        for row_index, row in enumerate(result.rows):
            for column, field in enumerate(fields):
                value = row[field]
                item = QTableWidgetItem("NA" if value is None else "%.7g" % value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(row_index, column, item)
        self.table.resizeColumnsToContents()
        self.tabs.addTab(self.table, "Time Slices")
        method_page = QWidget()
        method_layout = QVBoxLayout(method_page)
        method = QLabel(result.method["note"] + "\n\n" + "\n".join(result.warnings) + "\n\n" +
                        "Estimator: %s\n" % result.method["estimator"] +
                        "Lineage: %s\n" % result.config.scope_name +
                        "Time unit: %s | Transform: %s | Trees: %s | Split: %s\n" % (
                            result.config.time_unit, result.config.transform, result.input_tree_count, result.config.split_method) +
                        "\n".join("Group %s: %s (%s taxa)" % (index, group["name"],
                                   len(group["taxa"]) if group["taxa"] else "unassigned")
                                  for index, group in enumerate(result.method["groups"]) if result.has_groups) + "\n\n" +
                        result.method.get("point_plot", {}).get("note", "") + "\n\n" +
                        ("Optional open circles: linear branch interpolation on the saved analysis scale. "
                         "Display slices do not change variance; these are point estimates, not observed taxa "
                         "or draws from the ancestral posterior.\n\n" if result.method.get("interactive_plot") else "") +
                        "\n".join("R: %s | phytools: %s" % tuple(version) for version in result.method["versions"]))
        method.setWordWrap(True)
        method.setTextFormat(Qt.PlainText)
        method.setTextInteractionFlags(Qt.TextSelectableByMouse)
        method_layout.addWidget(method)
        method_layout.addStretch()
        self.tabs.addTab(method_page, "Method")
        layout.addWidget(self.tabs, 1)
        self.view_combo.currentIndexChanged.connect(self._refresh)
        self.comparison_check.toggled.connect(self._refresh)
        self._refresh()

    def set_comparison_baseline(self, result):
        self.comparison_baseline = result
        self.comparison_check.setEnabled(result is not None and self.view_combo.currentData() == "total")
        self.comparison_check.setToolTip("Whole tree: grey. Selected lineage: color and interval. Shared reference ages."
            if result is not None else "No whole-tree result with matching source and sampling settings.")
        self._refresh()

    def _figure_path(self, extension):
        record = self.result.method["figures"][self.view_combo.currentData()][extension]
        root = Path(self.result.run_directory).resolve()
        path = (root / record["path"]).resolve()
        if root not in path.parents or DTTAnalysisService.sha256(path) != record["sha256"]:
            raise ValueError("DTT figure is missing or modified: %s" % path)
        return path

    def _refresh(self):
        try:
            if self.result.method.get("interactive_plot"):
                comparing = self.comparison_baseline is not None and self.comparison_check.isChecked()
                self.comparison_check.setEnabled(self.comparison_baseline is not None and self.view_combo.currentData() == "total")
                self.preview.set_comparison(self.comparison_baseline, comparing)
                self.preview.comparison_preference = self.comparison_check.isChecked()
                self.preview.set_mode(self.view_combo.currentData())
                index = self.export_combo.findData("comparison")
                active = comparing and self.view_combo.currentData() == "total"
                self.export_combo.setItemText(self.export_combo.findData("csv"), "Selected result CSV" if active else "CSV")
                if active and index < 0:
                    self.export_combo.addItem("Comparison CSV", "comparison")
                elif not active and index >= 0:
                    self.export_combo.removeItem(index)
                return
            pixmap = QPixmap(str(self._figure_path("png")))
            if pixmap.isNull():
                raise ValueError("Cannot display the saved DTT figure.")
            self.preview.setPixmap(pixmap)
        except (OSError, ValueError, ImportError) as exc:
            QMessageBox.warning(self, "DTT Figure Unavailable", str(exc))
            if self.comparison_check.isChecked():
                self.comparison_check.setChecked(False)

    def export_to(self, path, extension):
        target = Path(path).resolve()
        root = Path(self.result.run_directory).resolve()
        if target == root or root in target.parents:
            raise ValueError("DTT exports cannot overwrite the saved analysis.")
        if extension == "comparison":
            from gui.widgets.dtt_comparison_plot import export_comparison_csv
            export_comparison_csv(self.result, self.comparison_baseline, path)
        elif extension == "csv":
            DTTAnalysisService.export_csv(self.result, path)
        elif extension == "samples":
            DTTAnalysisService.export_samples_csv(self.result, path)
        elif extension == "estimates":
            self.preview.data.export_estimates(path, self.preview.slice_slider.value())
        else:
            if self.result.method.get("interactive_plot"):
                self.preview.export_to(path, extension)
                return
            source = self._figure_path(extension)
            if source.resolve() != Path(path).resolve():
                shutil.copyfile(str(source), str(path))

    def _export(self):
        kind = self.export_combo.currentData()
        extension = "csv" if kind in ("samples", "estimates", "comparison") else kind
        name = kind if kind in ("samples", "estimates", "comparison") else self.view_combo.currentData()
        path, _ = get_save_file_name(self, "Export DTT", "dtt_%s.%s" % (name, extension),
                                     "%s Files (*.%s)" % (extension.upper(), extension))
        if path:
            try:
                if Path(path).suffix.lower() != "." + extension:
                    path += "." + extension
                self.export_to(path, kind)
            except (OSError, ValueError) as exc:
                QMessageBox.critical(self, "DTT Export Failed", str(exc))


class DTTResultDialog(QDialog):
    """Compatibility container for saved standalone DTT results."""
    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.result = result
        self.setWindowTitle("DTT - " + result.config.trait_column)
        self.resize(1080, 750)
        configure_resizable_window(self)
        layout = QVBoxLayout(self)
        self.content = DTTResultWidget(result, self)
        layout.addWidget(self.content)
        for name in ("view_combo", "export_combo", "export_button", "tabs", "preview", "table"):
            setattr(self, name, getattr(self.content, name))

    def _figure_path(self, extension):
        return self.content._figure_path(extension)

    def export_to(self, path, extension):
        return self.content.export_to(path, extension)

    def closeEvent(self, event):
        if hasattr(self.preview, "save_view"):
            self.preview.save_timer.stop()
            self.preview.save_view()
        super().closeEvent(event)
