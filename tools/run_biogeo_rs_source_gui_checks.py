"""Qt workflow regression using a real public-data BSM project on D:."""
import csv
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtGui import QFontMetrics
from PyQt5.QtWidgets import QApplication, QComboBox, QDialog, QMessageBox, QPushButton
from application.services.project_service import ProjectService
from application.services.result_table_service import ResultTableService
from gui.main_window import MainWindow
from infrastructure.biogeo_rs.sources import BiogeoRSSourceReader


def main():
    source = (Path(sys.argv[1]) if len(sys.argv) > 1 else sorted(
        Path("D:/RASP5_biogeo_rs_single_20260928").glob("end_to_end_*/project"))[-1])
    output = Path("D:/RASP5_source_checks") / ("gui_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    project_path = output / "Psychotria source project"
    shutil.copytree(str(source), str(project_path))
    if not hasattr(QFontMetrics, "horizontalAdvance"):
        QFontMetrics.horizontalAdvance = lambda self, text: QFontMetrics.width(self, text)
    app = QApplication.instance() or QApplication([])
    project_service = ProjectService()
    project = project_service.open(project_path)
    window = MainWindow()
    window._set_current_project(project, restore=True)
    errors = []
    QMessageBox.critical = lambda _p, _t, message: errors.append(message)
    QMessageBox.warning = lambda _p, _t, message: errors.append(message)
    original_exec = QDialog.exec_
    QDialog.exec_ = lambda self: QDialog.Accepted

    synthetic = BiogeoRSSourceReader.__new__(BiogeoRSSourceReader)
    synthetic.probability_allocation = False
    synthetic.sample_count = 2
    synthetic.areas = {0: "A", 1: "B"}
    synthetic.metadata = {"source_seed": "29"}
    synthetic.rows = lambda progress_callback=None: iter((
        {"assignment_status": "undetermined", "reason": "zero_total_weight"},
        {"assignment_status": "undetermined", "reason": "unsupported_multi_area_founder_target"},
        {"assignment_status": "not_applicable", "reason": "event_has_no_dispersal_source"},
        {"assignment_status": "unique_candidate", "reason": "unique_positive_candidate",
         "source_area_index": "0", "target_area_index": "1", "event_kind": "range_expansion"},
    ))
    synthetic_network = synthetic.network_result()
    assert synthetic_network.summary["source_assignment_counts"]["undetermined"] == 2
    assert synthetic_network.summary["source_reason_counts"] == {
        "zero_total_weight": 1, "unsupported_multi_area_founder_target": 1}
    assert len(synthetic_network.precomputed_bsm_network_edges) == 1

    def wait():
        deadline = time.monotonic() + 60
        while window.biogeo_rs_sources_worker is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.005)
        app.processEvents()
        assert window.biogeo_rs_sources_worker is None, "Source worker did not finish"
        assert not errors, errors

    try:
        bsm = next(item for item in project.objects if item.object_type == "biogeo_rs_bsm")
        window.show()
        window.workspace.show_run(bsm.generated_by_run_id)
        summary = window.workspace.result_text
        def load_summary():
            deadline = time.monotonic() + 20
            while summary.loading and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.02)
            assert not summary.loading and summary.explore_bar.isVisible(), summary.toPlainText()[:500]
        load_summary()
        summary.table.activated.emit(summary.proxy.index(1, 0))
        history_events = window._biogeo_rs_bsm_events_dialog
        assert history_events.table.rowCount() and history_events.sample_edit.text() == '1'
        assert history_events.selected_link_event()['sample'] == '1'
        history_events.close()
        summary.allocate.click()
        wait()
        item = next(item for item in project.objects if item.object_type == "biogeo_rs_sources")
        run = project.run_by_id(item.generated_by_run_id)
        assert run.status == "completed"
        assert run.input_object_ids == [bsm.object_id]
        assert run.requested_config["bsm_seed"] == project.run_by_id(bsm.generated_by_run_id).requested_config["seed"]
        assert run.effective_parameters["source_seed"] == "29"
        assert run.effective_parameters["actual_workers"]
        assert run.engine["biogeo_cli"]["version"] == "0.1.7-dev.20260930"
        table = ResultTableService().load({
            "root": project.root_path, "type": item.object_type,
            "path": str(project_service.verify_object_path(project, item)), "metadata": item.metadata})
        assert len(table["tables"][0]["rows"]) == 5
        window._open_project_biogeo_rs_bsm_events(item)
        wait()
        events = window._biogeo_rs_bsm_events_dialog
        assert events.table.rowCount() > 0 and "conditional_probability" in events.HEADERS
        assert events.reason_combo is not None
        assert events.HEADERS.index("reason") < events.HEADERS.index("source_area")
        assert events.HEADERS.index("q_index") < events.HEADERS.index("source_area")
        events.search_edit.setText("unique_candidate")
        events.refresh()
        assert events.table.rowCount() > 0
        status_column = events.HEADERS.index("source_status")
        assert all(events.table.item(i, status_column).toolTip() == "unique_candidate"
                   for i in range(events.table.rowCount()))
        import gui.dialogs.biogeo_rs_bsm_events_dialog as event_module
        picker = event_module.get_save_file_name
        destination = output / "assigned_sources.csv"
        event_module.get_save_file_name = lambda *a, **k: (str(destination), "")
        try:
            events.export_filtered()
        finally:
            event_module.get_save_file_name = picker
        with destination.open(encoding="utf-8-sig", newline="") as stream:
            exported = list(csv.DictReader(stream))
        assert exported and all(row["source_status"] == "unique_candidate" for row in exported)
        assert all(row["event_id"] for row in exported)
        events.close()
        window._open_project_bsm_network(item.object_id)
        wait()
        network = window._biogeo_rs_bsm_network_dialog
        assert network.current_network["source_assignment_method"] == "rust_effective_dmat_conditional_sampled"
        assert network.current_network["source_seed"] == "29"
        assert network.current_network["edge_rows"]
        assert network.current_network["source_reason_counts"] == {}
        assert not network.source_reason_button.isVisible()
        network.current_network["source_reason_counts"] = {"zero_total_weight": 2}
        network._update_info(network.current_network, network._visible_edge_rows, network._active_layout_mode)
        assert not network.source_reason_button.isVisible()
        network.details_button.setChecked(True)
        assert network.source_reason_button.isVisible()
        assert "Zero total source weight (2)" in network.source_reason_menu.actions()[0].text()
        network.source_reason_menu.actions()[0].trigger()
        diagnostic_events = window._biogeo_rs_bsm_events_dialog
        assert diagnostic_events.reason_combo.currentData() == "zero_total_weight"
        assert diagnostic_events.table.rowCount() == 0  # This real fixture has no zero-weight cases.
        original_event_rows = diagnostic_events.reader.event_rows
        example = next(original_event_rows(None))
        diagnostic_events.reader.event_rows = lambda _scope: iter((
            dict(example, reason="zero_total_weight", q_index="1", source_range="A+B", target_area="C"),
            dict(example, reason="unique_candidate"),
        ))
        diagnostic_events.refresh()
        assert diagnostic_events.table.rowCount() == 1
        assert diagnostic_events.table.item(0, diagnostic_events.HEADERS.index("q_index")).text() == "1"
        assert diagnostic_events.table.item(0, diagnostic_events.HEADERS.index("source_range")).text() == "A+B"
        assert diagnostic_events.table.item(0, diagnostic_events.HEADERS.index("target_area")).text() == "C"
        diagnostic_events.reader.event_rows = original_event_rows
        diagnostic_events.close()
        network.current_network["source_reason_counts"] = {}
        network._update_info(network.current_network, network._visible_edge_rows, network._active_layout_mode)
        network.threshold_edit.setText("0")
        network.refresh_network()
        network.export_svg_to_path(output / "source_network.svg")
        network.export_pdf_to_path(output / "source_network.pdf")
        assert (output / "source_network.svg").stat().st_size > 1000
        assert (output / "source_network.pdf").read_bytes().startswith(b"%PDF")
        network.save_to_project_requested.emit(network.build_layout_payload())
        assert not errors, errors
        layout = next(o for o in project.objects if o.object_type == "bsm_network_layout"
                      and o.metadata.get("source_bsm_object_id") == item.object_id)
        assert layout.generated_by_run_id != item.generated_by_run_id
        payload = json.loads(project_service.verify_object_path(project, layout).read_text(encoding="utf-8"))
        assert payload["network_ref"]["source_seed"] == "29"
        network.close()
        def accept_probability(dialog):
            if dialog.windowTitle() == "BSM Source Allocation":
                selector = next(combo for combo in dialog.findChildren(QComboBox)
                                if combo.findData("probabilities") >= 0)
                selector.setCurrentIndex(selector.findData("probabilities"))
            return QDialog.Accepted
        QDialog.exec_ = accept_probability
        window._start_biogeo_rs_sources(bsm)
        wait()
        QDialog.exec_ = lambda self: QDialog.Accepted
        probability_item = next(o for o in project.objects if o.object_type == "biogeo_rs_sources"
                                and o.metadata.get("allocation_mode") == "probabilities")
        probability_run = project.run_by_id(probability_item.generated_by_run_id)
        assert probability_run.requested_config["source_seed"] is None
        assert probability_run.effective_parameters["source_seed"] == "NA"
        assert probability_item.metadata["route_rows"] > 0
        probability_table = ResultTableService().load({
            "root": project.root_path, "type": probability_item.object_type,
            "path": str(project_service.verify_object_path(project, probability_item)),
            "metadata": probability_item.metadata})
        assert "original events" in probability_table["caption"]
        window.workspace.show_run(probability_item.generated_by_run_id)
        load_summary()
        idx = next(i for i in range(summary.proxy.rowCount()) if summary.proxy.index(i, 0).data() == 'probability distribution')
        summary.table.activated.emit(summary.proxy.index(idx, 0))
        wait()
        probability_events = window._biogeo_rs_bsm_events_dialog
        assert probability_events.table.rowCount() > 0
        assert "route_probabilities" in probability_events.HEADERS
        assert "conditional_probability" not in probability_events.HEADERS
        assert probability_events.status_combo.currentData() == 'probability_distribution'
        row = probability_events.selected_link_event()
        assert row['route_candidates'] and probability_events.routes.rowCount() == len(row['route_candidates'])
        assert abs(sum(float(r[2]) for r in row['route_candidates'])-1) < 1e-8
        probability_events.close()
        window._open_project_bsm_network(probability_item.object_id)
        wait()
        probability_network = window._biogeo_rs_bsm_network_dialog
        values = probability_network.current_network
        assert values["source_allocation_mode"] == "probabilities"
        assert values["source_assignment_method"] == "rust_effective_dmat_joint_conditional_probabilities"
        counts = values["source_assignment_counts"]
        assigned_events = counts.get("probability_distribution", 0) + counts.get("state_transition", 0)
        assert abs(sum(row["total_count"] for row in values["edge_rows"]) - assigned_events) < 1e-8
        assert values["source_route_rows"] >= assigned_events
        assert "expected" in probability_network.threshold_label.text().lower()
        probability_network.close()
        window.close()
        moved = output / "moved project \u91cd\u5f00"
        shutil.copytree(str(project_path), str(moved))
        reopened = project_service.open(moved)
        window = MainWindow()
        window._set_current_project(reopened, restore=True)
        window._activate_project_object(item.object_id)
        wait()
        assert window._biogeo_rs_bsm_events_dialog.isVisible()
        window._open_project_bsm_network_layout(reopened.object_by_id(layout.object_id))
        wait()
        network = window._biogeo_rs_bsm_network_dialog
        assert network.current_network["source_seed"] == "29"
        network.close()
        window._open_project_bsm_network(reopened.object_by_id(probability_item.object_id).object_id)
        wait()
        assert window._biogeo_rs_bsm_network_dialog.current_network["source_allocation_mode"] == "probabilities"
        window._biogeo_rs_bsm_network_dialog.close()
        window._start_biogeo_rs_sources(reopened.object_by_id(bsm.object_id))
        window.biogeo_rs_sources_worker.cancel()
        wait()
        assert reopened.runs[-1].status == "cancelled"
        assert len([o for o in reopened.objects if o.object_type == "biogeo_rs_sources"]) == 2
        # Legacy candidate mode must remain distinct and readable.
        window._open_project_biogeo_rs_bsm_network(reopened.object_by_id(bsm.object_id))
        legacy = window._biogeo_rs_bsm_network_dialog
        assert legacy.current_network["source_assignment_method"] == "rust_candidate_equal_allocation_not_sampled"
        assert "equal share" in legacy.threshold_label.text()
        with patch.object(window, "_register_project_bsm_network_layout") as register:
            old_project = window.current_project
            window.current_project = project
            try:
                legacy.save_to_project_requested.emit(legacy.build_layout_payload())
                register.assert_not_called()
            finally:
                window.current_project = old_project
        window._set_current_project(project, restore=False)
        assert not legacy.isVisible()
        window.close()
    finally:
        QDialog.exec_ = original_exec
    print("PASS source action -> background worker -> independent run -> event filtering/CSV")
    print("PASS assigned network -> SVG/PDF -> saved layout -> project relocation/reopen")
    print("PASS cancellation leaves no result; old candidate network remains available")
    print("PASS network reason action opens a reason-filtered source event table")
    print("PASS v2 joint route probabilities -> one-event accounting -> project relocation/reopen")
    print("Evidence: " + str(output))


if __name__ == "__main__":
    main()
