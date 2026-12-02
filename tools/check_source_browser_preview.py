"""Verify bounded preview and full export against a saved probability-allocation result."""
import argparse
import csv
import os
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from application.services.project_service import ProjectService
from infrastructure.biogeo_rs.cli import BiogeoCLI
from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader
from infrastructure.biogeo_rs.sources import BiogeoRSSourceReader
from gui.dialogs.biogeo_rs_bsm_events_dialog import BiogeoRSBSMEventsDialog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("source_object_id")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    service = ProjectService()
    project = service.open(args.project)
    source = project.object_by_id(args.source_object_id)
    bsm = project.object_by_id(source.metadata["source_bsm_object_id"])
    histories = BiogeoRSBSMReader(service.verify_object_path(project, bsm).parent, BiogeoCLI.current().executable.parent / "schemas")
    reader = BiogeoRSSourceReader(service.verify_object_path(project, source).parent, histories)
    from app.bootstrap import ApplicationBootstrap
    app = ApplicationBootstrap().build_qt_application()
    for font in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    app.setFont(QFont("Segoe UI", 10))
    browser = BiogeoRSBSMEventsDialog(reader)
    browser.show()
    app.processEvents()
    total = int(reader.complete["events"])
    assert total > browser.PREVIEW_LIMIT == browser.table.rowCount()
    assert f"{total:,}" in browser.status_label.text()
    index = next(i for i in range(browser.table.rowCount())
                 if len(browser.table.item(i, 0).data(Qt.UserRole)["route_candidates"]) > 1)
    age_col = browser.HEADERS.index("age")
    browser.table.setCurrentCell(index, age_col)
    event = browser.selected_link_event()
    assert browser.routes.rowCount() == len(event["route_candidates"])
    assert abs(sum(float(r[2]) for r in event["route_candidates"]) - 1) < 1e-8
    browser.table.setFocus()
    QTest.keyClick(browser.table, Qt.Key_C, Qt.ControlModifier)
    assert app.clipboard().text() == event["age_before_present"]
    assert browser.grab().save(str(args.output / "source-events.png"))
    path = args.output / "all-matches.csv"
    with patch("gui.dialogs.biogeo_rs_bsm_events_dialog.get_save_file_name", return_value=(str(path), "")):
        browser.export_filtered()
    keys = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["sample"], row["event_id"]
            assert key not in keys
            keys.add(key)
            if row["scope"] == "cladogenetic":
                assert row["node_id"].isdigit()
            if key == (event["sample"], event["event_id"]):
                assert row["age"] == event["age_before_present"] and row["route_probabilities"] == event["route_probabilities"]
    assert len(keys) == total
    print(f"PASS {browser.table.rowCount()} preview, {total} unique exported events, route weights and full-precision age")
    browser.close()


if __name__ == "__main__":
    main()
