"""Real corHMM/phytools x R/Rust BSM integration, coexistence and Qt checks."""
import argparse
import csv
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--source-project", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.exists():
        parser.error("Use a fresh directory")
    work.mkdir(parents=True)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    repo = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.weave_state_state_statistics import compare_states, occupancy_statistics, summarize_states
    from application.services.weave_state_state_service import WeaveStateStateService
    from application.services.weave_analysis_service import WeaveAnalysisService
    from application.services.analysis_link_service import AnalysisLinkService
    from application.services.result_table_service import ResultTableService
    from application.services.corhmm_analysis_service import CorHMMAnalysisService
    from application.services.corhmm_history_service import CorHMMHistoryService
    from domain.models.weave_config import WeaveConfig
    from domain.models.weave_state_state_config import WeaveStateStateConfig
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.corhmm_history_config import CorHMMHistoryConfig
    from domain.models.state_matrix import StateMatrix
    from infrastructure.weave.trait_sources import read_trait_histories, trait_labels
    from infrastructure.weave.history_sources import RHistories, RustHistories, segments_to_history
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from PyQt5.QtCore import QSettings, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox, QDialogButtonBox
    from gui.main_window import MainWindow
    from gui.weave import WeaveConfigDialog
    from ete3 import Tree
    checks, errors, unhandled = [], [], []
    def passed(message):
        checks.append(message)
        print("PASS: " + message, file=sys.__stdout__, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors, unhandled=unhandled), indent=2), encoding="utf-8")
    def reject(fn, message):
        try:
            fn()
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            assert message.lower() in str(exc).lower(), str(exc)
            return
        raise AssertionError("Expected rejection: " + message)
    # Deliberately asynchronous change times, one complete range AB, one null.
    x = {("a",): [dict(older=4., younger=2., state=0), dict(older=2., younger=0., state=1)]}
    y = {("a",): [dict(older=4., younger=3., state=0), dict(older=3., younger=1., state=3), dict(older=1., younger=0., state=1)]}
    got = compare_states(x, y, [0, 1, 2], [0, 1, 3, 7])
    assert got["joint_time"] == [[1., 0., 1., 0.], [0., 1., 1., 0.], [0., 0., 0., 0.]]
    assert got["D"] == .5 and got["total_time"] == 4
    assert sum(got["trait_marginal"]) == sum(got["range_marginal"]) == 1
    assert all(abs(sum(r)) < 1e-15 for r in got["departure"])
    assert occupancy_statistics([[1, 1], [1, 1]])["D"] == 0
    assert occupancy_statistics([[2, 0], [0, 2]])["D"] == 1
    assert occupancy_statistics([[0, 2], [2, 0]])["D"] == 1
    assert occupancy_statistics([[2, 2], [0, 0]])["status"] == "no_contrast"
    a, b = occupancy_statistics([[2, 0], [0, 2]]), occupancy_statistics([[0, 2], [2, 0]])
    assert summarize_states([a, b])["D"]["mean"] == 1
    assert all(c["departure"]["mean"] == 0 for c in summarize_states([a, b])["cells"])
    bad = deepcopy(y)
    bad[("a",)][1]["older"] = 3.2
    reject(lambda: compare_states(x, bad, [0,1], [0,1,3]), "overlap")
    reject(lambda: compare_states(x, y, [0,1], [0,1]), "unknown state")
    reject(lambda: compare_states(x, {}, [0,1], [0,1]), "same branches")
    reject(lambda: occupancy_statistics([[0,0]]), "positive")
    reject(lambda: occupancy_statistics([[float("nan")]]), "Invalid")
    decimal = AnalysisLinkService.tree_graph(Tree("((a:0.2,b:0.2):1.0,c:1.2);", format=1))
    segments = [dict(edge=e, segment=0, period=0, start=0., end=decimal.nodes[c]["length"],
                     **{"from": 1, "to": 1, "event_count": 0}) for e, c in decimal.edges.items()]
    geographic = segments_to_history(decimal, segments, [], {1: 1})["intervals"]
    assert any(r["younger"] < 0 for path in geographic.values() for r in path)
    observed = {decimal.clades[c]: [dict(older=decimal.nodes[decimal.parent[c]]["age"],
                 younger=decimal.nodes[c]["age"], state=0)] for c in decimal.edges.values()}
    rounded = compare_states(observed, geographic, [0,1], [0,1])
    assert math.isclose(rounded["total_time"], 2.6) and rounded["D"] == 0
    assert any(r["younger"] < 0 for path in geographic.values() for r in path), "Do not mutate source histories"
    invalid_time = deepcopy(geographic)
    next(iter(invalid_time.values()))[-1]["younger"] = -1e-4
    reject(lambda: compare_states(observed, invalid_time, [0,1], [0,1]), "invalid interval")
    token = CancellationToken()
    token.cancel()
    with cancellation_scope(token):
        try:
            compare_states(x, y, [0,1], [0,1,3])
        except AnalysisCancelled:
            pass
        else:
            raise AssertionError("Integral did not cancel")
    passed("Hand-computed overlap, complete/null ranges, multistate/unvisited states, D aggregation, decimal endpoint tolerance, invalid paths and cancellation")
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    def hook(kind, exc, tb):
        unhandled.append("".join(traceback.format_exception(kind, exc, tb)))
        (work / "failure.log").write_text("\n".join(unhandled), encoding="utf-8")
        print(unhandled[-1], file=sys.__stdout__, flush=True)
    sys.excepthook = hook
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    projects = window.project_service
    source = projects.open(Path(args.source_project))
    project = projects.create(work / "\u4e2d\u6587 coexistence project", name="State coexistence checks")
    window._set_current_project(project, restore=False)
    def begin(method):
        run = projects.begin_analysis_run(project, method, [], requested_config={})
        return run, projects.resolve_relative_path(project, run.run_directory)
    def register(run, path, kind, **meta):
        item = projects.register_result_object(project, run.run_id, object_type=kind, name=kind, result_path=path, metadata=meta)
        projects.complete_analysis_run(project, run.run_id)
        return item
    inputs = {}
    for kind in ("trait_history_set", "biogeo_rs_bsm", "bsm_event_set"):
        item = next(i for i in source.objects if i.object_type == kind)
        path = projects.verify_object_path(source, item)
        run, directory = begin("copied " + kind)
        shutil.copytree(str(path.parent), str(directory / "histories"))
        meta = {}
        if kind == "biogeo_rs_bsm":
            source_run = source.run_by_id(item.generated_by_run_id)
            req = json.loads(projects.resolve_relative_path(source, source_run.generated_config_path).read_text(encoding="utf-8"))
            shutil.copytree(str(projects.resolve_relative_path(source, req["source_fit"])), str(directory / "fit"))
            WeaveAnalysisService.write_json(directory / "request.json", dict(format="rasp5_biogeo_rs_bsm_request_v1", source_fit=projects.relative_path(project, directory / "fit")))
            run.generated_config_path = projects.relative_path(project, directory / "request.json")
        elif kind == "bsm_event_set":
            meta["bsm_directory"] = projects.relative_path(project, directory / "histories")
        inputs[kind] = register(run, directory / "histories" / path.name, kind, **meta)
    links = AnalysisLinkService(projects)
    phy = read_trait_histories(links, project, inputs["trait_history_set"].object_id)
    tree = Tree((phy.root / "tree.nwk").read_text(encoding="utf-8"), format=1)
    names = tree.get_leaf_names()
    runner = window.phytools_service.runner
    fitting, history_service = CorHMMAnalysisService(runner), CorHMMHistoryService(runner)
    cor_items = []
    for nstates, categories in ((2, 2), (3, 1)):
        matrix = StateMatrix([], names, ["State"], [dict(Name=n, State=["\u72b6\u6001_F", "T", "0"][i % nstates]) for i, n in enumerate(names)], "")
        run, directory = begin("corHMM test fit")
        fit = fitting.analyze(tree=tree, matrix=matrix, config=CorHMMConfig(["State"], "State", model="ER", rate_categories=categories,
            starts=2, threads=2, max_evaluations=3000), directory=directory)
        projects.complete_analysis_run(project, run.run_id)
        run, directory = begin("corHMM histories")
        reader = history_service.analyze(source_directory=fit.run_directory,
            config=CorHMMHistoryConfig(histories=32, seed=37, threads=2), directory=directory)
        cor_items.append(register(run, reader.path, "corhmm_history_set"))
        assert len(trait_labels(reader.path, "corhmm_history_set")) == nstates
    passed("Real binary hidden-rate and multistate corHMM fits/histories on the exact BSM tree, two workers, Unicode labels")
    svc = window.weave.state_state_service
    results = {}
    for kind in ("biogeo_rs_bsm", "bsm_event_set"):
        for tag, item in (("phytools", inputs["trait_history_set"]), ("corHMM", cor_items[0]), ("corHMM-multistate", cor_items[1])):
            run, directory = begin("state coexistence " + tag + " " + kind)
            cfg = WeaveStateStateConfig(item.object_id, inputs[kind].object_id, 16, 29)
            path = svc.analyze(project, cfg, directory)
            result = svc.read(path)
            results[(tag, kind)] = result
            assert len(result["summary"]["cells"]) == len(result["dictionaries"]["trait"]) * len(result["dictionaries"]["ranges"])
            assert all(math.isclose(r["total_time"], result["tree_total_time"], rel_tol=1e-12) for r in result["history_pairs"])
            projects.complete_analysis_run(project, run.run_id)
            if tag != "corHMM-multistate":
                reader = read_trait_histories(links, project, item.object_id)
                run, directory = begin("state event " + tag + " " + kind)
                ecfg = WeaveConfig(item.object_id, inputs[kind].object_id, list(reader.states.values())[1]["label"], 16, 29)
                event = window.weave.service.read(window.weave.service.analyze(project, ecfg, directory))
                assert event["trait_backend"]["backend"] == reader.metadata["backend"]
                if tag == "corHMM":
                    assert event["trait_backend"]["hidden_categories"] == 2
                    assert event["trait_backend"]["state_view"] == "observed"
                for ev, st in zip(event["history_pairs"], result["history_pairs"]):
                    assert (ev["trait_sample"], ev["bsm_sample"]) == (st["trait_sample"], st["bsm_sample"])
                    assert math.isclose(ev["T0"]+ev["T1"], st["total_time"], rel_tol=1e-12)
                projects.complete_analysis_run(project, run.run_id)
    passed("All phytools/corHMM observed/multistate x R/Rust BSM combinations; State x Event backend and duration consistency")
    # Independent interval partition (not the production two-pointer intersection).
    item = cor_items[0]
    trait = read_trait_histories(links, project, item.object_id)
    context = links.bsm(project, inputs["biogeo_rs_bsm"].object_id)
    run, directory = begin("independent validation")
    geo = RustHistories(project, projects, context, directory)
    graph = links.graph([dict(id=k, label=r["label"], age=r["age"]) for k,r in trait.nodes.items()],
        [dict(id=k, parent=r["parent"], child=r["child"], length=r["length"]) for k,r in trait.edges.items()])
    result = results[("corHMM", "biogeo_rs_bsm")]
    scheduled = {r["bsm_sample"]: [] for r in result["history_pairs"]}
    for row in result["history_pairs"]:
        scheduled[row["bsm_sample"]].append(row)
    reference = []
    for sample, history in geo.histories():
        for row in scheduled.get(sample, []):
            by_edge = {}
            for interval in trait.sample(row["trait_sample"])["intervals"]:
                clade = graph.clades[graph.edges[str(interval["edge"])]]
                by_edge.setdefault(clade, []).append(interval)
            xs = [r["id"] for r in result["dictionaries"]["trait"]]
            ys = [r["id"] for r in result["dictionaries"]["ranges"]]
            expected = [[0.] * len(ys) for _ in xs]
            native_edges = []
            for edge, child in graph.edges.items():
                clade = graph.clades[child]
                xx, yy = by_edge[clade], history["intervals"][clade]
                cuts = sorted(set([v for r in xx for v in (r["older_age"],r["younger_age"])] + [v for r in yy for v in (r["older"],r["younger"])]))
                for low, high in zip(cuts, cuts[1:]):
                    mid = (low+high)/2
                    a = next(r["state"] for r in xx if r["younger_age"] <= mid <= r["older_age"])
                    b = next(r["state"] for r in yy if r["younger"] <= mid <= r["older"])
                    expected[xs.index(a)][ys.index(b)] += high-low
                native_edges.append(dict(parent=int(graph.parent[child]), child=int(child),
                    x=[dict(state="X"+str(r["state"]), duration=r["older_age"]-r["younger_age"]) for r in xx],
                    y=[dict(state="Y"+str(r["state"]), duration=r["older"]-r["younger"]) for r in yy]))
            assert all(math.isclose(a,b,abs_tol=1e-10) for r,s in zip(expected,row["joint_time"]) for a,b in zip(r,s))
            reference.append(dict(edges=native_edges, D=row["D"], departure=row["departure"],
                xs=["X"+str(s) for s in xs], ys=["Y"+str(s) for s in ys]))
    WeaveAnalysisService.write_json(work / "native-reference.json", dict(tips=names, cases=reference))
    proc = subprocess.run([str(runner.resolve_rscript_path()), "--vanilla", str(repo / "tools/weave_state_state_reference.R"), str(work / "native-reference.json")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=no_console_creationflags(),
        env=build_r_subprocess_environment(runner.resolve_site_library_path()), timeout=180)
    (work / "native-reference.log").write_bytes(proc.stdout)
    assert proc.returncode == 0, proc.stdout.decode("utf-8", errors="replace")
    projects.complete_analysis_run(project, run.run_id)
    passed("All real paired occupancies match independent breakpoint partition and native phytools Map.Overlap/calcD")
    # UI lifecycle and saved/reopened tables.
    beats = [0]
    timer = QTimer()
    timer.timeout.connect(lambda: beats.__setitem__(0, beats[0]+1))
    timer.start(10)
    def wait(allow_errors=False):
        deadline = time.monotonic()+180
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline, "Worker timeout"
            QTest.qWait(30)
        QTest.qWait(150)
        assert not unhandled, unhandled
        if not allow_errors:
            assert not errors, errors
    config = WeaveStateStateConfig(cor_items[0].object_id, inputs["biogeo_rs_bsm"].object_id, 32, 41)
    with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))):
        dialog = WeaveConfigDialog(project, projects, window, comparison="state_state")
        dialog.trait.setCurrentIndex(dialog.trait.findData(cor_items[1].object_id))
        dialog.show()
        QTest.qWait(200)
        assert dialog.state.count() == 3 and not dialog.state.isVisible()
        assert dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
        assert dialog.grab().save(str(work / "01-config.png"))
        assert dialog.mode.findData("null") == -1
        assert dialog.mode.findData("descriptive") == -1
        assert dialog.mode.count() == 1
        dialog.close()
        before = beats[0]
        window.weave.run(config)
        wait()
        assert beats[0] > before+5
        saved = project.objects[-1]
        assert saved.object_type == "weave_state_state_result"
        output = projects.verify_object_path(project, saved)
        tables = ResultTableService().load(dict(type=saved.object_type, path=str(output)))
        assert len(tables["tables"]) == 6
        reopened = projects.open(project.root_path)
        window._set_current_project(reopened, restore=False)
        view = window.workspace.result_text
        def reselect():
            window._activate_project_object(saved.object_id)
            deadline = time.monotonic()+30
            while view.loading:
                assert time.monotonic() < deadline
                QTest.qWait(30)
        reselect()
        assert view.model.rowCount() > 0 and len(view._tables) == 6
        assert window.grab().save(str(work / "02-results.png"))
        view.table_choice.setCurrentIndex(4)
        QTest.qWait(100)
        assert window.grab().save(str(work / "03-departures.png"))
        passed("Windows GUI, multistate selection, corHMM null guard, responsive task, result registration and offline project reopen")
        for name in svc.COMPANIONS + ("analysis-spec.json",):
            companion = output.parent / name
            original = companion.read_bytes()
            for action in ("truncate", "delete"):
                try:
                    if action == "truncate":
                        companion.write_bytes(original[:-1])
                    else:
                        companion.unlink()
                    reselect()
                    assert view.model.rowCount() == 0 and "Cannot read result table" in view.message.text()
                finally:
                    companion.write_bytes(original)
                reselect()
                assert view.model.rowCount() > 0
        passed("Modify/delete/restore every companion invalidates the same-session result cache")
        count = len(reopened.objects)
        window.weave.run(config)
        window._request_analysis_cancel(window.weave_worker)
        wait()
        assert reopened.runs[-1].status == "cancelled" and len(reopened.objects) == count
        invalid = deepcopy(config)
        invalid.trait_history_id = inputs["biogeo_rs_bsm"].object_id
        window.weave.run(invalid)
        wait(True)
        assert reopened.runs[-1].status == "failed" and len(reopened.objects) == count
        errors.clear()
        with patch.object(projects, "complete_analysis_run", side_effect=OSError("injected final save failure")):
            window.weave.run(config)
            wait(True)
        assert reopened.runs[-1].status == "failed" and len(reopened.objects) == count
        assert "injected final save failure" in errors[-1]
        errors.clear()
        passed("Cancellation, failure and final-save rollback register no successful output")
    data = svc.read(output)
    original = output.read_bytes()
    for change, message in ((lambda r: r.update(version=999), "format"),
            (lambda r: r["history_pairs"][0].update(D=999), "contradict"),
            (lambda r: r["history_pairs"][0].update(trait_sample=999), "pairing"),
            (lambda r: r["dictionaries"]["ranges"][0].update(label="wrong"), "Range label")):
        changed = deepcopy(data)
        change(changed)
        try:
            svc.write_json(output, changed)
            reject(lambda: svc.read(output), message)
        finally:
            output.write_bytes(original)
    # No execution of source engines when reopening a completed result.
    with patch.object(subprocess, "Popen", side_effect=AssertionError("Offline reopen launched an engine")):
        assert svc.read(output)["summary"] == data["summary"]
    other = tree.copy(method="deepcopy")
    other.children[0].dist += .001
    reject(lambda: links.compatible(links.tree_graph(tree), links.tree_graph(other)), "branch lengths")
    passed("Unknown/corrupt formats, altered pairings/labels and branch-length mismatch rejected; reopening runs no engine")
    timer.stop()
    window.close()
    window.deleteLater()
    QTest.qWait(300)
    assert not errors and not unhandled
    sys.excepthook = sys.__excepthook__
    passed("All State x State and corHMM Weave checks completed")


if __name__ == "__main__":
    main()
