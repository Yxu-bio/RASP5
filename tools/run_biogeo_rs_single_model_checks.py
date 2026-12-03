"""Exercise a Rust single-model project run; generated data stays on D:."""
import hashlib
import csv
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
sys.path.insert(0, str(ROOT))

from ete3 import Tree
from PyQt5.QtGui import QFontMetrics
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from application.services.project_service import ProjectService
from application.services.result_table_service import ResultTableService
from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
from gui.dialogs.biogeo_rs_config_dialog import BiogeoRSConfigDialog
from gui.main_window import MainWindow
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.clade_node_identity import CladeNodeIdentityService
from infrastructure.tree.tree_reader import TreeReader


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    base = Path(r"D:\RASP5_biogeo_rs_single_20260928")
    base.mkdir(parents=True, exist_ok=True)
    output = base / ("end_to_end_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    output.mkdir()
    source = ROOT / "examples" / "Psychotria" / "Trees_States"
    projects = ProjectService()
    project = projects.create_with_inputs(output / "project", [
        {"source_path": str(source / "Psychotria.tree"), "object_type": "tree"},
        {"source_path": str(source / "distribution.csv"), "object_type": "range_matrix"},
    ])
    tree_item = next(item for item in project.objects if item.object_type == "tree")
    matrix_item = next(item for item in project.objects if item.object_type == "range_matrix")
    tree_path = projects.verify_object_path(project, tree_item)
    matrix_path = projects.verify_object_path(project, matrix_item)
    tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
    matrix = CsvMatrixReader().read(str(matrix_path))
    service = BiogeoRSSingleModelService()
    config = service.default_config(len(service.inputs.dataset_builder._collect_area_names_and_rows(matrix)[0]))
    config.selected_model = "DEC"
    tree_item.metadata["branch_unit"] = "Ma"
    config.root_age = "10"
    run = projects.begin_analysis_run(
        project, "biogeo-rs", [tree_item.object_id, matrix_item.object_id],
        requested_config=config.to_preset_dict())
    directory = projects.resolve_relative_path(project, run.run_directory)
    result = service.analyze(tree=tree, matrix=matrix, source_tree_path=str(tree_path),
                             config=config, run_directory=directory)
    assert result.node_results and result.effective_parameters["optimization_converged"]
    expected_ids = CladeNodeIdentityService.build_reference_node_id_map(tree)
    assert result.reference_node_ids == expected_ids
    assert {key: node.display_node_id for key, node in result.node_results.items()} == expected_ids
    assert any(str(node.raw_method_payload["engine_node_id"]) != node.display_node_id
               for node in result.node_results.values())
    assert any(node.event_summary.startswith("Cladogenetic split:") for node in result.node_results.values())
    artifact = directory / "biogeo-rs-single" / "result"
    request = directory / "biogeo-rs-single" / "analysis.tsv"
    direct = output / "direct-cli"
    service.cli.run(["--error-format", "tsv", "analysis-run", "--request", str(request),
                     "--output-dir", str(direct)])
    for name in ("nodes.tsv", "edges.tsv", "states.tsv", "node_posteriors.tsv", "split_posteriors.tsv"):
        assert sha256(artifact / "posteriors" / name) == sha256(direct / "posteriors" / name), name
    snapshot = BiogeographicResultSnapshotService().write(
        result, directory / "result.json", project.root_path)
    item = projects.register_result_object(
        project, run.run_id, object_type="reconstruction_result",
        name="biogeo-rs DEC result", result_path=snapshot,
        metadata={"method": "biogeo-rs", "model_name": "DEC"})
    projects.complete_analysis_run(
        project, run.run_id, effective_parameters=result.effective_parameters,
        generated_config_path=result.generated_config_path, log_paths=result.log_paths)
    reopened = projects.open(project.root_path)
    restored = BiogeographicResultSnapshotService().read(
        projects.verify_object_path(reopened, reopened.object_by_id(item.object_id)),
        reference_tree=tree, project_root=reopened.root_path)
    assert len(restored.node_results) == len(result.node_results)
    assert restored.reference_node_ids == expected_ids
    bsm_run = projects.begin_analysis_run(
        reopened, "biogeo-rs Stochastic Histories", [item.object_id],
        requested_config={"backend": "biogeo-rs", "source_model": "DEC", "samples": 10})
    bsm_service = BiogeoRSBSMService()
    bsm = bsm_service.analyze(
        fitted_result=str(artifact), samples=10, seed=7, threads="auto",
        run_directory=projects.resolve_relative_path(reopened, bsm_run.run_directory))
    assert bsm["completed_samples"] == 10
    assert bsm["exe_sha256"] == sha256(service.cli.executable)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if not hasattr(QFontMetrics, "horizontalAdvance"):
        QFontMetrics.horizontalAdvance = lambda self, text: QFontMetrics.width(self, text)
    app = QApplication.instance() or QApplication([])
    area_count = len(service.inputs.dataset_builder._collect_area_names_and_rows(matrix)[0])
    comparison_config = service.default_config(area_count)
    comparison_config.comparison_criterion = "aicc"
    comparison_editor = BiogeoRSConfigDialog(service, area_count, config=comparison_config)
    assert comparison_editor._collect_config().comparison_criterion == "aicc"
    comparison_editor.close()
    window = MainWindow()
    window._set_current_project(reopened, restore=True)
    dialog = ProjectAnalysisDialog(window, method="biogeo-rs")
    assert dialog.method_combo.currentText() == "biogeo-rs"
    dialog.pages.setCurrentIndex(1)
    assert dialog.pages.currentIndex() == 1 and dialog.parameter_editor.single_model, dialog.error_label.text()
    dialog.accept()
    assert dialog.prepared_config.selected_model == "DEC"
    window._apply_analysis_input_draft(dialog.selection())
    errors = []
    QMessageBox.critical = lambda _parent, _title, message: errors.append(message)
    window.run_biogeo_rs_single(prepared_config=dialog.prepared_config)
    deadline = time.monotonic() + 30
    while window.biogeo_rs_single_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert window.biogeo_rs_single_worker is None and not errors, errors
    assert window.current_result_window is not None and window.current_result_window.isVisible()
    original_exec = QDialog.exec_
    QDialog.exec_ = lambda _dialog: QDialog.Accepted
    try:
        window._generate_project_bsm_for_result(item.object_id)
    finally:
        QDialog.exec_ = original_exec
    deadline = time.monotonic() + 30
    while window.biogeo_rs_bsm_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert window.biogeo_rs_bsm_worker is None and not errors, errors
    assert any(obj.object_type == "biogeo_rs_bsm" for obj in reopened.objects)
    final_project = projects.open(reopened.root_path)
    saved_bsm = next(obj for obj in final_project.objects if obj.object_type == "biogeo_rs_bsm")
    payload = ResultTableService().load({
        "root": final_project.root_path, "type": "biogeo_rs_bsm",
        "path": str(projects.verify_object_path(final_project, saved_bsm)),
        "metadata": dict(saved_bsm.metadata)})
    assert payload["tables"] and payload["tables"][0]["rows"]
    if window.current_result_window is not None:
        window.current_result_window.close()
    window.close()
    reopened_window = MainWindow()
    reopened_window._set_current_project(final_project, restore=True)
    assert reopened_window._restore_project_reconstruction_result(final_project.object_by_id(item.object_id))
    reopened_window.open_result_window()
    view = reopened_window.current_result_window
    original_span = tree.get_farthest_leaf()[1]
    assert not math.isclose(original_span, 10)
    assert math.isclose(view.renderer.adapter.branch_length_span, 10)
    assert view.renderer.adapter.branch_unit == "unknown" and not view.branch_mode_actions["chronogram"].isEnabled()
    assert "time unit unconfirmed" in view.tree_time_status.text()
    assert math.isclose(reopened_window.current_tree.get_farthest_leaf()[1], original_span)
    overlay = view._occupancy_loader(saved_bsm.object_id, lambda *_: None)
    assert overlay["samples"] > 0 and len(overlay["edges"]) == 2 * len(tree) - 2
    payload = view.figure_payload()
    assert payload["controls"]["branch_geometry"] == "fitted"
    saved = reopened_window._register_project_tree_figure(payload, item.object_id)
    reopened_window._open_project_tree_figure(saved)
    assert math.isclose(reopened_window.current_result_window.renderer.adapter.branch_length_span, 10)
    del payload["controls"]["branch_geometry"]
    payload["controls"].update(branch_mode="chronogram", branch_unit="Ma")
    legacy = reopened_window._register_project_tree_figure(payload, item.object_id)
    reopened_window._open_project_tree_figure(legacy)
    view = reopened_window.current_result_window
    assert view.renderer.adapter.branch_mode == "chronogram"
    assert math.isclose(view.renderer.adapter.branch_length_span, original_span)
    assert view.figure_payload()["controls"]["branch_geometry"] == "input"
    reopened_window._update_result_window(activate=True)
    assert math.isclose(view.renderer.adapter.branch_length_span, original_span)
    final_project.object_by_id(tree_item.object_id).metadata["branch_unit"] = "years"
    previous = view.renderer
    reopened_window._update_result_window(activate=False)
    assert view.renderer is previous and view.tree_panel.renderer is previous
    assert view.figure_payload()["controls"]["branch_unit"] == "Ma"
    final_project.object_by_id(tree_item.object_id).metadata["branch_unit"] = "Ma"
    view.close()
    print("PASS fitted display geometry, BSM overlay, explicit units and pre-change saved figures")
    reopened_window._open_workspace_object(saved_bsm.object_id)
    events_dialog = reopened_window._biogeo_rs_bsm_events_dialog
    assert events_dialog.isVisible() and events_dialog.table.rowCount() > 0
    observed_kind = events_dialog.table.item(0, 2).text()
    events_dialog.kind_combo.setCurrentIndex(
        events_dialog.kind_combo.findData(events_dialog.selected_link_event()["event_kind"]))
    events_dialog.refresh()
    assert events_dialog.table.rowCount() > 0
    assert all(events_dialog.table.item(index, 2).text() == observed_kind
               for index in range(events_dialog.table.rowCount()))
    import gui.dialogs.biogeo_rs_bsm_events_dialog as event_module
    original_picker = event_module.get_save_file_name
    export_path = output / "filtered_events.csv"
    event_module.get_save_file_name = lambda *_args, **_kwargs: (str(export_path), "")
    try:
        events_dialog.export_filtered()
    finally:
        event_module.get_save_file_name = original_picker
    with export_path.open("r", encoding="utf-8-sig", newline="") as stream:
        exported = list(csv.DictReader(stream))
    assert exported and all(row["event_kind"] == events_dialog.kind_combo.currentData() for row in exported)
    events_dialog.close()
    reopened_window._open_project_biogeo_rs_bsm_network(saved_bsm)
    network_dialog = reopened_window._biogeo_rs_bsm_network_dialog
    assert network_dialog.isVisible()
    assert network_dialog.current_network["edge_rows"]
    assert network_dialog.current_network["source_assignment_method"] == (
        "rust_candidate_equal_allocation_not_sampled")
    assert any(float(row.get("richness", 0) or 0) > 0
               for row in network_dialog.current_network["node_rows"])
    network_dialog.grab().save(str(output / "rust_bsm_network.png"))
    network_dialog.save_to_project_requested.emit(network_dialog.build_layout_payload())
    saved_layout_project = projects.open(final_project.root_path)
    saved_layout = next(obj for obj in saved_layout_project.objects
                        if obj.object_type == "bsm_network_layout" and
                        dict(obj.metadata or {}).get("source_bsm_object_id") == saved_bsm.object_id)
    assert projects.verify_object_path(saved_layout_project, saved_layout).is_file()
    network_dialog.close()
    reopened_window._set_current_project(saved_layout_project, restore=True)
    reopened_window._open_project_bsm_network_layout(saved_layout)
    assert reopened_window._biogeo_rs_bsm_network_dialog.isVisible()
    reopened_window._biogeo_rs_bsm_network_dialog.close()
    reopened_window.close()
    print("PASS Rust single-model optimize -> v3 tree -> direct CLI parity -> project reopen")
    print("PASS BSM from saved v3 single-model fit, without refitting")
    print("PASS New Analysis parameters -> async GUI task -> result tree")
    print("PASS result object -> GUI Generate BSM -> saved BSM object")
    print("PASS saved Rust BSM -> event browser, network and project layout reopen")
    print("Evidence:", output)


if __name__ == "__main__":
    main()
