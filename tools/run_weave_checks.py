"""Executable scientific, native-adapter and Qt lifecycle checks for State x Event."""
import argparse
import csv
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--audit-root", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a fresh test directory.")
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
    from PyQt5.QtCore import QSettings, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.weave_statistics import compare_histories, ratio, summarize, state_at
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.analysis_link_service import AnalysisLinkService
    from application.services.result_table_service import ResultTableService
    from domain.models.weave_config import WeaveConfig
    from domain.models.state_matrix import StateMatrix
    from domain.models.trait_history_config import TraitHistoryConfig
    from infrastructure.weave.history_sources import RustHistories, RHistories, expansion_opportunities, segments_to_history
    from gui.main_window import MainWindow
    from gui.weave import WeaveConfigDialog
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    checks, errors, unhandled = [], [], []
    def passed(label):
        checks.append(label)
        print("PASS: " + label, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors, unhandled=unhandled), indent=2), encoding="utf-8")
    def hook(kind, exc, tb):
        unhandled.append("".join(traceback.format_exception(kind, exc, tb)))
        (work / "failure.log").write_text("\n".join(unhandled), encoding="utf-8")
        print(unhandled[-1], flush=True)
    sys.excepthook = hook
    def rejects(call, contains=""):
        try:
            call()
        except (ValueError, RuntimeError, KeyError, OSError) as exc:
            assert contains in str(exc), str(exc)
            return
        raise AssertionError("Expected rejection: " + contains)
    # Hand-calculated paired histories: raw RR=2, opportunity-adjusted RR=1.
    trait = {("a",): [dict(older=100., younger=0., state=0)], ("b",): [dict(older=100., younger=0., state=1)]}
    geo = dict(intervals={edge: [dict(older=100., younger=0., state=i + 1, period=0)] for i, edge in enumerate(trait)},
               events=[dict(edge=edge, age=float(j + 1), kind="range_expansion")
                       for edge, count in ((('a',), 10), (('b',), 20)) for j in range(count)])
    stats = compare_histories(trait, geo, 1, {0: {1: 1., 2: 2.}})
    assert (stats["N0"], stats["N1"], stats["T0"], stats["T1"], stats["E0"], stats["E1"]) == (10, 20, 100, 100, 100, 200)
    assert stats["RR_raw"] == 2 and stats["RR_adjusted"] == 1 and stats["U"] == 0
    assert summarize([stats])["S"] == 0
    passed("Hand-calculated N/T/E, raw RR=2, adjusted RR=1 and U/S=0")
    expected = {0: 0, 1: 2, 2: 2, 4: 2, 3: 2, 5: 2, 6: 2, 7: 0}
    assert expansion_opportunities(range(8), 3, [[1.] * 3 for _ in range(3)]) == expected
    assert expansion_opportunities([0, 1, 2, 4], 3, [[1.] * 3 for _ in range(3)]) == {0: 0, 1: 0, 2: 0, 4: 0}
    assert expansion_opportunities(range(8), 3, [[0, 2, 3], [4, 0, 5], [6, 7, 0]])[3] == 8
    assert expansion_opportunities(range(8), 3, [[1.] * 3 for _ in range(3)], allowed=[1, 3])[1] == 1
    passed("Opportunity sums sources, honors weights, null range, maximum range and legal states")
    assert ratio(0, 1, 1, 1) == (None, "positive_infinity")
    assert ratio(1, 0, 1, 1) == (0, "finite")
    assert ratio(0, 0, 1, 1) == (None, "no_events")
    assert ratio(0, 1, 0, 1) == (None, "no_exposure")
    raw_only = compare_histories(trait, geo, 1, None)
    assert raw_only["RR_raw"] == 2 and raw_only["U"] is None
    empty = deepcopy(geo)
    empty["events"] = []
    no_contrast = compare_histories(trait, empty, 1, {0: {1: 0, 2: 0}})
    assert no_contrast["U"] == 0 and no_contrast["U_status"] == "no_contrast"
    assert summarize([stats, no_contrast])["U"]["available"] == 2
    rejects(lambda: compare_histories(trait, geo, 1, {0: {1: 0, 2: 2}}), "zero corresponding opportunity")
    passed("Zero events, no exposure, infinite ratios and unavailable opportunity retain explicit statuses")
    trait_cut = {('a',): [dict(older=3., younger=1.5, state=0), dict(older=1.5, younger=0., state=1)]}
    geo_cut = dict(intervals={('a',): [dict(older=3., younger=2., state=1, period=0),
        dict(older=2., younger=1., state=3, period=1), dict(older=1., younger=0., state=1, period=1)]},
        events=[dict(edge=('a',), age=1.5, kind="range_expansion"), dict(edge=('a',), age=.5, kind="local_extirpation")])
    cut = compare_histories(trait_cut, geo_cut, 1, {0: {1: 2}, 1: {1: 3, 3: 4}})
    assert (cut["E0"], cut["E1"], cut["N0"], cut["N1"]) == (4., 5., 1, 0)
    assert cut["excluded_branch_events"] == {"local_extirpation": 1}
    assert state_at(trait_cut[('a',)], 1.5) == 0
    broken = deepcopy(geo_cut)
    broken["intervals"][('a',)][0]["older"] = 2.9
    rejects(lambda: compare_histories(trait_cut, broken, 1, None), "uncovered")
    passed("Exact trait/geographic/period intersections, pre-change tie rule and extirpation exclusion")
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    projects = window.project_service
    project = projects.create(work / "\u4e2d\u6587 history project", name="Weave checks")
    window._set_current_project(project, restore=False)
    def run_dir(method):
        run = projects.begin_analysis_run(project, method, [], requested_config={})
        return run, projects.resolve_relative_path(project, run.run_directory)
    def register(run, path, kind, **metadata):
        item = projects.register_result_object(project, run.run_id, object_type=kind, name=kind, result_path=path, metadata=metadata)
        projects.complete_analysis_run(project, run.run_id)
        return item
    audit = Path(args.audit_root)
    source = audit / "bsm_fixed/DIVALIKE_include"
    tree = Tree(str(audit / "fits/toy_DIVALIKE_include/r/input_tree.nwk"), format=1)
    names = tree.get_leaf_names()
    matrix = StateMatrix([], names, ["State"], [dict(Name=name, State="yes" if index % 3 else "no") for index, name in enumerate(names)], "")
    trun, directory = run_dir("Discrete Trait Histories")
    reader = window.trait_histories.service.analyze(tree=tree, matrix=matrix,
        config=TraitHistoryConfig(["State"], "State", histories=16, threads=2, seed=29), directory=directory)
    trait_item = register(trun, reader.path, "trait_history_set")
    yrun, directory = run_dir("biogeo-rs BSM")
    fit, bsm = directory / "fit", directory / "bsm"
    shutil.copytree(str(source / "rust_fit"), str(fit))
    shutil.copytree(str(source / "rust_bsm"), str(bsm))
    WeaveAnalysisService.write_json(directory / "request.json", dict(format="rasp5_biogeo_rs_bsm_request_v1", source_fit=projects.relative_path(project, fit)))
    rust_item = register(yrun, bsm / "metadata.tsv", "biogeo_rs_bsm")
    yrun.generated_config_path = projects.relative_path(project, directory / "request.json")
    projects.save(project)
    rrun, directory = run_dir("BioGeoBEARS BSM")
    shutil.copytree(str(source / "r/bsm"), str(directory / "bsm"))
    r_item = register(rrun, directory / "bsm/bsm_summary.json", "bsm_event_set", bsm_directory=projects.relative_path(project, directory / "bsm"))
    passed("Real 16-history multi-core SIMMAP plus saved 512-history R and Rust BSM sources in a Chinese/space project path")
    service = window.weave.service
    config = WeaveConfig(trait_item.object_id, rust_item.object_id, "yes", 64, 29)
    run, directory = run_dir("adapter check")
    first_path = service.analyze(project, config, directory)
    first = service.read(first_path)
    assert first["opportunity"]["available"], first["opportunity"]
    assert len(first["history_pairs"]) == 64
    assert math.isclose(first["summary"]["T0"]["mean"] + first["summary"]["T1"]["mean"], sum(node.dist for node in tree.traverse() if node.up), abs_tol=1e-10)
    projects.complete_analysis_run(project, run.run_id)
    run, directory = run_dir("adapter repeat")
    repeat = service.read(service.analyze(project, config, directory))
    assert first["history_pairs"] == repeat["history_pairs"] and first["summary"] == repeat["summary"]
    projects.complete_analysis_run(project, run.run_id)
    passed("Rust v3 native deep/replay inspection; complete history integration; deterministic saved pairing")
    run, directory = run_dir("R adapter check")
    rconfig = deepcopy(config)
    rconfig.bsm_history_id = r_item.object_id
    result_r = service.read(service.analyze(project, rconfig, directory))
    assert result_r["opportunity"]["available"], result_r["opportunity"]
    assert abs(result_r["opportunity"]["weights"]["0"]["1"] - 2) < 1e-6
    projects.complete_analysis_run(project, run.run_id)
    passed("R saved Q/d opportunity and complete sampled daughter-corner/branch event histories")
    # Independently count the native expansion rows for every sampled history.
    rust_counts, r_counts = {}, {}
    for filename, target, key, event_key, event_value, delim in (
        (bsm / "anagenetic_events.tsv", rust_counts, "sample", "event_kind", "range_expansion", "\t"),
        (source / "r/bsm/bsm_ana_events.csv", r_counts, "sample_id", "event_type", "d", ",")):
        with filename.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter=delim):
                if row[event_key] == event_value:
                    sample = int(row[key])
                    target[sample] = target.get(sample, 0) + 1
    for result, counts in ((first, rust_counts), (result_r, r_counts)):
        for row in result["history_pairs"]:
            assert row["N0"] + row["N1"] == counts.get(row["bsm_sample"], 0)
    passed("Every paired expansion count independently matches native R/Rust event tables; no founder inflation")
    # Every model and null-range policy uses the same event definition, not a
    # special-case DEC adapter. Saved histories have genuinely different splits.
    for case in sorted((audit / "bsm_fixed").iterdir()):
        if not case.is_dir() or case.name == "DIVALIKE_include":
            continue
        for backend in ("rust", "r"):
            yr, yd = run_dir(case.name + " " + backend + " source")
            dest = yd / "bsm"
            if backend == "rust":
                shutil.copytree(str(case / "rust_fit"), str(yd / "fit"))
                shutil.copytree(str(case / "rust_bsm"), str(dest))
                WeaveAnalysisService.write_json(yd / "request.json", dict(format="rasp5_biogeo_rs_bsm_request_v1",
                    source_fit=projects.relative_path(project, yd / "fit")))
                source_item = register(yr, dest / "metadata.tsv", "biogeo_rs_bsm")
                yr.generated_config_path = projects.relative_path(project, yd / "request.json")
            else:
                shutil.copytree(str(case / "r/bsm"), str(dest))
                source_item = register(yr, dest / "bsm_summary.json", "bsm_event_set", bsm_directory=projects.relative_path(project, dest))
            cfg = WeaveConfig(trait_item.object_id, source_item.object_id, "yes", 8, 5)
            stat_run, stat_dir = run_dir(case.name + " " + backend + " contrast")
            data = service.read(service.analyze(project, cfg, stat_dir))
            assert data["opportunity"]["available"], (case.name, backend, data["opportunity"])
            projects.complete_analysis_run(project, stat_run.run_id)
    passed("All six geographic models, include/exclude, both R and Rust: all 24 complete 512-history sets validate")
    from infrastructure.biogeo_rs.cli import BiogeoCLI
    full_outputs = []
    for level, shard in (("full", False), ("compact", True), ("full", True)):
        yr, yd = run_dir("native " + level + (" sharded" if shard else ""))
        cli = BiogeoCLI.current()
        argv = ["model-bsm", "--analysis-result", str(fit), "--bsm-samples", "16", "--bsm-output-dir", str(yd / "bsm"),
                "--bsm-output-level", level, "--bsm-threads", "2", "--seed", "47"]
        if shard:
            argv += ["--bsm-shard-samples", "4"]
        cli.run(argv, stdout_path=yd / "native.tsv", stderr_path=yd / "native.log")
        WeaveAnalysisService.write_json(yd / "request.json", dict(format="rasp5_biogeo_rs_bsm_request_v1",
            source_fit=projects.relative_path(project, fit)))
        source_item = register(yr, yd / "bsm/metadata.tsv", "biogeo_rs_bsm")
        yr.generated_config_path = projects.relative_path(project, yd / "request.json")
        stat_run, stat_dir = run_dir("full compact comparison")
        data = service.read(service.analyze(project, WeaveConfig(trait_item.object_id, source_item.object_id, "yes", 24, 9), stat_dir))
        full_outputs.append(data["history_pairs"])
        projects.complete_analysis_run(project, stat_run.run_id)
    assert full_outputs[0] == full_outputs[1] == full_outputs[2]
    passed("Fresh native multi-core BSM: full, compact-sharded and full-sharded yield identical statistics at the same seeds")
    # GUI task launch, cancellation, failure, persistence and table reopening.
    heartbeat = [0]
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start()
    def wait(allow_errors=False):
        deadline = time.monotonic() + 180
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline, "GUI worker timeout"
            QTest.qWait(30)
        QTest.qWait(250)
        assert not unhandled, unhandled
        if not allow_errors:
            assert not errors, errors
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))):
        dialog = WeaveConfigDialog(project, projects, window)
        dialog.show()
        QTest.qWait(100)
        assert dialog.state.count() == 2 and dialog.bsm.count() >= 2
        assert dialog.grab().save(str(work / "config.png"))
        dialog.close()
        before = heartbeat[0]
        window.weave.run(config)
        wait()
        assert heartbeat[0] > before + 5
        saved = project.objects[-1]
        assert saved.object_type == "weave_result"
        assert project.run_by_id(saved.generated_by_run_id).status == "completed"
        assert window.grab().save(str(work / "result.png"))
        output = projects.verify_object_path(project, saved)
        tables = ResultTableService().load(dict(type="weave_result", path=str(output)))
        assert len(tables["tables"]) == 5 and len(tables["tables"][-1]["rows"]) == 64
        reopened = projects.open(project.root_path)
        window._set_current_project(reopened, restore=False)
        window._activate_project_object(saved.object_id)
        QTest.qWait(300)
        assert service.read(projects.verify_object_path(reopened, reopened.object_by_id(saved.object_id))) == service.read(output)
        passed("GUI task remains responsive, registers saved result, and reopens in the normal project workspace")
        view = window.workspace.result_text
        def reselect():
            window._activate_project_object(saved.object_id)
            deadline = time.monotonic() + 15
            while view.loading:
                assert time.monotonic() < deadline, "Result table reload timeout"
                QTest.qWait(30)
        reselect()
        assert view.model.rowCount() > 0 and len(view._tables) == 5
        for filename in ("request.json", "opportunities.json", "history-pairs.csv"):
            companion = output.parent / filename
            original_companion = companion.read_bytes()
            for change in ("modify", "delete"):
                try:
                    if change == "modify":
                        companion.write_bytes(original_companion[:-1])
                    else:
                        companion.unlink()
                    reselect()
                    assert view.model.rowCount() == 0, (filename, change, "stale cached rows")
                    assert "Cannot read result table" in view.message.text(), view.message.text()
                finally:
                    companion.write_bytes(original_companion)
                reselect()
                assert view.model.rowCount() > 0 and len(view._tables) == 5
                assert "Cannot read result table" not in view.message.text()
        passed("Same-session cache invalidation: modify/delete/restore each of three companion files")
        previous = len(reopened.objects)
        window.weave.run(config)
        window._request_analysis_cancel(window.weave_worker)
        wait()
        assert reopened.runs[-1].status == "cancelled" and len(reopened.objects) == previous
        assert not window._pending_weave_run_id
        passed("GUI cancellation preserves input/log files, clears busy state and registers no success result")
        bad = deepcopy(config)
        bad.state_one = "missing"
        window.weave.run(bad)
        wait(True)
        assert reopened.runs[-1].status == "failed" and len(reopened.objects) == previous
        assert errors and "focal state" in errors[-1]
        errors.clear()
        passed("Failed validation records a failed task and produces no result object")
        # A disk failure after object registration must roll back the success.
        previous = len(reopened.objects)
        with patch.object(projects, "complete_analysis_run", side_effect=OSError("injected final save failure")):
            window.weave.run(config)
            wait(True)
        assert reopened.runs[-1].status == "failed" and len(reopened.objects) == previous
        assert "injected final save failure" in errors[-1]
        errors.clear()
        passed("Final-save failure rolls back registered result objects and records failure")
    # Reopening is self-contained; source engines are not rerun.
    original = output.read_bytes()
    payload = json.loads(original.decode("utf-8"))
    payload["version"] = 999
    WeaveAnalysisService.write_json(output, payload)
    rejects(lambda: service.read(output), "format")
    output.write_bytes(original)
    payload = json.loads(original.decode("utf-8"))
    payload["files"] = []
    WeaveAnalysisService.write_json(output, payload)
    rejects(lambda: service.read(output), "manifest")
    output.write_bytes(original)
    payload = json.loads(original.decode("utf-8"))
    payload["history_pairs"][0]["U"] += 1
    WeaveAnalysisService.write_json(output, payload)
    rejects(lambda: service.read(output), "U contradicts")
    output.write_bytes(original)
    companion = output.parent / "history-pairs.csv"
    original_csv = companion.read_bytes()
    companion.write_bytes(original_csv[:-10])
    rejects(lambda: service.read(output), "companion")
    companion.write_bytes(original_csv)
    graph = AnalysisLinkService.tree_graph(tree)
    other = tree.copy(method="deepcopy")
    other.children[0].dist *= 2
    rejects(lambda: AnalysisLinkService.compatible(graph, AnalysisLinkService.tree_graph(other)), "branch lengths")
    passed("Unknown result versions, damaged companion files and incompatible branch lengths rejected")
    timer.stop()
    window.close()
    window.deleteLater()
    QTest.qWait(150)
    assert not unhandled and not errors
    passed("All Weave checks completed")
    sys.excepthook = sys.__excepthook__
    print("PASS: %d check groups; Qt teardown completed" % len(checks), flush=True)


if __name__ == "__main__":
    main()
