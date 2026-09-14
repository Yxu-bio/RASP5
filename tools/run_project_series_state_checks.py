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

from PyQt5.QtWidgets import QApplication, QMessageBox

from domain.models.sdiva_config import SDivaConfig
from domain.models.sdec_config import SDECConfig
from domain.models.sbgb_config import SBGBConfig
from gui.main_window import MainWindow
from infrastructure.tree.tree_reader import TreeReader
from visualization.renderers.sdiva_result_renderer import SDivaResultRenderer
from visualization.renderers.sdec_result_renderer import SDECResultRenderer
from visualization.renderers.biogeobears_result_renderer import BioGeoBEARSResultRenderer


DATA_ROOT = ROOT / "data" / "benchmarks" / "psychotria"
RENDERERS = {
    "S-DIVA": SDivaResultRenderer,
    "S-DEC": SDECResultRenderer,
    "S-BioGeoBEARS": BioGeoBEARSResultRenderer,
}


def run_series(window, method):
    matrix = window._current_range_matrix_view_silent()
    trees = window.current_prepared_tree_entries
    assert len(trees) == 2
    if method == "S-DIVA":
        config = SDivaConfig.default_for_areas(matrix.state_columns)
        run_id = window._begin_project_sdiva_run(config)
        result = window.sdiva_service.run(
            tree_entries=trees, matrix=matrix, reference_tree=window.current_tree,
            config=config, run_directory_name=run_id,
        )
        complete = window._on_sdiva_finished
    elif method == "S-DEC":
        config = SDECConfig.default_for_areas(matrix.state_columns)
        config.mode = "evaluate"
        config.use_fixed_rates = True
        config.dispersion = 0.02
        config.extinction = 0.01
        run_id = window._begin_project_sdec_run(config)
        result = window.sdec_service.analyze(
            reference_tree=window.current_tree, matrix=matrix, tree_entries=trees,
            run_name_prefix="%s/per_tree/sdec" % run_id,
            config=config, run_directory_name=run_id,
        )
        complete = window._on_sdec_finished
    else:
        config = SBGBConfig.default_for_areas(matrix.state_columns, matrix.range_taxon_ranges)
        config.test_j_models = False
        config.root_age = window._estimate_root_age_for_config()
        run_id = window._begin_project_sbgb_run(config)
        result = window.sbgb_service.analyze(
            reference_tree=window.current_tree, matrix=matrix, tree_entries=trees,
            config=config, run_name_prefix="%s/per_tree/sbgb" % run_id,
            run_directory_name=run_id,
        )
        complete = window._on_sbgb_finished
    with patch.object(QMessageBox, "critical") as critical:
        complete(result)
        critical.assert_not_called()
    project = window.current_project
    assert project.run_by_id(run_id).status == "completed"
    assert result.effective_tree_count == 2
    item = project.object_by_id(project.active_object_ids["reconstruction_result"])
    assert item.generated_by_run_id == run_id
    assert window._active_reconstruction_result() is result
    assert window.current_sdiva_result is None
    assert window.current_sdec_result is None
    assert window.current_biogeobears_result is None
    return item, result


def node_summary(result):
    return {
        key: (tuple(node.pie_labels), tuple(node.pie_percents),
              node.supporting_tree_count, node.total_tree_count)
        for key, node in result.node_results.items()
    }


def assert_series_view(window, item, expected_leaf_states):
    context = window._get_active_result_context()
    method = item.metadata["method"]
    display_method = item.metadata["model_name"]
    result = context["result"]
    assert context["project_object_id"] == item.object_id
    assert context["method_name"] == display_method
    assert context["renderer_cls"] is RENDERERS[method]
    assert result.node_results and result.effective_tree_count == 2
    view = window.current_result_window
    assert view is not None and view.isVisible()
    assert view.current_result is result
    assert isinstance(view.renderer, RENDERERS[method])
    assert view.windowTitle().endswith(display_method)
    leaf_states, _colors = window._build_leaf_state_payload_from_matrix()
    assert leaf_states == expected_leaf_states
    assert "Active method: %s" % display_method in window._build_project_context_text()
    if method == "S-BioGeoBEARS":
        summary = window._build_project_context_text()
        assert "Current BioGeoBEARS result: available" in summary
        assert "BioGeoBEARS result -> BSM generation: not ready" in summary
    return result


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory(prefix="series_state_", dir=str(ROOT / "runs")) as temp_root:
        temp = Path(temp_root).resolve()
        original_root = temp / "original project"
        moved_root = temp / "moved project"
        tree_text = TreeReader().read_tree(str(DATA_ROOT / "Psychotria.tree"))
        tree_set_path = temp / "two_trees.nex"
        tree_set_path.write_text(
            "#NEXUS\nBegin trees;\nTree first = %s\nTree second = %s\nEnd;\n"
            % (tree_text, tree_text), encoding="utf-8",
        )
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
        replacement_path = temp / "replacement_areas.csv"
        with replacement_path.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(["Name", "C", "D"])
            for index, row in enumerate(rows):
                writer.writerow([row["Name"], int(index % 2 == 0), int(index % 2 == 1)])
        window = MainWindow()
        service = window.project_service
        cases = []
        try:
            window._set_current_project(service.create(original_root), restore=False)
            window._import_and_load_tree(str(DATA_ROOT / "Psychotria.tree"))
            window._import_and_load_matrix(str(matrix_path))
            window._import_and_load_tree_collection(str(tree_set_path))
            window.tree_collection_options.enable_random_sampling = False
            window._recompute_tree_collection_state()
            for method, column in (
                ("S-DIVA", "Alternate"), ("S-DEC", "Primary"),
                ("S-BioGeoBEARS", "Alternate"),
            ):
                window._on_matrix_trait_column_selected(column)
                previous_view = window.current_result_window
                item, result = run_series(window, method)
                assert window.current_result_window is previous_view
                cases.append((item, result, node_summary(result), column))
                window.current_method_name = "ape"
                with patch.object(
                    window.biogeographic_result_snapshot_service, "read",
                    side_effect=AssertionError("Cached result was read from disk"),
                ), patch.object(
                    window, "_build_trait_leaf_state_payload",
                    side_effect=AssertionError("Series view used trait session state"),
                ):
                    window.open_result_window()
                    assert assert_series_view(window, item, expected[column]) is result
                    window.current_result_window.close()
                    window.open_result_window()
                    assert_series_view(window, item, expected[column])
                other_column = "Primary" if column == "Alternate" else "Alternate"
                window._on_matrix_trait_column_selected(other_column)
                window.open_result_window()
                assert_series_view(window, item, expected[column])
                assert window.current_selected_trait_column == other_column

                # Both file import and existing-object activation must finish before a view refresh.
                replacement_item = window._import_and_load_matrix(str(replacement_path))
                for activate in (False, True):
                    if activate:
                        window._activate_project_object(item.object_id)
                        with patch.object(QMessageBox, "critical") as critical:
                            window._activate_project_object(replacement_item.object_id)
                            critical.assert_not_called()
                    project = window.current_project
                    assert project.active_object_ids["range_matrix"] == replacement_item.object_id
                    assert Path(window.current_matrix.source_path) == service.resolve_object_path(project, replacement_item)
                    assert window.current_matrix.state_columns == ["C", "D"]
                    assert not project.active_object_ids.get("reconstruction_result")
                    assert window._project_reconstruction_result_cache == {}
                    assert window.current_result_window is None
                window._activate_project_object(item.object_id)
                assert_series_view(window, item, expected[column])

            previous_view = window.current_result_window
            with patch.object(
                window, "_refresh_result_window_if_open", side_effect=RuntimeError("refresh probe"),
            ):
                extra_item, _extra_result = run_series(window, "S-DEC")
            assert window.current_result_window is previous_view
            assert "S-DEC completed" in window.statusBar().currentMessage()
            window.open_result_window()
            window._activate_project_object(replacement_item.object_id)
            replacement_result_item, replacement_result = run_series(window, "S-DEC")
            replacement_run = window.current_project.run_by_id(replacement_result_item.generated_by_run_id)
            assert replacement_item.object_id in replacement_run.input_object_ids
            assert replacement_run.requested_config["input_profile"]["source_columns"] == ["C", "D"]
            assert replacement_result.area_order == ["C", "D"]
            window.close()
            assert original_root.resolve().parent == moved_root.resolve().parent == temp
            shutil.move(str(original_root), str(moved_root))

            for item, _result, summary, column in cases:
                project = service.open(moved_root)
                service.set_active_object(project, "reconstruction_result", item.object_id)
                window._set_current_project(project, restore=True)
                assert window.current_result_window is None
                assert window._get_active_result_context()["result"] is None
                before_column = window.current_selected_trait_column
                with patch.object(window, "sdec_worker", object()), patch.object(
                    QMessageBox, "warning",
                ) as warning:
                    window.open_result_window()
                    assert warning.call_count == 1
                assert window.current_selected_trait_column == before_column
                assert project.active_object_ids["reconstruction_result"] == item.object_id
                assert window._project_reconstruction_result_cache == {}
                window.current_tree = None
                with patch.object(
                    window.biogeographic_result_snapshot_service, "read",
                    wraps=window.biogeographic_result_snapshot_service.read,
                ) as read, patch.object(QMessageBox, "warning") as warning:
                    window.open_result_window()
                    warning.assert_not_called()
                    assert read.call_count == 1
                restored = assert_series_view(window, item, expected[column])
                assert node_summary(restored) == summary
                assert Path(restored.run_directory).resolve().relative_to(moved_root).parts
                assert window.current_tree_collection is not None
                assert window.current_selected_trait_column == column

            for item, _result, summary, column in reversed(cases):
                window._activate_project_object(item.object_id)
                assert node_summary(assert_series_view(window, item, expected[column])) == summary

            item = cases[0][0]
            result_path = service.resolve_object_path(window.current_project, item)
            original_bytes = result_path.read_bytes()
            try:
                result_path.write_bytes(b"invalid snapshot\n")
                with patch.object(QMessageBox, "critical") as critical:
                    window._activate_project_object(item.object_id)
                    assert critical.call_count == 1
                assert not window.current_project.active_object_ids.get("reconstruction_result")
                assert window.current_result_window is None
                window.current_sdiva_result = cases[0][1]
                assert window._active_reconstruction_result() is None
                window.current_sdiva_result = None
            finally:
                result_path.write_bytes(original_bytes)

            window._activate_project_object(extra_item.object_id)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                window._delete_project_run(extra_item.generated_by_run_id)
            deadline = time.monotonic() + 15
            while window.project_run_delete_worker is not None:
                assert time.monotonic() < deadline, "Run deletion did not finish"
                app.processEvents()
                time.sleep(0.01)
            assert window.current_project.object_by_id(extra_item.object_id) is None
            assert window._active_reconstruction_result() is None
            assert window._project_reconstruction_result_cache == {}
            assert window.current_result_window is None
            window._set_current_project(service.create(temp / "empty project"), restore=False)
            assert window.current_sdiva_result is None and window.current_sdec_result is None
            assert window.current_biogeobears_result is None
        finally:
            window.close()

        legacy = MainWindow()
        try:
            legacy._load_tree_from_path(str(DATA_ROOT / "Psychotria.tree"))
            legacy._load_matrix_from_path(str(matrix_path), preferred_column="Alternate")
            apply_methods = {
                "S-DIVA": legacy._apply_sdiva_result,
                "S-DEC": legacy._apply_sdec_result,
                "S-BioGeoBEARS": legacy._apply_biogeobears_result,
            }
            for item, result, _summary, column in cases:
                legacy._on_matrix_trait_column_selected(column)
                apply_methods[item.metadata["method"]](deepcopy(result))
                assert legacy.current_result_window.current_result is legacy._active_reconstruction_result()
                assert legacy.current_method_name == item.metadata["model_name"]
        finally:
            legacy.close()
        app.processEvents()
    print("S-series result-state checks passed: real S-DIVA/S-DEC/S-BioGeoBEARS runs, "
          "cached/lazy views, recorded matrix columns, relocation, switching, "
          "running-input protection, failure/deletion, and projectless compatibility.")


if __name__ == "__main__":
    main()
