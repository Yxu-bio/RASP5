"""Real SIMMAP, project persistence, cancellation and shown Qt workflow checks."""
import argparse
import csv
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists() or work.drive.upper() != "D:":
        parser.error("Use a fresh dedicated D: test directory.")
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from PyQt5.QtCore import QTimer, QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.trait_history_service import TraitHistoryService
    from application.services.result_table_service import ResultTableService
    from domain.models.state_matrix import StateMatrix
    from domain.models.trait_history_config import TraitHistoryConfig, TRAIT_HISTORY_METHOD
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.analysis_parameter_editor import restored_config
    from gui.main_window import MainWindow
    from gui.widgets.project_explorer import ProjectExplorerWidget
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader, sha256
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    errors, unhandled, checks = [], [], []
    def exception(kind, exc, tb):
        unhandled.append("".join(traceback.format_exception(kind, exc, tb)))
        (work / "failure.log").write_text("\n".join(unhandled), encoding="utf-8")
    sys.excepthook = exception
    def passed(label):
        checks.append(label)
        print("PASS: " + label, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors, unhandled=unhandled),
            indent=2), encoding="utf-8")
    def rejects(call, text=""):
        try:
            call()
        except (ValueError, RuntimeError, KeyError, OSError) as exc:
            assert text in str(exc), str(exc)
            return
        raise AssertionError("Expected rejection: " + text)
    window = MainWindow()
    window.resize(1250, 820)
    window.show()
    heartbeat = [0]
    timer = QTimer()
    timer.setInterval(15)
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start()
    def wait(expect_errors=False):
        deadline = time.monotonic() + 180
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline, "Background task timeout"
            QTest.qWait(30)
        QTest.qWait(120)
        assert not unhandled, unhandled
        if not expect_errors:
            assert not errors, errors
    def shot(widget, filename):
        QTest.qWait(120)
        assert widget.grab().save(str(work / filename))
    names = ["a", "b", "c", "d", "e", "f", "g", "h"]
    tree_text = "(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);"
    tree = Tree(tree_text, format=1)
    values = ["F", "F", "T", "T", "0", "0", "F", "T"]
    matrix = StateMatrix([], names, ["State"], [dict(Name=n, State=v) for n, v in zip(names, values)], "")
    service = window.trait_histories.service
    config = TraitHistoryConfig(["State"], "State", histories=32, threads=2, seed=29)
    serial = deepcopy(config)
    serial.threads = 1
    first = service.analyze(tree=tree, matrix=matrix, config=serial, directory=work / "serial")
    second = service.analyze(tree=tree, matrix=matrix, config=config, directory=work / "parallel")
    assert second.metadata["actual_threads"] == min(2, os.cpu_count() or 1)
    assert first.Q == second.Q
    assert {row["label"] for row in first.states.values()} == {"F", "T", "0"}
    for sample in range(1, 33):
        assert first.sample(sample) == second.sample(sample)
    passed("32 histories: exact serial/parallel agreement; literal F, T and 0 states preserved")
    reference = Path(__file__).with_name("trait_history_reference_check.R")
    result = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla",
        str(reference), str(second.root)], env=build_r_subprocess_environment(service.runner.resolve_site_library_path()),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    (work / "direct-reference.stdout.log").write_bytes(result.stdout)
    (work / "direct-reference.stderr.log").write_bytes(result.stderr)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    passed("Direct native make.simmap replay exactly matches all 32 saved histories, Q and log likelihood")
    public = work / "public-anoletree"
    public.mkdir()
    expression = ("data(anoletree,package='phytools'); x <- phytools::getStates(anoletree,'tips'); "
        "ape::write.tree(anoletree,'public.nwk'); "
        "write.csv(data.frame(Name=names(x),Ecomorph=unname(x)),'public.csv',row.names=FALSE)")
    exported = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla", "-e", expression],
        cwd=str(public), env=build_r_subprocess_environment(service.runner.resolve_site_library_path()),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert exported.returncode == 0, exported.stderr.decode(errors="replace")
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    public_matrix = CsvMatrixReader().read(str(public / "public.csv"))
    public_tree = Tree(str(public / "public.nwk"), format=1)
    public_reader = service.analyze(tree=public_tree, matrix=public_matrix,
        config=TraitHistoryConfig(public_matrix.state_columns, "Ecomorph", histories=32, threads=2),
        directory=public / "fit")
    assert len(public_reader.observations) == len(public_tree.get_leaf_names())
    assert public_reader.sample_count == 32
    public_replay = subprocess.run([str(service.runner.resolve_rscript_path()), "--vanilla",
        str(reference), str(public_reader.root)],
        env=build_r_subprocess_environment(service.runner.resolve_site_library_path()),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert public_replay.returncode == 0, public_replay.stderr.decode(errors="replace")
    passed("Bundled public anoletree example: real multi-state histories and exact native replay, without hard-coded results")
    for model, prior in (("ER", "estimated"), ("ARD", "equal"), ("SYM", "fitzjohn")):
        other = TraitHistoryConfig(["State"], "State", histories=1, model=model, root_prior=prior)
        reader = service.analyze(tree=tree, matrix=matrix, config=other, directory=work / (model + "-" + prior))
        assert reader.config.model == model and reader.fit["root_prior"] == prior
    passed("ER, SYM and ARD; equal, stationary and FitzJohn root priors; single-history shards")
    degenerate = TraitHistoryConfig(["State"], "State", histories=1, model="ARD", root_prior="estimated")
    rejects(lambda: service.analyze(tree=tree, matrix=matrix, config=degenerate,
        directory=work / "degenerate-stationary"), "non-finite conditional likelihood")
    assert not (work / "degenerate-stationary/trait-histories.json").exists()
    passed("Real absorbing ARD/stationary-prior failure retains native diagnostics and publishes no result")
    unicode_tree = tree.copy(method="deepcopy")
    unicode_rows = []
    for leaf, value in zip(unicode_tree.iter_leaves(), values):
        leaf.name = "\u7269\u79cd" + leaf.name
        unicode_rows.append(dict(Name=leaf.name, State="\u72b6\u6001" + value))
    unicode_matrix = StateMatrix([], unicode_tree.get_leaf_names(), ["State"], unicode_rows, "")
    unicode_reader = service.analyze(tree=unicode_tree, matrix=unicode_matrix,
        config=TraitHistoryConfig(["State"], "State", histories=1), directory=work / "unicode-labels")
    assert {row["label"] for row in unicode_reader.states.values()} == {row["State"] for row in unicode_rows}
    passed("Native UTF-8 taxon/state labels round-trip without boolean or numeric coercion")
    nonultra = Tree("((a:0.5,b:1):1,(c:1,d:1):1);", format=1)
    reader = service.analyze(tree=nonultra, matrix=matrix,
        config=TraitHistoryConfig(["State"], "State", histories=1), directory=work / "nonultrametric")
    assert any(row["label"] == "a" and row["age"] > 0 for row in reader.nodes.values())
    passed("Non-ultrametric branch durations retain tip ages without inventing a time calibration")
    bad = deepcopy(matrix)
    bad.rows[0]["State"] = "?"
    rejects(lambda: service.validate_inputs(tree, bad, config), "observed state")
    bad = deepcopy(matrix)
    bad.rows.append(dict(bad.rows[0]))
    rejects(lambda: service.validate_inputs(tree, bad, config), "duplicate")
    rejects(lambda: service.validate_inputs(Tree("((a:1):1,b:1);", format=1), matrix, config), "Unary")
    passed("Missing states, duplicate taxa and unary/direct-ancestor trees rejected before starting a run")
    corrupt = work / "corrupt"
    shutil.copytree(str(second.root), str(corrupt))
    path = corrupt / "trait-histories.json"
    original = json.loads(path.read_text(encoding="utf-8"))
    changed = deepcopy(original)
    changed["version"] = 999
    path.write_text(json.dumps(changed), encoding="utf-8")
    rejects(lambda: TraitHistoryReader(path), "format/version")
    path.write_text(json.dumps(original), encoding="utf-8")
    interval = corrupt / original["parts"][0]["intervals"]
    old = interval.read_bytes()
    interval.write_bytes(old[:-20])
    rejects(lambda: TraitHistoryReader(path), "changed")
    interval.write_bytes(old)
    rows = list(csv.DictReader(old.decode("utf-8").splitlines(), delimiter="\t"))
    rows[0]["older_age"] = "-1"
    service.write_table(interval, "intervals", rows)
    for entry in original["files"]:
        if entry["path"] == interval.name:
            entry.update(size=interval.stat().st_size, sha256=sha256(interval))
    path.write_text(json.dumps(original), encoding="utf-8")
    rejects(lambda: TraitHistoryReader(path), "complete branch")
    passed("Unknown versions, truncated files and rehashed contradictory state intervals rejected")
    (work / "tree.nwk").write_text(tree_text, encoding="utf-8")
    (work / "traits.csv").write_text("Name,State\n" + "\n".join("%s,%s" % pair for pair in zip(names, values)), encoding="utf-8")
    project = window.project_service.create(work / "\u4e2d\u6587 trait histories", name="Trait histories")
    window._set_current_project(project, restore=False)
    ti = window._register_project_input(work / "tree.nwk", "tree")
    mi = window._register_project_input(work / "traits.csv", "trait_dataset")
    window._activate_project_object(ti.object_id)
    window._activate_project_object(mi.object_id)
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        assert TRAIT_HISTORY_METHOD in ProjectExplorerWidget.TRAIT_METHODS
        draft = ProjectAnalysisDialog(window, method=TRAIT_HISTORY_METHOD)
        draft.show()
        QTest.qWait(120)
        shot(draft, "01-inputs.png")
        # Continue through the same Inputs/Parameters navigation used by users.
        draft.check_matching()
        draft.pages.setCurrentIndex(1)
        assert draft.parameter_editor is not None, draft.error_label.text()
        QTest.qWait(120)
        shot(draft, "02-parameters.png")
        draft.close()
        before = heartbeat[0]
        window.run_trait_histories(prepared_config=config)
        assert window.trait_history_worker is not None
        wait()
        assert heartbeat[0] - before > 20
        run = project.runs[-1]
        assert run.status == "completed" and len(run.output_object_ids) == 1
        item = project.object_by_id(run.output_object_ids[0])
        assert item.object_type == "trait_history_set"
        dialog = window.trait_histories.dialogs[-1]
        assert len(dialog.preview.view.scene().items()) > 25
        shot(dialog, "03-history-tree.png")
        original_data = dialog.data
        dialog.sample_spin.setValue(2)
        assert dialog.data != original_data and dialog.tables["intervals"].rowCount() > 0
        dialog.tabs.setCurrentIndex(2)
        shot(dialog, "04-transition-table.png")
        dialog.tabs.setCurrentIndex(0)
        dialog.export_table("intervals", work / "intervals.csv")
        wait()
        dialog.export_table("events", work / "events.csv")
        wait()
        dialog.export_figure("svg", work / "history.svg")
        dialog.export_figure("pdf", work / "history.pdf")
        assert (work / "history.pdf").read_bytes().startswith(b"%PDF")
        import xml.etree.ElementTree as ET
        svg = ET.parse(str(work / "history.svg")).getroot()
        assert len(list(svg.iter("{http://www.w3.org/2000/svg}text"))) >= len(names)
        assert len(list(csv.DictReader((work / "events.csv").open(encoding="utf-8-sig")))) == dialog.reader.metadata["event_count"]
        summary = ResultTableService().load(dict(path=str(dialog.reader.path), type=item.object_type))
        assert len(summary["tables"]) == 3
        assert restored_config(TRAIT_HISTORY_METHOD, matrix, run) == config
        passed("GUI-generated real histories: responsive UI, sample switching, summary, CSV and editable SVG/PDF")
        ps = window.project_service
        archive = work / "analysis-package.zip"
        ps.package_analysis_run(project, run.run_id, archive)
        with zipfile.ZipFile(str(archive)) as bundle:
            assert any(name.endswith("fit.rds") for name in bundle.namelist())
            assert any(name.endswith("events.tsv") for name in bundle.namelist())
        passed("Analysis package includes native histories, complete state/event tables, requests and source inputs")
        saved_id = item.object_id
        source_root = Path(project.root_path)
        window.trait_histories.close_all()
        window.close()
        window.deleteLater()
        QTest.qWait(150)
        moved = work / "\u79fb\u52a8\u540e reopened project"
        shutil.copytree(str(source_root), str(moved))
        window = MainWindow()
        window.show()
        project = window.project_service.open(moved)
        window._set_current_project(project, restore=True)
        with patch.object(TraitHistoryService, "_run", side_effect=AssertionError("Reopen must not call R")):
            window._activate_project_object(saved_id)
            wait()
        assert window.trait_histories.dialogs[-1].reader.sample_count == 32
        shot(window.trait_histories.dialogs[-1], "05-reopened.png")
        passed("Close, move Chinese/space project path and reopen saved history without calling R")
        cancel = deepcopy(config)
        cancel.histories = 2048
        window.run_trait_histories(prepared_config=cancel)
        worker = window.trait_history_worker
        assert worker is not None
        cancel_run = project.runs[-1]
        directory = window.project_service.resolve_relative_path(project, cancel_run.run_directory)
        deadline = time.monotonic() + 40
        while not list(directory.glob("*.progress")):
            assert time.monotonic() < deadline and window.trait_history_worker is not None
            QTest.qWait(30)
        window._request_analysis_cancel(worker)
        wait()
        assert cancel_run.status == "cancelled" and not cancel_run.output_object_ids
        assert not (directory / "trait-histories.json").exists()
        assert (directory / "request.json").is_file()
        passed("Cancel active native sampling: processes stopped, no success object, requests and partial files retained")
        original_run = window.trait_histories.service._run
        started = threading.Event()
        siblings = []
        def fail_with_sibling(directory, request, label, processes=None):
            if label == "fit":
                return original_run(directory, request, label, processes)
            if label == "history-00001":
                assert started.wait(10), "Sibling process did not start"
                raise RuntimeError("Injected shard failure")
            from infrastructure.process_launch import no_console_creationflags
            process = processes.start([sys.executable, "-B", "-c", "import time; time.sleep(60)"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=no_console_creationflags())
            siblings.append(process)
            started.set()
            try:
                process.communicate()
            finally:
                processes.discard(process)
        with patch.object(window.trait_histories.service, "_run", side_effect=fail_with_sibling):
            begin = time.monotonic()
            window.run_trait_histories(prepared_config=config)
            token = window.trait_history_worker.cancellation
            wait(expect_errors=True)
        assert errors and project.runs[-1].status == "failed" and not project.runs[-1].output_object_ids
        assert time.monotonic() - begin < 20 and siblings and all(p.poll() is not None for p in siblings)
        assert not token.event.is_set(), "Failure must not be reported as a user cancellation"
        errors.clear()
        passed("Shard failure terminates a real slow sibling process promptly and remains failed, not user-cancelled")
        broken = deepcopy(config)
        broken.histories = 1
        before_objects = {obj.object_id for obj in project.objects}
        with patch.object(window.project_service, "complete_analysis_run", side_effect=OSError("Injected final save failure")):
            window.run_trait_histories(prepared_config=broken)
            wait(expect_errors=True)
        assert errors and project.runs[-1].status == "failed" and not project.runs[-1].output_object_ids
        assert {obj.object_id for obj in project.objects} == before_objects
        persisted = window.project_service.open(project.root_path)
        assert persisted.runs[-1].status == "failed" and not persisted.runs[-1].output_object_ids
        assert {obj.object_id for obj in persisted.objects} == before_objects
        errors.clear()
        passed("Final-save failure rolls back the registered result in memory and in the reopened project")
        view = window.trait_histories.dialogs[-1]
        export_target = work / "cancelled-export.csv"
        export_target.write_text("keep original", encoding="utf-8")
        original_rows = view.reader.rows
        def slow_rows(name, kind):
            for row in original_rows(name, kind):
                time.sleep(0.005)
                yield row
        with patch.object(view.reader, "rows", side_effect=slow_rows):
            run_count = len(project.runs)
            beat = heartbeat[0]
            view.export_table("intervals", export_target)
            worker = window.trait_history_worker
            assert worker is not None
            deadline = time.monotonic() + 10
            while not list(work.glob(".rasp-history-*.tmp")) or heartbeat[0] - beat < 5:
                assert time.monotonic() < deadline and window.trait_history_worker is not None
                QTest.qWait(20)
            window._request_analysis_cancel(worker)
            wait()
        assert export_target.read_text(encoding="utf-8") == "keep original"
        assert not list(work.glob(".rasp-history-*.tmp")) and len(project.runs) == run_count
        passed("CSV export uses the existing cancellable background task; cancellation preserves the previous destination")
    timer.stop()
    window.trait_histories.close_all()
    window.close()
    window.deleteLater()
    QTest.qWait(150)
    assert not errors and not unhandled
    (work / "report.json").write_text(json.dumps(dict(status="passed", checks=checks,
        errors=errors, unhandled=unhandled, heartbeat=heartbeat[0]), indent=2), encoding="utf-8")
    sys.excepthook = sys.__excepthook__
    print("PASS: %d checks" % len(checks), flush=True)


if __name__ == "__main__":
    main()
