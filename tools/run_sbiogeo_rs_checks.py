"""Real CLI + Qt checks for Rust tree-set analyses; all artifacts stay on D:."""
import csv
import json
import math
import os
import shutil
import sys
import time
from copy import deepcopy
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ete3 import Tree
from PyQt5.QtGui import QFontMetrics
from PyQt5.QtWidgets import QApplication, QMessageBox
from application.services.sbiogeo_rs_analysis_service import SBiogeoRSAnalysisService
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from application.services.result_schema_adapter import ResultSchemaAdapterFactory
from application.services.result_table_service import ResultTableService
from domain.models.biogeo_rs_config import BiogeoRSConfig
from domain.models.tree_collection import TreeCollectionEntry
from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
from gui.main_window import MainWindow
from infrastructure.biogeo_rs.cli import read_key_values
from infrastructure.biogeo_rs.posteriors import BiogeoRSSingleModelPosteriorParser
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.tree_reader import TreeReader


def entry(text, name):
    return TreeCollectionEntry(name, text, text, Tree(text, format=1), True)


def close_window(window):
    if window.current_result_window is not None:
        window.current_result_window.close()
    window.close()


def wait_worker(app, window):
    deadline = time.monotonic() + 120
    while window.sbiogeo_rs_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.sbiogeo_rs_worker is None, "Tree-set worker timed out"
    app.processEvents()


def main():
    base = Path("D:/RASP5_sbiogeo_rs_checks") / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    base.mkdir(parents=True)
    output = base / "\u6811\u96c6\u5408 with spaces"
    output.mkdir()
    matrix_path = output / "ranges.csv"
    matrix_path.write_text("Name,A,B\na,1,0\nb,1,0\nc,0,1\nd,0,1\n", encoding="utf-8")
    matrix = CsvMatrixReader().read(str(matrix_path))
    entries = [entry("((a:1,b:1):1,(c:1,d:1):1);", "same"),
               entry("((a:1,c:1):1,(b:1,d:1):1);", "alternative")]
    reference = entries[0].parsed_tree
    service = SBiogeoRSAnalysisService()
    default = service.single_service.default_config(2)
    default.parallel_trees = 2
    default.optimization_max_iterations = 1000
    reader = BiogeoRSSingleModelPosteriorParser(service.cli.executable.parent / "schemas")

    for include in (False, True):
        for model in service.single_service.PRESETS:
            config = deepcopy(default)
            config.include_null_range = include
            config.selected_model = model
            directory = output / ("%s_%s" % (model.replace("+", "_"), include))
            service.reset_cancel()
            result = service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries,
                                     config=config, run_directory=directory)
            assert result.effective_tree_count == 2, result.tree_failure_reasons
            assert result.node_results["a|b"].supporting_tree_count == 1
            assert result.node_results["a|b"].total_tree_count == 2
            assert result.node_results["a|b"].unmatched_tree_count == 1
            assert result.node_results["a|b|c|d"].supporting_tree_count == 2
            per_tree = [reader.parse(Path(path), entries[i].parsed_tree, model)
                        for i, path in enumerate(sorted(result.per_tree_engine_result_paths))]
            for key, node in result.node_results.items():
                sources = [r.node_results[key] for r in per_tree if key in r.node_results]
                for state, actual in node.state_supports.items():
                    expected = sum(n.state_supports.get(state, 0) for n in sources) / len(sources)
                    assert math.isclose(actual, expected, abs_tol=1e-8)
                assert math.isclose(sum(node.state_supports.values()), 100, abs_tol=1e-8)
            request = directory / "biogeo-rs-series/trees/tree_000001/biogeo-rs-single/analysis.tsv"
            direct = directory / "direct"
            service.cli.run(["analysis-run", "--request", str(request), "--output-dir", str(direct)])
            artifact = request.parent / "result"
            for name in ("node_posteriors.tsv", "nodes.tsv", "states.tsv"):
                assert (artifact / "posteriors" / name).read_bytes() == (direct / "posteriors" / name).read_bytes()
            metadata = read_key_values((artifact / "metadata.tsv").read_text(), "biogeo-analysis-result-v3")
            assert metadata["include_null_range"] == str(include).lower()
            print("PASS six-model tree fits", model, "include_null=", include, flush=True)

    service.reset_cancel()
    bad = entry("((a:1,b:1):1,(c:1,wrong:1):1);", "wrong taxa")
    partial = service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries + [bad],
                              config=default, run_directory=output / "partial")
    assert partial.effective_tree_count == 2 and partial.failed_tree_count == 1
    assert all(n.total_tree_count == 2 for n in partial.node_results.values())
    assert ResultTableService().from_result(partial)["tables"][-1]["rows"][-1][2] == "failed"
    serial_config = deepcopy(default)
    serial_config.parallel_trees = 1
    service.reset_cancel()
    serial = service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries,
                             config=serial_config, run_directory=output / "serial")
    for key, node in serial.node_results.items():
        for state, value in node.state_supports.items():
            assert math.isclose(value, partial.node_results[key].state_supports[state], abs_tol=1e-8)
    service.reset_cancel()
    only_one = service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries[:1],
                               config=default, run_directory=output / "one-tree")
    assert ResultSchemaAdapterFactory.create(only_one).build_method_summary().is_tree_set
    assert only_one.model_statistics["threads"] == 1
    modifier = output / "shared-dispersal.tsv"
    original_modifier = "from\tA\tB\nA\t1\t1\nB\t1\t1\n"
    modifier.write_text(original_modifier, encoding="utf-8")
    frozen_config = deepcopy(serial_config)
    frozen_config.modifier_paths["dispersal_multipliers"] = str(modifier)
    service.reset_cancel()
    frozen_result = service.analyze(
        reference_tree=reference, matrix=matrix, tree_entries=entries, config=frozen_config,
        run_directory=output / "frozen-input",
        progress_callback=lambda done, total, message: modifier.write_text("invalid replacement", encoding="utf-8"))
    assert frozen_result.effective_tree_count == 2
    copies = list((output / "frozen-input/biogeo-rs-series/trees").rglob("shared-dispersal.tsv"))
    assert len(copies) == 2 and all(path.read_text() == original_modifier for path in copies)
    from infrastructure.biogeo_rs.visual_strata import FORMAT, write_visual_strata
    schedule = write_visual_strata(
        {"format": FORMAT, "areas": ["A", "B"],
         "periods": [{"oldest_age": 10, "matrix": [[1, 1], [1, 1]]}]},
        ["A", "B"], output / "absolute-strata")
    with schedule.open(newline="", encoding="utf-8") as stream:
        table = list(csv.reader(stream, delimiter="\t"))
    matrix_column = table[0].index("matrix")
    table[1][matrix_column] = str(schedule.parent / table[1][matrix_column])
    with schedule.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerows(table)
    strata_config = deepcopy(default)
    strata_config.modifier_paths["dispersal_strata"] = str(schedule)
    service.reset_cancel()
    strata_result = service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries,
                                    config=strata_config, run_directory=output / "absolute-strata-run")
    assert strata_result.effective_tree_count == 2
    for staged in (output / "absolute-strata-run").rglob("strata.tsv"):
        with staged.open(newline="", encoding="utf-8") as stream:
            row = next(csv.DictReader(stream, delimiter="\t"))
        assert not Path(row["matrix"]).is_absolute()
        assert (staged.parent / row["matrix"]).is_file()
    failed_config = deepcopy(default)
    failed_config.optimization_max_iterations = 1
    service.reset_cancel()
    try:
        service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries,
                        config=failed_config, run_directory=output / "not-converged")
        raise AssertionError("Nonconvergence accepted")
    except RuntimeError as exc:
        assert "No eligible" in str(exc)
        manifest = json.loads((output / "not-converged/biogeo-rs-series/series-request.json").read_text())
        assert manifest["status"] == "failed"
        assert all("converge" in r["error"] for r in manifest["trees"])

    service.reset_cancel()
    def cancel_after_first(done, total, message):
        if done == 1:
            service.cancel()
    try:
        service.analyze(reference_tree=reference, matrix=matrix, tree_entries=entries * 5,
                        config=default, run_directory=output / "cancelled",
                        progress_callback=cancel_after_first)
        raise AssertionError("Cancellation accepted as success")
    except InterruptedError:
        assert not service._active
        manifest = json.loads((output / "cancelled/biogeo-rs-series/series-request.json").read_text())
        assert manifest["status"] == "cancelled"
        assert any(r["status"] == "not_started" for r in manifest["trees"])
    print("PASS exact clades, denominators, partial failure, nonconvergence and cancellation", flush=True)

    if not hasattr(QFontMetrics, "horizontalAdvance"):
        QFontMetrics.horizontalAdvance = lambda self, text: QFontMetrics.width(self, text)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    errors = []
    QMessageBox.critical = lambda parent, title, message: errors.append((title, message))
    QMessageBox.warning = lambda parent, title, message: errors.append((title, message))
    project = window.project_service.create(output / "public example project")
    window._set_current_project(project, restore=False)
    source = ROOT / "examples/Psychotria/Trees_States"
    window._import_and_load_tree(str(source / "Psychotria.tree"))
    window._import_and_load_matrix(str(source / "distribution.csv"))
    window._import_and_load_tree_collection(str(source / "dataset.trees"))
    # Use the real input controls; pin the sample size without bypassing draft validation.
    defaults = {"tree_set_options": {"pre_burnin": 0, "post_burnin": 0,
                "enable_random_sampling": True, "random_sample_size": 3}}
    dialog = ProjectAnalysisDialog(window, method="S-biogeo-rs", defaults=defaults)
    dialog.pages.setCurrentIndex(1)
    assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
    editor = dialog.parameter_editor
    assert editor.tree_set and editor.parallel_trees.value() == 2
    editor.root_age.setText("10")
    editor.iterations.setValue(1000)
    editor.include_null.setChecked(False)
    dialog.accept()
    assert dialog.prepared_config is not None, dialog.error_label.text()
    window._apply_analysis_input_draft(dialog.selection())
    assert len(window.current_prepared_tree_entries) == 3
    window.run_sbiogeo_rs(prepared_config=dialog.prepared_config)
    assert window._project_reconstruction_running()
    wait_worker(app, window)
    assert not errors, errors
    run = project.runs[-1]
    assert run.status == "completed", run
    assert len(run.requested_config["tree_set_profile"]["selected_source_indices"]) == 3
    assert run.engine["biogeo_cli"]["version"]
    item = project.object_by_id(project.active_object_ids["reconstruction_result"])
    assert item.metadata["method"] == "S-biogeo-rs"
    result = window._active_reconstruction_result()
    assert result.effective_tree_count == 3, result.tree_failure_reasons
    assert window.current_result_window.isVisible()
    summary = ResultSchemaAdapterFactory.create(result).build_method_summary()
    assert summary.is_tree_set and "Rscript" not in summary.result_semantics_note
    assert window.project_explorer.downstream_button.property("action") != "generate_bsm"
    snapshot = BiogeographicResultSnapshotService().read(
        window.project_service.verify_object_path(project, item), result.reference_tree, project.root_path)
    assert snapshot.model_statistics["backend"] == "biogeo-rs"
    before = {key: n.state_supports for key, n in result.node_results.items()}
    close_window(window)
    moved = output / "moved project"
    shutil.copytree(str(project.root_path), str(moved))
    reopened = MainWindow()
    reopened._set_current_project(reopened.project_service.open(moved), restore=True)
    reopened._activate_project_object(item.object_id)
    assert reopened.current_result_window.isVisible(), errors
    view = reopened.current_result_window
    assert abs(view.renderer.adapter.branch_length_span - 10) < 1e-9
    payload = view.figure_payload()
    assert payload["controls"]["branch_geometry"] == "scaled_reference"
    figure = reopened._register_project_tree_figure(payload, item.object_id)
    reopened._open_project_tree_figure(figure)
    assert abs(reopened.current_result_window.renderer.adapter.branch_length_span - 10) < 1e-9
    del payload["controls"]["branch_geometry"]
    legacy = reopened._register_project_tree_figure(payload, item.object_id)
    reopened._open_project_tree_figure(legacy)
    legacy_renderer = reopened.current_result_window.renderer
    assert legacy_renderer.branch_geometry == "input" and 5.19 < legacy_renderer.adapter.branch_length_span < 5.21, (
        legacy_renderer.branch_geometry, legacy_renderer.adapter.branch_length_span, errors)
    restored = reopened._active_reconstruction_result()
    assert {key: n.state_supports for key, n in restored.node_results.items()} == before
    assert all(Path(p).is_dir() and moved in Path(p).parents for p in restored.per_tree_engine_result_paths)
    defaults["input_profile"] = run.requested_config["input_profile"]
    for object_id in run.input_object_ids:
        obj = reopened.current_project.object_by_id(object_id)
        defaults[obj.object_type] = object_id
    repeat = ProjectAnalysisDialog(reopened, method="S-biogeo-rs", defaults=defaults, source_run=run)
    repeat.pages.setCurrentIndex(1)
    assert repeat.pages.currentIndex() == 1, repeat.error_label.text()
    assert repeat.parameter_editor._collect_config().parallel_trees == 2
    repeat.close()
    assert BiogeoRSConfig.from_preset_dict(run.requested_config).include_null_range is False
    count = len([obj for obj in reopened.current_project.objects if obj.object_type == "reconstruction_result"])
    reopened.run_sbiogeo_rs(prepared_config=repeat.parameter_editor._collect_config())
    cancelled_run = reopened.current_project.runs[-1]
    reopened._cancel_sbiogeo_rs()
    wait_worker(app, reopened)
    assert cancelled_run.status == "cancelled"
    assert not reopened._project_reconstruction_running()
    assert len([obj for obj in reopened.current_project.objects
                if obj.object_type == "reconstruction_result"]) == count
    invalid = repeat.parameter_editor._collect_config()
    invalid.modifier_paths["distance_matrix"] = str(output / "missing-matrix.tsv")
    reopened.run_sbiogeo_rs(prepared_config=invalid)
    failed_run = reopened.current_project.runs[-1]
    wait_worker(app, reopened)
    assert failed_run.status == "failed"
    assert not reopened._project_reconstruction_running()
    assert len(errors) == 1 and errors[0][0] == "S-biogeo-rs Failed", errors
    errors.clear()
    close_window(reopened)
    assert not errors, errors
    print("PASS public tree set -> Qt parameters -> async run -> result tree -> moved project reopen", flush=True)
    print("Evidence:", output, flush=True)


if __name__ == "__main__":
    main()
