"""Browse sampled biogeo-rs BSM v3 events without loading every history into Qt."""
import csv
import math
import os
import tempfile

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressDialog, QPushButton,
    QShortcut, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from gui.file_dialog_paths import get_save_file_name
from gui.window_behavior import configure_resizable_window
from gui.presentation import button_style


class BiogeoRSBSMEventsDialog(QDialog):
    link_selection_changed = pyqtSignal(object)
    HEADERS = (
        "sample", "scope", "event_kind", "age", "node", "edge",
        "source_range", "target_range", "source_area", "target_area", "source_status",
    )
    PREVIEW_LIMIT = 3000

    def __init__(self, reader, parent=None, initial_reason="", initial_sample="", initial_status=""):
        super().__init__(parent)
        self.reader = reader
        if getattr(reader, "source_attribution", False):
            self.HEADERS = (
                "sample", "event_kind", "reason", "q_index", "age",
                "source_range", "target_range", "source_area", "target_area",
                "source_status", "scope", "node", "edge", "event_id",
                "conditional_probability", "positive_candidates", "segment",
                "event_ordinal", "founder_daughter_order",
                "source_state_index", "target_state_index", "source_area_index", "target_area_index",
            )
            if getattr(reader, "probability_allocation", False):
                self.HEADERS = tuple("route_probabilities" if field == "conditional_probability" else field
                                     for field in self.HEADERS)
        self.HEADERS = (*self.HEADERS, "node_id")
        self.setWindowTitle("biogeo-rs Stochastic History Events")
        self.resize(1150, 690)
        configure_resizable_window(self)
        layout = QVBoxLayout(self)
        filters = QGridLayout()
        self.scope_combo = QComboBox(self)
        for label, value in (("All", ""), ("Anagenetic", "anagenetic"),
                             ("Cladogenetic", "cladogenetic")):
            self.scope_combo.addItem(label, value)
        self.kind_combo = QComboBox(self)
        for value in ("", "range_expansion", "local_extirpation", "range_switching",
                      "range_copying", "subset_sympatry", "vicariance", "founder_event"):
            self.kind_combo.addItem(value.replace("_", " ").capitalize() or "All event kinds", value)
        self.sample_edit = QLineEdit(self)
        self.sample_edit.setPlaceholderText("All histories")
        self.sample_edit.setText(initial_sample)
        self.age_min_edit = QLineEdit(self)
        self.age_min_edit.setPlaceholderText("Min")
        self.age_max_edit = QLineEdit(self)
        self.age_max_edit.setPlaceholderText("Max")
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Node, range or area")
        self.apply_button = QPushButton("Apply filters", self)
        self.apply_button.clicked.connect(self.refresh)
        self.more_filters = QCheckBox("More filters", self)
        for column, (label, widget) in enumerate((
                ("Scope", self.scope_combo), ("Event", self.kind_combo),
                ("History #", self.sample_edit), ("Age min (tree units)", self.age_min_edit),
                ("Age max (tree units)", self.age_max_edit), ("Search", self.search_edit))):
            extra = column in (0, 3, 4)
            caption = QLabel(label, self)
            slot = {0:0, 1:0, 2:1, 3:1, 4:2, 5:2}[column]
            filters.addWidget(caption, 2 if extra else 0, slot)
            filters.addWidget(widget, 3 if extra else 1, slot)
            if extra:
                for field in (widget, caption):
                    self.more_filters.toggled.connect(field.setVisible)
                    field.hide()
        self.reason_combo = None
        self.status_combo = None
        if getattr(reader, "source_attribution", False):
            self.reason_combo = QComboBox(self)
            self.reason_combo.addItem("All reasons", "")
            reasons = (key[7:] for key, count in reader.complete.items()
                       if key.startswith("reason.") and int(count) > 0)
            for reason in sorted(set(reasons) | ({initial_reason} if initial_reason else set())):
                self.reason_combo.addItem(reason.replace("_", " ").capitalize(), reason)
            if initial_reason:
                self.reason_combo.setCurrentIndex(self.reason_combo.findData(initial_reason))
            self.status_combo = QComboBox(self)
            self.status_combo.addItem("All assignments", "")
            for status in sorted({k[7:] for k in reader.complete if k.startswith("status.")} | ({initial_status} if initial_status else set())):
                self.status_combo.addItem(status.replace("_", " ").capitalize(), status)
            self.status_combo.setCurrentIndex(max(0, self.status_combo.findData(initial_status)))
            filters.addWidget(QLabel("Assignment", self), 0, 3)
            filters.addWidget(self.status_combo, 1, 3)
            reason_title = QLabel("Reason", self)
            filters.addWidget(reason_title, 2, 3)
            filters.addWidget(self.reason_combo, 3, 3)
            for field in (reason_title, self.reason_combo):
                self.more_filters.toggled.connect(field.setVisible)
                field.hide()
            self.more_filters.setChecked(bool(initial_reason))
        filters.addWidget(self.more_filters, 1, 4)
        filters.addWidget(self.apply_button, 1, 5)
        layout.addLayout(filters)
        self.status_label = QLabel(self)
        bar = QHBoxLayout()
        bar.addWidget(self.status_label, 1)
        self.all_fields = QCheckBox("All fields")
        bar.addWidget(self.all_fields)
        layout.addLayout(bar)
        self.table = QTableWidget(self)
        self.table.setColumnCount(len(self.HEADERS))
        titles = {"sample": "History #", "age": "Age (tree units)", "event_kind": "Event",
                  "source_status": "Source status", "q_index": "Period index", "reason": "Reason",
                  "node": "Node label", "node_id": "Node ID"}
        self.table.setHorizontalHeaderLabels([titles.get(k, k.replace("_", " ").title()) for k in self.HEADERS])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.copy_cell = QShortcut(QKeySequence.Copy, self.table)
        self.copy_cell.setContext(Qt.WidgetShortcut)
        self.copy_cell.activated.connect(self._copy_cell)
        self.table.currentCellChanged.connect(self._selection_changed)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.all_fields.toggled.connect(self._columns)
        self._columns(False)
        layout.addWidget(self.table, 1)
        self.time_note = QLabel(
            "Age is in tree branch-length units, measured from the most distant tip; "
            "it is not automatically Ma. 'Undetermined' means the engine did not sample a source area.", self)
        self.time_note.setWordWrap(True)
        if getattr(reader, "source_attribution", False):
            if getattr(reader, "probability_allocation", False):
                self.setWindowTitle("biogeo-rs Conditional Route Probabilities")
                self.time_note.setText(
                    "One row is one original event. Route probabilities are conditional contributions "
                    "to that event, not additional sampled events or routes. Undetermined events have no "
                    "route candidate; zero total weight means no positive effective source weight. "
                    "Period is the 0-based q_index; age uses tree branch-length units, not automatically Ma.")
            else:
                self.setWindowTitle("biogeo-rs Conditional Source Allocations")
                self.time_note.setText(
                    "Source seed %s. Conditional probability describes the selected source given an existing event, "
                    "not the probability of that event or history. Undetermined events have no assigned route. "
                    "Zero total source weight means no candidate has positive effective weight in that period. "
                    "A multi-area founder target has no single target area. "
                    "Period index is the engine's 0-based q_index used for the event. "
                    "Age uses input tree branch-length units, not automatically Ma." % reader.metadata["source_seed"])
            self.search_edit.setPlaceholderText("Area, state, assignment status or reason")
        self.table.horizontalHeaderItem(self.HEADERS.index("age")).setToolTip("Age before the most distant tip in tree branch-length units, not automatically Ma.")
        self.status_label.setToolTip(self.time_note.text())
        self.time_note.hide()
        self.detail_text = QLabel(self)
        self.detail_text.setTextFormat(Qt.PlainText)
        self.detail_text.setWordWrap(True)
        self.detail_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.detail_text)
        self.routes = QTableWidget(0, 3, self)
        self.routes.setHorizontalHeaderLabels(["Source area", "Target area", "Conditional probability"])
        self.routes.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.routes.setEditTriggers(QTableWidget.NoEditTriggers)
        self.routes.horizontalHeaderItem(2).setToolTip("Probability of this route given the event, its history and the fitted model; not the probability that the event occurred.")
        self.routes.verticalHeader().hide()
        self.routes.setMaximumHeight(130)
        self.copy_route = QShortcut(QKeySequence.Copy, self.routes)
        self.copy_route.setContext(Qt.WidgetShortcut)
        self.copy_route.activated.connect(self._copy_route)
        self.routes.hide()
        layout.addWidget(self.routes)
        buttons = QDialogButtonBox(QDialogButtonBox.Close, self)
        self.link_button = buttons.addButton("Link trait analysis...", QDialogButtonBox.ActionRole)
        button_style(self.link_button, "Network")
        self.export_button = buttons.addButton("Export All Matches (CSV)...", QDialogButtonBox.ActionRole)
        self.export_button.clicked.connect(self.export_filtered)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def _columns(self, show_all):
        visible = ("sample", "event_kind", "age", "source_range", "target_range", "source_status", "node")
        for col, key in enumerate(self.HEADERS):
            self.table.setColumnHidden(col, not show_all and key not in visible)
            self.table.setColumnWidth(col, {"sample": 85, "event_kind": 170, "age": 145, "source_status": 185,
                                            "reason": 265, "q_index": 110}.get(key, 135))

    def _selection_changed(self, *_):
        row = self.selected_link_event()
        self.link_selection_changed.emit(row)
        self.routes.hide()
        self.routes.setRowCount(0)
        self.detail_text.clear()
        if not row or not getattr(self.reader, "source_attribution", False):
            return
        probability = getattr(self.reader, "probability_allocation", False)
        candidates = row.get("route_candidates", [])
        if not probability and row["source_area"] and row["target_area"]:
            candidates = [(row["source_area"], row["target_area"], row.get("conditional_probability", ""))]
        heading = ("Candidate routes" if probability else "Assigned route") if candidates else "No assigned route"
        reason = row["reason"]
        self.detail_text.setText("%s  |  History %s, %s%s" % (
            heading, row["sample"], row["event_kind"].replace("_", " "),
            ("  |  " + reason.replace("_", " ")) if reason not in ("", "NA") else ""))
        self.detail_text.setToolTip("Event ID: " + row["event_id"])
        self.routes.setRowCount(len(candidates))
        for i, candidate in enumerate(candidates):
            for j, value in enumerate(candidate):
                raw = str(value)
                entry = QTableWidgetItem(format(float(value), ".6g") if j == 2 and raw not in ("", "NA") else raw)
                entry.setToolTip(raw)
                self.routes.setItem(i, j, entry)
        self.routes.setVisible(bool(candidates))

    def _copy_cell(self):
        row = self.selected_link_event()
        col = self.table.currentColumn()
        if row is not None and col >= 0:
            QApplication.clipboard().setText(str(self._raw_value(row, self.HEADERS[col])))

    def _copy_route(self):
        item = self.routes.currentItem()
        if item is not None:
            QApplication.clipboard().setText(item.toolTip())

    @staticmethod
    def _raw_value(row, key):
        return row.get("age_before_present", row[key]) if key == "age" else row[key]

    def selected_link_event(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.UserRole) if item is not None else None

    def link_time_window(self):
        values = self._filters()
        return values["low"], values["high"]

    def set_link_time_window(self, low, high):
        selected = self.selected_link_event()
        self.age_min_edit.setText("%.17g" % low)
        self.age_max_edit.setText("%.17g" % high)
        self.refresh()
        for index in range(self.table.rowCount()):
            if selected is not None and self.table.item(index, 0).data(Qt.UserRole) == selected:
                self.table.setCurrentCell(index, 0)
                break

    def _filters(self):
        sample = self.sample_edit.text().strip()
        lower = self.age_min_edit.text().strip()
        upper = self.age_max_edit.text().strip()
        if sample and (not sample.isdecimal() or int(sample) >= self.reader.sample_count):
            raise ValueError("Sample must be an integer from 0 to %d." % (self.reader.sample_count - 1))
        low = float(lower) if lower else None
        high = float(upper) if upper else None
        if (low is not None and not math.isfinite(low)) or (high is not None and not math.isfinite(high)):
            raise ValueError("Age bounds must be finite numbers.")
        if low is not None and high is not None and low > high:
            raise ValueError("Minimum age cannot exceed maximum age.")
        return {
            "scope": str(self.scope_combo.currentData() or ""),
            "kind": str(self.kind_combo.currentData() or ""),
            "reason": str(self.reason_combo.currentData() or "") if self.reason_combo is not None else "",
            "status": str(self.status_combo.currentData() or "") if self.status_combo is not None else "",
            "sample": sample, "low": low, "high": high,
            "search": self.search_edit.text().strip().casefold(),
        }

    def _matching_rows(self, filters, progress=None):
        scopes = (filters["scope"],) if filters["scope"] else ("anagenetic", "cladogenetic")
        if getattr(self.reader, "source_attribution", False):
            scopes = (None,)
        scanned = 0
        for scope in scopes:
            for row in self.reader.event_rows(scope):
                scanned += 1
                if progress is not None and scanned % 500 == 0:
                    progress.setLabelText("Scanned %d sampled events..." % scanned)
                    QApplication.processEvents()
                    if progress.wasCanceled():
                        raise InterruptedError("Event scan cancelled")
                if filters["scope"] and row["scope"] != filters["scope"]:
                    continue
                if filters["kind"] and row["event_kind"] != filters["kind"]:
                    continue
                if filters["reason"] and row["reason"] != filters["reason"]:
                    continue
                if filters["status"] and row["source_status"] != filters["status"]:
                    continue
                if filters["sample"] and row["sample"] != filters["sample"]:
                    continue
                if filters["low"] is not None and row["age"] < filters["low"]:
                    continue
                if filters["high"] is not None and row["age"] > filters["high"]:
                    continue
                if filters["search"] and not any(filters["search"] in str(row[key]).casefold()
                                                 for key in ("node", "source_range", "target_range",
                                                             "source_area", "target_area", "source_status") +
                                                            (("reason", "event_id") if getattr(
                                                                self.reader, "source_attribution", False) else ()) +
                                                            (("route_probabilities",) if getattr(
                                                                self.reader, "probability_allocation", False) else ())):
                    continue
                yield row

    def refresh(self):
        progress = QProgressDialog("Filtering sampled events...", "Cancel", 0, 0, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(500)
        self.apply_button.setEnabled(False)
        error = None
        try:
            filters = self._filters()
            rows = []
            for row in self._matching_rows(filters, progress):
                rows.append(row)
                if len(rows) > self.PREVIEW_LIMIT:
                    break
        except InterruptedError:
            return
        except Exception as exc:
            error = str(exc)
        finally:
            progress.close()
            self.apply_button.setEnabled(True)
        if error is not None:
            QMessageBox.warning(self, "Cannot Browse BSM Events", error)
            return
        truncated = len(rows) > self.PREVIEW_LIMIT
        self.applied_filters = filters
        rows = rows[:self.PREVIEW_LIMIT]
        self.table.setUpdatesEnabled(False)
        self.table.setCurrentCell(-1, -1)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for column, key in enumerate(self.HEADERS):
                raw = str(self._raw_value(row, key))
                value = ("%.6g" % row[key] if key == "age" else
                         raw.replace("_", " ").capitalize() if key in ("source_status", "event_kind", "reason") else raw)
                entry = QTableWidgetItem(value)
                entry.setToolTip(raw)
                self.table.setItem(index, column, entry)
            self.table.item(index, 0).setData(Qt.UserRole, row)
        self.table.setUpdatesEnabled(True)
        if rows:
            self.table.setCurrentCell(0, 0)
        else:
            self._selection_changed()
        total = getattr(self.reader, "complete", {}).get("events") if not any(
            v is not None and v != "" for v in filters.values()) else None
        self.status_label.setText(("First %s of %s original events" % (f"{len(rows):,}", f"{int(total):,}")
                                   if total is not None else "First %s matching events (more available)" % f"{len(rows):,}")
                                  + "; CSV includes all matches." if truncated else "%s matching events" % f"{len(rows):,}")

    def export_filtered(self):
        try:
            filters = self._filters()
            if filters != getattr(self, "applied_filters", None):
                raise ValueError("Apply the changed filters before exporting.")
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot Export BSM Events", str(exc))
            return
        destination, _selected = get_save_file_name(
            self, "Export biogeo-rs BSM events", "", "CSV files (*.csv);;All files (*)")
        if not destination:
            return
        if not destination.lower().endswith(".csv"):
            destination += ".csv"
        progress = QProgressDialog("Exporting sampled events...", "Cancel", 0, 0, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(500)
        temporary = None
        count = 0
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="",
                                             dir=os.path.dirname(destination), suffix=".tmp",
                                             delete=False) as stream:
                temporary = stream.name
                writer = csv.DictWriter(stream, fieldnames=self.HEADERS)
                writer.writeheader()
                for row in self._matching_rows(filters, progress):
                    writer.writerow({key: self._raw_value(row, key) for key in self.HEADERS})
                    count += 1
            os.replace(temporary, destination)
            temporary = None
        except InterruptedError:
            pass
        except Exception as exc:
            QMessageBox.critical(self, "Export BSM Events Failed", str(exc))
        finally:
            progress.close()
            if temporary is not None and os.path.exists(temporary):
                os.unlink(temporary)
