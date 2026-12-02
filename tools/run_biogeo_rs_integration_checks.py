"""Exercise the published Windows biogeo-rs CLI through RASP5 project services."""
import hashlib
import shutil
import sys
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
sys.path.insert(0, str(ROOT))

from ete3 import Tree

from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
from application.services.project_service import ProjectService
from application.services.result_table_service import ResultTableService
from infrastructure.biogeo_rs.cli import BiogeoCLI, BiogeoProtocolError
from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.tree_reader import TreeReader


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    base = Path(r"D:\RASP5_biogeo_rs_integration_20260927")
    base.mkdir(parents=True, exist_ok=True)
    root = base / ("integration_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    root.mkdir()
    source = ROOT / "examples" / "Psychotria" / "Trees_States"
    projects = ProjectService()
    project = projects.create_with_inputs(root / "Psychotria project", [
        {"source_path": str(source / "Psychotria.tree"), "object_type": "tree"},
        {"source_path": str(source / "distribution.csv"), "object_type": "range_matrix"},
    ])
    tree_item = next(item for item in project.objects if item.object_type == "tree")
    matrix_item = next(item for item in project.objects if item.object_type == "range_matrix")
    tree_path = projects.verify_object_path(project, tree_item)
    matrix_path = projects.verify_object_path(project, matrix_item)
    tree = Tree(TreeReader().read_tree(str(tree_path)), format=1)
    matrix = CsvMatrixReader().read(str(matrix_path))
    # Keep this suite on the frozen release to cover pre-diagnostics artifacts.
    service = BiogeoRSModelService(BiogeoCLI())
    area_count = len(service.dataset_builder._collect_area_names_and_rows(matrix)[0])
    config = service.default_config(area_count)
    assert config.include_null_range is False
    run = projects.begin_analysis_run(
        project, "biogeo-rs Model Test", [tree_item.object_id, matrix_item.object_id],
        requested_config=config.to_preset_dict())
    run_path = projects.resolve_relative_path(project, run.run_directory)
    result = service.analyze(tree=tree, matrix=matrix, source_tree_path=str(tree_path),
                             config=config, run_directory=run_path)
    assert len(result.rows) == 6
    assert result.backend == "biogeo-rs" and result.engine_version == "0.1.0"
    assert len(result.engine_sha256) == 64
    assert any(row.converged is False for row in result.rows)
    snapshot = ModelComparisonSnapshotService().write(
        result, run_path / "model_comparison.json", project.root_path)
    item = projects.register_result_object(
        project, run.run_id, object_type="model_comparison",
        name="Rust six-model comparison", result_path=snapshot,
        metadata={"backend": result.backend})
    projects.complete_analysis_run(
        project, run.run_id, generated_config_path=result.generated_config_path,
        log_paths=result.log_paths, engine={"biogeo_cli": {
            "version": result.engine_version, "sha256": result.engine_sha256}},
        effective_parameters={"include_null_range": False})
    reopened = projects.open(project.root_path)
    assert reopened.run_by_id(run.run_id).status == "completed"
    restored = ModelComparisonSnapshotService().read(
        projects.verify_object_path(reopened, reopened.object_by_id(item.object_id)),
        reopened.root_path)
    assert restored.engine_sha256 == result.engine_sha256
    assert [r.log_likelihood for r in restored.rows] == [r.log_likelihood for r in result.rows]
    displayed = ResultTableService().load({
        "type": "model_comparison", "path": str(snapshot), "root": reopened.root_path})
    assert any(table["title"] == "Model-averaged ancestral ranges" and table["rows"]
               for table in displayed["tables"])

    direct = root / "direct same request"
    service.cli.run([
        "--error-format", "tsv", "model-workflow",
        "--request", str(run_path / "biogeo-rs" / "workflow.tsv"),
        "--output-dir", str(direct)])
    workflow = run_path / "biogeo-rs" / "workflow-result"
    comparison = workflow / "model-batch" / "comparison.tsv"
    assert digest(comparison) == digest(direct / "model-batch" / "comparison.tsv")

    strata_source = root / "stratified input"
    shutil.copytree(ROOT / "engines" / "biogeo-rs" / "v0.1.0" / "examples" /
                    "stratified_analysis", strata_source)
    strata_tree = Tree(TreeReader().read_tree(str(strata_source / "tree.nwk")), format=1)
    strata_matrix = CsvMatrixReader().read(str(strata_source / "ranges.tsv"))
    strata_config = service.default_config(4)
    strata_config.modifier_paths["dispersal_strata"] = str(strata_source / "anagenetic_strata.tsv")
    stratified = root / "stratified six models"
    strata_result = service.analyze(
        tree=strata_tree, matrix=strata_matrix,
        source_tree_path=str(strata_source / "tree.nwk"),
        config=strata_config, run_directory=stratified)
    assert len(strata_result.rows) == 6
    assert (stratified / "biogeo-rs" / "inputs" / "dispersal_strata" /
            "period_01_distance.tsv").is_file()
    strata_direct = root / "direct stratified request"
    service.cli.run([
        "--error-format", "tsv", "model-workflow",
        "--request", str(stratified / "biogeo-rs" / "workflow.tsv"),
        "--output-dir", str(strata_direct)])
    assert digest(stratified / "biogeo-rs" / "workflow-result" / "model-batch" /
                  "comparison.tsv") == digest(strata_direct / "model-batch" / "comparison.tsv")

    fitted = next(row for row in restored.rows if row.model_name == restored.best_model_name)
    assert fitted.success and fitted.converged
    bsm_run = projects.begin_analysis_run(
        reopened, "biogeo-rs Stochastic Histories", [item.object_id],
        requested_config={"backend": "biogeo-rs", "source_model": fitted.model_name,
                          "samples": 10, "seed": 7, "threads": "auto"})
    bsm_path = projects.resolve_relative_path(reopened, bsm_run.run_directory)
    sampled = BiogeoRSBSMService().analyze(
        fitted_result=fitted.artifact_path, samples=10, seed=7, threads="auto",
        run_directory=bsm_path)
    bsm_item = projects.register_result_object(
        reopened, bsm_run.run_id, object_type="biogeo_rs_bsm",
        name="Rust stochastic histories", result_path=sampled["metadata_path"],
        metadata={"backend": "biogeo-rs", "source_model_comparison_object_id": item.object_id})
    projects.complete_analysis_run(
        reopened, bsm_run.run_id,
        generated_config_path=sampled["request_path"], log_paths=sampled["log_paths"],
        effective_parameters={"source_model": fitted.model_name, "samples": 10, "seed": 7},
        engine={"biogeo_cli": {"version": sampled["engine_version"],
                                "sha256": sampled["exe_sha256"]}})
    reopened = projects.open(reopened.root_path)
    bsm_result = ResultTableService().load({
        "type": "biogeo_rs_bsm",
        "path": str(projects.verify_object_path(reopened, reopened.object_by_id(bsm_item.object_id))),
        "root": reopened.root_path, "metadata": bsm_item.metadata})
    assert reopened.run_by_id(bsm_run.run_id).status == "completed"
    assert len(bsm_result["tables"][0]["rows"]) == 10
    direct_bsm = root / "direct stochastic histories"
    bsm_cli = BiogeoRSBSMService()
    bsm_cli.select_cli(fitted.artifact_path)
    bsm_cli.cli.run([
        "--error-format", "tsv", "model-bsm", "--analysis-result", fitted.artifact_path,
        "--bsm-samples", "10", "--bsm-output-dir", str(direct_bsm),
        "--bsm-output-level", "compact", "--bsm-threads", "auto", "--seed", "7"])
    assert digest(Path(sampled["result_dir"]) / "sample_event_counts.tsv") == digest(
        direct_bsm / "sample_event_counts.tsv")
    schemas = bsm_cli.cli.executable.parent / "schemas"
    compact_reader = BiogeoRSBSMReader(sampled["result_dir"], schemas)
    compact_edges = compact_reader.network_result().precomputed_bsm_network_edges
    assert compact_edges and compact_reader.format == "biogeo-bsm-compact-tsv-v3"
    assert compact_edges == BiogeoRSBSMReader(direct_bsm, schemas).network_result().precomputed_bsm_network_edges
    def cancel_aggregation(_count):
        raise InterruptedError("test cancellation")
    try:
        compact_reader.network_result(progress_callback=cancel_aggregation)
    except InterruptedError:
        pass
    else:
        raise AssertionError("BSM network aggregation ignored cancellation.")
    for level, extra in (("full", []), ("compact", ["--bsm-shard-samples", "4"])):
        alternate = root / (level + " alternate BSM" + (" shards" if extra else ""))
        bsm_cli.cli.run([
            "--error-format", "tsv", "model-bsm", "--analysis-result", fitted.artifact_path,
            "--bsm-samples", "10", "--bsm-output-dir", str(alternate),
            "--bsm-output-level", level, "--bsm-threads", "auto", "--seed", "7",
            *extra])
        bsm_cli.cli.run(["--error-format", "tsv", "bsm-inspect", "--bsm-result",
                         str(alternate), "--deep"])
        alternate_reader = BiogeoRSBSMReader(alternate, schemas)
        assert len(list(alternate_reader.count_rows())) == 10
        assert alternate_reader.network_result().precomputed_bsm_network_edges == compact_edges
    for level in ("full", "summary"):
        old_result = root / ("v2 " + level + " BSM")
        service.cli.run([
            "--error-format", "tsv", "model-bsm", "--analysis-result", fitted.artifact_path,
            "--bsm-samples", "10", "--bsm-output-dir", str(old_result),
            "--bsm-output-level", level, "--seed", "7"])
        old_reader = BiogeoRSBSMReader(old_result, service.cli.executable.parent / "schemas")
        assert old_reader.version == 2 and len(list(old_reader.count_rows())) == 10
    nonconverged = next(row for row in restored.rows if row.converged is False)
    try:
        BiogeoRSBSMService().analyze(
            fitted_result=nonconverged.artifact_path, samples=10, seed=7, threads="auto",
            run_directory=root / "rejected nonconverged BSM")
    except ValueError as exc:
        assert "converged" in str(exc)
    else:
        raise AssertionError("BSM accepted a nonconverged fitted result.")

    include = service.default_config(area_count)
    include.include_null_range = True
    include_result = service.analyze(
        tree=tree, matrix=matrix, source_tree_path=str(tree_path), config=include,
        run_directory=root / "中文 空格 include")
    assert len(include_result.rows) == 6
    assert "include_null_range\ttrue" in (
        (root / "中文 空格 include" / "biogeo-rs" / "workflow-result" /
         "model-batch" / "models" / "DEC" / "metadata.tsv").read_text(encoding="utf-8"))

    bad = service.default_config(area_count)
    bad.modifier_paths["distance_matrix"] = str(root / "missing-distance.tsv")
    try:
        service.analyze(tree=tree, matrix=matrix, source_tree_path=str(tree_path),
                        config=bad, run_directory=root / "invalid modifier")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Missing modifier was silently accepted.")
    assert not (root / "invalid modifier" / "biogeo-rs" / "workflow-result").exists()

    malformed = root / "unknown-format.tsv"
    malformed.write_text("format\tbiogeo-model-comparison-v999\n", encoding="utf-8")
    from infrastructure.biogeo_rs.cli import read_sectioned_comparison
    try:
        read_sectioned_comparison(malformed)
    except BiogeoProtocolError:
        pass
    else:
        raise AssertionError("Unknown comparison format was accepted.")
    tampered = root / "tampered workflow"
    shutil.copytree(run_path / "biogeo-rs", tampered)
    altered = tampered / "workflow-result" / "model-batch" / "comparison.tsv"
    altered.write_bytes(altered.read_bytes() + b"\n")
    try:
        service._import_result(tampered / "workflow-result", config)
    except BiogeoProtocolError as exc:
        assert "fingerprint" in str(exc)
    else:
        raise AssertionError("Modified comparison artifact was accepted.")

    cancel_cli = BiogeoCLI.current()
    started = threading.Event()
    outcome = []

    def progress(line):
        if "\tunit_started\t" in line:
            started.set()

    def run_to_cancel():
        try:
            cancel_cli.run([
                "--error-format", "tsv", "--progress-format", "tsv", "model-workflow",
                "--request", str(run_path / "biogeo-rs" / "workflow.tsv"),
                "--output-dir", str(root / "cancelled workflow")], progress=progress)
        except InterruptedError:
            outcome.append("cancelled")
        except Exception as exc:
            outcome.append(repr(exc))
        else:
            outcome.append("completed")

    thread = threading.Thread(target=run_to_cancel)
    thread.start()
    if not started.wait(timeout=60):
        cancel_cli.cancel()
        thread.join(timeout=20)
        raise AssertionError("No Rust progress event before cancellation.")
    cancel_cli.cancel()
    thread.join(timeout=20)
    assert not thread.is_alive() and outcome == ["cancelled"], outcome
    cancel_cli.reset_cancel()
    assert cancel_cli.handshake()[0]["engine_version"] == "0.1.3-dev.20260929"
    print("PASS six-model project reopen, ancestral table, direct CLI parity,")
    print("PASS BSM from saved fit, deep validation, reopen, CLI parity, v2/v3 formats and cancellation,")
    print("PASS engine-published time-stratified geography and direct CLI parity,")
    print("PASS include/exclude, Chinese/space path, failure, unknown format/fingerprint, cancel/reset")
    print("Evidence:", root)


if __name__ == "__main__":
    main()
