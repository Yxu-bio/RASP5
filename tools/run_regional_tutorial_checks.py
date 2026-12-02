"""Run the paper event catalogue through the desktop workflow and publish evidence."""
import argparse
import csv
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    assets, published, runtime = [work / s for s in ("assets", "results", "runtime")]
    for path in (assets, published, runtime):
        path.mkdir()
    os.environ.update(TEMP=str(runtime), TMP=str(runtime), RASP5_DATA_HOME=str(runtime), QT_QPA_PLATFORM="offscreen", QT_FONT_DPI="96")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QCoreApplication, QEvent, Qt, QRectF
    from PyQt5.QtGui import QFont, QFontDatabase, QPainter, QColor, QImage
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.regional_assembly_service import read_events, EVENT_COLUMNS, RegionalAssemblyService, write_json
    from application.services.regional_node_service import NODE_COLUMNS, MAPPED_EVENT_COLUMNS, inputs as node_inputs
    from application.services.regional_predictor_service import COLUMNS, validate_input
    from gui.main_window import MainWindow
    from gui.regional_assembly import RegionalAssemblyConfigDialog
    from gui.regional_workflows import RegionalBatchDialog, RegionalStudyConfigDialog
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    for name in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf", "arialbd.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + name)
    app.setFont(QFont("Segoe UI", 10))
    checks, errors = [], []
    def hook(kind, error, tb):
        errors.append("".join(traceback.format_exception(kind, error, tb)))
        print(errors[-1], file=sys.__stderr__, flush=True)
    sys.excepthook = hook
    def passed(message):
        checks.append(message)
        write_json(work / "report.json", dict(checks=checks, errors=errors))
        print("PASS " + message, file=sys.__stdout__, flush=True)
    def write_csv(path, columns, rows):
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    def reject(call, fragment):
        try:
            call()
        except ValueError as exc:
            assert fragment in str(exc), str(exc)
        else:
            raise AssertionError("Expected: " + fragment)
    def capture(widget, name):
        widget.show()
        QTest.qWait(180)
        assert widget.grab().save(str(assets / name))
    events_path = args.data.resolve() / "Jiang2026/jiang-regional-events.csv"
    events = read_events(events_path)
    assert len(events) == 1066 and len({r["event_id"] for r in events}) == 558
    bad = deepcopy(events[:2])
    bad[1].update(event_id=bad[0]["event_id"], region="different", age_ma=1., lower_ma=0., upper_ma=2.)
    write_csv(work / "conflicting.csv", EVENT_COLUMNS, bad)
    reject(lambda: read_events(work / "conflicting.csv"), "line 3")
    bad[1].update(age_ma=bad[0]["age_ma"], lower_ma=bad[0]["lower_ma"], upper_ma=bad[0]["upper_ma"])
    write_csv(work / "consistent.csv", EVENT_COLUMNS, bad)
    assert len(read_events(work / "consistent.csv")) == 2
    bad[1]["age_ma"] = "not a number"
    write_csv(work / "bad-number.csv", EVENT_COLUMNS, bad)
    reject(lambda: read_events(work / "bad-number.csv"), "line 3")
    nodes = [dict(clade="test", node_id="n1", age_ma=2, lower_ma=1, upper_ma=3)]
    mapped = [dict(event_id="e1", clade="test", group="test", event_kind="in_situ", region="A", age_ma=2, lower_ma=1, upper_ma=3, node_id="n1")]
    write_csv(work / "nodes.csv", NODE_COLUMNS, nodes)
    write_csv(work / "mapped.csv", MAPPED_EVENT_COLUMNS, mapped)
    assert len(node_inputs(work / "nodes.csv", work / "mapped.csv")[0]) == 1
    nodes[0]["age_ma"] = "bad"
    write_csv(work / "invalid-node.csv", NODE_COLUMNS, nodes)
    reject(lambda: node_inputs(work / "invalid-node.csv", work / "mapped.csv"), "line 2")
    predictor = dict(clade="test", taxon="test", region="A", immigration=1, emigration=1, area=0, isolation=1, total_branch_length=1, perimeter=1)
    write_csv(work / "invalid-predictor.csv", COLUMNS, [predictor])
    reject(lambda: validate_input(work / "invalid-predictor.csv"), "line 2")
    # CSV record numbers differ from physical lines when blanks or quoted newlines occur.
    for fixture, columns, rows, text_field, call in (
        ("event", EVENT_COLUMNS, [bad[1]], "group", read_events),
        ("node", NODE_COLUMNS, nodes, "clade", lambda p: node_inputs(p, work / "mapped.csv")),
        ("mapped", MAPPED_EVENT_COLUMNS, [dict(mapped[0], age_ma="bad")], "group", lambda p: node_inputs(work / "nodes.csv", p)),
        ("predictor", COLUMNS, [predictor], "taxon", validate_input)):
        for multiline in (False, True):
            content = deepcopy(rows)
            if multiline:
                content[0][text_field] = "first\nsecond"
            target = work / (fixture + "-physical-%s.csv" % multiline)
            write_csv(target, columns, content)
            text = target.read_text(encoding="utf-8-sig")
            target.write_text(text.replace("\n", "\n\n", 1), encoding="utf-8-sig")
            reject(lambda p=target, f=call: f(p), "line %s" % (4 if multiline else 3))
    passed("Input diagnostics: paper IDs preserved, conflicting same-ID ages rejected, numeric errors identify CSV rows")
    passed("CSV diagnostics use physical ending lines for blank lines and quoted multiline fields in all four inputs")
    window = MainWindow()
    window.resize(1280, 850)
    projects = window.project_service
    project = projects.create(work / "Jiang 2026 regional project \u4e2d\u6587")
    window._set_current_project(project, restore=False)
    def wait():
        deadline = time.monotonic() + 120
        while window.regional_assembly_worker is not None:
            assert time.monotonic() < deadline
            QTest.qWait(20)
        assert not errors, errors
    def close_results():
        for dialog in list(window.regional_assembly.dialogs):
            dialog.close()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    try:
        with patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))):
            dialog = RegionalAssemblyConfigDialog(project, projects, window)
            dialog.tabs.setCurrentIndex(1)
            with patch("gui.regional_assembly.get_open_file_name", return_value=(str(events_path), "CSV")):
                dialog.choose_events()
            assert "1066 regional records | 558 original event IDs" in dialog.event_status.text()
            assert dialog.event_preview.rowCount() == 200
            assert dialog.event_preview.item(0, 0).text() == "S16-001"
            assert dialog.event_preview.item(0, 5).text() == "24.38"
            assert dialog.event_preview.editTriggers() == dialog.event_preview.NoEditTriggers
            cfg = dialog.config
            capture(dialog, "regional-paper-input.png")
            dialog.close()
            window.regional_assembly.run(cfg)
            wait()
            run = project.runs[-1]
            assert run.status == "completed", run.error_message
            item = project.object_by_id(run.output_object_ids[0])
            path = projects.verify_object_path(project, item)
            result = RegionalAssemblyService.read(path)
            fig = window.regional_assembly.dialogs[-1]
            fig.region.setCurrentIndex(fig.region.findData("QTP"))
            for metric, short in (("interval_support_in_situ", "insitu"), ("interval_support_immigration", "immigration"),
                                  ("interval_support_emigration", "emigration"), ("cumulative_in_situ", "cumulative")):
                fig.metric.setCurrentIndex(fig.metric.findData(metric))
                capture(fig, "regional-jiang-" + short + ".png")
                for ext in ("svg", "png", "pdf", "csv"):
                    target = published / ("jiang-qtp-" + short + "." + ext)
                    fig.export_to(target, ext)
                    assert target.stat().st_size > 100
            fig.region.setCurrentIndex(0)
            fig.metric.setCurrentIndex(fig.metric.findData("interval_support_in_situ"))
            capture(fig, "regional-jiang-regions.png")
            fig.tabs.setCurrentIndex(1)
            capture(fig, "regional-jiang-values.png")
            qtp = [r for r in result["summary"] if r["region"] == "QTP" and r["group"] == "All clades" and r["metric"] == "cumulative_in_situ"]
            assert min(qtp, key=lambda r: r["younger_ma"])["median"] == 366
            assert any("central-age counts are incomplete" in w for w in result["warnings"])
            shutil.copy2(str(path.parent / "summary.csv"), str(published / "jiang-summary.csv"))
            write_json(work / "actual-result-path.json", dict(path=str(path), project=str(project.root_path)))
            passed("Actual Jiang GUI: read-only 200-row preview, 1066 regional roles / 558 original IDs, 366 central-age QTP in-situ events, four measures exported in four formats")
            close_results()
            for kind, name in (("node_randomization", "regional-node-config.png"), ("geographic_predictors", "regional-predictor-config.png")):
                config = RegionalStudyConfigDialog(kind, window)
                capture(config, name)
                if kind == "node_randomization":
                    config.files["nodes_file"].setText(str(work / "nodes.csv"))
                    config.files["events_file"].setText(str(work / "mapped.csv"))
                    config.smoothing.setValue(4)
                    reject(lambda: config.config, "odd number")
                    config.smoothing.setValue(5)
                    assert config.config["smoothing_bins"] == 5
                config.close()
            batch = RegionalBatchDialog(window)
            capture(batch, "regional-batch-config.png")
            batch.close()
            passed("Tutorial config screenshots use actual controls; invalid node smoothing rejected before task launch")
            root, identity = project.root_path, item.object_id
            window.close()
            window.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            window = MainWindow()
            with patch("subprocess.Popen", side_effect=AssertionError("Offline reopen launched engine")):
                project = window.project_service.open(root)
                window._set_current_project(project, restore=False)
                window._activate_project_object(identity)
                wait()
                assert window.regional_assembly.dialogs
                loaded = window.regional_assembly.dialogs[-1].result
                assert loaded == result
            passed("New application window opens saved paper result without R/Rust or source re-import")
    finally:
        if window.regional_assembly_worker is not None:
            window.regional_assembly_worker.cancel()
            wait()
        close_results()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    # A redraw of reported totals, deliberately not an invented event trajectory.
    image = QImage(1200, 650, QImage.Format_ARGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QColor("#20252b"))
    painter.setFont(QFont("Segoe UI", 20, QFont.Bold))
    painter.drawText(QRectF(40, 20, 1120, 45), Qt.AlignCenter, "Xing & Ree (2017): published cumulative event medians")
    painter.setFont(QFont("Segoe UI", 12))
    painter.drawText(QRectF(40, 70, 1120, 30), Qt.AlignCenter, "Reference values from the paper, NOT a RASP5 rerun")
    colors = [QColor("#157d80"), QColor("#bb5270")]
    for j, (label, values) in enumerate((("Hengduan Mountains", (508, 335)), ("Himalayas-QTP", (192, 411)))):
        center = 330 + 550 * j
        for k, value in enumerate(values):
            x, height = center - 125 + k * 140, value * .7
            painter.fillRect(QRectF(x, 510 - height, 110, height), colors[k])
            painter.setPen(QColor("#20252b"))
            painter.setFont(QFont("Segoe UI", 16, QFont.Bold))
            painter.drawText(QRectF(x, 470 - height, 110, 35), Qt.AlignCenter, str(value))
        painter.setFont(QFont("Segoe UI", 14))
        painter.drawText(QRectF(center - 220, 525, 440, 35), Qt.AlignCenter, label)
    for k, label in enumerate(("In situ diversification", "Colonization")):
        x = 320 + k * 340
        painter.fillRect(QRectF(x, 590, 20, 20), colors[k])
        painter.setFont(QFont("Segoe UI", 12))
        painter.drawText(QRectF(x + 30, 580, 300, 40), Qt.AlignVCenter, label)
    painter.end()
    assert image.save(str(assets / "regional-xing-benchmarks.png"))
    write_json(published / "run-evidence.json", dict(dataset_doi="10.1073/pnas.2602323123", date="2026-11-11",
        config=dict(mode="dated_events", bin_width=1., max_age=0., smoothing_bins=5),
        source_rows=dict(S16=367, S17=191, original_ids=558, regional_roles=1066),
        omitted_central_ages=["S16-284", "S17-138"], checks=checks,
        plant_benchmark_status="Published values only; no original trees/histories available for rerun"))
    passed("Curated evidence has no private paths; plant chart explicitly labels published benchmarks")


if __name__ == "__main__":
    main()
