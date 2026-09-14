import csv
import os
import shutil
import sys
import time
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QMessageBox

from domain.models.bayestraits_config import BayesTraitsConfig
from domain.models.phytools_config import PhytoolsConfig
from gui.main_window import MainWindow
from infrastructure.tree.tree_reader import TreeReader
from visualization.renderers.biogeobears_result_renderer import BioGeoBEARSResultRenderer
from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer


DATA = ROOT / "data" / "benchmarks" / "psychotria"
MESSAGES = []


def wait_for_window(app, window):
    deadline = time.monotonic() + 180
    while window._project_reconstruction_running():
        assert time.monotonic() < deadline, "Analysis did not finish within 180 seconds"
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def launch(app, window, method, config, expect_failure=False):
    getter = "_open_bayestraits_config_dialog" if method == "BayesTraits" else "_open_phytools_config_dialog"
    before = len(window.current_project.runs)
    with patch.object(window, getter, return_value=deepcopy(config)), patch.object(
        window, "_confirm_bayestraits_runtime", return_value=True,
    ):
        window.project_explorer.analysis_combo.setCurrentText(method)
        assert window.project_explorer.run_analysis_button.isEnabled()
        window.project_explorer.run_analysis_button.click()
    project = window.current_project
    assert len(project.runs) == before + 1, MESSAGES
    run = project.runs[-1]
    assert run.status == "running"
    assert not window.project_explorer.run_analysis_button.isEnabled()
    with patch.object(QMessageBox, "warning") as warning:
        window._activate_project_object(run.input_object_ids[-1])
        assert warning.call_count == 1
    wait_for_window(app, window)
    assert run.status == ("failed" if expect_failure else "completed"), (run.error_message, MESSAGES)
    assert run.generated_config_path and run.log_paths
    service = window.project_service
    assert service.resolve_relative_path(project, run.generated_config_path).is_file()
    for path in run.log_paths:
        assert service.resolve_relative_path(project, path).is_file()
    if expect_failure:
        assert not run.output_object_ids
        return run
    assert not MESSAGES, MESSAGES
    item = project.object_by_id(project.active_object_ids["reconstruction_result"])
    assert item.object_type == "trait_result" and item.generated_by_run_id == run.run_id
    assert item.metadata["method"] == method
    assert window.current_trait_result is None
    result = window._active_reconstruction_result()
    assert result.config is not config
    assert service.resolve_object_path(project, item).is_file()
    if method.startswith("S-"):
        assert run.requested_config["tree_set_profile"]["selected_source_indices"] == [2, 3], run.requested_config["tree_set_profile"]
        assert result.input_tree_count == result.effective_tree_count == 2
        run_dir = service.resolve_relative_path(project, run.run_directory)
        per_tree_paths = list((run_dir / "per_tree").rglob("phytools_manifest.json"))
        assert len(per_tree_paths) == 2
        for path in per_tree_paths:
            assert path.resolve().relative_to(run_dir).parts
    return item, result


def signature(result):
    return {
        "type": type(result).__name__,
        "nodes": {key: asdict(node) for key, node in getattr(result, "node_results", {}).items()},
        "metadata": deepcopy(result.metadata),
        "statistics": deepcopy(result.model_statistics),
        "config": deepcopy(vars(result.config)),
        "values": dict(getattr(result, "plot_node_values", {}) or {}),
        "tips": dict(getattr(result, "plot_tip_values", {}) or {}),
    }


def assert_view(window, item, expected):
    context = window._get_active_result_context()
    result = context["result"]
    assert context["project_object_id"] == item.object_id
    assert context["project_object_type"] == "trait_result"
    assert context["method_name"] == result.model_name == item.metadata["model_name"]
    if window._is_trait_statistics_result(result):
        assert not hasattr(result, "node_results")
        dialog = window.current_trait_statistics_dialog
        assert dialog is not None and dialog.isVisible() and dialog.result is result
        assert dialog._summary_rows()
        assert window.current_result_window is None or not window.current_result_window.isVisible()
    else:
        view = window.current_result_window
        assert view is not None and view.isVisible() and view.current_result is result
        assert view.windowTitle().endswith(result.model_name)
        assert window.current_trait_statistics_dialog is None or not window.current_trait_statistics_dialog.isVisible()
        if type(result).__name__ == "ContinuousTraitResult":
            assert isinstance(view.renderer, ContinuousTraitResultRenderer)
            assert window._build_leaf_state_payload_from_matrix() == ({}, {})
            assert result.trait_transform == "log10"
            assert result.original_tip_values and result.plot_tip_values
        else:
            assert isinstance(view.renderer, BioGeoBEARSResultRenderer)
            column = result.config.trait_column
            assert window._build_leaf_state_payload_from_matrix()[0] == expected[column]
    return result


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory(prefix="trait_project_", dir=str(ROOT / "runs")) as directory:
        temp = Path(directory).resolve()
        original, moved = temp / "original project", temp / "moved project"
        tree_text = TreeReader().read_tree(str(DATA / "Psychotria.tree"))
        trees = temp / "three_trees.nex"
        trees.write_text(
            "#NEXUS\nBegin trees;\n" + "\n".join(
                "Tree tree%d = %s" % (i, tree_text) for i in range(1, 4)
            ) + "\nEnd;\n", encoding="utf-8",
        )
        with (DATA / "distribution.csv").open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        matrix_path = temp / "mixed_traits.csv"
        expected = {"State": {}, "Alternate": {}}
        with matrix_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Name", "State", "Alternate", "Value", "Other"])
            for index, row in enumerate(rows):
                alternate = row["State"].translate(str.maketrans("ABCD", "BCDA"))
                writer.writerow([row["Name"], row["State"], alternate, 2.0 + index * index / 21.0, 4 + (index * 7 % 17) / 5.0])
                expected["State"][row["Name"]] = row["State"]
                expected["Alternate"][row["Name"]] = alternate
        window = MainWindow()
        cases = []
        try:
            service = window.project_service
            window._set_current_project(service.create(original), restore=False)
            tree_item = window._import_and_load_tree(str(DATA / "Psychotria.tree"))
            data_item = window._import_and_load_matrix(str(matrix_path), object_type="trait_dataset")
            assert window.project_explorer.analysis_combo.count() == 5
            assert window.project_explorer.analysis_combo.findText("DEC") == -1
            window.tree_collection_options.pre_burnin = 1
            window.tree_collection_options.enable_random_sampling = False
            window._import_and_load_tree_collection(str(trees))
            columns = list(window.current_matrix.state_columns)
            records = window._bayestraits_node_records_for_config()
            bt = BayesTraitsConfig.default_for_columns(columns, node_ids=[records[0]["display_node_id"]])
            bt.trait_column = "State"
            bt.selected_trait_columns = ["State"]
            bt.auto_map_categorical = True
            bt.restrict_all = "RestrictAll 1"
            bt.ml_tries = 5
            bt.stones = ""
            continuous_bt = deepcopy(bt)
            continuous_bt.model = "CONTINUOUS_RANDOM_WALK"
            continuous_bt.trait_column = "Value"
            continuous_bt.selected_trait_columns = ["Value"]
            continuous_bt.continuous_transform = "log10"
            continuous_bt.restrict_all = ""
            continuous_bt.continuous_asr = True
            continuous_bt.iterations = 2000
            continuous_bt.burnin = 1000
            continuous_bt.sample_frequency = 100
            continuous_bt.random_seed = 12345
            stats = deepcopy(continuous_bt)
            stats.continuous_asr = False
            stats.analysis_method = "ML"
            stats.selected_trait_columns = ["Value", "Other"]
            plan = [
                ("BayesTraits", bt),
                ("BayesTraits", stats),
                ("BayesTraits", continuous_bt),
                ("phytools", PhytoolsConfig(columns, trait_column="Value", method="FASTANC_CI", continuous_transform="log10")),
                ("ape", PhytoolsConfig(columns, trait_column="Alternate", method="ACE_ER")),
                ("S-phytools", PhytoolsConfig(columns, trait_column="Value", method="FASTANC", continuous_transform="log10", threads=2)),
                ("S-ape", PhytoolsConfig(columns, trait_column="State", method="ACE_ER", threads=2)),
            ]
            for method, config in plan:
                previous_view = window.current_result_window
                item, result = launch(app, window, method, config)
                run = window.current_project.run_by_id(item.generated_by_run_id)
                assert tree_item.object_id in run.input_object_ids and data_item.object_id in run.input_object_ids
                assert run.requested_config["input_profile"]["preferred_column"] == result.config.trait_column
                if not cases:
                    assert window.current_result_window is None
                else:
                    assert window.current_result_window is previous_view
                with patch.object(
                    window.trait_result_snapshot_service, "read", side_effect=AssertionError("Cached result read again"),
                ), patch.object(window, "current_trait_result", object()), patch.object(window, "current_method_name", "DIVA"):
                    window.open_result_window()
                    assert assert_view(window, item, expected) is result
                    window._on_matrix_trait_column_selected("Other")
                    window.open_result_window()
                    assert_view(window, item, expected)
                cases.append((item, result, signature(result)))
                print("Passed real project run:", result.model_name, flush=True)

            run_engine = window.phytools_service.runner.run

            def fail_engine(run_files):
                run_files.script_path.write_text('stop("intentional engine failure")\n', encoding="utf-8")
                return run_engine(run_files)

            with patch.object(window.phytools_service.runner, "run", side_effect=fail_engine):
                failed = launch(app, window, "phytools", plan[3][1], expect_failure=True)
            assert "intentional engine failure" in failed.error_message
            assert MESSAGES and len(MESSAGES) == 1, MESSAGES
            MESSAGES.clear()
            assert window._active_reconstruction_result() is cases[-1][1]

            # A closed result stays closed after an analysis completes.
            window.current_result_window.close()
            extra_item, _extra_result = launch(app, window, "ape", plan[4][1])
            assert window.current_result_window is None or not window.current_result_window.isVisible()
            window.close()
            assert original.resolve().parent == moved.resolve().parent == temp
            shutil.move(str(original), str(moved))
            for item, old_result, old_signature in cases:
                project = service.open(moved)
                service.set_active_object(project, "reconstruction_result", item.object_id)
                window._set_current_project(project, restore=True)
                assert window._active_reconstruction_result() is None
                assert window.current_result_window is None
                assert window.current_trait_statistics_dialog is None
                with patch.object(window, "phytools_worker", object()), patch.object(QMessageBox, "warning") as warning:
                    window.open_result_window()
                    assert warning.call_count == 1
                window.current_tree = None
                window.open_result_window()
                restored = assert_view(window, item, expected)
                portable_old = window.trait_result_snapshot_service._portable_value(old_signature, original)
                portable_new = window.trait_result_snapshot_service._portable_value(signature(restored), moved)
                assert portable_old == portable_new, item.metadata
                assert restored.config.trait_column == old_result.config.trait_column
                for path in restored.log_paths:
                    assert Path(path).is_file() and Path(path).resolve().relative_to(moved).parts
                assert window.current_trait_result is None
            for item, _result, _sig in reversed(cases):
                window._activate_project_object(item.object_id)
                assert_view(window, item, expected)
            stats_item = cases[1][0]
            package = service.package_analysis_run(window.current_project, stats_item.generated_by_run_id, temp / "trait_run.zip")
            assert Path(package["path"]).is_file()
            source = service.resolve_object_path(window.current_project, stats_item)
            payload = source.read_bytes()
            try:
                source.write_bytes(b"invalid trait snapshot\n")
                window._activate_project_object(stats_item.object_id)
                assert len(MESSAGES) == 1
                MESSAGES.clear()
                assert window._active_reconstruction_result() is None
                assert window.current_result_window is None and window.current_trait_statistics_dialog is None
            finally:
                source.write_bytes(payload)
            window._activate_project_object(stats_item.object_id)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                window._delete_project_run(stats_item.generated_by_run_id)
            wait_for_window(app, window)
            assert window.current_project.object_by_id(stats_item.object_id) is None
            assert window._active_reconstruction_result() is None
            assert window.current_trait_statistics_dialog is None
            window._set_current_project(service.create(temp / "empty project"), restore=False)
            assert window._project_reconstruction_result_cache == {}
        finally:
            wait_for_window(app, window)
            window.close()
        legacy = MainWindow()
        try:
            legacy._load_tree_from_path(str(DATA / "Psychotria.tree"))
            legacy._load_matrix_from_path(str(matrix_path))
            for _item, result, _sig in cases:
                legacy._apply_trait_result(deepcopy(result))
                assert legacy.current_trait_result is not None
                if legacy._is_trait_statistics_result(result):
                    assert legacy.current_trait_statistics_dialog.isVisible()
                else:
                    assert legacy.current_result_window.isVisible()
        finally:
            legacy.close()
        app.processEvents()
        assert not MESSAGES, MESSAGES
    print("Trait project checks passed: real GUI workers for BayesTraits nodes/statistics/continuous, "
          "phytools, ape, S-phytools and S-ape; source columns, portable snapshots, "
          "lazy/cached views, failure records, deletion, packaging and projectless compatibility. "
          "Short MCMC runs check workflow, not convergence.")


if __name__ == "__main__":
    def record_message(_parent, title, message, *args, **kwargs):
        MESSAGES.append((title, message))
        return QMessageBox.Ok

    with patch.object(QMessageBox, "critical", side_effect=record_message), patch.object(
        QMessageBox, "warning", side_effect=record_message,
    ):
        main()
