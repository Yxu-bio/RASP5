"""Read-only distance-effect comparison, with background recalculation."""
import csv
import json
import math
from copy import deepcopy
from queue import Empty, Queue
from threading import Thread
from types import SimpleNamespace

from PyQt5.QtCore import QTimer, pyqtSignal
from PyQt5.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel,
                            QMessageBox, QPushButton, QTabWidget, QTableWidget,
                            QTableWidgetItem, QTextBrowser, QVBoxLayout)
from application.services.bayarea_comparison_service import BayAreaComparisonService
from gui.file_dialog_paths import get_save_file_name
from gui.icons import icon
from gui.window_behavior import configure_resizable_window


def _calculate(queue, statistics):
    try:
        queue.put((BayAreaComparisonService().calculate(SimpleNamespace(model_statistics=statistics)), ""))
    except Exception as exc:
        queue.put((None, str(exc)))


class BayAreaComparisonDialog(QDialog):
    comparison_ready = pyqtSignal(object)

    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle("BayArea - Distance Effect")
        self.resize(840, 680)
        configure_resizable_window(self)
        self.result = result
        self.report = dict(result.model_statistics.get(BayAreaComparisonService.KEY, {}) or {})
        self._queue = Queue()
        layout = QVBoxLayout(self)
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        label = QLabel("BF distance / no distance: above 1 favors distance dependence; below 1 favors no distance effect.", self)
        label.setWordWrap(True)
        layout.addWidget(label)
        self.tabs = QTabWidget(self)
        self.summary = self._table(["Quantity", "Value"], "Comparison")
        self.chains = self._table(["Chain", "Samples", "Near zero", "Effective kernel contributions", "ln BF"], "Chains")
        self.sensitivity = self._table(["Bandwidth multiplier", "Bandwidth", "ln BF", "BF distance / no distance"], "Bandwidth Sensitivity")
        self.diagnostics = self._table(["Parameter", "Chain", "Approx. ESS", "Half-mean shift (SD)", "Split-Rhat"], "Diagnostics")
        self.method = QTextBrowser(self)
        self.tabs.addTab(self.method, "Method and Sources")
        layout.addWidget(self.tabs, 1)
        self.warnings = QTextBrowser(self)
        self.warnings.setMaximumHeight(130)
        layout.addWidget(self.warnings)
        buttons = QHBoxLayout()
        self.recalculate_button = QPushButton(icon("RotateCcw"), "Recalculate", self)
        self.recalculate_button.setToolTip("Re-read all original chains using the saved burn-in and original prior; no MCMC rerun.")
        self.recalculate_button.clicked.connect(self.recalculate)
        self.export_button = QPushButton(icon("Download"), "Export Report...", self)
        self.export_button.clicked.connect(self._export)
        close_button = QPushButton("Close", self)
        close_button.clicked.connect(self.close)
        buttons.addWidget(self.recalculate_button)
        buttons.addWidget(self.export_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._poll)
        self._render()

    def _table(self, headers, title):
        table = QTableWidget(0, len(headers), self)
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        self.tabs.addTab(table, title)
        return table

    def _fill(self, table, rows):
        table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                text = "Not estimated" if value is None else ("%.6g" % value if isinstance(value, float) else str(value))
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                table.setItem(row, column, item)

    def _render(self):
        r = self.report
        status = r.get("status", "not_calculated")
        names = {"estimated": "Approximate estimate", "provisional": "Provisional estimate - inspect warnings",
                 "not_estimable": "Insufficient samples near zero - Bayes factor withheld",
                 "unavailable": "Comparison unavailable", "not_calculated": "No comparison saved - use Recalculate"}
        self.status.setText(names.get(status, status))
        fields = [("Alternative", "alternative_model"), ("Null", "null_model"),
                  ("BF distance / no distance", "bf_distance_null"), ("ln BF distance / no distance", "log_bf_distance_null"),
                  ("Prior density at zero", "prior_density_zero"), ("Posterior density at zero", "posterior_density_zero"),
                  ("Distance prior", "prior"), ("Prior scale", "prior_scale"), ("Burn-in (cycles)", "burnin"),
                  ("Retained samples", "sample_count"), ("Samples within one bandwidth of zero", "near_zero_count"),
                  ("Bandwidth h", "bandwidth")]
        self._fill(self.summary, [(label, r.get(key)) for label, key in fields])
        self._fill(self.chains, [[item.get(key) for key in ("chain", "samples", "near_zero_count", "effective_kernel_contributions", "log_bf_distance_null")]
                                for item in r.get("chains", [])])
        self._fill(self.sensitivity, [[item["factor"], item["bandwidth"], item["log_bf_distance_null"],
                                      math.exp(item["log_bf_distance_null"]) if abs(item["log_bf_distance_null"]) < 700 else None]
                                     for item in r.get("bandwidth_sensitivity", [])])
        rows = []
        for name, data in sorted(r.get("diagnostics", {}).get("parameters", {}).items()):
            for index, diagnostic in enumerate(data["chains"]):
                rows.append([name, index + 1, diagnostic["ess_approx"], diagnostic["standardized_half_shift"], data["split_rhat"]])
        self._fill(self.diagnostics, rows)
        self.warnings.setPlainText("\n".join(r.get("warnings", [])) or "No screening warning. This is not proof of convergence or accurate density estimation.")
        self.method.setPlainText(
            "Savage-Dickey density ratio\n\n"
            "BF distance / no distance = prior density at beta=0 / posterior density at beta=0. "
            "These are densities, not the fraction of samples exactly equal to zero.\n\n"
            "All retained samples have equal weight. Gaussian kernels are evaluated directly at zero using "
            "the R bw.nrd0 bandwidth rule, not R's FFT-grid approximation. Positive-only runs use a "
            "half-Cauchy prior and reflected kernels. Signed runs use a Cauchy prior and ordinary kernels. "
            "The null retains this run's gain/loss priors, not the GUI INDEPENDENCE preset priors.\n\n"
            "Bandwidth sensitivity is not a confidence interval. ESS, drift and kernel-contribution checks "
            "are approximate screens, not a guarantee of BF precision. No finite BF is reported with fewer "
            "than 20 pooled samples within one bandwidth of zero.\n\n"
            "Landis et al. (2013), Systematic Biology, doi:10.1093/sysbio/syt040.\n"
            "R stats: bw.nrd0 and density documentation.\n\n"
            + str(r.get("boundary", "")) + "\n" + str(r.get("burnin_rule", "")) + "\n\n"
            + "\n".join(r.get("source_paths", [])))
        self.export_button.setEnabled(bool(r))

    def recalculate(self):
        if self._timer.isActive():
            return
        self.recalculate_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.status.setText("Reading original chains and estimating distance effect...")
        Thread(target=_calculate, args=(self._queue, deepcopy(self.result.model_statistics)), daemon=True).start()
        self._timer.start()

    def _poll(self):
        try:
            report, error = self._queue.get_nowait()
        except Empty:
            return
        self._timer.stop()
        self.recalculate_button.setEnabled(True)
        if report and report.get("status") == "unavailable" and self.report:
            error = "\n".join(report.get("warnings", [])) or "Comparison unavailable."
        if error:
            if self.report:
                self.status.setText("Recalculation failed - showing the previously saved report")
                self.warnings.setPlainText("The saved report has not been changed.\n" + error
                                           + "\n\nSaved report warnings:\n"
                                           + ("\n".join(self.report.get("warnings", [])) or "None"))
            else:
                self.status.setText("Comparison failed: " + error)
            self.export_button.setEnabled(bool(self.report))
            return
        self.report = report
        self.result.model_statistics[BayAreaComparisonService.KEY] = report
        self._render()
        self.comparison_ready.emit(self.result)

    def export_report(self, path):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            if str(path).lower().endswith(".csv"):
                writer = csv.writer(handle)
                writer.writerow(["quantity", "value"])
                for key, value in self.report.items():
                    writer.writerow([key, json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value])
            else:
                json.dump(self.report, handle, ensure_ascii=False, indent=2, allow_nan=False)

    def _export(self):
        path, _ = get_save_file_name(self, "Export Distance Effect", "bayarea_distance_effect.json",
                                     "JSON report (*.json);;CSV report (*.csv)")
        if path:
            try:
                self.export_report(path)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Export Failed", str(exc))
