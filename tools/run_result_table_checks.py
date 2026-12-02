"""Exercise native Qt result tables against saved analyses and explicit fixtures."""
import argparse
from copy import deepcopy
import faulthandler
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
import uuid
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--bayarea-project", type=Path)
    parser.add_argument("--regional-project", type=Path, help="Saved Ding2020 project with the present-day assembly result")
    parser.add_argument("--biogeo-rs-project", type=Path)
    parser.add_argument("--scale", default="1")
    parser.add_argument("--before", help=argparse.SUPPRESS)
    args = parser.parse_args()
    work = args.workdir.resolve()
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    faulthandler.enable()
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QSettings, Qt, QTimer
    from PyQt5.QtGui import QDesktopServices
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QWidget, QAbstractItemView, QDialog, QPlainTextEdit, QPushButton
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False
    hidden = Hidden(app)
    app.installEventFilter(hidden)
    report = {"scale": args.scale, "checks": [], "screenshots": []}

    def fatal(kind, value, tb):
        report["error"] = "".join(traceback.format_exception(kind, value, tb))
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(report["error"], flush=True)
        os._exit(80)
    sys.excepthook = fatal
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "runtime/settings.ini"), QSettings.IniFormat)
    from gui.main_window import MainWindow
    from gui.widgets.analysis_result_summary import AnalysisResultSummary
    from gui.widgets.run_parameter_groups import parameter_groups
    from application.services.result_table_service import ResultTableService
    from application.services.export_service import ExportService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
    from domain.models.rasp_project import AnalysisRun, ProjectObject
    from domain.models.biogeobears_result import BioGeoBEARSResult, BioGeoBEARSNodeResult
    from domain.models.continuous_trait_result import ContinuousTraitResult, ContinuousTraitNodeResult

    project_copy = work / ("project_" + uuid.uuid4().hex[:8])
    shutil.copytree(str(args.project), str(project_copy))
    report["project_copy"] = str(project_copy)
    owned = []
    def passed(text):
        report["checks"].append(text)
        print("PASS:", text, flush=True)

    def capture(widget, name):
        QTest.qWait(80)
        assert widget.grab().save(str(work / (name + ".png")))
        report["screenshots"].append(name + ".png")

    def wait(widget, timeout=30):
        started = time.monotonic()
        while widget.loading:
            assert time.monotonic() - started < timeout, widget.message.text()
            time.sleep(.01)
            QTest.qWait(20)
        QTest.qWait(20)

    def inspect_warnings(widget, expected, screenshot=None):
        observed = []

        def read_dialog():
            dialog = QApplication.activeModalWidget() or widget.findChild(QDialog)
            assert isinstance(dialog, QDialog)
            text = dialog.findChild(QPlainTextEdit)
            assert text.isReadOnly()
            observed.append(text.toPlainText())
            if screenshot:
                capture(dialog, screenshot)
            dialog.reject()

        QTimer.singleShot(0, read_dialog)
        widget.warning_details.click()
        assert observed == ["\n\n".join(expected)]

    def parameter_value(tree, group_name, label):
        for index in range(tree.topLevelItemCount()):
            group = tree.topLevelItem(index)
            if group.text(0) == group_name:
                for child in range(group.childCount()):
                    row = group.child(child)
                    if row.text(0) == label:
                        assert group.isExpanded()
                        return row.text(1)
        raise AssertionError((group_name, label))

    def exercise():
        host = MainWindow()
        owned.append(host)
        host._set_current_project(host.project_service.open(project_copy), restore=False)
        host.resize(1280, 900)
        host.show()
        project = host.current_project
        original = deepcopy(project.to_dict())
        current_tree = host.current_tree
        widget = host.workspace.result_text
        requests = {}
        for run in project.runs:
            host.project_explorer.select_run(run.run_id)
            host.workspace.run_tabs.setCurrentIndex(0)
            wait(widget)
            assert not widget.message.text().startswith("Cannot"), (run.method, widget.message.text())
            assert widget.model.rowCount() > 0, (run.method, widget.toPlainText())
            assert widget.table.editTriggers() == QAbstractItemView.NoEditTriggers
            result = project.object_by_id(host.workspace.result_combo.currentData())
            request = host.workspace._result_request(project, run, result)
            requests.setdefault(run.method, (run, result, request))
            assert "Sources" not in widget.toPlainText()
            assert "Maximum range size" not in widget.toPlainText()
            capture(host, run.method.replace("+", "_") + "_results")
            if run.method == "DIVA":
                assert widget.model.headers == ["Node", "Equally optimal ranges"]
                assert widget.model.rowCount() == 35
            if run.method == "BioGeoBEARS-DEC":
                from ete3 import Tree
                from infrastructure.tree.tree_reader import TreeReader
                from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
                tree = Tree(TreeReader().read_tree(request["tree_path"]), format=1)
                parsed = BioGeoBEARSOutputParser().parse(reference_tree=tree,
                    output_json_path=request["path"], area_names=result.metadata["area_names"])
                assert "Log likelihood: %.6g" % parsed.model_statistics["log_likelihood"] in widget.toPlainText()
                assert widget.model.rowCount() == len(parsed.node_results)
                rows = {(row[0], row[1]): row[2] for row in widget._tables[1]["rows"]}
                for node in parsed.node_results.values():
                    for state, probability in node.state_supports.items():
                        # Same precision as existing node-summary CSV; no normalization.
                        assert abs(rows[int(node.display_node_id), state] - probability) < 0.00001
            if run.method == "phytools":
                snapshot = TraitResultSnapshotService().read(request["path"], None, project.root_path)
                rows = {row[0]: row for row in widget.model.rows}
                for node in snapshot.node_results.values():
                    row = rows[int(node.display_node_id)]
                    assert row[1:] == [node.mean, node.lower95, node.upper95]
            passed(run.method + ": real saved output, populated native table")
        assert host.current_tree is current_tree
        assert project.to_dict() == original
        passed("Browsing results does not replace current inputs or mutate the project")

        bsm_run, bsm_item, bsm_request = requests["BioGeoBEARS-DEC-BSM"]
        host.project_explorer.select_run(bsm_run.run_id)
        host.workspace.run_tabs.setCurrentIndex(0)
        wait(widget)
        assert sum(row[2] for row in widget.model.rows) == 4214
        widget.table_choice.setCurrentIndex(1)
        assert widget.model.rowCount() == 10
        routes = {(r[0], r[1]): r for r in widget.model.rows}
        assert routes["B", "D"][2:4] == (197.0, 1.97)
        assert routes["C", "D"][2:4] == (1.0, 0.01)
        capture(host, "bsm_routes")
        widget.table.sortByColumn(3, Qt.DescendingOrder)
        assert widget.proxy.index(0, 3).data(Qt.UserRole) == 1.97
        widget.search.setText("B")
        assert 0 < widget.proxy.rowCount() < 10
        widget.table.selectRow(0)
        QTest.keyClick(widget.table, Qt.Key_C, Qt.ControlModifier)
        assert "\t" in app.clipboard().text()
        prior_rows = widget.proxy.rowCount()
        host.workspace._result_changed()
        assert widget.table_choice.currentIndex() == 1 and widget.proxy.rowCount() == prior_rows
        assert widget.search.text() == "B"
        passed("BSM uses all saved route counts including 0.01; numeric sorting, filter, copy, refresh are stable")

        widget.search.clear()
        for width, height in ((1040, 740), (1280, 900)):
            host.resize(width, height)
            capture(host, "bsm_routes_%s" % width)
            assert widget.search.geometry().right() <= widget.width()
        host.showMaximized()
        capture(host, "bsm_routes_maximized")
        host.showNormal()
        host.resize(1280, 900)
        host.workspace.run_tabs.setCurrentIndex(1)
        assert host.workspace.repeat_button.parentWidget() is host.workspace.input_page
        assert host.workspace.parameters.topLevelItemCount() > 0
        capture(host, "inputs_parameters")
        ws = host.workspace
        assert [ws.run_tabs.tabText(i) for i in range(ws.run_tabs.count())] == [
            "Results", "Inputs and Parameters", "Run Record"
        ]
        ws.show_run_record()
        assert ws.log_text.isReadOnly() and ws.log_text.isVisible()
        selected_log = ws.log_combo.currentData()
        details = ws.record_details.text()
        with patch.object(ws, "_read_log", wraps=ws._read_log) as read_log:
            ws.record_view.setCurrentIndex(ws.record_view.findData("metadata"))
            ws._refresh_visible_record()
            assert not read_log.called
        assert ws.raw_metadata.isReadOnly() and ws.raw_metadata.isVisible()
        assert not ws.log_combo.isVisible() and not ws.log_text.isVisible()
        assert ws.record_details.text() == details
        raw = ws.raw_metadata.toPlainText()
        assert json.loads(raw)["run_id"] == bsm_run.run_id
        ws.copy_metadata.click()
        assert app.clipboard().text() == raw
        host.statusBar().clearMessage()
        ws.record_view.setCurrentIndex(ws.record_view.findData("logs"))
        assert ws.log_combo.currentData() == selected_log and not ws.copy_metadata.isVisible()
        passed("One Run Record tab switches modes, preserves the log selection and copies complete JSON")

        special = "A\u00a0B\u2028C\u2029D"
        no_log = AnalysisRun("test_no_log", "DEC", "failed", run_directory="runs/not_created",
                             requested_config={"test_unicode": special})
        project.runs.append(no_log)
        host.hide()
        try:
            ws.show_run(no_log.run_id)
        finally:
            host.show()
        assert ws.run_tabs.currentWidget() is ws.run_record_page
        assert not ws.open_run_folder.isEnabled() and not ws.log_combo.isVisible()
        assert "runs/not_created" in ws.record_details.text()
        assert ws.log_text.toPlainText() == "No log file is available for this analysis."
        ws.show_run_record("metadata")
        assert json.loads(ws.raw_metadata.toPlainText())["requested_config"]["test_unicode"] == special
        with patch.object(QApplication, "clipboard") as clipboard:
            ws.copy_metadata.click()
        clipboard.return_value.setText.assert_called_once()
        copied = clipboard.return_value.setText.call_args[0][0]
        assert json.loads(copied)["requested_config"]["test_unicode"] == special
        host.statusBar().clearMessage()
        passed("Hidden selection immediately replaces stale logs; clipboard JSON preserves special Unicode")

        # Multiple outputs remain separately selectable; one output hides only the selector.
        multi = AnalysisRun("test_multi", "BioGeoBEARS Model Test", "completed",
            input_object_ids=requests["BioGeoBEARS-DEC"][0].input_object_ids,
            output_object_ids=[requests["BioGeoBEARS-DEC"][1].object_id, bsm_item.object_id],
            run_directory=bsm_run.run_directory)
        project.runs.append(multi)
        host.project_explorer.set_project(project)
        host.project_explorer.select_run(multi.run_id)
        host.workspace.run_tabs.setCurrentIndex(0)
        wait(widget)
        assert host.workspace.result_combo.count() == 2
        assert host.workspace.result_combo.isVisible()
        host.workspace.result_combo.setCurrentIndex(host.workspace.result_combo.findData(bsm_item.object_id))
        wait(widget)
        assert widget.model.rowCount() == 5
        passed("Multiple outputs in one analysis select the correct table")

        for state in ("running", "failed", "cancelled", "interrupted"):
            run = AnalysisRun("test_" + state, "DEC", state, run_directory=bsm_run.run_directory,
                error_message="Engine stopped" if state == "failed" else "")
            project.runs.append(run)
            host.workspace.show_run(run.run_id)
            assert widget.model.rowCount() == 0 and widget.message.text()
        passed("Running/failed/cancelled/interrupted states do not retain the preceding result")

        isolated = AnalysisResultSummary()
        owned.append(isolated)
        isolated.resize(900, 620)
        isolated.show()
        missing = dict(bsm_request, path=str(work / "missing/rasp5_bsm_event_index.json"))
        isolated.load_request("missing", missing)
        wait(isolated)
        assert "Cannot read" in isolated.message.text()
        assert isolated.model.rowCount() == 0
        capture(isolated, "missing_result")

        # Deliberately delay reads to verify responsiveness, latest-selection ownership and close.
        real_load = ResultTableService.load
        def slow_load(service, request):
            time.sleep(0.25)
            return real_load(service, request)
        pulses = []
        pulse = QTimer()
        pulse.setInterval(10)
        pulse.timeout.connect(lambda: pulses.append(1))
        pulse.start()
        with patch.object(ResultTableService, "load", slow_load):
            isolated.load_request("slow_bsm", bsm_request)
            isolated.load_request("latest_continuous", requests["phytools"][2])
            wait(isolated)
            assert isolated.model.rowCount() == 35
            assert isolated.model.headers[1] == "Mean"
            assert len(pulses) >= 10
            isolated.load_request("close_pending", bsm_request)
            isolated.close()
            isolated.deleteLater()
            QTest.qWait(500)
            owned.remove(isolated)
        pulse.stop()
        passed("Missing file is explicit; delayed loading stays responsive, drops stale selection and closes safely")

        service = ResultTableService()
        result = BioGeoBEARSResult(reference_tree=None, model_name="BayArea")
        result.node_results["a|b"] = BioGeoBEARSNodeResult(node_key="a|b", display_node_id="37",
            states=["A", "AB"], state_supports={"A": 0.0, "AB": 100.0})
        result.parse_warnings = [
            "Chain %s: Low effective sample size; inspect chain convergence and compare independent seeds." % n
            for n in range(1, 25)
        ]
        path = work / "bayarea_fixture.json"
        BiogeographicResultSnapshotService().write(result, path, work)
        request = {"type": "reconstruction_result", "metadata": {"method": "BayArea"},
                   "root": str(work), "path": str(path)}
        data = service.load(request)
        assert sorted(row[2] for row in data["tables"][1]["rows"]) == [0.0, 100.0]
        assert data["warnings"] == result.parse_warnings
        summary = AnalysisResultSummary()
        owned.append(summary)
        summary.resize(680, 500)
        summary.show()
        summary.load_request("bayarea", request, warnings=[result.parse_warnings[0]])
        wait(summary)
        assert not summary.message.isVisible() and summary.warning_bar.isVisible()
        assert summary.warning_count.text() == "24 result warnings"
        assert summary.table.viewport().height() >= 8 * summary.table.verticalHeader().defaultSectionSize()
        inspect_warnings(summary, result.parse_warnings)
        summary.clear()
        assert not summary.warning_bar.isVisible()
        warning = "Interpret the estimates with caution."
        summary.load_request("dec_warning", requests["DEC"][2], warnings=[warning])
        wait(summary)
        assert summary.message.isVisible() and warning in summary.message.text()
        assert not summary.warning_bar.isVisible()
        passed("BayArea warnings open as full, deduplicated text; other methods keep warnings inline")
        from domain.models.sdiva_result import SDivaNodeResult, SDivaResult
        series = SDivaResult(reference_tree=None, tree_count_total=100,
            reference_diva_node_ids={"a|b": 37}, input_tree_count=100, effective_tree_count=100)
        series.node_results["a|b"] = SDivaNodeResult("a|b", 90, 100, states=["A", "B"],
            state_supports={"A": 60.0, "B": 30.0})
        data = service.from_result(series)
        assert data["tables"][0]["headers"][2] == "State support (%)"
        assert data["tables"][0]["rows"][0] == [37, "A", 60.0, 90, 100]
        from domain.models.trait_model_result import TraitModelResult
        model = TraitModelResult(model_statistics={"tree_count": 100, "numeric_summaries":
            {"Lh": {"mean": -10.0, "min": -12.0, "max": -8.0, "n": 100}}})
        data = service.from_result(model, True)
        assert data["tables"][0]["rows"] == [("Lh", -10.0, -12.0, -8.0, 100)]
        result.node_results["a|b"].state_supports = {"A": 50.0, "AB": 50.0}
        assert service.from_result(result)["tables"][0]["rows"][0][1:] == ["A, AB", 50.0]
        passed("S-DIVA keeps its support denominator; tied states and model-level statistics are retained")
        result.model_name = "S-ape ace"
        result.metadata = {"tree_set": True}
        result.input_tree_count = 10
        node = result.node_results["a|b"]
        node.state_supports = {"A": 90.0, "AB": 10.0}
        node.supporting_tree_count, node.total_tree_count = 1, 10
        data = service.from_result(result, True)
        assert data["tables"][0]["rows"][0] == [37, "A", 90.0, 1, 10]
        assert data["tables"][1]["rows"][0][-2:] == [1, 10]
        node.supporting_tree_count = 0
        assert service.from_result(result, True)["tables"][0]["rows"][0][-2:] == [0, 10]
        passed("S-ape shows the saved supporting/total tree counts, including zero; probabilities unchanged")

        continuous = ContinuousTraitResult(reference_tree=None, trait_transform="log",
            trait_display_scale="original", metadata={"uncertainty_kind": "confidence_interval",
            "summary_statistic": "mean", "interval_label": "95% CI"})
        continuous.node_results["a|b"] = ContinuousTraitNodeResult(node_key="a|b", display_node_id="37",
            mean=1.0, lower95=0.5, upper95=1.5, raw_method_payload={
            "original_mean": 2.718, "original_lower95": 1.649, "original_upper95": 4.482})
        table = service.from_result(continuous, True)["tables"][0]
        assert table["rows"][0][1:] == [2.718, 1.649, 4.482]
        continuous.metadata["uncertainty_kind"] = "point_estimate"
        assert len(service.from_result(continuous, True)["tables"][0]["headers"]) == 2
        passed("BayArea snapshot warnings and true zero; continuous display scale and interval semantics")

        from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
        from domain.models.biogeobears_model_test_result import (
            BioGeoBEARSModelTestResult, BioGeoBEARSModelTestRow, BioGeoBEARSModelTestLRTEntry)
        comparison = BioGeoBEARSModelTestResult(rows=[
            BioGeoBEARSModelTestRow("DEC", "DEC", success=True, log_likelihood=-44.4, num_params=2,
                aic=92.8, aicc=93.1, delta_aic=0.0, delta_aicc=0.0, weight=1.0),
            BioGeoBEARSModelTestRow("DEC+J", "DEC+J", error_message="Fit failed")],
            lrt_entries=[BioGeoBEARSModelTestLRTEntry("DEC+J", "DEC", "DEC+J", "DEC", error_message="Unavailable")])
        path = work / "comparison.json"
        ModelComparisonSnapshotService().write(comparison, path, work)
        data = service.load({"type": "model_comparison", "root": str(work), "path": str(path)})
        likelihood_column = data["tables"][0]["headers"].index("Log likelihood")
        assert data["tables"][0]["rows"][1][likelihood_column] is None
        assert len(data["tables"]) == 2
        passed("Model comparison: saved estimates, missing values, failures and LRT table")

        # Large read-only view: no item/widget per cell and no redraw-triggered reparse.
        large = AnalysisResultSummary()
        owned.append(large)
        large.resize(900, 650)
        large.show()
        big = {"tables": [service.table("Node ranges", ["Node", "Range", "Probability (%)"],
            [(i // 10 + 1535, "A" + str(i % 10), 10.0) for i in range(15340)])]}
        started = time.monotonic()
        large._show_data(big)
        QTest.qWait(30)
        assert time.monotonic() - started < 3
        assert large.model.rowCount() == 15340
        capture(large, "large_table")
        started = time.monotonic()
        QTest.keyClicks(large.search, "1535")
        assert large.proxy.rowCount() == 10
        assert time.monotonic() - started < 3
        passed("15,340-row fixture renders with model/view cells and stays scrollable")
        stale = AnalysisResultSummary()
        owned.append(stale)
        stale.load_request("bsm_stale", bsm_request)
        wait(stale)
        assert stale.model.rowCount() == 5
        index_path = Path(bsm_request["path"])
        index_before = index_path.read_bytes()
        with (index_path.parent / "bsm_ana_events.csv").open("a", encoding="utf-8") as stream:
            stream.write("\n")
        stale.load_request("bsm_stale", bsm_request)
        wait(stale)
        assert "source files changed" in stale.message.text()
        assert stale.model.rowCount() == 0
        assert index_path.read_bytes() == index_before
        capture(stale, "stale_bsm")
        passed("Changing a BSM source invalidates both the view cache and saved index without rebuilding it")

        for method, values, expected in (
            ("DEC", {"include_null_range": False, "model_name": "DEC", "threads": 4},
             ["Model and priors", "Ranges, geography and time", "Execution and files"]),
            ("corHMM", {"root_prior": "equal", "max_evaluations": 500, "trait_columns": ["Trait"],
                        "unknown_key": {"test": 1}},
             ["Model and priors", "Sampling and optimization", "Data preparation", "Additional fields"]),
            ("BayArea", {"bayarea_trace_diagnostics": {"gain": 2.5}}, ["Fit and diagnostics"]),
        ):
            groups = parameter_groups(values)
            assert [group for group, _ in groups] == expected, method
            flattened = [entry for _, entries in groups for entry in entries]
            assert len(flattened) == len(values) and dict(flattened) == values
        passed("Geography and trait settings use the same groups; unknown values are retained")

        trait_run = requests["phytools"][0]
        host.project_explorer.select_run(trait_run.run_id)
        ws = host.workspace
        ws.run_tabs.setCurrentIndex(1)
        assert ws.parameter_view.currentData() == "configured"
        assert parameter_value(ws.parameters, "Data preparation", "Trait column") == trait_run.requested_config["trait_column"]
        ws.parameter_view.setCurrentIndex(ws.parameter_view.findData("recorded"))
        assert parameter_value(ws.parameters, "Fit and diagnostics", "Result node count") == str(
            trait_run.effective_parameters["result_node_count"])
        passed("Real phytools configured and recorded parameter cells match the saved values")

        if args.bayarea_project:
            bayarea_copy = work / "bayarea_project"
            shutil.copytree(args.bayarea_project, bayarea_copy)
            project = host.project_service.open(bayarea_copy)
            host._set_current_project(project, restore=False)
            run = next(run for run in project.runs if run.method == "BayArea-DISTANCE_NORM")
            host.project_explorer.select_run(run.run_id)
            host.workspace.run_tabs.setCurrentIndex(0)
            wait(widget)
            assert widget.model.rowCount() == 18
            assert widget.warning_count.text() == "25 result warnings"
            ws = host.workspace
            assert not ws.subtitle.isVisible()
            assert not host.progress_dock.isVisible() and not host.statusBar().isVisible()
            assert widget.table.viewport().height() >= 12 * widget.table.verticalHeader().defaultSectionSize()
            capture(host, "bayarea_results")
            inspect_warnings(widget, widget._data_warnings, "bayarea_warnings")

            ws.show_run_record()
            assert "Started: " + run.started_at.replace("T", " ", 1) in ws.record_details.text()
            assert run.run_directory in ws.record_details.text()
            assert ws.open_run_folder.isVisible() and ws.open_run_folder.isEnabled()
            assert ws.log_combo.currentText() == "rasp.log"
            with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
                ws.open_run_folder.click()
            assert Path(opened.call_args[0][0].toLocalFile()) == bayarea_copy / run.run_directory
            capture(host, "bayarea_run_record_logs")
            ws.show_run_record("metadata")
            assert ws.open_run_folder.isVisible() and ws.raw_metadata.isVisible()
            capture(host, "bayarea_run_record_metadata")
            passed("Completed result has no redundant header or idle task area; Run Record keeps time and opens the run folder")

            ws.run_tabs.setCurrentIndex(1)
            assert ws.parameter_view.currentData() == "configured"
            groups = {ws.parameters.topLevelItem(i).text(0): ws.parameters.topLevelItem(i)
                      for i in range(ws.parameters.topLevelItemCount())}
            assert "Tree" not in groups and "Range Matrix" not in groups
            assert not groups["Additional fields"].isExpanded()
            geography = groups["Ranges, geography and time"]
            coordinates = next(geography.child(i) for i in range(geography.childCount())
                               if geography.child(i).text(0) == "Coordinates")
            assert coordinates.childCount() and not coordinates.isExpanded()
            capture(host, "bayarea_configured")
            ws.parameter_view.setCurrentIndex(ws.parameter_view.findData("recorded"))
            groups = [ws.parameters.topLevelItem(i).text(0) for i in range(ws.parameters.topLevelItemCount())]
            assert "Fit and diagnostics" in groups
            capture(host, "bayarea_recorded")
            ws.source_links.itemAt(0).widget().findChild(QPushButton).click()
            assert ws.identity[0] != "run" and ws.return_button.isVisible()
            ws.return_button.click()
            assert ws.identity == ("run", run.run_id) and ws.run_tabs.currentIndex() == 1
            assert ws.parameter_view.currentData() == "recorded"
            metadata = json.loads(ws._raw_metadata_json)
            assert metadata["requested_config"] == run.requested_config
            assert metadata["effective_parameters"] == run.effective_parameters
            passed("Saved Psychotria BayArea: 18 nodes, 25 warnings, grouped settings and input back navigation")

        if args.biogeo_rs_project:
            rust_copy = work / "biogeo_rs_project"
            shutil.copytree(args.biogeo_rs_project, rust_copy)
            project = host.project_service.open(rust_copy)
            host._set_current_project(project, restore=False)
            ws = host.workspace
            from ete3 import Tree
            from infrastructure.tree.clade_node_identity import CladeNodeIdentityService
            from infrastructure.tree.tree_reader import TreeReader
            from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
            rust_run = next(run for run in project.runs if run.method == "biogeo-rs")
            r_run = next(run for run in project.runs if run.method == "BioGeoBEARS-DEC")
            rust_item = project.object_by_id(rust_run.output_object_ids[0])
            r_item = project.object_by_id(r_run.output_object_ids[0])
            rust_request = ws._result_request(project, rust_run, rust_item)
            r_request = ws._result_request(project, r_run, r_item)
            assert rust_request["tree_path"] == r_request["tree_path"]
            tree = Tree(TreeReader().read_tree(r_request["tree_path"]), format=1)
            r_result = BioGeoBEARSOutputParser().parse(reference_tree=tree,
                output_json_path=r_request["path"], area_names=r_item.metadata["area_names"])
            expected = {key: node.display_node_id for key, node in r_result.node_results.items()}
            assert sorted(map(int, expected.values())) == list(range(20, 38))

            snapshot = Path(rust_request["path"])
            original_bytes = snapshot.read_bytes()
            raw = json.loads(original_bytes)
            assert any(str(row["raw_method_payload"]["engine_node_id"]) == row["display_node_id"] != expected[key]
                       for key, row in raw["node_results"].items())
            host.project_explorer.select_run(rust_run.run_id)
            wait(widget)
            assert [row[0] for row in widget.model.rows] == list(range(20, 38))
            capture(host, "biogeo-rs-reference-node-ids")
            widget.table_choice.setCurrentIndex(1)
            probabilities = {(row[0], row[1]): row[2] for row in widget.model.rows}
            for key, row in raw["node_results"].items():
                for state, value in row["state_supports"].items():
                    assert probabilities[int(expected[key]), state] == value
            host._activate_project_object(rust_item.object_id)
            view = host.current_result_window
            assert view and view.isVisible()
            assert {key: node.display_node_id for key, node in view.standard_node_payloads.items()} == expected
            view._set_selected_clade(CladeNodeIdentityService.node_clade_key(tree), toggle=False)
            assert view.statusBar().currentMessage() == "Selected node: node 37"
            view.close()
            assert snapshot.read_bytes() == original_bytes

            raw.pop("biogeo_rs_reference_newick")
            legacy = work / "legacy_rust_without_embedded_tree.json"
            legacy.write_text(json.dumps(raw), encoding="utf-8")
            missing = str(work / "missing.tree")
            legacy_data = service.load(dict(rust_request, path=str(legacy), tree_path=missing))
            assert [row[0] for row in legacy_data["tables"][0]["rows"]] == list(range(20, 38))
            raw["model_statistics"]["artifact_path"] = str(rust_copy / "missing-artifact")
            legacy.write_text(json.dumps(raw), encoding="utf-8")
            legacy_data = service.load(dict(rust_request, path=str(legacy)))
            assert [row[0] for row in legacy_data["tables"][0]["rows"]] == list(range(20, 38))
            legacy_data = service.load(dict(rust_request, path=str(legacy), tree_path=missing))
            rows = legacy_data["tables"][0]["rows"]
            assert len(rows) == 18 and all(row[0].startswith("Clade: ") for row in rows)
            assert "Reference tree unavailable" in " ".join(legacy_data["warnings"])
            passed("Saved Rust table and tree share R reference IDs 20-37; probabilities and original files are unchanged")

        if args.regional_project:
            regional_copy = work / ("regional_" + uuid.uuid4().hex[:8])
            shutil.copytree(str(args.regional_project), str(regional_copy))
            project = host.project_service.open(regional_copy)
            host._set_current_project(project, restore=False)
            ws = host.workspace
            widget = ws.result_text
            batch = next(r for r in project.runs if r.method == "Regional Assembly Batch")
            assembly = next(r for r in project.runs if r.method == "Regional Assembly")
            host.project_explorer.select_run(batch.run_id)
            ws.run_tabs.setCurrentIndex(1)
            picker = ws.regional_inputs
            assert picker.kind.count() == 3
            for index in range(3):
                picker.kind.setCurrentIndex(index)
                assert picker.choice.count() == 17
            host.project_explorer.select_run(assembly.run_id)
            ws.run_tabs.setCurrentIndex(0)
            wait(widget, timeout=180)
            assert widget.warning_bar.isVisible() and not widget.message.isVisible()
            assert "3,123" in widget.warning_count.text() and widget.model.rowCount() == 11776
            assert widget.table.viewport().height() > widget.height() * 0.5
            inspect_warnings(widget, widget._display_warnings)
            capture(host, "regional_results")
            ws.run_tabs.setCurrentIndex(1)
            assert not ws.source_scroll.isVisible() and picker.only_kind.text() == "Histories with dispersal origins (17)"
            assert picker.choice.count() == 17 and not picker.kind.isVisible()
            assert parameter_value(ws.parameters, "Regions and time", "Oldest age (Ma)") == "Full input span"
            assert parameter_value(ws.parameters, "History sampling", "Joint histories") == "100"
            capture(host, "regional_inputs")
            ws.parameter_view.setCurrentIndex(1)
            picker.choice.setCurrentIndex(10)
            selected = picker.choice.currentData()
            picker.open_button.click()
            assert ws.identity == ("run", project.object_by_id(selected).generated_by_run_id)
            assert ws.return_button.isVisible()
            ws.return_button.click()
            assert ws.identity == ("run", assembly.run_id) and ws.run_tabs.currentIndex() == 1
            assert picker.choice.currentData() == selected and ws.parameter_view.currentIndex() == 1
            passed("Ding2020 regional results: compact diagnostics, all inputs, and return to selected history")

        panel = host.progress_panel
        panel.set_idle()
        assert not host.progress_dock.isVisible() and not host.statusBar().isVisible()
        panel.set_busy_indeterminate("Running DEC")
        host._set_status_message("Running DEC")
        assert host.progress_dock.isVisible() and not host.statusBar().isVisible()
        cancelled = []
        panel.set_cancel_handler(lambda: cancelled.append(True))
        assert panel.progress_bar.isVisible() and panel.cancel_button.isVisible()
        panel.cancel_button.click()
        assert cancelled == [True] and not panel.cancel_button.isEnabled()
        panel.set_cancelled("DEC cancelled")
        assert not host.progress_dock.isVisible() and host.statusBar().currentMessage() == "DEC cancelled"
        panel.set_done("DEC completed")
        assert not host.progress_dock.isVisible()
        assert host.statusBar().isVisible() and host.statusBar().currentMessage() == "DEC completed"
        deadline = time.monotonic() + 6
        while host.statusBar().isVisible() and time.monotonic() < deadline:
            QTest.qWait(50)
        assert not host.statusBar().isVisible()
        host._set_task_run()
        panel.set_error("Export failed")
        assert host.progress_dock.isVisible() and not host.statusBar().isVisible()
        host.task_details_button.click()
        assert host.application_log_dock.isVisible()
        host.application_log_dock.hide()
        host.dismiss_task_button.click()
        assert not host.progress_dock.isVisible()
        passed("Task area shows progress/cancel and failure actions, and completion clears itself")

        report["completed"] = True
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        for window in owned:
            window.close()
            window.deleteLater()
        QTimer.singleShot(100, app.quit)
    QTimer.singleShot(0, exercise)
    app.exec_()
    return 0 if report.get("completed") else 1


if __name__ == "__main__":
    sys.exit(main())
