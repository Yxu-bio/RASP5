"""Regression checks for GUI audit F01-F05; outputs stay in --workdir."""
import argparse
import csv
import json
import os
import shutil
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--visible", action="store_true")
    parser.add_argument("--bsm-dir", type=Path)
    parser.add_argument("--area-geojson", type=Path)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for name in ("runtime", "inputs", "screenshots", "phase2"):
        (work / name).mkdir(exist_ok=True)
    os.environ["QT_QPA_PLATFORM"] = "windows" if args.visible else "offscreen"
    os.environ["RASP5_DATA_HOME"] = str(work / "runtime")
    os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")

    from PyQt5.QtCore import QPoint, QPointF, Qt
    from PyQt5.QtGui import QFont, QFontDatabase, QWheelEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QPushButton
    from application.services.spatial_data_service import SpatialDataService
    from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog
    from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
    from gui.dialogs.result_view_window import ResultViewWindow
    from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
    from gui.main_window import MainWindow
    from tools import run_phase2_spatial_checks as phase2
    from tools.run_large_tree_rendering_checks import build_dec_result, build_discrete_renderer
    from visualization.renderers.dec_result_renderer import DECResultRenderer

    app = QApplication.instance() or QApplication([])
    if not args.visible:
        for font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf", "msyh.ttc"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    app.setFont(QFont("Segoe UI", 10))
    report = {"platform": app.platformName(), "checks": {}}

    def settle():
        QTest.qWait(100)

    def capture(widget, name):
        settle()
        assert widget.grab().save(str(work / "screenshots" / (name + ".png")))

    def fitted(view):
        settle()
        for _ in range(20):
            if not view._fit_pending:
                break
            settle()
        assert not view._fit_pending, (view.isVisible(), view.size(), view.scene().itemsBoundingRect())
        rect = view.mapFromScene(view.scene().itemsBoundingRect()).boundingRect()
        vp = view.viewport().rect()
        assert vp.adjusted(-3, -3, 3, 3).contains(rect), (rect, vp)
        occupancy = max(rect.width() / vp.width(), rect.height() / vp.height())
        assert occupancy > 0.65, occupancy
        return round(occupancy, 3)

    def choose(combo, value):
        index = combo.findData(value)
        assert index >= 0, value
        combo.setCurrentIndex(index)

    def checked_columns(dialog):
        return [dialog.area_list.item(i).checkState() for i in range(dialog.area_list.count())]

    def zoom(view):
        point = view.viewport().rect().center()
        event = QWheelEvent(QPointF(point), QPointF(view.viewport().mapToGlobal(point)),
                            QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                            Qt.NoScrollPhase, False)
        QApplication.sendEvent(view.viewport(), event)
        settle()

    # Real project imports; no pre-existing project or analysis is modified.
    host = MainWindow()
    host.resize(1280, 800)
    host.show()
    project = host.project_service.create(work / "project", name="GUI audit regression")
    host._set_current_project(project, restore=False)
    data = ROOT / "data/benchmarks/psychotria"
    for filename in ("Psychotria.tree", "distribution.csv"):
        shutil.copy2(data / filename, work / "inputs" / filename)
    tree = host._import_and_load_tree(str(work / "inputs/Psychotria.tree"))
    original = host._import_and_load_matrix(str(work / "inputs/distribution.csv"))
    with (work / "inputs/distribution.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    alternate_path = work / "inputs/alternate.csv"
    with alternate_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Name", "First", "Second", "A", "B", "C"])
        for row in rows:
            writer.writerow([row["Name"], "AB", "AC", 1, 0, 1])
    alternate = host._import_and_load_matrix(str(alternate_path))
    capture(host, "main_project")
    defaults = {"tree": tree.object_id, "range_matrix": original.object_id,
                "input_profile": {"preferred_column": "State", "source_columns": ["State"]}}
    dialog = ProjectAnalysisInputsDialog(host, method="DEC", defaults=defaults)
    dialog.show()
    choose(dialog.matrix_combo, alternate.object_id)
    choose(dialog.column_combo, "Second")
    for method in ("S-DEC", "BioGeoBEARS", "BayArea", "DEC"):
        dialog.method_combo.setCurrentText(method)
        assert dialog.method_combo.findText(method) >= 0
        assert dialog.matrix_combo.currentData() == alternate.object_id, method
        assert dialog.column_combo.currentData() == "Second", method
    choose(dialog.column_combo, "__binary__")
    assert checked_columns(dialog) == [Qt.Checked] * 3
    dialog.area_list.item(1).setCheckState(Qt.Unchecked)
    dialog.method_combo.setCurrentText("S-DEC")
    assert checked_columns(dialog) == [Qt.Checked, Qt.Unchecked, Qt.Checked]
    dialog.method_combo.setCurrentText("DEC")
    assert dialog.check_matching()["input_profile"]["source_columns"] == ["A", "C"]
    capture(dialog, "F01_preserved_inputs")
    choose(dialog.matrix_combo, "")
    dialog.method_combo.setCurrentText("BioGeoBEARS")
    assert dialog.matrix_combo.currentData() == ""
    dialog.method_combo.setCurrentText(dialog.host.project_explorer.TRAIT_METHODS[0])
    assert dialog.matrix_combo.findData(alternate.object_id) == -1
    dialog.reject()
    report["checks"]["F01"] = "Compatible method changes preserve matrix, representation and area selection; empty selection stays empty; trait inputs exclude range matrices."

    result, bsm_dir = phase2._check_parser_and_event_table(work / "phase2", app)
    areas, matrix = phase2._build_spatial_inputs()
    spatial_project = phase2._check_spatial_project_roundtrip(work / "phase2", areas, matrix)
    spatial = SpatialDataManagerDialog(SpatialDataService(), project=spatial_project)
    spatial.resize(1280, 760)
    spatial.show()
    settle()
    assert spatial.map_widget.view._fit_pending  # Map tab has not been shown yet.
    spatial.tabs.setCurrentWidget(spatial.map_widget)
    map_occupancy = fitted(spatial.map_widget.view)
    capture(spatial, "F02_spatial_first_view")
    zoom(spatial.map_widget.view)
    transform = spatial.map_widget.view.transform()
    spatial.map_widget.show_labels_check.setChecked(True)
    assert spatial.map_widget.view.transform() == transform
    spatial.tabs.setCurrentIndex(0)
    spatial.tabs.setCurrentWidget(spatial.map_widget)
    settle()
    assert spatial.map_widget.view.transform() == transform
    spatial.resize(1180, 740)
    settle()
    assert spatial.map_widget.view.transform() == transform
    spatial.map_widget.fit_button.click()
    fitted(spatial.map_widget.view)
    QTest.mouseClick(spatial.map_widget.view.viewport(), Qt.LeftButton,
                     pos=spatial.map_widget.view.viewport().rect().center())
    assert spatial.map_widget.view._auto_fit, "A selection click must not count as panning"
    sizes = []
    for width, height in ((960, 700), (1280, 760)):
        spatial.resize(width, height)
        settle()
        sizes.append([spatial.width(), spatial.height()])
        assert spatial.height() <= height, ("Window cannot shrink", spatial.size())
        for button in spatial.findChildren(QPushButton):
            if button.isVisible():
                assert button.width() >= button.sizeHint().width(), (button.text(), button.width(), button.sizeHint().width())
                assert button.height() >= button.sizeHint().height(), (button.text(), button.height(), button.sizeHint().height())
        capture(spatial, "F03_spatial_%sx%s" % (width, height))
    spatial.showMaximized()
    capture(spatial, "F03_spatial_maximized")
    spatial.close()
    report["checks"]["F03"] = {"actual_sizes": sizes, "visible_buttons_unclipped": True}
    if args.area_geojson:
        from unittest.mock import patch
        from PyQt5.QtWidgets import QMessageBox
        import time

        area_path = work / "inputs" / args.area_geojson.name
        shutil.copy2(args.area_geojson, area_path)
        real_spatial = SpatialDataManagerDialog(SpatialDataService())
        real_spatial.resize(1280, 840)
        real_spatial.show()
        # Exercise the real import worker; only the file chooser/acknowledgement is supplied.
        with patch.object(real_spatial, "_open_file_name", return_value=(str(area_path), "")), \
                patch.object(QMessageBox, "information"), patch.object(QMessageBox, "critical") as critical:
            real_spatial.load_areas_button.click()
            deadline = time.monotonic() + 30
            while real_spatial.area_import_worker is not None and time.monotonic() < deadline:
                settle()
            assert real_spatial.area_import_worker is None, "Area import did not finish"
            assert not critical.called, critical.call_args_list
        assert real_spatial.project().areas
        real_spatial.tabs.setCurrentWidget(real_spatial.map_widget)
        fitted(real_spatial.map_widget.view)
        capture(real_spatial, "F02_real_area_import")
        report["checks"]["real_area_import"] = len(real_spatial.project().areas)
        real_spatial.close()

    occupancies = {"spatial": map_occupancy}
    for mode in ("map", "network"):
        editor = BSMNetworkMapEditorDialog(result, area_records=areas if mode == "map" else [], range_matrix=matrix)
        editor.threshold_edit.setText("0")
        editor.refresh_network()
        assert editor.view._fit_pending
        editor.resize(1280, 760)
        editor.show()
        occupancies[mode] = fitted(editor.view)
        capture(editor, "F02_%s_first_view" % mode)
        key = "A->C"
        curve = editor.edge_layout[key]["curve"]
        editor.update_edge_control(key, "curve", QPointF(curve[0] + 35, curve[1] + 30))
        signature = phase2._layout_signature(editor.edge_layout[key])
        zoom(editor.view)
        transform = editor.view.transform()
        edit = editor.width_scale_spin.lineEdit()
        for text in ("abc", "", "9", "-1", "1.8", "5", "0.2"):
            edit.setFocus()
            edit.selectAll()
            QTest.keyClick(edit, Qt.Key_Backspace)
            QTest.keyClicks(edit, text)
            QTest.keyClick(edit, Qt.Key_Tab)
            settle()
            value = editor.width_scale_spin.value()
            assert 0.2 <= value <= 5.0
            assert abs(editor.width_scale_spin.locale().toDouble(edit.text())[0] - value) < 1e-8
            assert editor._edge_width_scale() == value
            assert float(editor.build_layout_payload()["controls"]["edge_width_scale"]) == value
            assert phase2._layout_signature(editor.edge_layout[key]) == signature
            assert editor.view.transform() == transform
            if text == "1.8":
                assert value == 1.8
        QTest.keyClick(editor.width_scale_spin, Qt.Key_Up)
        assert abs(editor.width_scale_spin.value() - 0.3) < 1e-9
        editor.view_fit()
        fitted(editor.view)
        assert phase2._layout_signature(editor.edge_layout[key]) == signature
        path = work / (mode + ".bsm-network-layout.json")
        editor.save_layout_to_path(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        for legacy_width, effective in (("abc", 1.0), ("nan", 5.0), ("inf", 5.0),
                                        ("9", 5.0), ("0.1", 0.2), ("0", 1.0)):
            broken = deepcopy(payload)
            broken["controls"]["edge_width_scale"] = legacy_width
            path.write_text(json.dumps(broken), encoding="utf-8")
            editor.load_layout_from_path(path)
            assert editor.width_scale_spin.value() == effective
            assert "previous effective rendering value" in editor.info_text.toPlainText()
            assert phase2._layout_signature(editor.edge_layout[key]) == signature
            assert float(editor.build_layout_payload()["controls"]["edge_width_scale"]) == effective
        editor.width_scale_spin.setValue(1.8)
        editor.save_layout_to_path(path)
        capture(editor, "F05_%s_numeric_width" % mode)
        editor.close()
    report["checks"]["F02"] = {"first_view_occupancy": occupancies, "fit_preserves_manual_layout": True}
    report["checks"]["F05"] = "Keyboard editing, invalid/empty input, bounds, stepper, map/circle layouts, viewport preservation and legacy saved-width compatibility passed."

    from ete3 import Tree
    reference = Tree("((Taxon1:1,Taxon2:1):1,(Taxon3:1,Taxon4:1):1);")
    dec = build_dec_result(reference)
    renderer = build_discrete_renderer(DECResultRenderer, reference, dec)
    window = ResultViewWindow()
    window.set_window_title_by_method("DEC")
    window.set_renderer(renderer)
    window.set_result(dec)
    window.resize(1280, 760)
    window.show()
    settle()
    panel = window.node_info_panel
    table = panel.list_table
    for row in range(table.rowCount()):
        if row == 0:
            table.setFocus()
            QTest.keyClick(table, Qt.Key_Home, Qt.ControlModifier)
        else:
            QTest.keyClick(table, Qt.Key_Down)
        settle()
        assert table.currentRow() == row
        key = table.item(row, 0).data(Qt.UserRole)
        assert window.current_selected_clade_key == key
        payload = window.standard_node_payloads[key]
        assert "Node " + payload.display_node_id in panel.info_placeholder.toPlainText()
        assert panel.legend_table.rowCount() == len(dec.node_results[key].pie_labels)
        QTest.keyClick(table, Qt.Key_Right)
        assert window.current_selected_clade_key == key
        QTest.mouseClick(table.viewport(), Qt.LeftButton, pos=table.visualItemRect(table.item(row, 0)).center())
        assert window.current_selected_clade_key == key  # A repeated row click does not toggle twice.
    capture(window, "F04_keyboard_node_legend")
    panel.top_tabs.setCurrentWidget(panel.info_tab)
    capture(window, "F04_keyboard_node_information")
    window._refresh_result_context_preserving_selection()
    assert window.current_selected_clade_key == key
    window.close()
    report["checks"]["F04"] = "Keyboard row navigation synchronizes tree selection, legend and Information; column navigation/repeated click/refresh preserve selection."

    network = phase2._check_network_statistics_and_exports(work / "phase2", result, areas, matrix)
    phase2._check_precomputed_network(bsm_dir, result, network, areas, matrix)
    phase2._check_network_editor(work / "phase2", app, result, areas, matrix)
    report["checks"]["existing_phase2"] = "Parser, filters, CSV export, spatial round-trip, network statistics/cache, map/circle layout persistence passed."
    if args.bsm_dir:
        report["S01"] = check_event_counts(args.bsm_dir, work)
    host.close()
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


def check_event_counts(source, work):
    from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
    from gui.dialogs.bsm_event_table_dialog import BSMEventTableDialog
    from infrastructure.biogeobears.biogeobears_bsm_event_parser import BioGeoBEARSBSMEventParser

    target = work / "real_bsm"
    shutil.copytree(source, target)
    parser = BioGeoBEARSBSMEventParser()
    parsed = parser.parse(output_json_path=str(work / "not_supplied.json"), bsm_dir=str(target))
    skipped = {}
    kept = {}
    for scope, rows in parsed.raw_tables.items():
        excluded = [row for row in rows if parser._row_to_event(scope, row) is None]
        skipped[scope] = {"count": len(excluded),
                          "node_types": dict(Counter(row.get("node.type", "") for row in excluded)),
                          "per_sample": dict(Counter(row.get("sample_id", "") for row in excluded))}
        kept[scope] = len(rows) - len(excluded)
    dialog = BSMEventTableDialog(parsed)
    assert dialog.events_table.rowCount() == len(parsed.events)
    dialog.close()
    service = BioGeoBEARSAnalysisService()
    loaded = service.load_existing_bsm_events(str(target), force_rebuild_index=True)
    assert loaded.summary["normalized_event_count"] == len(parsed.events)
    assert loaded.event_row_counts == parsed.event_row_counts
    cached = service.load_existing_bsm_events(str(target))
    assert cached.summary["normalized_event_count"] == len(parsed.events)
    assert cached.event_row_counts == parsed.event_row_counts
    return {"raw_rows": parsed.event_row_counts, "effective_events": kept,
            "total_effective": len(parsed.events), "excluded_rows": skipped,
            "parser_service_table_agree": True}


if __name__ == "__main__":
    main()
