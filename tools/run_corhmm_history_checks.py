"""Real corHMM fits, native histories, strict failure and Qt/project round trips."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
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
    if work.exists():
        parser.error("Use a fresh work directory")
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from application.services.corhmm_analysis_service import CorHMMAnalysisService
    from application.services.corhmm_history_service import CorHMMHistoryService
    from application.services.result_table_service import ResultTableService
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.corhmm_history_config import CorHMMHistoryConfig
    from domain.models.state_matrix import StateMatrix
    from infrastructure.corhmm.history_reader import CorHMMHistoryReader
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import sha256
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    runner = PhytoolsRunner(repo / "engines/R/bin/Rscript.exe", repo / "engines/R/site-library")
    fits, service = CorHMMAnalysisService(runner), CorHMMHistoryService(runner)
    checks = []
    def passed(message):
        checks.append(message)
        print("PASS: " + message, file=sys.__stdout__, flush=True)
        (work / "report.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    def reject(fn, message):
        try:
            fn()
        except (ValueError, RuntimeError, OSError) as exc:
            assert message.lower() in str(exc).lower(), str(exc)
            return
        raise AssertionError("Expected rejection: " + message)
    def rscript(arguments, cwd=work):
        result = subprocess.run([str(runner.resolve_rscript_path()), "--vanilla"] + arguments,
            cwd=str(cwd), env=build_r_subprocess_environment(runner.resolve_site_library_path()),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300,
            creationflags=no_console_creationflags())
        assert result.returncode == 0, result.stdout.decode("utf-8", errors="replace")
        return result.stdout
    tree_text = "(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);"
    tree = Tree(tree_text, format=1)
    names, values = list("abcdefgh"), ["F", "F", "T", "T", "0", "T", "0", "F"]
    matrix = StateMatrix([], names, ["State"], [dict(Name=n, State=v) for n, v in zip(names, values)], "")
    native_config = CorHMMConfig(["State"], "State", model="ER", starts=1, threads=1, max_evaluations=3000)
    saved, histories = {}, {}
    for model, categories, prior in (("ER", 2, "yang"), ("SYM", 1, "equal"), ("ARD", 1, "maddfitz"), ("ER", 2, "equal")):
        tag = "%s_%d_%s" % (model, categories, prior)
        cfg = deepcopy(native_config)
        cfg.model, cfg.rate_categories, cfg.root_prior = model, categories, prior
        result = fits.analyze(tree=tree, matrix=matrix, config=cfg, directory=work / (tag+"-fit"))
        saved[tag] = result
        history = service.analyze(source_directory=result.run_directory, config=CorHMMHistoryConfig(histories=4, threads=1),
            directory=work / (tag+"-histories"))
        histories[tag] = history
        log = rscript([str(repo / "tools/corhmm_history_reference_check.R"), str(history.root)])
        (work / (tag+"-reference.log")).write_bytes(log)
        assert {r["label"] for r in history.observed_states.values()} == {"0", "F", "T"}
        assert len(history.states) == categories * 3
        for sample in range(1,5):
            joint, obs = history.sample(sample), history.observed_view().sample(sample)
            assert len(joint["events"]) >= len(obs["events"])
            for edge in history.edges:
                assert abs(sum(r["older_age"]-r["younger_age"] for r in obs["intervals"] if r["edge"] == edge)
                           - history.edges[edge]["length"]) < 1e-10
    passed("Real ER/SYM/ARD fits, all root priors, hidden classes; direct native replay and independent root checks")
    source = saved["ER_2_yang"].run_directory
    fingerprint = sha256(Path(source) / "start_001/fit.rds")
    sequential = service.analyze(source_directory=source, config=CorHMMHistoryConfig(histories=32, threads=1),
        directory=work / "serial")
    parallel = service.analyze(source_directory=source, config=CorHMMHistoryConfig(histories=32, threads=2),
        directory=work / "parallel")
    assert all(sequential.sample(i) == parallel.sample(i) for i in range(1,33))
    assert fingerprint == sha256(Path(source) / "start_001/fit.rds")
    assert parallel.metadata["event_count"] > parallel.metadata["observed_event_count"]
    passed("Serial/parallel exact equality, original fit unchanged, hidden-only transitions excluded from observed view")
    reject(lambda: service.analyze(source_directory=source,
        config=CorHMMHistoryConfig(histories=32, threads=2, max_attempt=1), directory=work / "failure"), "No shortest-path")
    assert not (work / "failure/corhmm-histories.json").exists()
    failures = list((work / "failure").glob("*.failure.json"))
    assert failures and json.loads(failures[0].read_text())["code"] == "sampling_step_limit"
    passed("Real attempt-limit failure retains diagnostics, rejects native substitute, publishes no success marker")
    public = work / "public"
    public.mkdir()
    rscript(["-e", "data(primates,package='corHMM'); ape::write.tree(primates$tree,'tree.nwk',digits=17); "
        "dat<-primates$trait; names(dat)[1]<-'Name'; write.csv(dat,'traits.csv',row.names=FALSE)"], public)
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    mat = CsvMatrixReader().read(str(public / "traits.csv"))
    cfg = CorHMMConfig(mat.state_columns, mat.state_columns[0], model="ER", starts=1, threads=1, max_evaluations=3000)
    fit = fits.analyze(tree=Tree(str(public / "tree.nwk"), format=1), matrix=mat, config=cfg, directory=public / "fit")
    pub = service.analyze(source_directory=fit.run_directory, config=CorHMMHistoryConfig(histories=4, threads=1), directory=public / "histories")
    (public / "reference.log").write_bytes(rscript([str(repo / "tools/corhmm_history_reference_check.R"), str(pub.root)]))
    passed("Public corHMM primates example: native fit, real histories and direct seeded replay")
    nonultra = Tree("(((a:0,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);", format=1)
    fit = fits.analyze(tree=nonultra, matrix=matrix, config=native_config, directory=work / "floor-fit")
    floored = service.analyze(source_directory=fit.run_directory, config=CorHMMHistoryConfig(histories=1), directory=work / "floor-history")
    assert floored.fit["adjusted_branch_count"] == len(floored.edges)
    assert abs(floored.fit["branch_length_offset"] - sys.float_info.epsilon**0.5) < 1e-18
    assert min(e["length"] for e in floored.edges.values()) == floored.fit["branch_length_offset"]
    tiny = Tree(tree_text.replace("a:1", "a:0.0000001"), format=1)
    tiny_fit = fits.analyze(tree=tiny, matrix=matrix, config=native_config, directory=work / "tiny-positive-fit")
    assert tiny_fit.model_statistics["adjusted_branch_count"] == 0
    assert tiny_fit.model_statistics["reconstruction_branch_floor"] == 1e-5
    assert any(close["label"] == "a" and close["age"] > 0 for close in floored.nodes.values())
    passed("Zero triggers a tree-wide offset; small positive branches are not floored for fitting; tip ages retained")
    unicode_tree = tree.copy(method="deepcopy")
    unicode_rows = []
    for leaf, value in zip(unicode_tree.iter_leaves(), values):
        leaf.name = "\u7269\u79cd_" + leaf.name
        unicode_rows.append(dict(Name=leaf.name, State="\u72b6\u6001_"+value))
    unicode_matrix = StateMatrix([], unicode_tree.get_leaf_names(), ["State"], unicode_rows, "")
    unicode_fit = fits.analyze(tree=unicode_tree, matrix=unicode_matrix, config=native_config,
                              directory=work / "unicode-fit")
    unicode_reader = service.analyze(source_directory=unicode_fit.run_directory,
        config=CorHMMHistoryConfig(histories=2, threads=1), directory=work / "\u4e2d\u6587 histories")
    assert {r["label"] for r in unicode_reader.observed_states.values()} == {r["State"] for r in unicode_rows}
    assert {r["label"] for r in unicode_reader.nodes.values() if r["label"]} == set(unicode_tree.get_leaf_names())
    passed("Native Unicode taxa, state labels and directory names round-trip without system-codepage decoding")
    bad_root = work / "corrupt"
    shutil.copytree(str(parallel.root), str(bad_root))
    marker = bad_root / "corhmm-histories.json"
    original = json.loads(marker.read_text())
    bad = deepcopy(original)
    bad["version"] = 999
    marker.write_text(json.dumps(bad))
    reject(lambda: CorHMMHistoryReader(marker), "format/version")
    marker.write_text(json.dumps(original))
    source_path = bad_root / original["parts"][0]["intervals"]
    content = source_path.read_bytes()
    source_path.write_bytes(content[:-10])
    reject(lambda: CorHMMHistoryReader(marker), "changed")
    source_path.write_bytes(content)
    rows = list(csv.DictReader(content.decode().splitlines(), delimiter="\t"))
    rows[0]["older_age"] = "-1"
    from application.services.trait_history_service import TraitHistoryService
    TraitHistoryService.write_table(source_path, "intervals", rows)
    for record in original["files"]:
        if record["path"] == source_path.name:
            record.update(size=source_path.stat().st_size, sha256=sha256(source_path))
    marker.write_text(json.dumps(original))
    reject(lambda: CorHMMHistoryReader(marker), "complete branch")
    passed("Unknown formats, truncated sources and rehashed invalid time intervals rejected")

    from PyQt5.QtCore import QTimer, QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QMessageBox
    from gui.main_window import MainWindow
    from gui.dialogs.corhmm_history_config_dialog import CorHMMHistoryConfigDialog
    app = QApplication.instance() or boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    from gui.parameter_wheel_guard import install_parameter_wheel_guard
    install_parameter_wheel_guard(app)
    window = MainWindow()
    window.show()
    errors, beats = [], [0]
    timer = QTimer()
    timer.timeout.connect(lambda: beats.__setitem__(0, beats[0]+1))
    timer.start(20)
    def wait_worker(attribute="trait_history_worker"):
        deadline = time.monotonic()+180
        while getattr(window, attribute) is not None:
            QTest.qWait(30)
            assert time.monotonic() < deadline, "Worker timed out"
        QTest.qWait(100)
    (work / "tree.nwk").write_text(tree_text)
    (work / "traits.csv").write_text("Name,State\n"+"\n".join("%s,%s" % p for p in zip(names, values)))
    project = window.project_service.create(work / "\u4e2d\u6587 corHMM project", name="corHMM histories")
    window._set_current_project(project, restore=False)
    ti = window._register_project_input(work / "tree.nwk", "tree")
    mi = window._register_project_input(work / "traits.csv", "trait_dataset")
    window._activate_project_object(ti.object_id)
    window._activate_project_object(mi.object_id)
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        cfg = deepcopy(native_config)
        cfg.rate_categories = 2
        window.run_corhmm(prepared_config=cfg)
        wait_worker("corhmm_worker")
        assert not errors, errors
        item = project.object_by_id(project.runs[-1].output_object_ids[0])
        source_id = item.object_id
        window._refresh_project_explorer(select_object_id=source_id)
        assert window.project_explorer.downstream_button.text() == "Generate Histories"
        window._activate_project_object(source_id)
        assert window.current_result_window.corhmm_histories_action.isVisible()
        config_dialog = CorHMMHistoryConfigDialog(item.name, parent=window)
        config_dialog.show()
        QTest.qWait(100)
        config_dialog.grab().save(str(work / "01-settings.png"))
        config_dialog.reject()
        before = beats[0]
        window.corhmm_histories.run_for_result(source_id, CorHMMHistoryConfig(histories=32, threads=2))
        wait_worker()
        assert not errors, errors
        assert beats[0]-before > 20
        run = project.runs[-1]
        assert run.status == "completed"
        item = project.object_by_id(run.output_object_ids[0])
        assert item.object_type == "corhmm_history_set" and source_id in run.input_object_ids
        dialog = window.corhmm_histories.dialogs[-1]
        assert len(dialog.preview.view.scene().items()) > 20
        dialog.grab().save(str(work / "02-observed-history.png"))
        observed_count = len(dialog.data["events"])
        dialog.view_combo.setCurrentIndex(1)
        assert len(dialog.data["events"]) >= observed_count
        dialog.grab().save(str(work / "03-hidden-history.png"))
        dialog.sample_spin.setValue(2)
        dialog.export_table("events", work / "joint-events.csv")
        wait_worker()
        dialog.view_combo.setCurrentIndex(0)
        dialog.export_table("events", work / "observed-events.csv")
        wait_worker()
        dialog.export_figure("svg", work / "history.svg")
        dialog.export_figure("pdf", work / "history.pdf")
        assert (work / "history.pdf").read_bytes().startswith(b"%PDF")
        import xml.etree.ElementTree as ET
        assert len(list(ET.parse(str(work / "history.svg")).iter("{http://www.w3.org/2000/svg}text"))) >= 8
        for kind, total in (("joint", dialog.joint_reader.metadata["event_count"]),
                            ("observed", dialog.joint_reader.metadata["observed_event_count"])):
            with (work / (kind+"-events.csv")).open(encoding="utf-8-sig") as f:
                assert len(list(csv.DictReader(f))) == total
        summary = ResultTableService().load(dict(type=item.object_type, path=str(dialog.joint_reader.path)))
        assert len(summary["tables"]) == 4
        passed("GUI result entry, responsive worker, observed/hidden views, CSV and editable SVG/PDF export")
        import zipfile
        archive = work / "analysis.zip"
        window.project_service.package_analysis_run(project, run.run_id, archive)
        with zipfile.ZipFile(str(archive)) as bundle:
            assert any(n.endswith("source/fit.rds") for n in bundle.namelist())
        identity, original_root = item.object_id, Path(project.root_path)
        window._close_dtt_windows()
        window.close()
        window.deleteLater()
        QTest.qWait(100)
        relocated = work / "\u79fb\u52a8\u540e corHMM project"
        shutil.copytree(str(original_root), str(relocated))
        window = MainWindow()
        window.show()
        project = window.project_service.open(relocated)
        window._set_current_project(project, restore=True)
        with patch.object(CorHMMHistoryService, "_run", side_effect=AssertionError("Reopen must not run R")):
            window._activate_project_object(identity)
            wait_worker()
        assert window.corhmm_histories.dialogs[-1].reader.sample_count == 32
        assert not errors, errors
        passed("Project save, package, move Chinese/space path and reopen with no R calls")
        window.corhmm_histories.run_for_result(source_id, CorHMMHistoryConfig(histories=2048, threads=2))
        worker = window.trait_history_worker
        assert worker is not None
        token = worker.cancellation
        deadline = time.monotonic()+60
        while len(token._processes) < 2:
            QTest.qWait(30)
            assert time.monotonic() < deadline
        window._request_analysis_cancel(worker)
        wait_worker()
        cancelled = project.runs[-1]
        assert cancelled.status == "cancelled" and not cancelled.output_object_ids
        assert all(p.poll() is not None for p in token._processes)
        assert not (relocated / cancelled.run_directory / "corhmm-histories.json").exists()
        assert not errors, errors
        passed("Cancel real engine subprocess through existing task lifecycle; no surviving process or success object")
        window._close_dtt_windows()
        window.close()
        window.deleteLater()
        QTest.qWait(100)
    timer.stop()
    # Drain widget ownership before QApplication is destroyed by Python shutdown.
    from PyQt5.QtCore import QCoreApplication, QEvent
    for widget in app.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QTest.qWait(100)
    print("COMPLETED %d check groups" % len(checks), file=sys.__stdout__, flush=True)


if __name__ == "__main__":
    import traceback
    import gc
    unhandled=[]
    def report_exception(kind,value,tb):
        message="".join(traceback.format_exception(kind,value,tb))
        unhandled.append(message)
        print(message,file=sys.__stderr__,flush=True)
    sys.excepthook=report_exception
    try:
        main()
        gc.collect()
        assert not unhandled,unhandled
    except BaseException:
        import traceback
        traceback.print_exc(file=sys.__stderr__)
        raise SystemExit(1)
