"""Real corHMM subprocess, project and GUI integration checks."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from copy import deepcopy
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists() or work.drive.upper() != "D:":
        parser.error("Use a fresh dedicated D: directory.")
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from application.services.corhmm_analysis_service import CorHMMAnalysisService
    from application.services.result_table_service import ResultTableService
    from application.services.result_schema_adapter import ResultSchemaAdapterFactory
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.state_matrix import StateMatrix
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    repo = Path(__file__).resolve().parents[1]
    service = CorHMMAnalysisService(PhytoolsRunner(repo / "engines/R/bin/Rscript.exe",
                                                  repo / "engines/R/site-library"))
    names = list("abcdefgh")
    tree = Tree("(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);", format=1)
    values = ["F", "F", "0", "0", "T", "0", "T", "F"]
    matrix = StateMatrix(ids=[str(i) for i in range(8)], taxa_names=names, state_columns=["State"],
        rows=[{"Name": n, "State": v} for n, v in zip(names, values)], source_path="")
    checks = []
    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    def rejected(call):
        try:
            call()
        except (ValueError, RuntimeError, KeyError, OSError):
            return
        raise AssertionError("Expected rejection")
    def run(config, label):
        return service.analyze(tree=tree, matrix=matrix, config=config, directory=work / label)
    config = CorHMMConfig(["State"], "State", starts=2, threads=2, max_evaluations=3000)
    result = run(config, "parallel")
    assert result.state_order == ["0", "F", "T"]
    assert len(result.node_results) == 7 and "|".join(names) in result.node_results
    assert result.model_statistics["optimization_converged"] is None
    summary = ResultSchemaAdapterFactory.create(result).build_method_summary()
    assert summary.method_type == "discrete_trait_asr" and not summary.has_event_model and not summary.has_time_model
    assert "corHMM" in summary.result_semantics_note and "BioGeoBEARS" not in summary.result_semantics_note
    passed("Parallel native corHMM, literal F/T/0, complete node and root mapping")
    serial = deepcopy(config)
    serial.threads = 1
    same = run(serial, "serial")
    assert same.model_statistics["starts"] == result.model_statistics["starts"]
    for key in result.node_results:
        assert same.node_results[key].state_supports == result.node_results[key].state_supports
    passed("Single/multi-worker identical seeds, selected fit and probabilities")
    for model, categories, prior in (("ER", 2, "yang"), ("SYM", 1, "equal"),
                                      ("ER", 2, "equal"), ("ARD", 1, "maddfitz")):
        cfg = deepcopy(config)
        cfg.model, cfg.rate_categories, cfg.root_prior, cfg.starts = model, categories, prior, 1
        fit = run(cfg, "%s_%s_%d" % (model, prior, categories))
        assert len(fit.node_results) == 7
        if prior == "equal":
            assert len(fit.model_statistics["root_prior_weights"]) == 3 * categories
            assert all(abs(w - 1.0 / (3 * categories)) < 1e-14
                       for w in fit.model_statistics["root_prior_weights"])
        for node in fit.node_results.values():
            assert abs(sum(node.state_supports.values()) - 100) < 1e-4
            assert len(node.raw_method_payload["hidden_state_probabilities"]) == 3 * categories
        folder = Path(fit.run_directory) / "start_001"
        direct = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla",
            str(repo / "tools/corhmm_reference_check.R"), str(folder / "request.json")],
            env=build_r_subprocess_environment(repo / "engines/R/site-library"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        (folder / "reference.log").write_bytes(direct.stdout)
        assert direct.returncode == 0, direct.stdout.decode("utf-8", errors="replace")
    passed("ER/SYM/ARD, hidden categories and all three root priors agree with direct corHMM")
    tables = ResultTableService().from_result(fit, trait=True)
    assert len(tables["tables"]) >= 6
    snapshot = work / "saved.json"
    snapshots = TraitResultSnapshotService()
    snapshots.write(fit, snapshot, project_root=work)
    restored = snapshots.read(snapshot, reference_tree=tree, project_root=work)
    assert isinstance(restored.config, CorHMMConfig)
    assert restored.node_results.keys() == fit.node_results.keys()
    assert ResultTableService().from_result(restored, trait=True)["tables"] == tables["tables"]
    passed("Snapshot and hidden-state/Q/fit/start tables round trip without R")
    native_path = work / "parallel/start_001/result.json"
    payload = json.loads(native_path.read_text(encoding="utf-8"))
    for kind in ("version", "root", "probabilities", "dictionary", "AICc", "Q"):
        bad = deepcopy(payload)
        if kind == "version":
            bad["version"] = 999
        elif kind == "root":
            bad["nodes"].pop(0)
        elif kind == "probabilities":
            bad["nodes"][0]["probabilities"][0] = 2
        elif kind == "dictionary":
            bad["dictionary"].pop()
        elif kind == "AICc":
            bad["AICc"] = (bad["AICc"] or 0) + 7
        else:
            bad["Q"][0][0] = 99
        path = work / ("bad_" + kind + ".json")
        path.write_text(json.dumps(bad), encoding="utf-8")
        rejected(lambda: service.read_native(path, config, tree, result.state_order))
    invalid = deepcopy(matrix)
    for row in invalid.rows:
        row["State"] = "?"
    rejected(lambda: service.validate_inputs(tree, invalid, config))
    passed("Reject unknown format, truncated root, invalid probabilities/Q/dictionary and missing states")
    public = work / "public-primates"
    public.mkdir()
    expression = ("data(primates,package='corHMM'); ape::write.tree(primates$tree,'tree.nwk'); "
                  "dat<-primates$trait; names(dat)[1]<-'Name'; "
                  "print(head(dat)); write.csv(dat,'traits.csv',row.names=FALSE)")
    exported = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla", "-e", expression],
        cwd=str(public), env=build_r_subprocess_environment(repo / "engines/R/site-library"),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    assert exported.returncode == 0, exported.stdout
    (public / "export.log").write_bytes(exported.stdout)
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    public_matrix = CsvMatrixReader().read(str(public / "traits.csv"))
    public_tree = Tree(str(public / "tree.nwk"), format=1)
    public_config = CorHMMConfig(public_matrix.state_columns, public_matrix.state_columns[0],
                                 model="ER", starts=2, threads=2, max_evaluations=3000)
    public_result = service.analyze(tree=public_tree, matrix=public_matrix, config=public_config,
                                   directory=public / "fit")
    assert len(public_result.node_results) == sum(not node.is_leaf() for node in public_tree.traverse())
    public_request = public / "fit/start_001/request.json"
    reference = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla",
        str(repo / "tools/corhmm_reference_check.R"), str(public_request)],
        env=build_r_subprocess_environment(repo / "engines/R/site-library"),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    (public / "reference.log").write_bytes(reference.stdout)
    assert reference.returncode == 0, reference.stdout
    passed("Public corHMM primates example: real parallel fit and independent native replay")
    saturated = deepcopy(config)
    saturated.rate_categories, saturated.starts = 2, 1
    overfit = run(saturated, "small-sample")
    assert overfit.model_statistics["parameters"] + 1 >= len(names)
    assert overfit.model_statistics["AICc"] is None
    passed("Small-sample AICc remains unavailable rather than publishing an invalid correction")
    unicode_tree = tree.copy(method="deepcopy")
    unicode_matrix = deepcopy(matrix)
    unicode_values = ["\u7ea2", "\u7ea2", "\u84dd", "\u84dd", "\u7eff", "\u84dd", "\u7eff", "\u7ea2"]
    for index, leaf in enumerate(unicode_tree.iter_leaves()):
        leaf.name = "\u7269\u79cd" + names[index]
        unicode_matrix.rows[index] = {"Name": leaf.name, "State": unicode_values[index]}
    unicode_fit = service.analyze(tree=unicode_tree, matrix=unicode_matrix, config=config,
                                 directory=work / "\u4e2d\u6587 tips and states")
    assert set(unicode_fit.state_order) == set(unicode_values)
    assert len(unicode_fit.node_results) == 7
    passed("Unicode taxa and trait labels survive native tree I/O and dictionary mapping")

    from PyQt5.QtCore import QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.analysis_parameter_editor import restored_config
    from gui.widgets.project_explorer import ProjectExplorerWidget
    app = boot.build_qt_application()
    import traceback
    unhandled = []
    def on_exception(kind, value, tb):
        message = "".join(traceback.format_exception(kind, value, tb))
        unhandled.append(message)
        print(message, file=sys.stderr, flush=True)
    sys.excepthook = on_exception
    app.setQuitOnLastWindowClosed(False)
    host = MainWindow()
    host.resize(1250, 820)
    host.show()
    heartbeat, errors = [0], []
    timer = QTimer()
    timer.setInterval(15)
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start()
    def wait(expect_error=False):
        deadline = time.monotonic() + 180
        while host._project_reconstruction_running():
            assert time.monotonic() < deadline, "GUI task timeout"
            QTest.qWait(25)
        QTest.qWait(150)
        if not expect_error:
            assert not errors, errors
        assert not unhandled, unhandled
    (work / "tree.nwk").write_text(tree.write(format=1), encoding="utf-8")
    (work / "traits.csv").write_text("Name,State\n" + "\n".join(
        n + "," + v for n, v in zip(names, values)), encoding="utf-8")
    project = host.project_service.create(work / "\u4e2d\u6587 corHMM project", name="corHMM test")
    host._set_current_project(project, restore=False)
    ti = host._register_project_input(work / "tree.nwk", "tree")
    mi = host._register_project_input(work / "traits.csv", "trait_dataset")
    host._activate_project_object(ti.object_id)
    host._activate_project_object(mi.object_id)
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        assert "corHMM" in ProjectExplorerWidget.TRAIT_METHODS
        draft = ProjectAnalysisDialog(host, method="corHMM")
        draft.show()
        draft.check_matching()
        draft.pages.setCurrentIndex(1)
        assert draft.parameter_editor is not None, draft.error_label.text()
        draft.parameter_editor.controls["rate_categories"].setValue(2)
        assert draft.parameter_editor._collect_config().rate_categories == 2
        QTest.qWait(100)
        assert draft.grab().save(str(work / "parameters.png"))
        draft.pages.setCurrentIndex(0)
        draft.pages.setCurrentIndex(1)
        assert draft.parameter_editor._collect_config().rate_categories == 2
        draft.close()
        before = heartbeat[0]
        host.run_corhmm(prepared_config=config)
        assert host.corhmm_worker is not None
        wait()
        run = project.runs[-1]
        assert run.status == "completed", run.error_message
        assert heartbeat[0] - before > 10
        item = project.object_by_id(run.output_object_ids[0])
        assert item.object_type == "trait_result"
        assert run.effective_parameters["backend_version"] == "2.10.5"
        assert restored_config("corHMM", matrix, run) == config
        root = host.project_service.resolve_relative_path(project, run.run_directory)
        native = root / "start_001/result.json"
        assert native.exists()
        assert (root / "start_001/fit.rds").exists()
        host._activate_project_object(item.object_id)
        host.open_result_window()
        QTest.qWait(200)
        assert host.current_result_window.grab().save(str(work / "tree.png"))
        actual = host._load_project_trait_result(item)
        assert set(actual.node_results) == set(result.node_results)
        passed("GUI Inputs/Parameters back navigation, Chinese project path, responsive worker and result tree")
        archive = work / "analysis.zip"
        host.project_service.package_analysis_run(project, run.run_id, archive)
        import zipfile
        with zipfile.ZipFile(str(archive)) as bundle:
            assert any(n.endswith("fit.rds") for n in bundle.namelist())
        reopened = host.project_service.open(project.root_path)
        host._set_current_project(reopened, restore=False)
        with patch.object(service.runner, "resolve_rscript_path", side_effect=AssertionError("No R on reopening")):
            host._activate_project_object(item.object_id)
            saved = host._load_project_trait_result(reopened.object_by_id(item.object_id))
        assert saved.state_order == ["0", "F", "T"]
        assert len(saved.node_results) == 7
        passed("Packaged native fit/logs/request; project reopen restores all probabilities without invoking R")
        long = deepcopy(config)
        long.starts, long.threads, long.rate_categories = 32, 2, 3
        host.run_corhmm(prepared_config=long)
        deadline = time.monotonic() + 20
        while not list(Path(host.project_service.resolve_relative_path(host.current_project,
                        host.current_project.runs[-1].run_directory)).glob("start_*/request.json")):
            assert time.monotonic() < deadline
            QTest.qWait(20)
        host._request_analysis_cancel(host.corhmm_worker)
        wait()
        cancelled = host.current_project.runs[-1]
        assert cancelled.status == "cancelled" and not cancelled.output_object_ids
        cancelled_root = host.project_service.resolve_relative_path(host.current_project, cancelled.run_directory)
        assert not (cancelled_root / "corhmm_result.json").exists()
        passed("Cancelling live parallel corHMM terminates the task and publishes no success result")
        broken = CorHMMAnalysisService(PhytoolsRunner(repo / "engines/R/bin/Rscript.exe", work / "empty_library"))
        rejected(lambda: broken.analyze(tree=tree, matrix=matrix, config=config, directory=work / "missing-engine"))
        passed("Missing engine fails explicitly; no silent fallback to another package")
        errors.clear()
        with patch.object(host.project_service, "complete_analysis_run", side_effect=OSError("Injected final-save failure")):
            host.run_corhmm(prepared_config=config)
            wait(expect_error=True)
        failed = host.current_project.runs[-1]
        assert failed.status == "failed" and not failed.output_object_ids
        assert errors and "Injected final-save failure" in errors[-1]
        ondisk = host.project_service.open(host.current_project.root_path)
        assert not ondisk.runs[-1].output_object_ids
        passed("Final project-save failure rolls back registered result objects in memory and on disk")
        old_active = deepcopy(host.current_project.active_object_ids)
        old_save = host.project_service.save
        injected = [False]
        def save_fault(project_arg, *args, **kwargs):
            if (not injected[0] and project_arg.active_object_ids.get("reconstruction_result") !=
                    old_active.get("reconstruction_result")):
                injected[0] = True
                raise OSError("Injected active-result save failure")
            return old_save(project_arg, *args, **kwargs)
        errors.clear()
        with patch.object(host.project_service, "save", side_effect=save_fault):
            host.run_corhmm(prepared_config=config)
            wait(expect_error=True)
        assert injected[0] and errors and "Injected active-result save failure" in errors[-1]
        assert host.current_project.active_object_ids == old_active
        assert host.current_project.runs[-1].status == "failed"
        assert not host.current_project.runs[-1].output_object_ids
        persisted = host.project_service.open(host.current_project.root_path)
        assert persisted.active_object_ids == old_active and not persisted.runs[-1].output_object_ids
        passed("Active-result save failure restores the old active reference and removes the new result")
    timer.stop()
    if host.current_result_window is not None:
        host.current_result_window.close()
        host.current_result_window.deleteLater()
    host.close()
    host.deleteLater()
    QTest.qWait(150)
    assert not unhandled, unhandled
    print("ALL CHECKS PASSED", flush=True)


if __name__ == "__main__":
    main()
