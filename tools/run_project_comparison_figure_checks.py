"""Real small-data GUI-worker checks for model comparisons and saved tree figures."""
import csv
import json
import os
import shutil
import sys
import time
import zipfile
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QComboBox, QPushButton, QMessageBox
from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtCore import QEvent, Qt
from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
from domain.models.sbgb_config import SBGBConfig
from domain.models.phytools_config import PhytoolsConfig
from gui.main_window import MainWindow
from run_project_family_state_checks import check_bsm_entry, node_summary
from run_project_trait_checks import launch as launch_trait

DATA = ROOT / "data" / "benchmarks" / "psychotria"
EVIDENCE = ROOT / "runs" / "project_comparison_figure_latest"


def settle(app):
    for _ in range(5):
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.01)


def wait(app, window):
    deadline = time.monotonic() + 240
    while window._project_reconstruction_running():
        assert time.monotonic() < deadline, "GUI worker did not finish"
        app.processEvents()
        time.sleep(0.01)
    settle(app)


def launch_comparison(app, window, config):
    before = len(window.current_project.runs)
    with patch.object(window, "_open_biogeobears_model_test_config_dialog", return_value=deepcopy(config)):
        window.project_explorer.analysis_combo.setCurrentText("BioGeoBEARS Model Test")
        assert window.project_explorer.run_analysis_button.isEnabled()
        window.project_explorer.run_analysis_button.click()
    assert len(window.current_project.runs) == before + 1
    run = window.current_project.runs[-1]
    assert run.status == "running"
    assert not window.project_explorer.run_analysis_button.isEnabled()
    with patch.object(QMessageBox, "warning") as warning:
        window._activate_project_object(run.input_object_ids[0])
        assert warning.called
    wait(app, window)
    assert window.project_explorer.run_analysis_button.isEnabled()
    assert window.run_bgb_model_test_action.isEnabled()
    assert not window._pending_model_comparison_project_run_id
    assert window.current_biogeobears_model_test_result is None
    project, service = window.current_project, window.project_service
    items = [project.object_by_id(identity) for identity in run.output_object_ids]
    report = next(item for item in items if item.object_type == "model_comparison")
    result = window.model_comparison_snapshot_service.read(service.resolve_object_path(project, report), project.root_path)
    run_dir = service.resolve_relative_path(project, run.run_directory)
    assert Path(result.run_directory) == run_dir
    assert Path(result.generated_config_path).is_file()
    assert all(Path(path).is_file() for path in result.log_paths)
    assert len(items) == result.effective_model_count + 1
    assert result.model_results == {}
    for row in result.rows:
        assert Path(row.workdir).relative_to(run_dir).parts[0] == "models"
        if row.success:
            item = project.object_by_id(result.model_result_object_ids[row.model_name])
            assert service.resolve_object_path(project, item) == Path(row.output_json_path)
    return report, result


def assert_figure(app, window, payload):
    settle(app)
    view = window.current_result_window
    actual = view.figure_payload()
    for key in ("source_result_object_id", "result_type", "controls", "palettes", "figure_groups", "selected_clade_key"):
        assert actual[key] == payload[key], (key, actual[key], payload[key])
    if payload["viewport"] is not None:
        assert all(abs(a - b) < 1e-8 for a, b in zip(actual["viewport"]["transform"], payload["viewport"]["transform"]))
        assert all(abs(a - b) < 0.025 for a, b in zip(actual["viewport"]["center"], payload["viewport"]["center"])), (actual["viewport"], payload["viewport"])
    assert view.save_to_project_action.isEnabled()
    assert view.current_result is window._active_reconstruction_result()


def save_figure(app, window, source, filename):
    settle(app)
    view = window.current_result_window
    source_path = window.project_service.resolve_object_path(window.current_project, source)
    original_bytes = source_path.read_bytes()
    before = len(window.current_project.objects)
    payload = view.figure_payload()
    view.save_to_project_action.trigger()
    assert len(window.current_project.objects) == before + 1
    item = window.current_project.objects[-1]
    assert item.object_type == "tree_figure"
    run = window.current_project.run_by_id(item.generated_by_run_id)
    assert run.status == "completed" and run.input_object_ids == [source.object_id]
    assert source_path.read_bytes() == original_bytes
    assert json.loads(window.project_service.resolve_object_path(window.current_project, item).read_text(encoding="utf-8")) == payload
    view.grab().save(str(EVIDENCE / filename))
    # Explicit refresh must not reset the display controls or a queued viewport restore.
    window._refresh_result_window_if_open()
    assert_figure(app, window, payload)
    view.close()
    window.open_result_window()
    assert_figure(app, window, payload)
    return item, payload


def customize(app, view, circular, color):
    if view.circular_tree_action.isChecked() != circular:
        view.circular_tree_action.trigger()
    view.show_branch_length_action.trigger()
    view.show_branch_support_action.trigger()
    view.show_leaf_name_action.trigger()
    view.tree_detail_combo.setCurrentIndex(view.tree_detail_combo.findData("detailed"))
    if view._is_range_color_result():
        view.range_color_combo.setCurrentIndex(view.range_color_combo.findData("biogeobears"))
        view._on_state_color_changed(view.current_result.area_order[0], color)
    elif not view._is_continuous_result():
        view._on_state_color_changed(view.current_result.state_order[0], color)
    else:
        view.continuous_display_combo.setCurrentIndex(view.continuous_display_combo.findData("analysis"))
        view.continuous_color_combo.setCurrentIndex(view.continuous_color_combo.findData("original"))
        key = next(iter(view.current_result.node_results))
        view._set_figure_groups([{"name": "Test group", "short_label": "G", "clade_key": key,
                                 "taxa": key.split("|"), "color": color}])
    view._set_selected_clade(next(iter(view.current_result.node_results)), toggle=False)
    settle(app)
    view.tree_panel.fit_to_view()
    view.tree_panel.zoom_in()
    view.tree_panel.zoom_in()
    settle(app)


def main():
    app = QApplication.instance() or QApplication([])
    # Offscreen Qt does not enumerate the Windows system font directory.
    for font in ("arial.ttf", "msyh.ttc"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    app.setFont(QFont("Arial", 9))
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    messages, figures = [], []
    started = time.monotonic()
    with TemporaryDirectory(prefix="comparison_figures_", dir=str(ROOT / "runs")) as directory:
        temp = Path(directory).resolve()
        original, moved = temp / "original project", temp / "moved project"
        with (DATA / "distribution.csv").open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        expected = {row["Name"]: row["State"] for row in rows}
        matrix_path, traits_path = temp / "ranges.csv", temp / "traits.csv"
        for path, continuous in ((matrix_path, False), (traits_path, True)):
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Name", "State", "Alternate"] + (["Value"] if continuous else []))
                for i, row in enumerate(rows):
                    alternate = row["State"].translate(str.maketrans("ABCD", "BCDA"))
                    writer.writerow([row["Name"], row["State"], alternate] + ([2 + i * i / 21.0] if continuous else []))
        window = MainWindow()
        try:
            service = window.project_service
            window._set_current_project(service.create(original), restore=False)
            tree = window._import_and_load_tree(str(DATA / "Psychotria.tree"))
            matrix = window._import_and_load_matrix(str(matrix_path))
            range_view = window._current_range_matrix_view_silent()
            config = SBGBConfig.default_for_areas(range_view.state_columns, range_view.range_taxon_ranges)
            config.test_j_models = True
            config.root_age = window._estimate_root_age_for_config()
            with patch.object(QMessageBox, "critical", side_effect=lambda *args: messages.append(str(args[2]))), patch.object(
                QMessageBox, "warning", side_effect=lambda *args: messages.append(str(args[2])),
            ), patch.object(QMessageBox, "information"):
                report, comparison = launch_comparison(app, window, config)
                assert not messages, messages
                assert comparison.effective_model_count == 6 and comparison.failed_model_count == 0
                run = window.current_project.run_by_id(report.generated_by_run_id)
                assert run.status == "completed" and run.input_object_ids == [tree.object_id, matrix.object_id]
                assert window._model_comparison_dialog is None and window.current_result_window is None
                assert abs(sum(row.weight for row in comparison.rows) - 1.0) < 1e-9
                for row in comparison.rows:
                    assert abs(row.aic - (2 * row.num_params - 2 * row.log_likelihood)) < 1e-8
                baseline_rows = [asdict(row) for row in comparison.rows]
                baseline_lrt = [asdict(row) for row in comparison.lrt_entries]
                with patch.object(window.biogeobears_service.output_parser, "parse", side_effect=AssertionError("Table view eagerly parsed trees")):
                    window._activate_project_object(report.object_id)
                assert not messages, messages
                dialog = window._model_comparison_dialog
                assert dialog.isVisible() and dialog.project_object_id == report.object_id
                dialog.grab().save(str(EVIDENCE / "model_comparison.png"))
                source = window.current_project.object_by_id(comparison.model_result_object_ids["DECJ"])
                window.project_explorer.select_run(run.run_id)
                assert window.workspace.result_combo.count() == 7
                window.workspace.result_combo.setCurrentIndex(window.workspace.result_combo.findData(source.object_id))
                assert window.project_explorer.downstream_button.text() == "Generate BSM"
                assert window.project_explorer.result_for_run(run.run_id).object_id == source.object_id
                window.project_explorer.select_object(report.object_id)
                assert window.workspace.result_combo.currentData() == report.object_id
                window.project_explorer.select_object(source.object_id)
                assert window.workspace.result_combo.currentData() == source.object_id
                combo = dialog.findChild(QComboBox, "comparisonModel")
                combo.setCurrentIndex(combo.findData(source.object_id))
                dialog.findChild(QPushButton, "viewComparisonTree").click()
                settle(app)
                assert not messages, messages
                assert window._active_reconstruction_result().config.model_name == "DECJ"
                scientific_nodes = node_summary(window._active_reconstruction_result())
                customize(app, window.current_result_window, True, "#a13547")
                figures.append(save_figure(app, window, source, "range_tree_figure.png"))
                view = window.current_result_window
                view.range_color_combo.setCurrentIndex(view.range_color_combo.findData("composition"))
                view.circular_tree_action.trigger()
                settle(app)
                view.tree_panel.fit_to_view()
                figures.append(save_figure(app, window, source, "range_tree_variant.png"))
                for figure, _payload in figures:
                    assert figure.metadata.get("preview_path")
                    window.project_explorer.select_object(figure.object_id)
                    assert window.workspace.stack.currentWidget() is window.workspace.figure_preview
                    selected = window.project_explorer.tree.currentItem()
                    assert selected.parent().data(0, Qt.UserRole + 1) == run.run_id
                assert node_summary(view.current_result) == scientific_nodes
                print("PASS real six-model comparison, candidate tree and two independent saved layouts", flush=True)

                bsm = check_bsm_entry(window, source, expected)
                assert bsm.metadata["source_reconstruction_object_id"] == source.object_id
                print("PASS selected DEC+J candidate -> real 2-map BSM, recorded input column/config", flush=True)
                window._model_comparison_dialog.close()
                traits = window._import_and_load_matrix(str(traits_path), object_type="trait_dataset")
                for method, trait_config in (
                    ("phytools", PhytoolsConfig(window.current_matrix.state_columns, trait_column="Value", method="FASTANC_CI", continuous_transform="log10")),
                    ("ape", PhytoolsConfig(window.current_matrix.state_columns, trait_column="Alternate", method="ACE_ER")),
                ):
                    item, result = launch_trait(app, window, method, trait_config)
                    window.open_result_window()
                    customize(app, window.current_result_window, method == "ape", "#176f65")
                    figures.append(save_figure(app, window, item, method + "_tree_figure.png"))
                print("PASS real continuous/discrete trait trees, palettes, scale, groups and refresh", flush=True)

                window._set_current_project(service.open(original), restore=True)
                window.close()
                settle(app)
                shutil.move(str(original), str(moved))
                window = MainWindow()
                service = window.project_service
                window._set_current_project(service.open(moved), restore=True)
                with patch.object(window.biogeobears_service, "analyze", side_effect=AssertionError("Restore reran BGB")), patch.object(
                    window.phytools_service, "analyze", side_effect=AssertionError("Restore reran traits"),
                ):
                    window._activate_project_object(report.object_id)
                    restored = window._model_comparison_dialog.result
                    expected_rows = deepcopy(baseline_rows)
                    for row in expected_rows:
                        for key in ("workdir", "output_json_path"):
                            row[key] = str(moved / Path(row[key]).relative_to(original))
                    assert [asdict(row) for row in restored.rows] == expected_rows
                    assert [asdict(row) for row in restored.lrt_entries] == baseline_lrt
                    for figure, payload in figures:
                        window._activate_project_object(figure.object_id)
                        assert not messages, messages
                        assert_figure(app, window, payload)
                        window._refresh_result_window_if_open()
                        assert_figure(app, window, payload)
                    window._activate_project_object(figures[0][0].object_id)
                    assert_figure(app, window, figures[0][1])
                    assert node_summary(window._active_reconstruction_result()) == scientific_nodes
                    assert window._build_leaf_state_payload_from_matrix()[0] == expected
                for extension in ("png", "svg", "pdf"):
                    path = EVIDENCE / ("restored_tree." + extension)
                    assert QApplication.instance() is app
                    getattr(window.current_result_window.renderer, "export_tree_" + extension)(str(path))
                    assert QApplication.instance() is app, "ETE created a second QApplication during export"
                    assert path.stat().st_size > 100
                print("PASS moved-project restore without engines; figures, comparison/LRT and PNG/SVG/PDF", flush=True)

                package = temp / "tree_figure.zip"
                service.package_analysis_run(window.current_project, figures[0][0].generated_by_run_id, package)
                with zipfile.ZipFile(str(package)) as archive:
                    names = archive.namelist()
                    assert any(name.endswith(".tree-figure.json") for name in names)
                    assert any(name.endswith("model_comparison.json") for name in names)
                    assert any(name.endswith(".tree") for name in names)
                try:
                    service.delete_analysis_run(window.current_project, report.generated_by_run_id)
                    raise AssertionError("Comparison deleted despite dependent figures/BSM")
                except ValueError as exc:
                    assert "depend" in str(exc).lower() or "downstream" in str(exc).lower(), str(exc)
                service.delete_analysis_run(window.current_project, figures[1][0].generated_by_run_id)
                assert window.current_project.object_by_id(source.object_id) is not None
                assert window.current_project.object_by_id(figures[0][0].object_id) is not None
                print("PASS figure ZIP includes upstream results; deleting a figure preserves its analysis", flush=True)

                # Parser faults exercise partial/all-failed comparisons without changing engine calculations.
                window._activate_project_object(matrix.object_id)
                window._on_matrix_trait_column_selected("State")
                config.test_j_models = False
                parse = BioGeoBEARSAnalysisService.parse_run_files
                def partial(service_instance, *, tree, run_files):
                    if "divalike" in str(run_files.workdir).lower():
                        raise ValueError("Injected candidate parse failure")
                    return parse(service_instance, tree=tree, run_files=run_files)
                with patch.object(BioGeoBEARSAnalysisService, "parse_run_files", partial):
                    old_comparison_dialog = window._model_comparison_dialog
                    old_comparison = old_comparison_dialog.result
                    partial_item, partial_result = launch_comparison(app, window, config)
                assert window._model_comparison_dialog is old_comparison_dialog
                assert old_comparison_dialog.result is old_comparison
                assert old_comparison_dialog.isVisible()
                assert partial_result.effective_model_count == 2 and partial_result.failed_model_count == 1
                assert partial_item.generated_by_run_id != report.generated_by_run_id
                assert window.current_project.run_by_id(partial_item.generated_by_run_id).status == "completed"
                with patch.object(BioGeoBEARSAnalysisService, "parse_run_files", side_effect=ValueError("Injected all-model failure")):
                    failed_item, failed_result = launch_comparison(app, window, config)
                assert failed_result.effective_model_count == 0 and failed_result.failed_model_count == 3
                assert not failed_result.model_result_object_ids
                assert window.current_project.run_by_id(failed_item.generated_by_run_id).status == "failed"
                window._activate_project_object(failed_item.object_id)
                assert window._model_comparison_dialog.result.failed_model_count == 3
                assert not messages, messages
                print("PASS repeated comparisons: separate directories; partial failure and all-failed report", flush=True)

                figure = window.current_project.object_by_id(figures[0][0].object_id)
                figure_path = service.resolve_object_path(window.current_project, figure)
                damaged = deepcopy(figures[0][1])
                damaged["version"] = 999
                figure_path.write_text(json.dumps(damaged), encoding="utf-8")
                figure.sha256 = service.sha256(figure_path)
                window._activate_project_object(figure.object_id)
                assert messages and "version" in messages[-1].lower(), messages
                messages.clear()
                assert window.current_result_window is None
                assert not window.current_project.active_object_ids.get("reconstruction_result")
                print("PASS invalid saved figure fails visibly and closes the previous result", flush=True)
            EVIDENCE.joinpath("summary.json").write_text(json.dumps({
                "status": "passed", "taxa": len(rows), "models": 6, "real_bsm_maps": 2,
                "trait_methods": ["FASTANC_CI", "ACE_ER"], "saved_figures": len(figures),
                "seconds": round(time.monotonic() - started, 2),
            }, indent=2) + "\n", encoding="utf-8")
        finally:
            wait(app, window)
            if window.current_result_window is not None:
                window.current_result_window.close()
            if window._model_comparison_dialog is not None:
                window._model_comparison_dialog.close()
            window.close()
            settle(app)
    print("Project comparison and tree-figure checks passed.", flush=True)


if __name__ == "__main__":
    main()
