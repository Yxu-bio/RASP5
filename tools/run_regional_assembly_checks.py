"""Executable accounting, real R/Rust, persistence and Qt checks; outputs stay in the chosen directory."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
import threading
from copy import deepcopy
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--events", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_FONT_DPI"] = "96"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import Qt, QCoreApplication, QEvent
    from PyQt5.QtGui import QFont, QFontDatabase
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.regional_assembly_statistics import regional_event, history_counts, grid, summarize_joint, dated_curves, quantiles
    from application.services.regional_assembly_service import RegionalAssemblyService, read_events, read_json, write_json
    from domain.models.regional_assembly_config import RegionalAssemblyConfig
    from gui.main_window import MainWindow
    from gui.regional_assembly import RegionalAssemblyConfigDialog, RegionalAssemblyResultDialog
    from infrastructure.task_cancellation import check_cancelled, CancellationToken, cancellation_scope, AnalysisCancelled
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    app.setFont(QFont("Segoe UI", 10))
    checks, errors = [], []
    def passed(message):
        checks.append(message)
        print("PASS " + message, file=sys.__stdout__, flush=True)
        (work / "report.json").write_text(json.dumps(dict(checks=checks, errors=errors), indent=2), encoding="utf-8")
    def hook(kind, exc, tb):
        message = "".join(traceback.format_exception(kind, exc, tb))
        errors.append(message)
        (work / "failure.log").write_text(message, encoding="utf-8")
        print(message, file=sys.__stderr__, flush=True)
    sys.excepthook = hook
    def raises(callback):
        try:
            callback()
        except (ValueError, OSError):
            return
        raise AssertionError("Expected rejection")
    def event(kind, age, before, after, **extra):
        return dict(id=kind, kind=kind, age=age, before=before, after=after, **extra)
    split = event("node", 2, ["A", "B"], [["A"], ["B"]])
    assert regional_event(split, {"A"})["in_situ"] == 0
    assert regional_event(split, {"A", "B"})["in_situ"] == 1
    founder = event("node", 1, ["A"], [["A"], ["B"]], dispersal_sources=["A"], dispersal_targets=["B"])
    assert regional_event(founder, {"A"})["emigration"] == 1
    assert regional_event(founder, {"B"})["immigration"] == 1
    assert regional_event(founder, {"A"})["in_situ"] == 0
    assert regional_event(dict(founder, allocation_undetermined=True), {"A"})["unresolved"] == 1
    mixture = dict(founder, routes=[("A", "C", .1), ("A", "D", .2), ("B", "C", .6), ("B", "D", .1)])
    assert abs(regional_event(mixture, {"A"})["emigration"]-.3) < 1e-12
    assert regional_event(mixture, {"A", "B"})["emigration"] == 1
    passed("Regional splits, composite areas, founder immigration and conditional route mass")
    histories = [event("root", 4, [], [["A"]]), event("node", 3, ["A"], [["A"], ["A"]]),
                 event("branch", 2, [], [["A"]]), event("branch", 1, ["A"], [[]]), event("termination", .5, ["A"], [])]
    bins = grid(1, 4)
    counts = history_counts(histories, {"A": ["A"]}, bins)["A"]
    assert [r["residents_end"] for r in counts] == [1, 2, 3, 1]
    assert counts[0]["residents_start"] == 0
    assert history_counts(histories, {"A": ["A"]}, grid(1, 2))["A"][0]["residents_start"] == 2
    raises(lambda: history_counts([event("branch", 1, ["A"], [[]])], {"A": ["A"]}, bins))
    pools = [dict(clade="One", group="Plants", histories={i: histories for i in range(4)}),
             dict(clade="Two", group="Animals", histories={i: histories for i in range(4)})]
    combined = summarize_joint(pools, {"A": ["A"]}, 1, 4, 4, 7)
    assert combined == summarize_joint(pools, {"A": ["A"]}, 1, 4, 4, 7)
    assert all(len({r["sample"] for r in combined["pairings"] if r["clade"] == c}) == 4 for c in ("One", "Two"))
    all_rows = [r for r in combined["joint_rows"] if r["group"] == "All clades"]
    assert all_rows[0]["in_situ_per_lineage_ma"] is None and all_rows[-1]["residents_end"] == 2
    cropped = summarize_joint(pools, {"A": ["A"]}, 1, 2, 4, 7)
    assert all(r["cumulative_in_situ"] == 2 for r in cropped["joint_rows"] if r["group"] == "All clades")
    assert quantiles([None, 0, 10])["median"] == 5
    raises(lambda: summarize_joint(pools, {"A": ["A"]}, 1, 4, 5, 7))
    passed("Resident balance, bin boundaries, root/older-tip treatment, missing denominators and reproducible joint pairing")
    one = dict(event_id="1", clade="", group="", region="A", event_kind="in_situ", age_ma=2., lower_ma=2., upper_ma=2.)
    curve = dated_curves([one], 1, 5, 1)["summary"]
    assert sum(r["median"] for r in curve if r["metric"] == "in_situ") == 1
    assert sum(r["median"] or 0 for r in curve if r["metric"] == "interval_support_in_situ") == 1
    passed("Point intervals are not duplicated and overlap support is separate from central-age counts")
    decimal_events = [event("root", .3, [], [["A"]]), event("node", .1, ["A"], [["A"], ["A"]])]
    counts = history_counts(decimal_events, {"A": ["A"]}, grid(.1, .3))["A"]
    assert [r["in_situ"] for r in counts] == [0, 0, 1]
    assert [r["residents_end"] for r in counts] == [1, 1, 2]
    decimal_events[1]["age"] = .1000000001
    assert [r["in_situ"] for r in history_counts(decimal_events, {"A": ["A"]}, grid(.1, .3))["A"]] == [0, 1, 0]
    assert len(grid(.02, .14)) == 7
    decimal_events[0]["age"], decimal_events[1]["age"] = 100., .1
    counts = history_counts(decimal_events, {"A": ["A"]}, grid(.1, 100.))["A"]
    assert counts[0]["residents_start"] == 0 and counts[0]["initial_residents"] == 1
    assert counts[-1]["in_situ"] == 1 and counts[-2]["in_situ"] == 0
    point = dict(one, age_ma=.3, lower_ma=.3, upper_ma=.3)
    rows = dated_curves([point], .1, .5, 1)["summary"]
    assert all(abs(r["younger_ma"]-.3) < 1e-10 for r in rows if r["metric"] in ("in_situ", "interval_support_in_situ") and r["median"])
    passed("Decimal grid boundaries use the declared side; nearby genuine events are not rounded onto boundaries")
    stress = [dict(one, event_id=str(i), age_ma=2500., lower_ma=0., upper_ma=4999.) for i in range(100000)]
    token = CancellationToken()
    timer = threading.Timer(.02, token.cancel)
    started = time.monotonic()
    timer.start()
    try:
        with cancellation_scope(token):
            dated_curves(stress, 1., 5000., 5)
    except AnalysisCancelled:
        elapsed = time.monotonic()-started
        assert elapsed < 1., elapsed
    else:
        raise AssertionError("Large real calculation did not observe cancellation")
    finally:
        timer.join()
        token.close()
    passed("Actual 100000-event/5000-bin computation cancels in %.3f seconds" % elapsed)
    started = time.monotonic()
    stress_result = dated_curves(stress[:20000], 1., 5000., 5)
    assert len(stress_result["summary"]) == 60000
    assert time.monotonic()-started < 5.
    passed("Wide-interval stress calculation uses range accumulation, not event-by-bin expansion")
    window = MainWindow()
    window.resize(1280, 850)
    window.show()
    folder = work / "project with spaces"
    shutil.copytree(str(args.project), str(folder))
    projects = window.project_service
    project = projects.open(folder)
    window._set_current_project(project, restore=False)
    saved_ids = []
    def wait():
        deadline = time.monotonic()+240
        while window.regional_assembly_worker is not None:
            assert time.monotonic() < deadline, "Regional worker timeout"
            QTest.qWait(20)
        assert not errors, errors
    def close_dialogs():
        for dialog in list(window.regional_assembly.dialogs):
            dialog.close()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    try:
        with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))):
            dialog = RegionalAssemblyConfigDialog(project, projects, window)
            dialog.show()
            assert len(dialog.sources) >= 3
            dialog.source_table.item(0, 0).setCheckState(Qt.Checked)
            dialog.config.validate()
            QTest.qWait(150)
            assert dialog.grab().save(str(work / "config.png"))
            dialog.region_table.item(0, 1).setText("TYPO")
            raises(lambda: dialog.config)
            dialog.close()
            passed("Configuration discovers saved R/Rust sources and rejects unknown shared geography")
            for kind in ("biogeo_rs_bsm", "biogeo_rs_sources", "bsm_event_set"):
                item = next(i for i in project.objects if i.object_type == kind)
                cfg = RegionalAssemblyConfig(sources=[dict(object_id=item.object_id, clade="Psychotria", group="Plants",
                    area_mapping={a: a for a in "ABCD"}, ma_per_unit=1.)], regions={"A": ["A"], "B": ["B"], "Archipelago": list("ABCD")}, replicates=20)
                window.regional_assembly.run(cfg)
                wait()
                run = project.runs[-1]
                assert run.status == "completed", run.error_message
                result_item = next(project.object_by_id(i) for i in run.output_object_ids if project.object_by_id(i).object_type == "regional_assembly_result")
                saved_ids.append(result_item.object_id)
                path = projects.verify_object_path(project, result_item)
                result = RegionalAssemblyService.read(path)
                assert len(result["pairings"]) == 20 and result["joint_rows"]
                raw = read_json(path.parent / "normalized-input.json")
                assert len(raw["pools"][0]["histories"]) >= 20
                pool = raw["pools"][0]
                present = len(pool["taxa"]) - sum(e["kind"] == "termination" for e in next(iter(pool["histories"].values())))
                assert all(r["residents_end"] == present for r in result["joint_rows"] if r["region"] == "Archipelago" and r["younger_ma"] == 0)
                figure = window.regional_assembly.dialogs[-1]
                QTest.qWait(150)
                for ext in ("svg", "pdf", "png", "csv"):
                    target = work / (kind+"."+ext)
                    figure.export_to(target, ext)
                    assert target.stat().st_size > 100
                assert figure.grab().save(str(work / (kind+"-window.png")))
                close_dialogs()
                passed("Real %s: 20 histories, lineage balance, saved result and SVG/PDF/PNG/CSV export" % kind)
            # A rare unknown source must warn even when its median count is zero.
            rare = dict(clade="Psychotria", group="Plants", taxa=["fixture1", "fixture2"], oldest=2., paths=[],
                provenance=dict(backend="synthetic accounting check"), tree_fingerprint="fixture", histories={})
            for sample in range(20):
                rare["histories"][sample] = [event("root", 2., [], [["A", "B"]]),
                    event("branch", .5, ["A", "B"], [["A", "B", "C"]], dispersal_sources=["A", "B"], dispersal_targets=["C"],
                          **(dict(allocation_undetermined=True) if sample == 0 else dict(routes=[("A", "C", 1.)])))]
            with patch("infrastructure.regional_assembly.history_reader.load_pool", return_value=rare):
                rare_path = window.regional_assembly.service.analyze(project, cfg, work / "rare-unknown-fixture")
            rare_result = RegionalAssemblyService.read(rare_path)
            assert any("Some outgoing routes" in w for w in rare_result["warnings"])
            assert any(r["region"] == "A" and r["younger_ma"] == 0 and r["metric"] == "emigration_per_source_lineage_ma" and r["available"] == 19 for r in rare_result["summary"])
            assert all(r["median"] == 0 for r in rare_result["summary"] if r["metric"] == "unresolved")
            passed("A single unresolved history out of twenty still warns and reports the 19 available rate values")
            cfg = RegionalAssemblyConfig(mode="dated_events", event_file=str(args.events))
            window.regional_assembly.run(cfg)
            wait()
            assert project.runs[-1].status == "completed"
            item = project.object_by_id(project.runs[-1].output_object_ids[0])
            saved_ids.append(item.object_id)
            path = projects.verify_object_path(project, item)
            paper = RegionalAssemblyService.read(path)
            assert len({e["event_id"] for e in read_events(args.events)}) == 558
            qtp = [r for r in paper["summary"] if r["group"] == "All clades" and r["region"] == "QTP" and r["metric"] == "cumulative_in_situ"]
            assert min(qtp, key=lambda r: r["younger_ma"])["median"] == 366
            assert any("central-age counts are incomplete" in w for w in paper["warnings"])
            figure = window.regional_assembly.dialogs[-1]
            assert "outgoing" not in figure.metric.itemText(figure.metric.findData("unresolved"))
            assert not any("Some outgoing routes" in w for w in paper["warnings"])
            QTest.qWait(150)
            for ext in ("svg", "pdf", "png", "csv"):
                figure.export_to(work/("jiang-2026."+ext), ext)
            assert figure.grab().save(str(work / "jiang-2026-window.png"))
            close_dialogs()
            passed("Jiang S16/S17: all 558 source table records, independent regional series and interval curves")
            original = read_json(path)
            for field, bad in (("version", 999), ("version", True), ("history_pairing", "guessed"), ("status", "running")):
                wrong = deepcopy(original)
                wrong[field] = bad
                write_json(path, wrong)
                raises(lambda: RegionalAssemblyService.read(path))
            write_json(path, original)
            companion = path.parent / "summary.csv"
            content = companion.read_bytes()
            companion.write_bytes(content+b"tamper")
            raises(lambda: RegionalAssemblyService.read(path))
            companion.write_bytes(content)
            wrong = deepcopy(original)
            wrong["summary"][0]["median"] = 123456
            write_json(path, wrong)
            raises(lambda: RegionalAssemblyService.read(path))
            write_json(path, original)
            assert RegionalAssemblyService.read(path) == original
            passed("Unknown format, partial output, altered statistics and altered companion data are rejected")
            # Exercise the real host cancellation lifecycle while the CPU worker is active.
            def slow(*args):
                while True:
                    check_cancelled()
                    time.sleep(.01)
            with patch.object(window.regional_assembly.service, "analyze", side_effect=slow):
                window.regional_assembly.run(cfg)
                QTest.qWait(50)
                window.regional_assembly_worker.cancel()
                wait()
            assert project.runs[-1].status == "cancelled" and not project.runs[-1].output_object_ids
            assert not window._pending_regional_assembly_run_id
            passed("Existing task cancellation marks the run cancelled and registers no incomplete output")
            with patch.object(window.regional_assembly.service, "analyze", side_effect=ValueError("deliberate failure")):
                window.regional_assembly.run(cfg)
                deadline = time.monotonic()+30
                while window.regional_assembly_worker is not None:
                    assert time.monotonic() < deadline
                    QTest.qWait(20)
            assert project.runs[-1].status == "failed" and not project.runs[-1].output_object_ids
            assert len(errors) == 1 and "deliberate failure" in errors.pop()
            passed("Failure is persisted, visible, and does not create a successful result")
            before_count = len(project.objects)
            with patch.object(projects, "_save_run_record", side_effect=OSError("disk full at task start")):
                window.regional_assembly.run(cfg)
            assert project.runs[-1].status == "failed" and not window._pending_regional_assembly_run_id
            assert len(errors) == 1 and "failure could not be saved" in errors.pop()
            assert len(project.objects) == before_count
            passed("Task-start disk failure is reported without an uncaught Qt exception")
            original_register = projects.register_result_object
            def fail_registration(*a, **kw):
                with patch.object(projects, "_save_run_record", side_effect=OSError("disk full at result registration")):
                    return original_register(*a, **kw)
            original_fail = projects.fail_analysis_run
            def fail_failure_save(*a, **kw):
                with patch.object(projects, "_save_run_record", side_effect=OSError("failure status cannot be written")):
                    return original_fail(*a, **kw)
            with patch.object(projects, "register_result_object", side_effect=fail_registration), \
                 patch.object(projects, "fail_analysis_run", side_effect=fail_failure_save):
                window.regional_assembly.run(cfg)
                deadline = time.monotonic()+60
                while window.regional_assembly_worker is not None:
                    assert time.monotonic() < deadline
                    QTest.qWait(20)
            assert project.runs[-1].status == "failed" and not project.runs[-1].output_object_ids
            assert len(project.objects) == before_count and not window._pending_regional_assembly_run_id
            assert len(errors) == 1 and "failure could not be saved" in errors.pop()
            passed("Result-registration disk failure rolls back the object and survives failure-status write errors")
            window.close()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            window = MainWindow()
            window.show()
            with patch("subprocess.Popen", side_effect=AssertionError("Offline reopen started an engine")):
                project = window.project_service.open(folder)
                window._set_current_project(project, restore=False)
                for identity in saved_ids:
                    item = project.object_by_id(identity)
                    window._activate_project_object(identity)
                    wait()
                    assert window.regional_assembly.dialogs
                    window.workspace.show_run(item.generated_by_run_id)
                    deadline = time.monotonic()+30
                    while window.workspace.result_text.loading:
                        assert time.monotonic() < deadline
                        QTest.qWait(20)
                    saved = RegionalAssemblyService.read(projects.verify_object_path(project, item))
                    expected_tables = 3 if "pool_allocations" in saved else 2
                    assert len(window.workspace.result_text._tables) == expected_tables, window.workspace.result_text.message.text()
                    assert window.workspace.result_text.model.rowCount() > 0
                    close_dialogs()
            passed("Fresh application window reopens all four saved results with no R/Rust subprocess")
    finally:
        if window.regional_assembly_worker is not None:
            window.regional_assembly_worker.cancel()
            deadline = time.monotonic()+10
            while window.regional_assembly_worker is not None and time.monotonic() < deadline:
                QTest.qWait(20)
        close_dialogs()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    passed("All regional assembly checks completed")


if __name__ == "__main__":
    main()
