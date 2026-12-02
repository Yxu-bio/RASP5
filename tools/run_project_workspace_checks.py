import csv
import json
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
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QObject, Qt
from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtWidgets import QApplication, QDialog, QLabel, QMessageBox
from domain.models.sdec_config import SDECConfig
from gui.dialogs.dec_config_dialog import DECConfigDialog
from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
from gui.main_window import MainWindow

DATA = ROOT / "data/benchmarks/psychotria"
ARTIFACTS = ROOT / "runs/project_workspace_latest"


def settle(app, duration=0.1):
    end = time.monotonic() + duration
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def wait_analysis(app, window):
    end = time.monotonic() + 90
    while window._project_reconstruction_running() and time.monotonic() < end:
        settle(app)
    assert not window._project_reconstruction_running(), "Analysis did not finish"


def screenshot(app, widget, name):
    settle(app)
    assert widget.grab().save(str(ARTIFACTS / name))


def main():
    app = QApplication.instance() or QApplication([])
    for font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf", "msyh.ttc"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font)
    app.setFont(QFont("Segoe UI", 10))
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    summary = {}
    with TemporaryDirectory(prefix="workspace_check_", dir=str(ARTIFACTS)) as temp_dir:
        temp = Path(temp_dir)
        window = MainWindow()
        window.resize(1280, 850)
        window.show()
        service = window.project_service
        project = service.create(temp / "project", name="Project Workspace Test")
        window._set_current_project(project, restore=False)
        tree = window._import_and_load_tree(str(DATA / "Psychotria.tree"))
        matrix = window._import_and_load_matrix(str(DATA / "distribution.csv"))
        alternate_path = temp / "alternate.csv"
        with (DATA / "distribution.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        with alternate_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Name", "First", "Second"])
            for row in rows:
                writer.writerow([row["Name"], row["State"], row["State"].translate(str.maketrans("ABCD", "BCDA"))])
        alternate = window._import_and_load_matrix(str(alternate_path))
        active = deepcopy(project.active_object_ids)
        current_matrix = window.current_matrix
        window.project_explorer.select_object(matrix.object_id)
        settle(app)
        table = window.workspace.stack.currentWidget()
        assert table.rowCount() == len(rows)
        assert window.current_matrix is current_matrix
        assert project.active_object_ids == active
        table._select_trait_column_index(2)
        assert project.active_object_ids == active
        saved_config = SDECConfig.default_for_areas(["A", "B", "C", "D"])
        window.current_dec_config = saved_config
        window.project_explorer.open_button.click()
        window.project_explorer._on_item_activated(window.project_explorer.tree.currentItem(), 0)
        assert window.current_matrix is current_matrix and project.active_object_ids == active
        assert window.current_dec_config is saved_config
        window.project_explorer.select_object(tree.object_id)
        settle(app, 0.3)
        assert tree.object_id in window.workspace._tree_pages
        assert window.current_matrix is current_matrix and project.active_object_ids == active
        window.project_explorer.open_button.click()
        assert window.current_dec_config is saved_config
        assert project.active_object_ids == active
        assert window.workspace._tree_windows[tree.object_id].isVisible()
        window.workspace.close_tree_windows()
        screenshot(app, window, "tree_page.png")
        window.project_explorer.select_object(matrix.object_id)

        checked = []

        def choose_inputs(dialog):
            dialog.tree_combo.setCurrentIndex(dialog.tree_combo.findData(tree.object_id))
            dialog.matrix_combo.setCurrentIndex(dialog.matrix_combo.findData(matrix.object_id))
            dialog.show()
            screenshot(app, dialog, "analysis_inputs.png")
            dialog.accept()
            assert dialog.pages.currentIndex() == 1, dialog.error_label.text()
            assert tree.name in dialog.input_summary.text() and matrix.name in dialog.input_summary.text()
            assert "Columns: State" in dialog.input_summary.text()
            window.project_explorer.select_object(alternate.object_id)
            alternate_table = window.workspace.stack.currentWidget()
            alternate_table._select_trait_column_index(3)
            assert window._analysis_input_draft is None
            assert window.current_matrix is current_matrix
            dialog.dec_editor._config.mode = "evaluate"
            dialog.dec_editor._config.use_fixed_rates = True
            dialog.dec_editor._config.dispersion = 0.025
            dialog.dec_editor._config.extinction = 0.01
            dialog.accept()
            assert dialog.result() == QDialog.Accepted, dialog.error_label.text()
            checked.append(deepcopy(dialog.selection()))
            return QDialog.Accepted

        with patch.object(ProjectAnalysisDialog, "exec_", choose_inputs), \
             patch.object(window, "_open_dec_config_dialog", side_effect=AssertionError("Unexpected second DEC dialog")), \
             patch.object(QMessageBox, "critical") as critical, \
             patch.object(QMessageBox, "warning") as warning:
            window.run_dec_action.trigger()
            assert window.dec_worker is not None, (critical.call_args_list, warning.call_args_list)
            run_id = window._pending_dec_project_run_id
            window.append_run_log("FIRST_RUN_ONLY")
            assert window.workspace.identity == ("run", run_id)
            window.project_explorer.select_object(alternate.object_id)
            assert window.workspace.identity == ("object", alternate.object_id)
            assert window.workspace.selected_column(alternate.object_id) == "Second"
            wait_analysis(app, window)
            assert not critical.called, critical.call_args_list
            assert not warning.called, warning.call_args_list
        run = project.run_by_id(run_id)
        assert run.status == "completed"
        assert run.input_object_ids == [tree.object_id, matrix.object_id]
        assert run.requested_config["input_profile"]["source_columns"] == ["State"]
        assert "Matched: 19" in run.requested_config["input_profile"]["taxon_matching_summary"]
        assert window.workspace.identity == ("object", alternate.object_id)
        assert window.current_result_window is None
        first_log = Path(project.root_path) / run.run_directory / "rasp.log"
        assert "FIRST_RUN_ONLY" in first_log.read_text(encoding="utf-8")
        assert "Load States Successfully" not in first_log.read_text(encoding="utf-8")
        screenshot(app, window, "matrix_after_analysis.png")

        window.project_explorer.select_run(run_id)
        settle(app)
        tabs = window.workspace.run_tabs
        assert [tabs.tabText(i) for i in range(tabs.count())] == ["Results", "Inputs and Parameters", "Run Record"]
        assert window.workspace.result_combo.count() >= 1
        assert window.project_explorer.open_button.text() == "View Tree"
        roots = [window.project_explorer.tree.topLevelItem(i).text(0) for i in range(window.project_explorer.tree.topLevelItemCount())]
        assert roots == ["Data", "Analyses"]
        assert len([i for i in window.project_explorer._walk_items() if i.data(0, Qt.UserRole) == "run"]) == 1
        screenshot(app, window, "analysis_results.png")
        window.workspace.run_tabs.setCurrentIndex(1)
        screenshot(app, window, "analysis_parameters.png")
        window.workspace.run_tabs.setCurrentIndex(2)
        assert "FIRST_RUN_ONLY" in window.workspace.log_text.toPlainText()
        screenshot(app, window, "analysis_log.png")
        original_config = deepcopy(run.requested_config)
        window._reuse_analysis_parameters(run)
        assert window.current_dec_config.dispersion == 0.025
        assert window.current_dec_config.mode == "evaluate"
        assert run.requested_config == original_config
        for worker_name, action in (("sdiva_worker", window.run_sdiva_action),
                                    ("sdec_worker", window.run_sdec_action),
                                    ("sbgb_worker", window.run_sbgb_action)):
            setattr(window, worker_name, QObject())
            window._refresh_project_explorer()
            assert window.project_explorer._busy
            window._finish_analysis_worker(worker_name, action)
            assert not window.project_explorer._busy
            assert window.project_explorer.new_analysis_button.isEnabled()

        # A second worker's failure must retain its own analysis, without stealing the matrix page.
        config = SDECConfig.default_for_areas(["A", "B", "C", "D"])
        second_id = window._begin_project_dec_run(config)
        window._logging_run_id = second_id
        window.append_run_log("SECOND_RUN_ONLY")
        window.project_explorer.select_object(alternate.object_id)
        window._fail_pending_project_dec_run("Intentional test failure")
        window._finish_analysis_worker("dec_worker", window.run_dec_action)
        assert window.workspace.identity == ("object", alternate.object_id)
        window.project_explorer.select_run(second_id)
        assert window.workspace.run_tabs.currentIndex() == 2
        assert "SECOND_RUN_ONLY" in window.workspace.log_text.toPlainText()
        assert "FIRST_RUN_ONLY" not in window.workspace.log_text.toPlainText()
        assert "Intentional test failure" in window.workspace.log_text.toPlainText()

        # Tree-set and trait inputs use the same explicit draft, with no global mutations.
        tree_set_path = temp / "tree_set.trees"
        tree_set_path.write_text((DATA / "Psychotria.tree").read_text() * 2, encoding="utf-8")
        tree_set = service.import_data_object(project, tree_set_path, "tree_set")
        trait = service.import_data_object(project, alternate_path, "trait_dataset")
        defaults = {"tree": tree.object_id, "tree_set": tree_set.object_id,
                    "range_matrix": matrix.object_id, "trait_dataset": trait.object_id}
        for method in ("S-DIVA", "S-DEC", "S-BioGeoBEARS", "S-phytools", "S-ape", "BayesTraits"):
            dialog = ProjectAnalysisInputsDialog(window, method=method, defaults=defaults)
            draft = dialog.check_matching()
            assert draft is not None, dialog.error_label.text()
            assert bool(draft.get("tree_set")) == method.startswith("S-")
            dialog.close()
            dialog.deleteLater()

        # Binary area subsets survive the legacy matrix conversion and recorded-result restoration.
        binary_path = temp / "binary.csv"
        with binary_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["Name", "A", "B", "C"])
            for row in rows:
                writer.writerow([row["Name"], 1, 0, 1])
        binary = service.import_data_object(project, binary_path, "range_matrix")
        dialog = ProjectAnalysisInputsDialog(window, method="DEC", defaults={"tree": tree.object_id, "range_matrix": binary.object_id})
        dialog.area_list.item(2).setCheckState(Qt.Unchecked)
        dialog.accept()
        old_binary_run = deepcopy(run)
        old_binary_run.input_object_ids = [tree.object_id, binary.object_id]
        old_binary_run.requested_config["input_profile"] = {"mode": "binary", "source_columns": ["A", "B", "C"], "area_names": ["A", "B", "C"]}
        assert not window._can_reuse_analysis_parameters(old_binary_run, dialog.selection())
        window._apply_analysis_input_draft(dialog.selection())
        assert window._current_range_matrix_view_silent().state_columns == ["A", "B"]
        assert window._project_requested_range_config({})["input_profile"]["source_columns"] == ["A", "B"]
        assert window._range_matrix_view_for_input_profile({"mode": "binary", "source_columns": ["A", "B"]}).state_columns == ["A", "B"]
        window._analysis_input_draft = None
        dialog.close()

        # Large data inspection is complete, cached, and never applied to the analysis inputs.
        dore = ROOT / "data/benchmarks/dore_ponerinae"
        large_matrix = service.import_data_object(project, dore / "taxa_bioregions_7areas_matrix.csv", "range_matrix")
        large_tree = service.import_data_object(project, dore / "final_inputs/Ponerinae_phylogeny_MCC_1534t.tree", "tree")
        window._refresh_project_explorer()
        active = deepcopy(project.active_object_ids)
        start = time.monotonic()
        window.project_explorer.select_object(large_matrix.object_id)
        settle(app)
        large_table = window.workspace.stack.currentWidget()
        assert large_table.rowCount() == 1534
        summary["1534_matrix_seconds"] = round(time.monotonic() - start, 3)
        large_table.verticalScrollBar().setValue(500)
        window.project_explorer.select_object(large_tree.object_id)
        start = time.monotonic()
        settle(app, 0.3)
        assert large_tree.object_id in window.workspace._tree_pages, window.workspace.details.toPlainText()
        summary["1534_tree_preview_seconds"] = round(time.monotonic() - start, 3)
        screenshot(app, window, "1534_tree_preview.png")
        window.project_explorer.select_object(large_matrix.object_id)
        settle(app)
        assert window.workspace.stack.currentWidget() is large_table
        assert large_table.verticalScrollBar().value() == 500
        assert project.active_object_ids == active
        screenshot(app, window, "1534_matrix.png")

        service.save(project)
        window.close()
        settled_root = temp / "moved_project"
        shutil.move(project.root_path, str(settled_root))
        reopened = MainWindow()
        reopened._set_current_project(service.open(settled_root), restore=True)
        reopened.show()
        reopened.project_explorer.select_run(run_id)
        reopened.workspace.run_tabs.setCurrentIndex(2)
        settle(app)
        assert "FIRST_RUN_ONLY" in reopened.workspace.log_text.toPlainText()
        assert reopened.current_result_window is None
        reopened.close()
        settle(app)
        summary.update(status="passed", real_dec_runs=1, failed_run=second_id, selection_isolated=True,
                       log_isolated=True, project_reopen=True, full_matrix=True, candidate_result_tabs=True)
    (ARTIFACTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
