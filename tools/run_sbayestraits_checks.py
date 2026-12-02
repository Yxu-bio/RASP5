"""Native BayesTraits tree-set parsing and shown Windows GUI regression checks."""
import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--audit-root", default="D:/RASP5_SBayesTraits_20261007")
    parser.add_argument("--parser-only", action="store_true")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        raise ValueError("Use a dedicated D: directory for these checks.")
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["PYTHONPYCACHEPREFIX"] = str(runtime / "pycache")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from tools.run_primate_bayestraits_continuous_test import _read_nexus_trees
    from application.services.bayestraits_analysis_service import BayesTraitsAnalysisService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from application.services.result_schema_adapter import ResultSchemaAdapterFactory
    from domain.models.bayestraits_config import BayesTraitsConfig
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader

    inputs = work / "inputs"
    inputs.mkdir(exist_ok=True)
    for name in ("Primates.tree", "100Trees.trees", "characters.csv"):
        shutil.copy2(str(root / "data/benchmarks/primate/Trees_States" / name), str(inputs / name))
    tree = _read_nexus_trees(inputs / "Primates.tree", limit=1)[0]
    trees = _read_nexus_trees(inputs / "100Trees.trees")
    entries = [SimpleNamespace(parsed_tree=t) for t in trees]
    matrix = CsvMatrixReader().read(str(inputs / "characters.csv"))
    service = BayesTraitsAnalysisService(work_root=work / "parser_runs")
    builder = service.dataset_builder
    records = builder.build_node_records(tree, builder._collect_taxon_ids(matrix, tree.get_leaf_names()))
    report = {"checks": [], "native_runs": [], "fixture_tips": len(tree), "fixture_trees": len(trees)}

    def passed(message):
        report["checks"].append(message)
        (work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("PASS: " + message, flush=True)

    def config(**values):
        cfg = BayesTraitsConfig.default_for_columns(matrix.state_columns,
                node_ids=[r["display_node_id"] for r in records])
        cfg.trait_column = "Sociality"
        cfg.selected_trait_columns = [cfg.trait_column]
        cfg.use_tree_collection = True
        for name, value in values.items():
            setattr(cfg, name, value)
        cfg.validate()
        return cfg

    cfg = config()
    restored = BayesTraitsConfig.from_preset_json_text(cfg.to_preset_json_text(), matrix.state_columns)
    assert restored.use_tree_collection and restored.to_preset_dict() == cfg.to_preset_dict()
    legacy = BayesTraitsConfig.from_preset_json_text('{}', matrix.state_columns, node_ids=cfg.selected_node_ids)
    assert not legacy.use_tree_collection
    for invalid in ([], [SimpleNamespace(parsed_tree=None)]):
        try:
            builder.build(reference_tree=tree, matrix=matrix, tree_entries=invalid, config=cfg,
                          output_dir=work / "rejected", run_name="missing_trees")
        except ValueError as exc:
            assert "prepared tree set" in str(exc)
        else:
            raise AssertionError("No selected trees must not fall back to the reference tree")
    continuous = config(model="CONTINUOUS_RANDOM_WALK", continuous_asr=True)
    assert continuous.use_tree_collection and continuous.analysis_method == "MCMC"
    passed("Explicit tree-set presets; legacy single-tree default; no silent empty-set fallback; continuous ASR configuration accepted")

    output_parser = service.output_parser
    from infrastructure.bayestraits.bayestraits_output_parser import validate_iterations
    off_grid = SimpleNamespace(burnin=1033, sample_frequency=100, iterations=20123)
    validate_iterations(list(range(1100, 20101, 100)), off_grid, "test")
    try:
        validate_iterations(list(range(1101, 20102, 100)), off_grid, "test")
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted a shifted sample schedule")
    try:
        config(analysis_method="MCMC", extra_commands="sAMple 100")
    except ValueError as exc:
        assert "MCMC fields" in str(exc)
    else:
        raise AssertionError("Allowed the command file to overwrite the requested sampling schedule")
    header = ["Tree No", "Node71 P(A)", "Node71 P(B)"]
    rows = [["1", "0.2", "0.8"], ["1", "0.4", "0.6"], ["2", "0.6", "0.4"],
            ["2", "nan", "0.2"], ["2", "inf", "0"], ["2", "0.2", "-"],
            ["2", "-0.1", "1.1"], ["2", "0.2"], ["2", "0.2", "0.2"]]
    valid = output_parser._valid_node_probability_rows(header, rows, "71", ["A", "B"])
    assert len(valid) == 3 and output_parser._logged_tree_count(header, valid, 2) == 2
    probabilities = output_parser._node_probabilities(header=header, rows=rows, node_id="71",
                                                     states=["A", "B"], display_labels={})
    assert abs(probabilities["A"] - 40) < 1e-10 and abs(probabilities["B"] - 60) < 1e-10
    assert output_parser._node_probabilities(header=header, rows=rows[3:], node_id="71",
                                            states=["A", "B"], display_labels={}) == {}
    for bad_header, bad_rows in ((["Iteration"], [["1"]]), (header, [["0", "0.5", "0.5"]]),
                                 (header, [["3", "0.5", "0.5"]]), (header, [["1.5", "0.5", "0.5"]])):
        try:
            output_parser._logged_tree_count(bad_header, bad_rows, 2)
        except ValueError as exc:
            assert "Tree No" in str(exc)
        else:
            raise AssertionError("Invalid native tree index was accepted")
    passed("Complete finite vectors only; distinct tree IDs, not MCMC draw counts; invalid native indices rejected")

    def assert_native_nodes(result, files):
        header, rows = output_parser._read_probability_table(files.output_log_path)
        states = output_parser._states_from_header(header)
        counts = {}
        for record in records:
            key, node_id = record["clade_key"], record["display_node_id"]
            valid = output_parser._valid_node_probability_rows(header, rows, node_id, states)
            node = result.node_results.get(key)
            if not valid:
                assert node is None
                continue
            assert node is not None
            expected = output_parser._logged_tree_count(header, valid, files.tree_count)
            assert node.supporting_tree_count == expected, (node_id, node.supporting_tree_count, expected)
            assert node.total_tree_count == files.tree_count
            assert node.raw_method_payload["sample_count"] == len(valid)
            means = {state: sum(float(row[header.index("Node%s P(%s)" % (node_id, state))])
                                for row in valid) / len(valid) for state in states}
            total = sum(means.values())
            for state, value in means.items():
                label = files.state_display_labels.get(state, state)
                assert abs(node.state_supports[label] - value * 100 / total) < 1e-10
            counts[node_id] = expected
        root_key = "|".join(sorted(tree.get_leaf_names()))
        assert root_key in result.node_results
        standard = ResultSchemaAdapterFactory.create(result).to_standard_result(result)
        assert standard.method_summary.is_tree_set
        assert not standard.method_summary.has_event_model and not standard.method_summary.has_time_model
        assert "BayesTraitsV5.exe" in standard.method_summary.result_semantics_note
        assert "Rscript" not in standard.method_summary.result_semantics_note
        return counts

    audit = Path(args.audit_root)
    for name, count, method in (("multistate_ml_10", 10, "ML"), ("multistate_mcmc_100", 100, "MCMC")):
        source = audit / "defaults/runs" / name / "trait.dat.Log.txt"
        if not source.is_file():
            print("SKIP saved audit replay (not present): " + str(source), flush=True)
            continue
        cfg = config(analysis_method=method)
        files = builder.build(reference_tree=tree, matrix=matrix, tree_entries=entries[:count], config=cfg,
                              output_dir=work / "replayed", run_name=name)
        files.output_log_path = files.workdir / "trait.dat.Log.txt"
        shutil.copy2(str(source), str(files.output_log_path))
        result = output_parser.parse(reference_tree=tree, run_files=files)
        counts = assert_native_nodes(result, files)
        if method == "MCMC":
            assert any("one MCMC chain" in w for w in result.parse_warnings)
        original = files.output_log_path.read_text()
        lines = original.splitlines()
        h = next(i for i, line in enumerate(lines) if line.startswith(("Tree No\t", "Iteration\t")))
        j = h + 1
        first = lines[j].rstrip("\t").split("\t")
        k = next(i for i, col in enumerate(lines[h].split("\t")) if col.startswith("Node"))
        root_id = next(r["display_node_id"] for r in records if len(r["leaf_names"]) == len(tree))
        missing_root = ["--" if col.startswith("Node%s P(" % root_id) else v
                        for col, v in zip(lines[h].split("\t"), first)]
        for bad in (lines[:j] + lines[j+1:], lines[:j] + [lines[j]] + lines[j:],
                    lines[:j] + ["\t".join(missing_root)] + lines[j+1:],
                    lines[:j] + ["\t".join(first[:-1])] + lines[j+1:],
                    lines[:j] + ["\t".join(first[:k] + ["nan"] + first[k+1:])] + lines[j+1:]):
            files.output_log_path.write_text("\n".join(bad))
            try:
                output_parser.parse(reference_tree=tree, run_files=files)
            except ValueError:
                pass
            else:
                raise AssertionError("Damaged native %s result was accepted" % method)
        files.output_log_path.write_text(original)
        if method == "ML":
            assert counts["52"] == 9
        path = work / (name + "_snapshot.json")
        snapshots = TraitResultSnapshotService()
        snapshots.write(result, path, project_root=work)
        loaded = snapshots.read(path, reference_tree=tree, project_root=work)
        assert loaded.config.use_tree_collection
        assert {n.display_node_id: n.supporting_tree_count for n in loaded.node_results.values()} == counts
        passed("Saved native %s replay: probabilities unchanged, root retained, node-specific tree counts and snapshot roundtrip" % name)

    if not args.parser_only:
        run_gui_checks(boot, work, inputs, report, passed, assert_native_nodes)
    report["status"] = "passed"
    (work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Completed: " + str(work), flush=True)


def run_gui_checks(boot, work, inputs, report, passed, assert_native_nodes):
    from PyQt5.QtCore import QTimer, Qt
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QMessageBox
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from application.services.result_table_service import ResultTableService

    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    windows = [window]
    window.resize(1280, 850)
    window.show()
    project = window.project_service.create(work / "\u6811\u96c6\u5408 GUI project", name="S-BayesTraits GUI Test")
    window._set_current_project(project, restore=False)
    dialogs, captures = [], []

    def settle(ms=50):
        QTest.qWait(ms)

    def click(button):
        assert button.isVisible() and button.isEnabled(), button.text()
        QTest.mouseClick(button, Qt.LeftButton)
        settle()

    def screenshot(widget, name):
        settle()
        path = work / (name + ".png")
        assert widget.grab().save(str(path))
        captures.append(str(path))

    def drive(entry, callback):
        failures = []
        def operate():
            d = next((w for w in app.topLevelWidgets()
                      if isinstance(w, ProjectAnalysisDialog) and w.isVisible()), None)
            try:
                assert d is not None
                dialogs.append(d)
                callback(d)
            except BaseException as exc:
                failures.append(exc)
                if d is not None:
                    d.reject()
        QTimer.singleShot(100, operate)
        entry()
        if failures:
            raise failures[0]

    def wait_worker(timeout=90):
        deadline = time.monotonic() + timeout
        while window.bayestraits_worker is not None and time.monotonic() < deadline:
            settle(50)
        if window.bayestraits_worker is not None:
            window._request_analysis_cancel(window.bayestraits_worker)
            while window.bayestraits_worker is not None and time.monotonic() < deadline + 15:
                settle(50)
            raise AssertionError("Native BayesTraits exceeded the check timeout")

    def select_inputs(d, column="Sociality", count=10, discard=False):
        if not project.objects:
            for button, filename in ((d.import_tree_button, "Primates.tree"),
                                     (d.import_matrix_button, "characters.csv"),
                                     (d.import_tree_set_button, "100Trees.trees")):
                with patch("gui.dialogs.project_analysis_inputs_dialog.get_open_file_name",
                           return_value=(str(inputs / filename), "")):
                    click(button)
                assert not d.error_label.text(), d.error_label.text()
        else:
            for combo, kind in ((d.tree_combo, "tree"), (d.matrix_combo, "trait_dataset"),
                                (d.tree_set_combo, "tree_set")):
                item = project.objects_of_type(kind)[0]
                combo.setCurrentIndex(combo.findData(item.object_id))
        d.column_combo.setCurrentIndex(d.column_combo.findData(column))
        if d.method_combo.currentText().startswith("S-"):
            d.pre_burnin.setValue(1 if discard else 0)
            d.post_burnin.setValue(1 if discard else 0)
            d.sample_enabled.setChecked(count != 100)
            d.sample_size.setValue(count)
        screenshot(d, "inputs_" + str(len(project.runs)))
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.pages.currentIndex() == 1, d.error_label.text()
        return d.parameter_editor

    def configure(d, method="ML", count=10, continuous=False, long=False, discard=False):
        editor = select_inputs(d, "Brain size species mean" if continuous else "Sociality", count, discard)
        editor.model_combo.setCurrentIndex(editor.model_combo.findData(
            "CONTINUOUS_RANDOM_WALK" if continuous else "MULTISTATE"))
        editor.analysis_combo.setCurrentIndex(editor.analysis_combo.findData(method))
        editor.mltries_spin.setValue(5)
        editor.iterations_spin.setValue(500000000 if long else 50000)
        editor.sample_spin.setValue(200)
        editor.burnin_spin.setValue(10000)
        editor.seed_spin.setValue(20261007)
        editor.stones_combo.setEditText("")
        assert editor._collect_config().use_tree_collection == d.method_combo.currentText().startswith("S-")
        if continuous:
            assert editor.output_mode_combo.findData("INTERNAL_NODES") >= 0
            assert editor.output_mode_combo.currentData() == "MODEL_STATISTICS"
        before = editor._collect_config().to_preset_dict()
        click(d.back_button)
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.parameter_editor is editor and editor._collect_config().to_preset_dict() == before
        for size in ((900, 650), (1180, 800)):
            d.resize(*size)
            screenshot(d, "parameters_%s_%s" % (len(project.runs), size[0]))
            assert d.buttons.geometry().bottom() <= d.height()
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.result() == QDialog.Accepted, d.error_label.text()

    def result_for(run):
        item = next(project.object_by_id(value) for value in run.output_object_ids
                    if project.object_by_id(value).object_type == "trait_result")
        window.project_explorer.select_run(run.run_id)
        return window._load_project_trait_result(item), item

    def double_click_run(run_id):
        explorer = window.project_explorer
        explorer.select_run(run_id)
        explorer.tree.expandAll()
        item = explorer.tree.currentItem()
        explorer.tree.scrollToItem(item)
        settle()
        rect = explorer.tree.visualItemRect(item)
        assert rect.isValid()
        spy = QSignalSpy(explorer.tree.itemDoubleClicked)
        QTest.mouseClick(explorer.tree.viewport(), Qt.LeftButton, pos=rect.center())
        settle()
        QTest.mouseDClick(explorer.tree.viewport(), Qt.LeftButton, pos=rect.center())
        settle(150)
        assert len(spy) > 0, ("No itemDoubleClicked event", explorer._busy, rect)

    try:
        d = ProjectAnalysisDialog(window, method="S-BayesTraits")
        dialogs.append(d)
        d.show()
        settle()
        assert d.tree_set_combo.isVisible() and d.sampling_widget.isVisible()
        click(d.buttons.button(QDialogButtonBox.Ok))
        assert d.pages.currentIndex() == 0 and d.error_label.text()
        screenshot(d, "missing_inputs")
        click(d.buttons.button(QDialogButtonBox.Cancel))
        assert not project.runs
        passed("S-BayesTraits is categorized as Tree Set; missing inputs and dialog cancellation do not start a task")

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            started = time.monotonic()
            drive(window.run_sbayestraits_action.trigger, lambda d: configure(d, discard=True))
            assert window.bayestraits_worker is not None
            assert window.progress_panel.cancel_button.isVisible()
            screenshot(window, "analysis_running")
            ticks = []
            timer = QTimer()
            timer.timeout.connect(lambda: ticks.append(time.monotonic()))
            timer.start(20)
            wait_worker()
            timer.stop()
            assert ticks and not errors.called and not warnings.called, (errors.call_args_list, warnings.call_args_list)
            run = project.runs[-1]
            assert run.status == "completed", run.error_message
            result, item = result_for(run)
            directory = window.project_service.resolve_relative_path(project, run.run_directory)
            assert result.input_tree_count == 10 and run.method == "S-BayesTraits"
            assert run.requested_config["use_tree_collection"]
            profile = run.requested_config["tree_set_profile"]
            assert profile["pre_burnin"] == profile["post_burnin"] == 1
            assert profile["selected_tree_count"] == 10 and len(profile["selected_source_indices"]) == 10
            counts = assert_native_nodes(result, SimpleNamespace(output_log_path=directory / "trait.dat.Log.txt",
                                                               tree_count=10, state_display_labels={}))
            tables = ResultTableService().from_result(result, trait=True)
            assert "Supporting trees" in tables["tables"][0]["headers"]
            double_click_run(run.run_id)
            assert window.current_result_window is not None and window.current_result_window.isVisible(), (errors.call_args_list, warnings.call_args_list)
            screenshot(window.current_result_window, "discrete_result_tree")
            report["native_runs"].append({"method": "S-BayesTraits ML", "seconds": time.monotonic() - started,
                "run_id": run.run_id, "trees": result.input_tree_count, "nodes": len(counts),
                "node_supporting_trees": counts, "source_indices": profile["selected_source_indices"]})
        ml_run_id, ml_result_id = run.run_id, item.object_id
        passed("Real 42-tip / 100-input-tree GUI import, discard + sample 10, native ML, responsive worker, exact node probabilities and result tree")

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            started = time.monotonic()
            drive(window.run_sbayestraits_action.trigger, lambda d: configure(d, method="MCMC", count=100))
            wait_worker()
            run = project.runs[-1]
            assert run.status == "completed" and not errors.called and not warnings.called
            result, _ = result_for(run)
            directory = window.project_service.resolve_relative_path(project, run.run_directory)
            counts = assert_native_nodes(result, SimpleNamespace(output_log_path=directory / "trait.dat.Log.txt",
                                                               tree_count=100, state_display_labels={}))
            assert result.input_tree_count == 100 and result.model_statistics["sample_count"] > 100
            assert result.effective_tree_count <= 100
            report["native_runs"].append({"method": "S-BayesTraits MCMC", "seconds": time.monotonic() - started,
                "run_id": run.run_id, "trees": 100, "logged_trees": result.effective_tree_count,
                "logged_rows": result.model_statistics["sample_count"], "nodes": len(counts)})
        passed("Real 100-tree MultiState MCMC uses one native tree-set chain; tree IDs and repeated draws remain distinct")

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            drive(window.run_sbayestraits_action.trigger,
                  lambda d: configure(d, method="MCMC", count=10, continuous=True))
            wait_worker()
            run = project.runs[-1]
            assert run.status == "completed" and not errors.called and not warnings.called
            result, _ = result_for(run)
            assert type(result).__name__ == "TraitModelResult" and result.input_tree_count == 10
            assert result.config.use_tree_collection and not result.config.continuous_asr
            assert result.model_statistics["numeric_summaries"]
            double_click_run(run.run_id)
            assert window.current_trait_statistics_dialog is not None and window.current_trait_statistics_dialog.isVisible()
            screenshot(window.current_trait_statistics_dialog, "continuous_model_statistics")
        passed("Continuous Model A native tree-set statistics open correctly; full-node output is available separately")

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            drive(window.run_sbayestraits_action.trigger,
                  lambda d: configure(d, method="MCMC", count=100, long=True))
            deadline = time.monotonic() + 15
            directory = window.project_service.resolve_relative_path(project, project.runs[-1].run_directory)
            while not (directory / "trait.dat.Log.txt").exists() and time.monotonic() < deadline:
                settle()
            assert window.bayestraits_worker is not None
            click(window.progress_panel.cancel_button)
            wait_worker(timeout=15)
            run = project.runs[-1]
            assert run.status == "cancelled" and not run.output_object_ids
            assert not errors.called and not warnings.called
            assert (directory / "trait.ini").is_file()
            screenshot(window, "cancelled_task")
        passed("Cancel Task stops a real long native tree-set chain, saves cancelled state / inputs / logs, and registers no partial result")

        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            drive(window.run_bayestraits_action.trigger, lambda d: configure(d))
            wait_worker()
            run = project.runs[-1]
            assert run.status == "completed" and not errors.called and not warnings.called
            result, _ = result_for(run)
            assert not result.config.use_tree_collection and result.input_tree_count == result.effective_tree_count == 1
        passed("Single-tree BayesTraits still uses only the reference tree after a tree-set run and cancellation")

        def invalid_trait(d):
            editor = select_inputs(d, column="Brain size species mean")
            editor.model_combo.setCurrentIndex(editor.model_combo.findData("MULTISTATE"))
            editor.auto_map_check.setChecked(False)
            editor.mltries_spin.setValue(5)
            click(d.buttons.button(QDialogButtonBox.Ok))
            assert d.result() == QDialog.Accepted, d.error_label.text()
        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            drive(window.run_sbayestraits_action.trigger, invalid_trait)
            wait_worker()
            run = project.runs[-1]
            assert run.status == "failed" and not run.output_object_ids
            assert errors.called and errors.call_args[0][1] == "S-BayesTraits Run Failed", errors.call_args_list
            assert "continuous" in errors.call_args[0][2].lower()
            assert not warnings.called
            assert window.run_sbayestraits_action.isEnabled()
        passed("Incompatible numerical data for MultiState fail explicitly under S-BayesTraits, save a failed run, and register no result")

        window.project_service.save(project)
        root_path = project.root_path
        window._dispose_result_window()
        window.close()
        settle()
        window = MainWindow()
        windows.append(window)
        window.show()
        with patch.object(QMessageBox, "critical") as errors, patch.object(QMessageBox, "warning") as warnings:
            window._open_rasp_project_path(root_path)
            project = window.current_project
            assert project is not None and len(project.runs) == 6
            double_click_run(ml_run_id)
            assert not errors.called and not warnings.called, (errors.call_args_list, warnings.call_args_list)
            result = window._load_project_trait_result(project.object_by_id(ml_result_id))
            assert result.config.use_tree_collection and result.input_tree_count == 10
            assert window.current_result_window is not None and window.current_result_window.isVisible()
            screenshot(window.current_result_window, "reopened_saved_tree")
            def reused(d):
                click(d.buttons.button(QDialogButtonBox.Ok))
                assert d.pages.currentIndex() == 1, d.error_label.text()
                assert d.parameter_editor._collect_config().use_tree_collection
                assert d.parameter_editor.mltries_spin.value() == 5
                assert d.pre_burnin.value() == d.post_burnin.value() == 1
                assert d.sample_enabled.isChecked() and d.sample_size.value() == 10
                click(d.buttons.button(QDialogButtonBox.Cancel))
            drive(lambda: window.new_project_analysis(source_run_id=ml_run_id), reused)
        passed("Fresh MainWindow + reopened project restores saved S-BayesTraits result and reusable Inputs / Parameters without rerunning")
        report["screenshots"] = captures
    finally:
        print("Closing audit windows", flush=True)
        if window.bayestraits_worker is not None:
            window._request_analysis_cancel(window.bayestraits_worker)
            wait_worker(timeout=20)
        for d in dialogs:
            d.close()
            d.deleteLater()
        for owner in windows:
            owner._dispose_result_window()
            if owner.current_trait_statistics_dialog is not None:
                owner.current_trait_statistics_dialog.close()
                owner.current_trait_statistics_dialog.deleteLater()
                owner.current_trait_statistics_dialog = None
            owner.close()
            owner.deleteLater()
        settle()
        print("Audit windows closed", flush=True)


if __name__ == "__main__":
    main()
