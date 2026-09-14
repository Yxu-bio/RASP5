import csv
import os
import shutil
import sys
import time
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

from domain.models.bayarea_config import BayAreaConfig
from domain.models.bbm_config import BBMConfig
from domain.models.sbgb_config import SBGBConfig
from gui.main_window import MainWindow
from visualization.renderers.biogeobears_result_renderer import BioGeoBEARSResultRenderer


DATA_ROOT = ROOT / "data" / "benchmarks" / "psychotria"


def run_family(window, method):
    matrix = window._current_range_matrix_view_silent()
    if method == "BioGeoBEARS":
        config = SBGBConfig.default_for_areas(matrix.state_columns, matrix.range_taxon_ranges)
        config.test_j_models = False
        config.root_age = window._estimate_root_age_for_config()
        run_id = window._begin_project_biogeobears_run(config)
        result = window.biogeobears_service.analyze(
            tree=window.current_tree, matrix=matrix, config=config, run_name=run_id,
        )
    elif method == "BayArea":
        config = BayAreaConfig.default_for_areas(matrix.state_columns)
        config.coordinates = {
            area: (-30.0 + index * 20.0, -90.0 + index * 45.0)
            for index, area in enumerate(matrix.state_columns)
        }
        config.chain_length = 10
        config.sample_frequency = 1
        config.seed = 13579
        run_id = window._begin_project_bayarea_run(config)
        result = window.bayarea_service.analyze(
            tree=window.current_tree, matrix=matrix, config=config,
            run_name=run_id + "/bayarea",
        )
        result = window.bayarea_service.reparse_existing_result(
            reference_tree=window.current_tree, result=result, burnin=3,
        )
    else:
        builder = window.bbm_service.dataset_builder
        taxon_ids = builder._collect_taxon_ids(matrix, list(window.current_tree.get_leaf_names()))
        records = builder.build_node_records(window.current_tree, taxon_ids)
        config = BBMConfig.default_for_areas(
            matrix.state_columns, node_ids=[str(records[0]["display_node_id"])],
        )
        config.chain_length = 200
        config.sample_frequency = 10
        config.discard_samples = 10
        config.chains = 2
        run_id = window._begin_project_bbm_run(config)
        result = window.bbm_service.analyze(
            tree=window.current_tree, matrix=matrix, config=config,
            run_name=run_id + "/bbm",
        )
    window._apply_biogeobears_result(result)
    project = window.current_project
    assert project.run_by_id(run_id).status == "completed"
    item = project.object_by_id(project.active_object_ids["reconstruction_result"])
    assert item.generated_by_run_id == run_id
    assert window.current_biogeobears_result is None
    return item, result


def node_summary(result):
    return {
        key: (tuple(node.pie_labels), tuple(node.pie_percents))
        for key, node in result.node_results.items()
    }


def assert_view(window, item, expected_states):
    context = window._get_active_result_context()
    result = context["result"]
    assert context["project_object_id"] == item.object_id
    assert context["project_method"] == item.metadata["method"]
    assert context["method_name"] == item.metadata["model_name"]
    assert context["renderer_cls"] is BioGeoBEARSResultRenderer
    assert result.node_results
    view = window.current_result_window
    assert view is not None and view.isVisible()
    assert view.current_result is result
    assert view.windowTitle().endswith(item.metadata["model_name"])
    assert isinstance(view.renderer, BioGeoBEARSResultRenderer)
    assert window._build_leaf_state_payload_from_matrix()[0] == expected_states
    assert window._active_reconstruction_result() is result
    return result


def check_bsm_entry(window, source_item, expected_states):
    window._activate_project_object(source_item.object_id)
    window._on_matrix_trait_column_selected("Alternate")
    # Simulate later edits to the old shared config, including the result's config alias.
    result = window._active_reconstruction_result()
    original_config = deepcopy(result.config)
    result.config.model_name = "DIVALIKE"
    window.current_biogeobears_config = result.config
    try:
        with patch("gui.main_window.BSMRunConfigDialog", autospec=True) as dialog, patch.object(
            window, "_start_analysis_worker",
        ) as start:
            dialog.return_value.exec_.return_value = QDialog.Accepted
            dialog.return_value.values.return_value = {
                "bsm_nummaps": 2, "bsm_seed": 24680, "bsm_maxtries_per_branch": 40000,
            }
            window.generate_biogeobears_bsm_events()
            assert start.call_count == 1
            assert dialog.call_args[0][0].model_name == original_config.model_name
        worker = start.call_args[1]["worker"]
        assert worker.config.model_name == original_config.model_name
        assert worker.config is not result.config
        assert worker.config.root_age == original_config.root_age
        assert dict(zip(worker.matrix.taxa_names, worker.matrix.range_taxon_ranges)) == expected_states
        assert set(worker.tree.get_leaf_names()) == set(expected_states)
        run = window.current_project.run_by_id(window._pending_bsm_project_run_id)
        assert run.input_object_ids == [source_item.object_id]
        assert run.requested_config["model_config"]["model_name"] == original_config.model_name
        successes, failures = [], []
        worker.succeeded.connect(successes.append)
        worker.failed.connect(failures.append)
        worker.run()
        assert not failures, failures
        assert len(successes) == 1
        window._on_biogeobears_bsm_finished(successes[0])
        assert run.status == "completed"
        assert int(successes[0].summary["nummaps"]) == 2
        bsm_item = window.current_project.object_by_id(
            window.current_project.active_object_ids["bsm_event_set"]
        )
        assert bsm_item.metadata["source_reconstruction_object_id"] == source_item.object_id
        window._activate_project_bsm_inputs(bsm_item)
        restored = window._load_project_bsm_result(bsm_item)
        assert int(restored.summary["nummaps"]) == 2
        assert window._build_leaf_state_payload_from_matrix()[0] == expected_states
        return bsm_item
    finally:
        result.config = original_config


def check_bsm_view_visibility(window, source_item, bsm_item, other_item, expected_states):
    window._activate_project_object(other_item.object_id)
    view = window.current_result_window
    with patch("gui.main_window.BSMRunConfigDialog", autospec=True) as dialog, patch.object(
        window, "_start_analysis_worker",
    ) as start:
        dialog.return_value.exec_.return_value = QDialog.Rejected
        window._generate_project_bsm_for_result(source_item.object_id)
        assert window.current_result_window is view
        assert_view(window, source_item, expected_states)
        window.current_result_window.close()
        window._generate_project_bsm_for_result(source_item.object_id)
        assert window.current_result_window is None
        assert dialog.call_count == 2
        start.assert_not_called()
    window._activate_project_bsm_inputs(bsm_item)
    window._load_project_bsm_result(bsm_item)
    assert window.current_result_window is None
    window._activate_project_object(other_item.object_id)
    view = window.current_result_window
    window._activate_project_bsm_inputs(bsm_item)
    window._load_project_bsm_result(bsm_item)
    assert window.current_result_window is view
    assert_view(window, source_item, expected_states)


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory(prefix="family_state_", dir=str(ROOT / "runs")) as temp_root:
        temp = Path(temp_root).resolve()
        original_root, moved_root = temp / "original project", temp / "moved project"
        with (DATA_ROOT / "distribution.csv").open(newline="", encoding="utf-8-sig") as source:
            rows = list(csv.DictReader(source))
        expected = {"Primary": {}, "Alternate": {}}
        matrix_path = temp / "two_columns.csv"
        with matrix_path.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(["Name", "Primary", "Alternate"])
            for row in rows:
                alternate = row["State"].translate(str.maketrans("ABCD", "BCDA"))
                writer.writerow([row["Name"], row["State"], alternate])
                expected["Primary"][row["Name"]] = row["State"]
                expected["Alternate"][row["Name"]] = alternate
        window = MainWindow()
        service = window.project_service
        cases = []
        try:
            window._set_current_project(service.create(original_root), restore=False)
            window._import_and_load_tree(str(DATA_ROOT / "Psychotria.tree"))
            window._import_and_load_matrix(str(matrix_path))
            for method, column in (
                ("BioGeoBEARS", "Primary"), ("BayArea", "Alternate"), ("BBM", "Primary"),
            ):
                window._on_matrix_trait_column_selected(column)
                previous_view = window.current_result_window
                item, result = run_family(window, method)
                cases.append((item, result, node_summary(result), column))
                assert window.current_result_window is previous_view
                window.current_method_name = "ape"
                with patch.object(
                    window.biogeographic_result_snapshot_service, "read",
                    side_effect=AssertionError("Cached snapshot read again"),
                ), patch.object(
                    window.biogeobears_service.output_parser, "parse",
                    side_effect=AssertionError("Cached BioGeoBEARS result parsed again"),
                ), patch.object(window, "current_biogeobears_result", object()):
                    window.open_result_window()
                    assert assert_view(window, item, expected[column]) is result
                    window.current_result_window.close()
                    window.open_result_window()
                    assert_view(window, item, expected[column])
                    window._on_matrix_trait_column_selected(
                        "Alternate" if column == "Primary" else "Primary"
                    )
                    window.open_result_window()
                    assert_view(window, item, expected[column])
                if method != "BioGeoBEARS":
                    window.current_biogeobears_config = cases[0][1].config
                    with patch.object(QMessageBox, "information") as info, patch.object(
                        window, "_start_analysis_worker",
                    ) as start:
                        window.generate_biogeobears_bsm_events()
                        assert info.call_count == 1
                        start.assert_not_called()
                    text = window._build_project_context_text()
                    assert "BioGeoBEARS result -> BSM generation: not ready" in text
            window.close()
            assert original_root.resolve().parent == moved_root.resolve().parent == temp
            shutil.move(str(original_root), str(moved_root))
            for item, _result, summary, column in cases:
                project = service.open(moved_root)
                service.set_active_object(project, "reconstruction_result", item.object_id)
                window._set_current_project(project, restore=True)
                assert window.current_result_window is None
                assert window._get_active_result_context()["result"] is None
                with patch.object(window, "bbm_worker", object()), patch.object(
                    QMessageBox, "warning",
                ) as warning:
                    window.open_result_window()
                    assert warning.call_count == 1
                assert window._project_reconstruction_result_cache == {}
                window.current_tree = None
                window.open_result_window()
                restored = assert_view(window, item, expected[column])
                assert node_summary(restored) == summary
                assert Path(restored.run_directory).resolve().relative_to(moved_root).parts
                if item.metadata["method"] == "BayArea":
                    run = project.run_by_id(item.generated_by_run_id)
                    assert run.requested_config["burnin"] == 0
                    assert restored.config.burnin == restored.model_statistics["burnin"] == 3
                assert window.current_biogeobears_result is None
            for item, _result, summary, column in reversed(cases):
                window._activate_project_object(item.object_id)
                assert node_summary(assert_view(window, item, expected[column])) == summary
            bsm_item = check_bsm_entry(window, cases[0][0], expected["Primary"])
            check_bsm_view_visibility(
                window, cases[0][0], bsm_item, cases[1][0], expected["Primary"],
            )

            # A failed source restore must not display the previous method with changed inputs.
            window._activate_project_object(cases[1][0].object_id)
            source_path = service.resolve_object_path(window.current_project, cases[0][0])
            payload = source_path.read_bytes()
            try:
                source_path.write_bytes(b"invalid result\n")
                try:
                    window._activate_project_bsm_inputs(bsm_item)
                except (ValueError, FileNotFoundError):
                    pass
                else:
                    raise AssertionError("Invalid source result was restored")
                assert not window.current_project.active_object_ids.get("reconstruction_result")
                assert window.current_result_window is None
                with patch.object(window, "current_biogeobears_result", cases[1][1]):
                    assert window._active_reconstruction_result() is None
            finally:
                source_path.write_bytes(payload)
            item = cases[2][0]
            window._activate_project_object(item.object_id)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                window._delete_project_run(item.generated_by_run_id)
            deadline = time.monotonic() + 15
            while window.project_run_delete_worker is not None:
                assert time.monotonic() < deadline, "Run deletion did not finish"
                app.processEvents()
                time.sleep(0.01)
            assert window.current_project.object_by_id(item.object_id) is None
            assert window._active_reconstruction_result() is None
            assert window._project_reconstruction_result_cache == {}
            assert window.current_result_window is None
        finally:
            window.close()
        legacy = MainWindow()
        try:
            legacy._load_tree_from_path(str(DATA_ROOT / "Psychotria.tree"))
            legacy._load_matrix_from_path(str(matrix_path), preferred_column="Primary")
            for item, result, _summary, column in cases:
                legacy._on_matrix_trait_column_selected(column)
                legacy._apply_biogeobears_result(deepcopy(result))
                assert legacy.current_biogeobears_result is legacy._active_reconstruction_result()
                assert legacy.current_result_window.current_result is legacy.current_biogeobears_result
                assert legacy.current_method_name == item.metadata["model_name"]
        finally:
            legacy.close()
        app.processEvents()
    print("Single-tree result-state checks passed: real BioGeoBEARS/BayArea/BBM runs, "
          "cached/lazy views, recorded matrix columns, relocation, burn-in, "
          "source-bound BSM, BSM view visibility, failure/deletion, and projectless compatibility. "
          "Short chains/maps test data flow only, not convergence or sampling precision.")


if __name__ == "__main__":
    def unexpected_message(_parent, title, message, *args, **kwargs):
        raise AssertionError("%s: %s" % (title, message))

    with patch.object(QMessageBox, "critical", side_effect=unexpected_message), patch.object(
        QMessageBox, "warning", side_effect=unexpected_message,
    ):
        main()
