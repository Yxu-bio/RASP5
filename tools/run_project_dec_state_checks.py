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
VENDOR_ROOT = ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(VENDOR_ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QMessageBox

from domain.models.sdec_config import SDECConfig
from gui.main_window import MainWindow
from visualization.renderers.dec_result_renderer import DECResultRenderer


DATA_ROOT = ROOT / "data" / "benchmarks" / "psychotria"


def run_dec(window, dispersion, during_run=None):
    matrix = window._current_range_matrix_view_silent()
    config = SDECConfig.default_for_areas(matrix.state_columns)
    config.mode = "evaluate"
    config.use_fixed_rates = True
    config.dispersion = dispersion
    config.extinction = 0.01
    run_id = window._begin_project_dec_run(config)
    if during_run is not None:
        during_run()
    result = window.dec_service.analyze(
        tree=window.current_tree,
        matrix=matrix,
        config=config,
        run_name=run_id,
    )
    window._on_dec_finished(result)
    project = window.current_project
    assert project.run_by_id(run_id).status == "completed"
    item = project.object_by_id(project.active_object_ids["reconstruction_result"])
    assert item.generated_by_run_id == run_id
    assert window.current_dec_result is None
    assert window._active_reconstruction_result() is result
    return item, result


def node_probabilities(result):
    return {
        key: tuple(zip(node.pie_labels, node.pie_percents))
        for key, node in result.node_results.items()
    }


def assert_dec_view(window, object_id):
    context = window._get_active_result_context()
    assert context["project_object_id"] == object_id
    assert context["method_name"] == "DEC"
    assert context["renderer_cls"] is DECResultRenderer
    assert context["result"].node_results
    view = window.current_result_window
    assert view is not None and view.isVisible()
    assert view.current_result is context["result"]
    assert isinstance(view.renderer, DECResultRenderer)
    assert view.windowTitle().endswith("DEC")
    assert "Active method: DEC" in window._build_project_context_text()
    return context["result"]


def check_view_during_run(window, temp):
    matrix_path = temp / "two_range_columns.csv"
    with (DATA_ROOT / "distribution.csv").open(newline="", encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))
    with matrix_path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(["Name", "Primary", "Alternate"])
        for row in rows:
            alternate = row["State"].translate(str.maketrans("ABCD", "BCDA"))
            writer.writerow([row["Name"], row["State"], alternate])
    window._import_and_load_tree(str(DATA_ROOT / "Psychotria.tree"))
    window._import_and_load_matrix(str(matrix_path))
    window._on_matrix_trait_column_selected("Alternate")
    old_item, _old_result = run_dec(window, 0.02)
    project_root = window.current_project.root_path
    window.close()
    window._set_current_project(window.project_service.open(project_root), restore=True)
    assert window._project_reconstruction_result_cache == {}
    window._on_matrix_trait_column_selected("Primary")
    expected_leaf_states = {row["Name"]: row["State"] for row in rows}
    observed = {}

    def open_pending_view():
        assert window._project_reconstruction_running()
        with patch.object(QMessageBox, "warning") as warning:
            window.open_result_window()
        observed["warnings"] = warning.call_args_list
        observed["column"] = window.current_selected_trait_column
        observed["active_id"] = window.current_project.active_object_ids["reconstruction_result"]
        observed["cache"] = dict(window._project_reconstruction_result_cache)
        observed["view"] = window.current_result_window

    new_item, new_result = run_dec(window, 0.1, during_run=open_pending_view)
    assert len(observed["warnings"]) == 1
    assert observed["warnings"][0][0][1] == "Analysis Running"
    assert observed["column"] == "Primary"
    assert observed["active_id"] == old_item.object_id
    assert observed["cache"] == {}
    assert observed["view"] is None
    run = window.current_project.run_by_id(new_item.generated_by_run_id)
    assert run.requested_config["input_profile"]["preferred_column"] == "Primary"
    window.open_result_window()
    assert assert_dec_view(window, new_item.object_id) is new_result
    leaf_states, _colors = window._build_leaf_state_payload_from_matrix()
    assert leaf_states == expected_leaf_states


def main():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory(prefix="dec_state_", dir=str(ROOT / "runs")) as temp_root:
        temp = Path(temp_root).resolve()
        project_root = temp / "original project"
        moved_root = temp / "moved project"
        window = MainWindow()
        service = window.project_service
        project = service.create(project_root, name="DEC state checks")
        window._set_current_project(project, restore=False)
        window._import_and_load_tree(str(DATA_ROOT / "Psychotria.tree"))
        window._import_and_load_matrix(str(DATA_ROOT / "distribution.csv"))
        try:
            with patch.object(QMessageBox, "critical") as critical:
                first_item, first_result = run_dec(window, 0.02)
                critical.assert_not_called()
            first_probabilities = node_probabilities(first_result)
            assert window.current_result_window is None

            # Legacy method selection must not change project result or tip states.
            window.current_method_name = "ape"
            with patch.object(
                window, "_build_trait_leaf_state_payload",
                side_effect=AssertionError("Project DEC used trait session state"),
            ), patch.object(
                window.dec_service.output_parser, "parse",
                side_effect=AssertionError("Cached DEC result was reparsed"),
            ):
                window.open_result_window()
                assert assert_dec_view(window, first_item.object_id) is first_result
                leaf_states, _colors = window._build_leaf_state_payload_from_matrix()
                assert leaf_states
                window.current_result_window.close()
                window.open_result_window()
                assert_dec_view(window, first_item.object_id)

            visible_view = window.current_result_window
            with patch.object(QMessageBox, "critical") as critical:
                second_item, second_result = run_dec(window, 0.2)
                critical.assert_not_called()
            assert window.current_result_window is visible_view
            assert visible_view.current_result is first_result
            window.open_result_window()
            assert assert_dec_view(window, second_item.object_id) is second_result
            assert node_probabilities(second_result) != first_probabilities

            # Completion must not refresh or close an existing view.
            with patch.object(
                window, "_refresh_result_window_if_open",
                side_effect=RuntimeError("render probe"),
            ), patch.object(QMessageBox, "critical") as critical:
                third_item, _third_result = run_dec(window, 0.1)
                critical.assert_not_called()
            assert window.current_result_window is visible_view
            assert visible_view.current_result is second_result
            assert "DEC completed" in window.statusBar().currentMessage()
            window.open_result_window()
            assert_dec_view(window, third_item.object_id)

            for item in (first_item, second_item, first_item):
                with patch.object(QMessageBox, "critical") as critical:
                    window._activate_project_object(item.object_id)
                    critical.assert_not_called()
                restored = assert_dec_view(window, item.object_id)
                if item is first_item:
                    assert node_probabilities(restored) == first_probabilities
                assert window.current_dec_result is None

            # Both DEC artifacts must be verified when opening another result.
            for path in (
                service.resolve_object_path(project, second_item),
                service.resolve_relative_path(
                    project, second_item.metadata["nodes_tree_path"]
                ),
            ):
                original_bytes = path.read_bytes()
                try:
                    path.write_bytes(b"corrupt DEC fixture\n")
                    with patch.object(QMessageBox, "critical") as critical:
                        window._activate_project_object(second_item.object_id)
                        assert critical.call_count == 1
                    assert not project.active_object_ids.get("reconstruction_result")
                    assert window.current_result_window is None
                    window.current_dec_result = first_result
                    assert window._active_reconstruction_result() is None
                    window.current_dec_result = None
                finally:
                    path.write_bytes(original_bytes)
                window._activate_project_object(first_item.object_id)
                assert_dec_view(window, first_item.object_id)

            window._activate_project_object(third_item.object_id)
            window.close()
            assert project_root.resolve().parent == temp
            assert moved_root.resolve().parent == temp
            shutil.move(str(project_root), str(moved_root))
            reopened = service.open(moved_root)
            window._set_current_project(reopened, restore=True)
            assert window._project_reconstruction_result_cache == {}
            assert window.current_result_window is None
            assert window._get_active_result_context()["result"] is None

            # The View action restores input objects too, even with no in-memory tree.
            window.current_tree = None
            with patch.object(
                window.dec_service.output_parser, "parse",
                wraps=window.dec_service.output_parser.parse,
            ) as parse, patch.object(QMessageBox, "warning") as warning:
                window.open_result_window()
                warning.assert_not_called()
                assert parse.call_count == 1
                restored = assert_dec_view(window, third_item.object_id)
            assert window.current_tree is not None
            assert Path(restored.results_json_path).resolve().relative_to(moved_root).parts
            assert Path(restored.nodes_tree_path).is_file()

            window._project_reconstruction_result_cache.clear()
            with patch.object(
                window.dec_service.output_parser, "parse",
                side_effect=ValueError("DEC parse probe"),
            ), patch.object(QMessageBox, "warning") as warning:
                window.open_result_window()
                assert warning.call_count == 1
            assert not reopened.active_object_ids.get("reconstruction_result")
            assert window.current_result_window is None
            window._activate_project_object(third_item.object_id)
            assert_dec_view(window, third_item.object_id)

            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                window._delete_project_run(third_item.generated_by_run_id)
            deadline = time.monotonic() + 15.0
            while window.project_run_delete_worker is not None:
                assert time.monotonic() < deadline, "Project deletion did not finish"
                app.processEvents()
                time.sleep(0.01)
            assert reopened.object_by_id(third_item.object_id) is None
            assert window._project_reconstruction_result_cache == {}
            assert window.current_result_window is None
            assert window._active_reconstruction_result() is None

            next_project = service.create(temp / "next project")
            window._set_current_project(next_project, restore=False)
            assert window._project_reconstruction_result_cache == {}
            assert window.current_dec_result is None
            check_view_during_run(window, temp)
        finally:
            window.close()

        legacy = MainWindow()
        try:
            legacy._load_tree_from_path(str(DATA_ROOT / "Psychotria.tree"))
            legacy._load_matrix_from_path(str(DATA_ROOT / "distribution.csv"))
            legacy_result = deepcopy(first_result)
            legacy._apply_dec_result(legacy_result)
            assert legacy.current_dec_result is legacy_result
            assert legacy.current_method_name == "DEC"
            assert legacy.current_result_window.current_result is legacy_result
            assert legacy._get_active_result_context()["renderer_cls"] is DECResultRenderer
        finally:
            legacy.close()
        app.processEvents()

    print(
        "DEC project state checks passed: real results, cached and lazy views, "
        "result switching, running-input protection, failed loads/refreshes, relocation, deletion, "
        "and projectless compatibility."
    )


if __name__ == "__main__":
    main()
