"""Reproduce the audit's Dore 1000-record spatial workflow on actual Qt workers."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    for folder in ("inputs", "runtime", "screenshots"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QFont
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QMessageBox
    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    from gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Segoe UI", 10))
    names = ("ponerinae_occurrences_subset_1000.csv", "Ponerinae_7_bioregions.geojson", "taxa_bioregions_7areas_matrix.csv")
    for name in names:
        shutil.copy2(ROOT / "data/benchmarks/dore_ponerinae" / name, work / "inputs" / name)
    host = MainWindow()
    target = host.matrix_reader.read(str(work / "inputs" / names[2]))
    dialog = SpatialDataManagerDialog(SpatialDataService(), matrix_taxa=target.taxa_names,
        matching_source_names={"active_matrix": names[2]}, parent=host)
    dialog.resize(1280, 800)
    dialog.show()
    durations = {}

    def wait_worker(attribute, start):
        deadline = time.monotonic() + 120
        while getattr(dialog, attribute) is not None:
            assert time.monotonic() < deadline, attribute
            QTest.qWait(50)
        durations[attribute] = round(time.monotonic() - start, 3)

    def capture(name):
        QTest.qWait(150)
        assert dialog.grab().save(str(work / "screenshots" / (name + ".png")))

    with patch.object(QMessageBox, "information") as feedback, \
         patch.object(QMessageBox, "warning") as warnings, \
         patch.object(QMessageBox, "critical") as failures:
        for filename, button, attribute in ((names[0], dialog.load_occurrences_button, "occurrence_import_worker"),
                                            (names[1], dialog.load_areas_button, "area_import_worker")):
            with patch.object(dialog, "_open_file_name", return_value=(str(work / "inputs" / filename), "")):
                start = time.monotonic()
                QTest.mouseClick(button, Qt.LeftButton)
                wait_worker(attribute, start)
            assert not failures.called, failures.call_args_list
        capture("F10_Dore_imported")
        start = time.monotonic()
        QTest.mouseClick(dialog.encode_button, Qt.LeftButton)
        wait_worker("encoding_worker", start)
        assert not failures.called, failures.call_args_list
        assert not warnings.called, warnings.call_args_list
        project = dialog.project()
        diagnostics = dialog.service.build_encoding_diagnostics(project.occurrences, project.areas,
                                                                 project.encoded_matrix, project.encoded_audit_rows)
        assert len(project.encoded_matrix.taxa_names) == 95
        assert len(diagnostics["matrix_empty_range_taxa"]) == 1
        assert diagnostics["status_counts"]["unmatched"] == 10
        assert "1 empty ranges" in dialog.readiness_label.text()
        assert names[2] in dialog.readiness_label.text()
        QTest.mouseClick(dialog.review_qa_button, Qt.LeftButton)
        dialog.qa_filter.setCurrentText("Empty range")
        assert dialog.qa_table.rowCount() == 1
        assert dialog.qa_table.item(0, 1).text() == diagnostics["matrix_empty_range_taxa"][0]
        capture("F10_Dore_empty_taxon")
        dialog.qa_filter.setCurrentText("Unassigned coordinate")
        assert dialog.qa_table.rowCount() == 10
        capture("F10_Dore_unassigned_records")
        dialog.tabs.setCurrentWidget(dialog.map_widget)
        dialog.showMaximized()
        dialog.map_widget.fit_button.click()
        capture("F10_Dore_map_maximized")
        report = {"status": "passed", "taxa": 95, "nonempty_taxa": 94,
                  "empty_taxa": diagnostics["matrix_empty_range_taxa"], "unassigned_records": 10,
                  "import_qa_issues": len(project.qa_issues), "durations_seconds": durations,
                  "summary": dialog.readiness_label.text(),
                  "encoding_feedback": str(feedback.call_args[0][2])}
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        dialog.reject()
        host.close()
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
