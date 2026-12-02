"""Real saved R/Rust histories, fresh R traits/DTT, and Qt link regressions."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
import zipfile
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--audit", default="D:/RASP5_Rust_R_Full_Audit/20260929")
    args = parser.parse_args()
    work, audit = Path(args.workdir).resolve(), Path(args.audit)
    if work.drive.upper() != "D:" or work.exists():
        parser.error("Use a new dedicated D: evidence directory.")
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
    from PyQt5.QtCore import Qt, QTimer, QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from ete3 import Tree
    from application.services.analysis_link_service import AnalysisLinkService
    from application.services.result_table_service import ResultTableService
    from domain.models.phytools_config import PhytoolsConfig
    from gui.main_window import MainWindow
    from gui.dialogs.bsm_event_table_dialog import BSMEventTableDialog
    from infrastructure.biogeobears.biogeobears_bsm_event_parser import BioGeoBEARSBSMEventParser
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    window = MainWindow()
    project = window.project_service.create(work / "\u4e2d\u6587 linked project", name="Linked histories and traits")
    window._set_current_project(project, restore=False)
    window.show()
    ps, service = window.project_service, window.analysis_links.service
    checks, errors, unhandled = [], [], []
    def record_error(kind, exc, tb):
        message = "".join(traceback.format_exception(kind, exc, tb))
        unhandled.append(message)
        (work / "failure.log").write_text(message + "\nDialogs: " + repr(errors), encoding="utf-8")
        print(message + "\nDialogs: " + repr(errors), flush=True)
    sys.excepthook = record_error
    heartbeat = [0]
    timer = QTimer()
    timer.setInterval(15)
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start()

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors, unhandled=unhandled,
            heartbeat=heartbeat[0]), indent=2), encoding="utf-8")

    def wait():
        deadline = time.monotonic() + 120
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline, "Task timeout"
            QTest.qWait(40)
        QTest.qWait(120)
        assert not errors and not unhandled, (errors, unhandled)

    def rejects(function, text=""):
        try:
            function()
        except (ValueError, KeyError, FileNotFoundError, RuntimeError) as exc:
            assert text in str(exc), str(exc)
            return
        raise AssertionError("Expected rejection: " + text)

    def click(button):
        assert button.isVisible() and button.isEnabled(), button.text()
        QTest.mouseClick(button, Qt.LeftButton)
        QTest.qWait(80)

    def shot(widget, filename):
        QTest.qWait(80)
        assert widget.grab().save(str(work / filename))

    tree_path = audit / "fits/toy_DIVALIKE_include/r/input_tree.nwk"
    (work / "traits.csv").write_text("Name,Size,State\n" + "\n".join(
        "t%d,%d,%s" % (i, i * i + 1, "X" if i % 3 else "Y") for i in range(1, 9)), encoding="utf-8")
    tree_item = window._register_project_input(tree_path, "tree")
    matrix_item = window._register_project_input(work / "traits.csv", "trait_dataset")
    window._activate_project_object(tree_item.object_id)
    window._activate_project_object(matrix_item.object_id)
    cases = {}
    source = audit / "bsm_fixed/DIVALIKE_include"
    for name, folder, kind, filename in (("rust", "rust_bsm", "biogeo_rs_bsm", "metadata.tsv"),
                                         ("r", "r/bsm", "bsm_event_set", "bsm_summary.json")):
        run = ps.begin_analysis_run(project, name + " history fixture", [tree_item.object_id])
        directory = ps.resolve_relative_path(project, run.run_directory) / "histories"
        shutil.copytree(str(source / folder), str(directory))
        metadata = {"bsm_directory": ps.relative_path(project, directory)}
        if name == "r":
            metadata["source_file_manifest"] = ps.build_file_manifest(project,
                [directory / "bsm_clado_events.csv", directory / "bsm_ana_events.csv"])
        item = ps.register_result_object(project, run.run_id, object_type=kind,
            name=name + " actual BSM (512 histories)", result_path=directory / filename, metadata=metadata)
        ps.complete_analysis_run(project, run.run_id)
        cases[name] = item

    with patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        window.run_phytools(prepared_config=PhytoolsConfig(["Size", "State"], trait_column="Size", continuous_transform="log10"))
        wait()
        continuous = project.object_by_id(project.runs[-1].output_object_ids[0])
        window.run_ape(prepared_config=PhytoolsConfig(["Size", "State"], trait_column="State", method="ACE_ER"))
        wait()
        discrete = project.object_by_id(project.runs[-1].output_object_ids[0])
        passed("Fresh fastAnc continuous and ace discrete reconstructions from the actual BSM input tree")
        r_context, rust_context = service.bsm(project, cases["r"].object_id), service.bsm(project, cases["rust"].object_id)
        service.compatible(r_context.graph, rust_context.graph)
        service.compatible(rust_context.graph, service.trait(project, continuous.object_id).graph)
        service.compatible(rust_context.graph, service.trait(project, discrete.object_id).graph)
        passed("R and Rust effective-tree dictionaries match both trait reconstructions")
        graph = service.tree_graph(Tree("((a:1,b:1):1,(c:1,d:1):1);", format=1))
        service.compatible(graph, service.tree_graph(Tree("((d:1,c:1):1,(b:1,a:1):1);", format=1)))
        for text, expected in (("((a:2,b:2):2,(c:2,d:2):2);", "branch lengths"),
                               ("((a:1,c:1):1,(b:1,d:1):1);", "topology"),
                               ("((a:1,b:1):1,(c:1,e:1):1);", "taxon sets")):
            rejects(lambda: service.compatible(graph, service.tree_graph(Tree(text, format=1))), expected)
        rejects(lambda: service.tree_graph(Tree("((a:1,a:1):1,(c:1,d:1):1);", format=1)), "Taxon names")
        passed("Rotation accepted; different taxa, topology, scaling and duplicated labels rejected")

        window._open_project_biogeo_rs_bsm_events(cases["rust"])
        events = window._biogeo_rs_bsm_events_dialog
        events.scope_combo.setCurrentIndex(events.scope_combo.findData("anagenetic"))
        events.refresh()
        selected = next(i for i in range(events.table.rowCount())
            if len(service.event(rust_context, events.table.item(i, 0).data(Qt.UserRole))["taxa"]) >= 2)
        events.table.setCurrentCell(selected, 0)
        event = events.selected_link_event()
        normalized = service.event(rust_context, event)
        assert normalized["selection_basis"] == "branch_descendants"
        click(events.link_button)
        link = window.analysis_links.dialogs[-1]
        link.trait_combo.setCurrentIndex(link.trait_combo.findData(continuous.object_id))
        assert link.tree_button.isEnabled() and link.dtt_button.isEnabled()
        shot(link, "rust_link.png")
        click(link.tree_button)
        view = window.current_result_window
        assert view.current_selected_clade_key == "|".join(normalized["taxa"])
        click(link.dtt_button)
        panel = view.dtt_panel
        assert panel.source is view.current_result and not panel.busy
        config = panel.editor._collect_config()
        assert config.groups[-1]["taxa"] == normalized["taxa"] and not config.scope_taxa
        assert config.oldest_slice == rust_context.graph.height and config.youngest_slice == 0
        assert not any(run.method == "DTT" for run in project.runs)
        panel.editor.step_spin.setValue(0.1)
        panel.editor.bootstrap_spin.setValue(30)
        panel.editor.threads_spin.setValue(2)
        click(panel.run_button)
        wait()
        assert len(panel.results) == 1
        prior_ids = list(panel.results)
        click(link.dtt_button)
        assert list(panel.results) == prior_ids and not panel.busy
        shot(view, "linked_dtt.png")
        passed("BSM event selects exact descendant node; real DTT runs via existing worker; repeat link preserves saved result")

        click(link.save_button)
        wait()
        saved = next(item for item in project.objects if item.object_type == "analysis_link")
        payload = service.read(project, saved)
        assert payload["event"]["taxa"] == normalized["taxa"]
        run = project.run_by_id(saved.generated_by_run_id)
        assert set(run.input_object_ids) == {continuous.object_id, cases["rust"].object_id}
        detail = ResultTableService().load(dict(type="analysis_link", path=str(ps.verify_object_path(project, saved)), root=project.root_path))
        assert detail["tables"][0]["rows"]
        passed("Link saves event, shared window, dependency IDs and source fingerprints; workspace table reloads")

        archive = work / "linked-analysis.zip"
        ps.package_analysis_run(project, saved.generated_by_run_id, archive)
        with zipfile.ZipFile(str(archive)) as package:
            names = package.namelist()
            assert any(name.endswith("analysis-link.json") for name in names)
            assert all(any(name.endswith(entry["path"]) for name in names) for entry in payload["source_files"])
        assert all(entry["size"] >= 0 for entry in payload["source_files"])
        passed("Existing analysis-package exporter includes link, trait inputs and complete history source manifest")

        event_file = next(path for path in rust_context.paths if path.name == "anagenetic_events.tsv")
        original_events = event_file.read_bytes()
        try:
            event_file.write_bytes(original_events.splitlines(keepends=True)[0])
            rejects(lambda: service.build(project, cases["rust"].object_id, continuous.object_id,
                                           event, 0, rust_context.graph.height))
        finally:
            event_file.write_bytes(original_events)
        fabricated = dict(event, sample="999999999")
        rejects(lambda: service.build(project, cases["rust"].object_id, continuous.object_id,
                                       fabricated, 0, rust_context.graph.height), "no longer present")
        passed("Native deep inspection rejects truncated histories; a valid branch/time cannot legitimize an absent event")

        events.table.setCurrentCell(-1, -1)
        QTest.qWait(30)
        assert link.event is None and not link.save_button.isEnabled() and view.current_selected_clade_key == ""
        events.table.setCurrentCell(selected, 0)
        link.trait_combo.setCurrentIndex(link.trait_combo.findData(discrete.object_id))
        assert link.tree_button.isEnabled() and not link.dtt_button.isEnabled()
        click(link.tree_button)
        assert window.current_result_window.current_selected_clade_key == "|".join(normalized["taxa"])
        passed("Selection clears correctly; discrete trait tree links without offering continuous DTT")

        lower, upper = 0.5000000000123456, 2.5000000000123456
        link.youngest_edit.setText("%.17g" % lower)
        link.oldest_edit.setText("%.17g" % upper)
        click(link.filter_button)
        assert events.link_time_window() == (lower, upper)
        assert link.event is not None and link.event["taxa"] == normalized["taxa"]
        assert all(lower <= events.table.item(i, 0).data(Qt.UserRole)["age"] <= upper
                   for i in range(events.table.rowCount()))
        link.youngest_edit.setText("2.8")
        link.oldest_edit.setText("3")
        click(link.filter_button)
        assert link.event is None and not link.save_button.isEnabled()
        assert window.current_result_window.current_selected_clade_key == ""
        for scope in ("anagenetic", "cladogenetic"):
            for row in events.reader.event_rows(scope):
                service.event(rust_context, row)
        passed("Shared event window retains an included selection, clears an excluded one; all Rust split/branch events map")

        directory = ps.resolve_relative_path(project, cases["r"].metadata["bsm_directory"])
        r_events = BioGeoBEARSBSMEventParser().parse(output_json_path=source / "r/bgb_result.json", bsm_dir=directory)
        for row in r_events.events:
            service.event(r_context, row)
        r_view = BSMEventTableDialog(r_events, parent=window)
        window.analysis_links.attach(r_view, cases["r"].object_id)
        r_view.show()
        for column, order in ((2, Qt.AscendingOrder), (4, Qt.DescendingOrder)):
            r_view.events_table.sortItems(column, order)
            r_view._apply_filters()
            for i in range(r_view.events_table.rowCount()):
                row = r_view.events_table.item(i, 0).data(Qt.UserRole)
                expected = (row.event_scope, row.sample_id,
                            "" if row.time is None else "%.6g" % float(row.time),
                            row.node, row.branch, row.event_type)
                assert all(r_view.events_table.item(i, c).text() == str(value)
                           for c, value in enumerate(expected)), (i, expected)
        index = next(i for i in range(r_view.events_table.rowCount())
                     if r_view.events_table.item(i, 0).data(Qt.UserRole).event_scope == "anagenetic"
                     and len(service.event(r_context, r_view.events_table.item(i, 0).data(Qt.UserRole))["taxa"]) >= 2)
        r_view.events_table.setCurrentCell(index, 0)
        r_selected = r_view.selected_link_event()
        r_bounds = (max(0, r_selected.time - 0.1234567890123456),
                    min(r_context.graph.height, r_selected.time + 0.1234567890123456))
        r_view.set_link_time_window(*r_bounds)
        assert r_view.link_time_window() == r_bounds
        assert r_view.selected_link_event() == r_selected
        assert r_view.events_table.item(r_view.events_table.currentRow(), 2).text() == "%.6g" % r_selected.time
        passed("R event sorting and filtered reselection retain the exact visible event payload")
        click(r_view.link_button)
        r_link = window.analysis_links.dialogs[-1]
        r_link.trait_combo.setCurrentIndex(r_link.trait_combo.findData(continuous.object_id))
        assert r_link.tree_button.isEnabled()
        shot(r_link, "r_link.png")
        click(r_link.save_button)
        wait()
        passed("Every real R BSM event maps; R event table uses the same saved-link flow")

        bad = deepcopy(payload)
        bad["version"] = 99
        rejects(lambda: service.validate_saved(project, bad), "version")
        bad["version"] = True
        rejects(lambda: service.validate_saved(project, bad), "version")
        rejects(lambda: service.build(project, cases["rust"].object_id, continuous.object_id, event, 0, float("nan")), "window")
        changed = ps.resolve_relative_path(project, project.run_by_id(continuous.generated_by_run_id).run_directory) / "tree.nwk"
        original = changed.read_bytes()
        try:
            changed.write_bytes(original + b"\n")
            rejects(lambda: service.read(project, saved), "source changed")
        finally:
            changed.write_bytes(original)
        passed("Unknown link version, invalid window and changed native input rejected")

        # Slow cancellable read exercises the normal task button without publishing a partial link.
        from infrastructure.task_cancellation import check_cancelled
        count = len([obj for obj in project.objects if obj.object_type == "analysis_link"])
        def slow_read():
            for unused in range(200):
                check_cancelled()
                time.sleep(0.01)
            return payload
        before = heartbeat[0]
        window.analysis_links._background(slow_read, lambda value: service.save(project, value, validated=True))
        QTest.qWait(120)
        window._request_analysis_cancel(window.analysis_link_worker)
        wait()
        assert heartbeat[0] > before
        assert len([obj for obj in project.objects if obj.object_type == "analysis_link"]) == count
        passed("Source validation stays responsive and cancellation creates no partial saved link")

        # A real hidden child process stands in for a slow native deep inspection.
        from infrastructure.task_cancellation import cancellable_run
        def slow_inspection(command, **kwargs):
            assert "bsm-inspect" in command and "--deep" in command
            return cancellable_run([sys.executable, "-B", "-c", "import time; time.sleep(60)"], **kwargs)
        with patch("application.services.analysis_link_service.cancellable_run", side_effect=slow_inspection):
            window.analysis_links._background(
                lambda: service.build(project, cases["rust"].object_id, continuous.object_id,
                                      event, 0, rust_context.graph.height),
                lambda value: service.save(project, value, validated=True))
            worker = window.analysis_link_worker
            deadline = time.monotonic() + 15
            while not worker.cancellation._processes:
                assert time.monotonic() < deadline, "Inspection child did not start"
                QTest.qWait(20)
            children = list(worker.cancellation._processes)
            started = time.monotonic()
            window._request_analysis_cancel(worker)
            wait()
            assert time.monotonic() - started < 10
            assert all(child.poll() is not None for child in children)
        assert len([obj for obj in project.objects if obj.object_type == "analysis_link"]) == count
        passed("Cancellation terminates the real inspection child process and publishes no partial link")

        window.close()
        QTest.qWait(120)
        relocated = work / "\u79fb\u52a8 project"
        shutil.copytree(project.root_path, str(relocated))
        window = MainWindow()
        project = ps.open(relocated)
        window._set_current_project(project, restore=False)
        window.show()
        window._activate_project_object(saved.object_id)
        wait()
        restored = window.analysis_links.dialogs[-1]
        assert restored.event["taxa"] == normalized["taxa"] and restored.tree_button.isEnabled()
        click(restored.tree_button)
        assert window.current_result_window.current_selected_clade_key == "|".join(normalized["taxa"])
        shot(restored, "reopened_link.png")
        passed("Closed and reopened after Chinese-path project relocation; original linkage and tree selection restored")
        window.close()
    timer.stop()
    print("Completed %d checks" % len(checks), flush=True)


if __name__ == "__main__":
    main()
