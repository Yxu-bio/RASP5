"""End-to-end saved-model posterior check; all generated data stays on D:."""
import hashlib
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
sys.path.insert(0, str(ROOT))

from ete3 import Tree
from PyQt5.QtGui import QFontMetrics
from PyQt5.QtWidgets import QApplication, QComboBox, QMessageBox, QPushButton

from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.biogeo_rs_posterior_service import BiogeoRSPosteriorService
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
from application.services.project_service import ProjectService
from gui.main_window import MainWindow
from infrastructure.biogeo_rs.cli import BiogeoProtocolError
from infrastructure.biogeo_rs.posteriors import (
    BiogeoRSSingleModelPosteriorParser, _state_display_labels,
)
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.clade_node_identity import CladeNodeIdentityService
from infrastructure.tree.tree_reader import TreeReader


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if not hasattr(QFontMetrics, "horizontalAdvance"):
        QFontMetrics.horizontalAdvance = lambda self, text: QFontMetrics.width(self, text)
    base = Path(r"D:\RASP5_biogeo_rs_posteriors_20260927")
    base.mkdir(parents=True, exist_ok=True)
    output = base / ("end_to_end_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    output.mkdir()
    project_service = ProjectService()
    source = ROOT / "examples" / "Psychotria" / "Trees_States"
    project = project_service.create_with_inputs(output / "project", [
        {"source_path": str(source / "Psychotria.tree"), "object_type": "tree"},
        {"source_path": str(source / "distribution.csv"), "object_type": "range_matrix"},
    ])
    tree_item = next(item for item in project.objects if item.object_type == "tree")
    matrix_item = next(item for item in project.objects if item.object_type == "range_matrix")
    tree_path = project_service.verify_object_path(project, tree_item)
    matrix_path = project_service.verify_object_path(project, matrix_item)
    tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
    matrix = CsvMatrixReader().read(str(matrix_path))
    comparison_service = BiogeoRSModelService()
    area_count = len(comparison_service.dataset_builder._collect_area_names_and_rows(matrix)[0])
    config = comparison_service.default_config(area_count)
    comparison_run = project_service.begin_analysis_run(
        project, "biogeo-rs Model Test", [tree_item.object_id, matrix_item.object_id],
        requested_config=config.to_preset_dict())
    comparison_dir = project_service.resolve_relative_path(project, comparison_run.run_directory)
    comparison = comparison_service.analyze(
        tree=tree, matrix=matrix, source_tree_path=str(tree_path), config=config,
        run_directory=comparison_dir)
    comparison_snapshot = ModelComparisonSnapshotService().write(
        comparison, comparison_dir / "model_comparison.json", project.root_path)
    comparison_item = project_service.register_result_object(
        project, comparison_run.run_id, object_type="model_comparison",
        name="biogeo-rs comparison", result_path=comparison_snapshot,
        metadata={"backend": "biogeo-rs"})
    project_service.complete_analysis_run(project, comparison_run.run_id)
    selected = next(row for row in comparison.rows if row.success and row.converged)
    posterior_run = project_service.begin_analysis_run(
        project, "biogeo-rs Single Model Tree",
        [comparison_item.object_id, tree_item.object_id, matrix_item.object_id],
        requested_config={"backend": "biogeo-rs", "source_model": selected.model_name})
    posterior_dir = project_service.resolve_relative_path(project, posterior_run.run_directory)
    posterior_service = BiogeoRSPosteriorService()
    result = posterior_service.analyze(
        comparison_directory=comparison_dir, fitted_result=selected.artifact_path,
        model_name=selected.model_name, run_directory=posterior_dir)
    assert result.node_results and result.effective_parameters["exe_sha256"] == sha256(posterior_service.cli.executable)
    assert result.reference_node_ids == CladeNodeIdentityService.build_reference_node_id_map(tree)
    assert any(node.event_summary.startswith("Cladogenetic split:") for node in result.node_results.values())
    labels = _state_display_labels([
        {"state_index": "0", "range": "A+B"},
        {"state_index": "1", "range": "A+B"},
    ])
    assert len(set(labels)) == 2 and all("state=" in label for label in labels)
    artifact = posterior_dir / "biogeo-rs-posterior" / "result"
    request = posterior_dir / "biogeo-rs-posterior" / "analysis.tsv"
    direct = output / "direct-cli"
    posterior_service.cli.run([
        "--error-format", "tsv", "analysis-run", "--request", str(request),
        "--output-dir", str(direct)])
    for name in ("nodes.tsv", "edges.tsv", "states.tsv", "node_posteriors.tsv", "split_posteriors.tsv"):
        assert sha256(artifact / "posteriors" / name) == sha256(direct / "posteriors" / name), name
    snapshot = BiogeographicResultSnapshotService().write(
        result, posterior_dir / "result.json", project.root_path)
    item = project_service.register_result_object(
        project, posterior_run.run_id, object_type="reconstruction_result",
        name="biogeo-rs result tree", result_path=snapshot,
        metadata={"method": "biogeo-rs", "model_name": result.model_name,
                  "source_model": selected.model_name,
                  "source_comparison_object_id": comparison_item.object_id})
    project_service.complete_analysis_run(
        project, posterior_run.run_id, effective_parameters=result.effective_parameters,
        generated_config_path=result.generated_config_path, log_paths=result.log_paths)
    reopened = project_service.open(project.root_path)
    restored = BiogeographicResultSnapshotService().read(
        project_service.verify_object_path(reopened, reopened.object_by_id(item.object_id)),
        reference_tree=tree, project_root=reopened.root_path)
    assert len(restored.node_results) == len(result.node_results)
    assert Path(restored.model_statistics["artifact_path"]).resolve() == artifact.resolve()
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window._set_current_project(reopened, restore=True)
    window._activate_project_object(comparison_item.object_id)
    app.processEvents()
    dialog = window._model_comparison_dialog
    assert dialog is not None
    model_combo = dialog.findChild(QComboBox, "rustFittedModel")
    tree_button = dialog.findChild(QPushButton, "rustSingleModelTree")
    assert model_combo is not None and tree_button is not None
    model_combo.setCurrentIndex(model_combo.findData(selected.model_name))
    assert tree_button.text() == "Open Result Tree"
    tree_button.click()
    app.processEvents()
    assert window.current_result_window is not None and window.current_result_window.isVisible()
    assert len(window.current_result_window.current_result.node_results) == len(result.node_results)
    alternative = next((row for row in comparison.rows
                        if row.model_name != selected.model_name and row.success and row.converged), None)
    if alternative is not None:
        model_combo.setCurrentIndex(model_combo.findData(alternative.model_name))
        assert tree_button.text() == "Generate Result Tree..."
        errors = []
        QMessageBox.critical = lambda _parent, _title, message: errors.append(message)
        tree_button.click()
        deadline = time.monotonic() + 30
        while window.biogeo_rs_posterior_worker is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()
        assert not errors, errors
        assert window.biogeo_rs_posterior_worker is None
        assert any(obj.metadata.get("source_model") == alternative.model_name and
                   obj.metadata.get("method") == "biogeo-rs" for obj in reopened.objects)
    from unittest.mock import patch
    from PyQt5.QtWidgets import QDialog
    from application.services.bsm_branch_occupancy import linked_histories
    with patch.object(QDialog, "exec_", return_value=QDialog.Accepted):
        window._generate_project_bsm_for_result(item.object_id)
    deadline = time.monotonic() + 30
    while window.biogeo_rs_bsm_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.01)
    maps, = linked_histories(reopened, item.object_id)
    assert maps.metadata["source_posterior_object_id"] == item.object_id
    history_run = reopened.run_by_id(maps.generated_by_run_id)
    with patch.dict(maps.metadata, source_posterior_object_id=None), patch.object(
            history_run, "input_object_ids", [comparison_item.object_id]):
        assert linked_histories(reopened, item.object_id) == [maps]
        with patch.dict(history_run.requested_config, source_model="a different fitted model"):
            assert not linked_histories(reopened, item.object_id)
    assert window._restore_project_reconstruction_result(item)
    window.open_result_window()
    assert window.current_result_window._occupancy_loader(maps.object_id, lambda *_: None)["samples"] > 0
    if alternative is not None:
        other = next(obj for obj in reopened.objects if obj.metadata.get("method") == "biogeo-rs"
                     and obj.metadata.get("source_model") == alternative.model_name)
        assert maps not in linked_histories(reopened, other.object_id)
    print("PASS comparison-derived BSM linked to its model and posterior, not another model")
    window.current_result_window.close()
    window.close()
    changed_comparison = output / "changed-input comparison"
    shutil.copytree(comparison_dir / "biogeo-rs", changed_comparison / "biogeo-rs")
    changed_tree = next((changed_comparison / "biogeo-rs" / "inputs").glob("tree.*"))
    changed_tree.write_bytes(changed_tree.read_bytes() + b"\n")
    try:
        BiogeoRSPosteriorService().analyze(
            comparison_directory=changed_comparison,
            fitted_result=(changed_comparison / "biogeo-rs" / "workflow-result" /
                           "model-batch" / "models" / selected.model_name),
            model_name=selected.model_name,
            run_directory=output / "changed-input posterior")
    except BiogeoProtocolError as exc:
        assert "inputs" in str(exc)
    else:
        raise AssertionError("Changed replay input was accepted against the saved fit.")
    changed_project_path = output / "changed-project"
    shutil.copytree(project.root_path, changed_project_path)
    changed_project = project_service.open(changed_project_path)
    changed_item = changed_project.object_by_id(item.object_id)
    changed_artifact = (changed_project_path / posterior_run.run_directory /
                        "biogeo-rs-posterior" / "result" / "posteriors" / "node_posteriors.tsv")
    changed_artifact.write_bytes(changed_artifact.read_bytes() + b"\n")
    changed_window = MainWindow()
    changed_window._set_current_project(changed_project, restore=True)
    try:
        changed_window._restore_project_reconstruction_result(changed_item)
    except ValueError as exc:
        assert "changed" in str(exc)
    else:
        raise AssertionError("Project reopen accepted a changed posterior artifact.")
    changed_window.close()
    tampered = output / "tampered-artifact"
    shutil.copytree(artifact, tampered)
    posterior_table = tampered / "posteriors" / "node_posteriors.tsv"
    posterior_table.write_bytes(posterior_table.read_bytes() + b"\n")
    try:
        BiogeoRSSingleModelPosteriorParser(posterior_service.cli.executable.parent / "schemas").parse(
            tampered, tree, selected.model_name)
    except BiogeoProtocolError:
        pass
    else:
        raise AssertionError("A modified posterior table was accepted.")
    from PyQt5.QtCore import QEvent
    assert window.current_result_window is None and changed_window.current_result_window is None
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    print("PASS six-model fit -> fixed single-model v3 -> direct CLI parity -> project reopen -> tree view")
    print("PASS split events, pinned engine, label collision, input drift and reopen tamper rejection")
    print("Evidence:", output)


if __name__ == "__main__":
    main()
