"""Exercise native Qt result tables against real Anolis outputs and explicit fixtures."""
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
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QWidget, QAbstractItemView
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

    def wait(widget):
        started = time.monotonic()
        while widget.loading:
            assert time.monotonic() - started < 30, widget.message.text()
            QTest.qWait(20)
        QTest.qWait(20)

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
            requests[run.method] = (run, result, request)
            assert "Sources" not in widget.toPlainText()
            assert "Maximum range size" not in widget.toPlainText()
            capture(host, run.method.replace("+", "_") + "_results")
            if run.method == "DIVA":
                assert widget.model.headers == ["Node", "Equally optimal ranges"]
                assert widget.model.rowCount() == 35
            if run.method == "BioGeoBEARS-DEC":
                assert "Log likelihood: -44.4865" in widget.toPlainText()
                assert widget.model.rowCount() == 35
                from ete3 import Tree
                from infrastructure.tree.tree_reader import TreeReader
                from infrastructure.biogeobears.biogeobears_output_parser import BioGeoBEARSOutputParser
                tree = Tree(TreeReader().read_tree(request["tree_path"]), format=1)
                parsed = BioGeoBEARSOutputParser().parse(reference_tree=tree,
                    output_json_path=request["path"], area_names=result.metadata["area_names"])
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
        host.workspace.run_tabs.setCurrentIndex(2)
        assert host.workspace.log_text.isReadOnly()
        host.workspace.run_tabs.setCurrentIndex(3)
        assert json.loads(host.workspace.raw_metadata.toPlainText())["run_id"] == bsm_run.run_id
        passed("Small/normal/maximized layouts; Inputs, Log and Raw Metadata preserved")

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
        result.parse_warnings = ["Low effective sample size; inspect chain convergence."]
        path = work / "bayarea_fixture.json"
        BiogeographicResultSnapshotService().write(result, path, work)
        data = service.load({"type": "reconstruction_result", "metadata": {"method": "BayArea"},
                             "root": str(work), "path": str(path)})
        assert sorted(row[2] for row in data["tables"][1]["rows"]) == [0.0, 100.0]
        assert data["warnings"] == result.parse_warnings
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
        assert data["tables"][0]["rows"][1][2] is None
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
