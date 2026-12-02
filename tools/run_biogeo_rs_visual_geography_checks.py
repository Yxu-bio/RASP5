"""Check visual geography against the published CLI; artifacts remain on D:."""
import csv
import hashlib
import os
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
sys.path.insert(0, str(ROOT))

from ete3 import Tree
from PyQt5.QtWidgets import QApplication, QDialog, QTabWidget

from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
from application.services.project_service import ProjectService
from domain.models.biogeo_rs_config import BiogeoRSConfig
from gui.dialogs.biogeo_rs_config_dialog import BiogeoRSConfigDialog
from gui.dialogs.biogeo_rs_geography_dialog import BiogeoRSGeographyDialog
from gui.dialogs.biogeo_rs_modifier_dialog import BiogeoRSModifierDialog
from infrastructure.biogeo_rs.cli import read_key_values
from infrastructure.biogeo_rs.visual_strata import (
    FORMAT, STATIC_FORMAT, validate_visual_modifiers, validate_visual_strata,
)
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.tree_reader import TreeReader


def matrix_values(path, areas):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream, delimiter="\t"))
    assert rows[0][1:] == areas
    assert [row[0] for row in rows[1:]] == areas
    return [row[1:] for row in rows[1:]]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    root = Path(r"D:\RASP5_biogeo_rs_visual_geography") / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    root.mkdir(parents=True)
    example = ROOT / "engines" / "biogeo-rs" / "v0.1.0" / "examples" / "stratified_analysis"
    tree_path = example / "tree.nwk"
    tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
    matrix = CsvMatrixReader().read(str(example / "ranges.tsv"))
    service = BiogeoRSModelService()
    areas, _rows = service.dataset_builder._collect_area_names_and_rows(matrix)
    assert areas == ["K", "O", "M", "H"]
    payload = {"format": FORMAT, "areas": areas, "periods": []}
    with (example / "anagenetic_strata.tsv").open("r", encoding="utf-8-sig", newline="") as stream:
        source_periods = list(csv.DictReader(stream, delimiter="\t"))
    for period in source_periods:
        with (example / period["area_sizes"]).open("r", encoding="utf-8-sig", newline="") as stream:
            sizes = [row["size"] for row in csv.DictReader(stream, delimiter="\t")]
        payload["periods"].append({
            "oldest_age": period["oldest_age"],
            "matrix": matrix_values(example / period["matrix"], areas),
            "distance_matrix": matrix_values(example / period["distance_matrix"], areas),
            "area_sizes": sizes,
        })
    validate_visual_strata(payload, areas)
    try:
        validate_visual_strata(dict(payload, areas=list(reversed(areas))), areas)
    except ValueError as exc:
        assert "match" in str(exc)
    else:
        raise AssertionError("Mismatched area order was accepted.")

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    editor = BiogeoRSGeographyDialog(areas, payload)
    editor.show()
    app.processEvents()
    assert editor.grab().save(str(root / "visual-strata-editor.png"))
    assert editor.period_table.rowCount() == 5
    assert editor.visual_strata() == payload
    editor.modifier.setCurrentIndex(editor.modifier.findData("area_sizes"))
    assert editor.table.columnCount() == 1 and editor.table.item(0, 0).text()
    editor.accept()
    assert editor.result() == QDialog.Accepted
    editor.close()
    empty = BiogeoRSGeographyDialog(areas)
    empty.period_table.item(0, 0).setText("10")
    empty.use_modifier.setChecked(True)
    empty._fill_ones()
    assert empty.table.item(0, 0).text() == "1"
    empty.accept()
    assert empty.result() == QDialog.Accepted
    empty.close()
    size_editor = BiogeoRSModifierDialog(areas, "area_sizes", "Area sizes",
                                         payload["periods"][0]["area_sizes"])
    size_editor.show()
    app.processEvents()
    assert size_editor.grab().save(str(root / "visual-static-editor.png"))
    assert size_editor.table.columnCount() == 1
    size_editor.accept()
    assert size_editor.result() == QDialog.Accepted
    size_editor.close()

    config = service.default_config(len(areas))
    config.visual_strata = payload
    restored = BiogeoRSConfig.from_preset_dict(config.to_preset_dict())
    assert restored.visual_strata == payload
    config_dialog = BiogeoRSConfigDialog(service, len(areas), config=config, area_names=areas)
    config_dialog.findChild(QTabWidget).setCurrentIndex(2)
    config_dialog.show()
    app.processEvents()
    assert config_dialog.grab().save(str(root / "rust-geography-tab.png"))
    assert config_dialog._collect_config().visual_strata == payload
    assert config_dialog.modifier_edits["dispersal_strata"].isReadOnly()
    config_dialog.close()
    conflict = BiogeoRSConfig.from_preset_dict(config.to_preset_dict())
    conflict.modifier_paths["dispersal_strata"] = str(example / "anagenetic_strata.tsv")
    try:
        conflict.validate()
    except ValueError as exc:
        assert "not both" in str(exc)
    else:
        raise AssertionError("Visual and external strata were both accepted.")

    compare_root = root / "中文 空格 six"
    compare_root.mkdir()
    workflow = service._prepare_request(tree, matrix, tree_path, config, compare_root)
    schedule = compare_root / "inputs" / "visual-strata" / "strata.tsv"
    assert schedule.is_file()
    assert "--dispersal-strata\tinputs/visual-strata/strata.tsv" in (
        (compare_root / "model-config.tsv").read_text(encoding="utf-8"))
    planned, _ = service.cli.run(["--error-format", "tsv", "model-workflow-plan", "--request", str(workflow)])
    assert read_key_values(planned, "biogeo-model-workflow-plan-v1")["status"] == "valid"

    single_service = BiogeoRSSingleModelService()
    single_root = root / "中文 空格 single"
    single_root.mkdir()
    single_request, _ = single_service._prepare_request(tree, matrix, tree_path, config, single_root)
    assert "dispersal_strata\tinputs/visual-strata/strata.tsv" in single_request.read_text(encoding="utf-8")
    planned, _ = single_service.cli.run(["--error-format", "tsv", "analysis-plan", "--request", str(single_request)])
    assert read_key_values(planned, "biogeo-analysis-plan-v1")["status"] == "valid"
    constrained = BiogeoRSConfig.from_preset_dict(config.to_preset_dict())
    constrained.visual_strata = deepcopy(payload)
    for period in constrained.visual_strata["periods"]:
        period["areas_allowed"] = [["1"] * len(areas) for _area in areas]
        period["areas_adjacency"] = [["1"] * len(areas) for _area in areas]
    constrained_root = root / "visual constraints"
    constrained_root.mkdir()
    constrained_request, _ = single_service._prepare_request(
        tree, matrix, tree_path, constrained, constrained_root)
    planned, _ = single_service.cli.run([
        "--error-format", "tsv", "analysis-plan", "--request", str(constrained_request)])
    assert read_key_values(planned, "biogeo-analysis-plan-v1")["status"] == "valid"

    static_config = BiogeoRSConfig.from_preset_dict(config.to_preset_dict())
    static_config.visual_strata = {}
    static_config.visual_modifiers = {
        "format": STATIC_FORMAT, "areas": areas,
        "values": {
            "dispersal_multipliers": payload["periods"][0]["matrix"],
            "distance_matrix": payload["periods"][0]["distance_matrix"],
            "area_sizes": payload["periods"][0]["area_sizes"],
        },
    }
    validate_visual_modifiers(static_config.visual_modifiers, areas)
    static_root = root / "visual static modifiers"
    static_root.mkdir()
    static_request, _ = single_service._prepare_request(
        tree, matrix, tree_path, static_config, static_root)
    assert (static_root / "inputs" / "visual-modifiers" / "area_sizes.tsv").is_file()
    planned, _ = single_service.cli.run([
        "--error-format", "tsv", "analysis-plan", "--request", str(static_request)])
    assert read_key_values(planned, "biogeo-analysis-plan-v1")["status"] == "valid"
    extirpation = BiogeoRSConfig.from_preset_dict(config.to_preset_dict())
    extirpation.visual_strata = {}
    extirpation.visual_modifiers = {
        "format": STATIC_FORMAT, "areas": areas,
        "values": {"extirpation_multipliers": ["1", "0.5", "1.25", "1"]},
    }
    extirpation_root = root / "visual extirpation"
    extirpation_root.mkdir()
    extirpation_request, _ = single_service._prepare_request(
        tree, matrix, tree_path, extirpation, extirpation_root)
    planned, _ = single_service.cli.run([
        "--error-format", "tsv", "analysis-plan", "--request", str(extirpation_request)])
    assert read_key_values(planned, "biogeo-analysis-plan-v1")["status"] == "valid"
    conflict = BiogeoRSConfig.from_preset_dict(static_config.to_preset_dict())
    conflict.visual_modifiers["values"]["extirpation_multipliers"] = ["1"] * len(areas)
    try:
        conflict.validate()
    except ValueError as exc:
        assert "mutually exclusive" in str(exc)
    else:
        raise AssertionError("Area sizes and extirpation multipliers were both accepted.")

    for static_field in ("dispersal_multipliers", "distance_matrix", "area_sizes"):
        duplicate_input = BiogeoRSConfig.from_preset_dict(config.to_preset_dict())
        duplicate_input.modifier_paths[static_field] = str(example / "period_01_distance.tsv")
        try:
            duplicate_input.validate()
        except ValueError as exc:
            assert "both statically and by time period" in str(exc)
        else:
            raise AssertionError("Static and period %s were both accepted." % static_field)

    projects = ProjectService()
    project = projects.create_with_inputs(root / "visual project", [
        {"source_path": str(tree_path), "object_type": "tree"},
        {"source_path": str(example / "ranges.tsv"), "object_type": "range_matrix"},
    ])
    source_ids = [item.object_id for item in project.objects]
    run = projects.begin_analysis_run(
        project, "biogeo-rs Model Test", source_ids,
        requested_config=config.to_preset_dict())
    run_path = projects.resolve_relative_path(project, run.run_directory)
    result = service.analyze(tree=tree, matrix=matrix, source_tree_path=tree_path,
                             config=config, run_directory=run_path)
    assert len(result.rows) == 6
    snapshot = ModelComparisonSnapshotService().write(
        result, run_path / "model_comparison.json", project.root_path)
    projects.register_result_object(
        project, run.run_id, object_type="model_comparison",
        name="Visual geography comparison", result_path=snapshot,
        metadata={"backend": "biogeo-rs"})
    projects.complete_analysis_run(
        project, run.run_id, generated_config_path=result.generated_config_path,
        log_paths=result.log_paths)
    reopened = projects.open(project.root_path)
    restored_config = BiogeoRSConfig.from_preset_dict(reopened.run_by_id(run.run_id).requested_config)
    assert restored_config.visual_strata == payload
    reopened_editor = BiogeoRSConfigDialog(
        service, len(areas), config=restored_config, area_names=areas)
    assert reopened_editor._collect_config().visual_strata == payload
    reopened_editor.close()
    regenerated = root / "regenerated from project"
    regenerated.mkdir()
    service._prepare_request(tree, matrix, tree_path, restored_config, regenerated)
    assert sha256(regenerated / "inputs" / "visual-strata" / "strata.tsv") == sha256(
        run_path / "biogeo-rs" / "inputs" / "visual-strata" / "strata.tsv")
    direct = root / "direct same request"
    service.cli.run(["--error-format", "tsv", "model-workflow", "--request",
                     str(run_path / "biogeo-rs" / "workflow.tsv"),
                     "--output-dir", str(direct)])
    assert sha256(run_path / "biogeo-rs" / "workflow-result" /
                  "model-batch" / "comparison.tsv") == sha256(direct / "model-batch" / "comparison.tsv")
    single_result = single_service.analyze(
        tree=tree, matrix=matrix, source_tree_path=tree_path,
        config=config, run_directory=root / "RASP5 single model")
    assert single_result.node_results
    direct_single = root / "direct single same request"
    single_service.cli.run([
        "--error-format", "tsv", "analysis-run", "--request",
        str(root / "RASP5 single model" / "biogeo-rs-single" / "analysis.tsv"),
        "--output-dir", str(direct_single)])
    assert sha256(root / "RASP5 single model" / "biogeo-rs-single" / "result" /
                  "posteriors" / "node_posteriors.tsv") == sha256(
                      direct_single / "posteriors" / "node_posteriors.tsv")
    print("PASS visual editors, validation, config persistence, single/six CLI plans")
    print("PASS static matrix, area-size, extirpation and period-constraint CLI plans")
    print("PASS project reopen/regeneration and six-model direct CLI comparison")
    print("PASS stratified single-model RASP5 fit equals direct CLI posteriors")
    print("Evidence:", root)


if __name__ == "__main__":
    main()
