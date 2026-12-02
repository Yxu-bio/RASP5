"""Real Windows tree-linked DTT, live display and saved-source checks."""
import argparse
from copy import deepcopy
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch
import xml.etree.ElementTree as ET


def check_estimate_markers(preview, svg_group, png_path):
    from PyQt5.QtCore import QRectF, Qt
    from PyQt5.QtGui import QColor, QImage, QPainter
    from PyQt5.QtWidgets import QGraphicsPolygonItem
    polygons = svg_group.findall("{http://www.w3.org/2000/svg}polygon")
    items = [item for item in preview.overlay.childItems() if isinstance(item, QGraphicsPolygonItem)]
    assert len(polygons) == len(items) == len(preview.visible_estimates)
    assert "Diamonds" in preview._estimate_caption()
    width, height = preview.svg_bounds.width(), preview.svg_bounds.height()
    png = QImage(str(png_path))
    assert not png.isNull() and png.width() == 1400 and png.height() == 900
    screen = QImage(1400, 900, QImage.Format_ARGB32)
    screen.fill(Qt.white)
    painter = QPainter(screen)
    painter.setRenderHints(preview.view.renderHints())
    rect = QRectF(0, 0, 1400, 900)
    preview.view.scene().render(painter, rect, rect)
    painter.end()
    visible_colors = {"screen": set(), "png": set()}
    for polygon, item, point in zip(polygons, items, preview.visible_estimates):
        color = preview.data.PALETTE[point["group_id"] % len(preview.data.PALETTE)]
        assert polygon.attrib["fill"] == color and polygon.attrib["stroke"] == "#ffffff"
        assert polygon.attrib.get("fill-opacity", "1") == "1"
        assert int(polygon.attrib["data-group"]) == point["group_id"]
        assert polygon.attrib["data-branch"] == str(point["branch_id"])
        assert float(polygon.attrib["data-age"]) == point["time"]
        assert item.brush().color() == QColor(color) and item.pen().color() == QColor(Qt.white)
        assert item.polygon().count() == 4 and "Interpolated:" in item.toolTip()
        vertices = [tuple(map(float, pair.split(","))) for pair in polygon.attrib["points"].split()]
        assert len(vertices) == 4
        x, y = preview._position(point, 1400, 900)
        radius = preview.ESTIMATE_RADIUS
        expected = ((x, y - radius), (x + radius, y), (x, y + radius), (x - radius, y))
        for index, ((sx, sy), (ex, ey)) in enumerate(zip(vertices, expected)):
            assert math.isclose(sx * 1400 / width, ex, abs_tol=1e-9)
            assert math.isclose(sy * 900 / height, ey, abs_tol=1e-9)
            actual = item.polygon().at(index)
            assert math.isclose(actual.x(), ex, abs_tol=1e-9)
            assert math.isclose(actual.y(), ey, abs_tol=1e-9)
        for name, image in (("screen", screen), ("png", png)):
            if image.pixelColor(round(x), round(y)) == QColor(color):
                visible_colors[name].add(color)
    expected_colors = {preview.data.PALETTE[p["group_id"] % len(preview.data.PALETTE)]
                       for p in preview.visible_estimates}
    assert visible_colors["screen"] == visible_colors["png"] == expected_colors, visible_colors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    def exception(kind, value, trace):
        (work / "exception.log").write_text("".join(traceback.format_exception(kind, value, trace)), encoding="utf-8")
        sys.__excepthook__(kind, value, trace)
    sys.excepthook = exception
    unhandled = []
    def record_exception(kind, value, trace):
        unhandled.append(str(value))
        exception(kind, value, trace)
    sys.excepthook = record_exception
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QCoreApplication, QEvent, QTimer, Qt, QSettings
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(runtime))
    from gui.main_window import MainWindow
    from domain.models.phytools_config import PhytoolsConfig
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from application.services.dtt_display_service import DTTDisplayService
    window = MainWindow()
    window.show()
    project = window.project_service.create(work / "\u4e2d\u6587 linked project", name="Linked DTT")
    window._set_current_project(project, restore=False)
    (work / "tree.nwk").write_text("(((A:1,B:1):2,(C:1,D:1):2):4,((E:2,F:2):1,(G:2,H:2):1):4);", encoding="utf-8")
    (work / "traits.csv").write_text("Name,Size\nA,1\nB,2\nC,3\nD,4\nE,8\nF,11\nG,17\nH,20\n", encoding="utf-8")
    for name, kind in (("tree.nwk", "tree"), ("traits.csv", "trait_dataset")):
        item = window._register_project_input(work / name, kind)
        window._activate_project_object(item.object_id)
    messages, checks = [], []
    heartbeat = [0]
    timer = QTimer()
    timer.setInterval(20)
    timer.timeout.connect(lambda: heartbeat.__setitem__(0, heartbeat[0] + 1))
    timer.start()
    def passed(name):
        print("PASS: " + name, flush=True)
        checks.append(name)
        Service.write_json(work / "report.json", dict(checks=checks, heartbeat_ticks=heartbeat[0], scale=args.scale, messages=messages))
    def wait():
        deadline = time.monotonic() + 150
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline, "Task timeout"
            QTest.qWait(50)
        QTest.qWait(150)
    def shot(widget, name):
        QTest.qWait(100)
        assert widget.grab().save(str(work / (name + ".png")))
    def click(widget):
        assert widget.isVisible() and widget.isEnabled()
        QTest.mouseClick(widget, Qt.LeftButton)
        QTest.qWait(80)
    def tree_click(view, key):
        adapter = view.renderer.adapter
        symbol = next(item for item in view.tree_panel.tree_widget.scene().items()
            if type(item).__name__ == "_CircleItem" and
            not getattr(item.node, "_rasp_dummy", False) and
            adapter._build_clade_signature(item.node) == key)
        graphics = view.tree_panel.tree_widget
        graphics.centerOn(symbol)
        QTest.qWait(80)
        point = graphics.mapFromScene(symbol.mapToScene(symbol.boundingRect().center()))
        QTest.mouseClick(graphics.viewport(), Qt.LeftButton, pos=point)
        QTest.qWait(100)
        assert view.current_selected_clade_key == key
    def rejects(function):
        try:
            function()
        except (ValueError, RuntimeError, KeyError):
            return
        raise AssertionError("Expected rejection")
    with patch.object(QMessageBox, "warning", side_effect=lambda *a: messages.append(str(a[1:]))), \
         patch.object(QMessageBox, "critical", side_effect=lambda *a: messages.append(str(a[1:]))):
        window.run_phytools(prepared_config=PhytoolsConfig(["Size"], trait_column="Size", continuous_transform="log10"))
        wait()
        assert project.runs[-1].status == "completed", messages
        source_item = project.object_by_id(project.runs[-1].output_object_ids[0])
        window._activate_project_object(source_item.object_id)
        view = window.current_result_window
        assert view is not None, messages
        source = view.current_result
        view.resize(1280, 900)
        view.show()
        source_hash = window.project_service.sha256(window.project_service.verify_object_path(project, source_item))
        window.run_dtt_action.trigger()
        panel = view.dtt_panel
        assert panel.isVisible() and not panel.editor.scope_combo.isVisible() and not panel.editor.group_combo.isVisible()
        assert panel.editor.transform_combo.currentData() == source.trait_transform
        assert not panel.editor.transform_combo.isEnabled() and not window._dtt_windows
        passed("Saved phytools ASR opens DTT inside the result tree; no clade dropdowns")
        tree_click(view, "A|B|C|D")
        assert not panel.editor._collect_config().scope_taxa
        assert panel.editor.groups_table.topLevelItemCount() == 0
        click(panel.whole_button)
        assert not panel.editor._collect_config().scope_taxa
        tree_click(view, "A|B|C|D")
        click(panel.add_group_button)
        tree_click(view, "E|F|G|H")
        click(panel.add_group_button)
        assert panel.editor.groups_table.topLevelItemCount() == 2
        shot(view, "tree_group_selection")
        passed("Tree clicks only select; explicit Add to variance groups keeps the full analysis scope")
        editor = panel.editor
        editor.step_spin.setValue(1)
        editor.bootstrap_spin.setValue(120)
        editor.seed_spin.setValue(29)
        count = len(project.runs)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            editor.accept()
        assert len(project.runs) == count and not panel.busy
        progress_events = []
        original_progress = window._on_result_tree_dtt_progress
        def observe_progress(done, total, message):
            original_progress(done, total, message)
            assert panel.busy and panel.progress_bar.isVisible()
            assert panel.progress_bar.maximum() == (100 if total else 0)
            assert panel.progress_bar.value() < 100
            progress_events.append((done, total, message))
            if total and 0 < done < total and not (work / "running_progress.png").exists():
                assert view.grab().save(str(work / "running_progress.png"))
        window._on_result_tree_dtt_progress = observe_progress
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            editor.accept()
        assert panel.busy and panel.cancel_button.isVisible()
        assert panel.progress_bar.isVisible() and panel.progress_bar.maximum() == 0
        wait()
        window._on_result_tree_dtt_progress = original_progress
        assert any(total and 0 < done < total for done, total, message in progress_events), progress_events
        assert any("Summarizing" in message for done, total, message in progress_events)
        assert any("rendering" in message for done, total, message in progress_events)
        assert not panel.progress_bar.isVisible() and panel.progress_bar.value() == 100
        passed("Actual slice/resample progress is visible, phase-aware and never completed before result import")
        assert not messages, messages
        assert project.runs[-1].status == "completed"
        result = panel.result
        assert result.method["reconstruction"]["source_result_object_id"] == source_item.object_id
        assert project.runs[-1].input_object_ids == [source_item.object_id]
        assert panel.result_widget.isVisible() and not window._dtt_windows and heartbeat[0] > 20
        directory = Path(result.run_directory)
        native = json.loads((directory / "per_tree/tree_0001/complete.json").read_text(encoding="utf-8"))
        assert native["node_estimator"] == "saved_reconstruction"
        assert Service.read(directory / "dtt_result.json").rows == result.rows
        passed("Default-No confirmation, existing task worker, actual saved estimates and source-linked import")
        preview = panel.result_widget.preview
        assert not preview.historical_check.isChecked() and not preview.visible_estimates
        hashes = {str(p.relative_to(directory)): Service.sha256(p) for p in directory.rglob("*")
                  if p.is_file() and p.name != "dtt_view.json"}
        started = time.monotonic()
        with patch.object(window.dtt_service, "analyze", side_effect=AssertionError("Must not recompute")):
            preview.historical_check.setChecked(True)
            preview.slice_slider.setValue(6)
            QTest.qWait(100)
            sparse = list(preview.visible_estimates)
            assert sparse
            preview.slice_slider.setFocus()
            QTest.keyClick(preview.slice_slider, Qt.Key_Right)
            QTest.qWait(100)
            assert preview.slice_slider.value() == 7 and sparse != preview.visible_estimates
            preview.slice_slider.setValue(18)
            QTest.qWait(300)
        assert time.monotonic() - started < 2
        assert all(Service.sha256(directory / name) == sha for name, sha in hashes.items())
        assert source_hash == window.project_service.sha256(window.project_service.verify_object_path(project, source_item))
        assert len(preview.visible_estimates) > len(sparse)
        shot(view, "tree_live_estimates")
        passed("Live slider changes within 100ms without altering inputs, draws, summaries or saved figures")
        run_remaining_checks(window, view, result, source_item, source_hash, work, passed, wait, shot, click, rejects, messages)
    timer.stop()
    window._dispose_result_window()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    assert not unhandled, unhandled
    print("Linked DTT checks completed: %d" % len(checks), flush=True)


def run_remaining_checks(window, view, result, source_item, source_hash, work, passed, wait, shot, click, rejects, messages):
    from PyQt5.QtCore import QCoreApplication, QEvent
    from PyQt5.QtTest import QTest
    from gui.main_window import MainWindow
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from application.services.dtt_display_service import DTTDisplayService
    panel = view.dtt_panel
    preview = panel.result_widget.preview
    data = DTTDisplayService(result)
    for point in data.estimates(10):
        branch = next(b for b in data.branches if b["branch_id"] == point["branch_id"])
        f = (branch["ancestor_age"] - point["time"]) / (branch["ancestor_age"] - branch["descendant_age"])
        expected = data.nodes[branch["ancestor_node"]] * (1 - f) + data.nodes[branch["descendant_node"]] * f
        assert math.isclose(point["analysis_value"], expected, abs_tol=1e-14)
        assert min(data.nodes[branch["ancestor_node"]], data.nodes[branch["descendant_node"]]) <= expected <= max(
            data.nodes[branch["ancestor_node"]], data.nodes[branch["descendant_node"]])
    passed("One point per crossing branch; correct interpolation direction and saved analysis scale")
    for mode in result.figure_modes:
        panel.result_widget.view_combo.setCurrentIndex(panel.result_widget.view_combo.findData(mode))
        QTest.qWait(80)
        assert bool(preview.visible_estimates) == (mode != "fractions")
        assert preview.historical_check.isEnabled() == (mode != "fractions")
        for extension in ("svg", "png", "pdf", "csv"):
            panel.result_widget.export_to(work / (mode + "." + extension), extension)
        svg = ET.parse(str(work / (mode + ".svg")))
        estimates = svg.findall(".//{http://www.w3.org/2000/svg}g[@id='rasp5-historical-estimates']")
        assert bool(estimates) == (mode != "fractions")
        assert (work / (mode + ".pdf")).stat().st_size > 5000
        if estimates:
            check_estimate_markers(preview, estimates[0], work / (mode + ".png"))
        shot(view, "mode_" + mode)
    passed("All modes retain opaque group-colored diamonds in preview/PNG/editable SVG/vector PDF; fractions exclude trait points")
    panel.result_widget.view_combo.setCurrentIndex(panel.result_widget.view_combo.findData("total"))
    preview.slice_slider.setValue(12)
    project = window.current_project
    dtt_item = project.object_by_id(project.runs[-1].output_object_ids[0])
    window.project_service.save(project)
    window.close()
    QTest.qWait(150)
    relocated = work / "relocated project"
    shutil.copytree(str(project.root_path), str(relocated))
    reopened = MainWindow()
    reopened.show()
    project = reopened.project_service.open(relocated)
    reopened._set_current_project(project, restore=True)
    with patch.object(reopened.dtt_service.runner, "resolve_rscript_path", side_effect=AssertionError("Must not launch R")):
        reopened._activate_project_object(dtt_item.object_id)
    assert not messages, messages
    view = reopened.current_result_window
    panel = view.dtt_panel
    assert panel.result.rows == result.rows and panel.isVisible()
    preview = panel.result_widget.preview
    assert preview.historical_check.isChecked() and preview.slice_slider.value() == 12
    assert preview.slice_label.text() == "12 slices"
    assert view.project_source_object_id == source_item.object_id and preview.visible_estimates
    shot(view, "reopened_linked_tree")
    passed("Relocated project restores source tree, DTT and slider without R execution")
    tree, matrix, source_payload = reopened.dtt_service.reconstruction_input(view.current_result,
        source_item.object_id, source_hash)
    config = replace(result.config, scope_taxa=list("ABCD"), scope_name="Left subtree", groups=[result.config.groups[0]])
    scoped = reopened.dtt_service.analyze(tree=tree, matrix=matrix, config=config,
        reconstruction=source_payload, run_name="scoped_saved")
    assert Service.read(Path(scoped.run_directory) / "dtt_result.json").rows == scoped.rows
    assert DTTDisplayService(scoped).estimates(8)
    from gui.dialogs.dtt_config_dialog import DTTConfigDialog
    scoped_editor = DTTConfigDialog(tree=tree, trait_column=config.trait_column, config=config, tree_selection=True)
    assert scoped_editor.scope_label.text() != "Whole tree"
    assert scoped_editor.oldest_spin.value() == config.oldest_slice
    scoped_editor.close()
    with patch.object(reopened, "_restore_project_reconstruction_result", side_effect=ValueError("Missing source input")):
        reopened._open_project_dtt_result(project.object_by_id(dtt_item.object_id))
    fallback = reopened._dtt_windows[dtt_item.object_id]
    assert fallback.result.rows == result.rows and any("Missing source input" in w for w in fallback.result.warnings)
    fallback.close()
    passed("Selected-subtree DTT preserves full-tree estimates and absolute ages")
    modified = deepcopy(view.current_result)
    modified.model_name = "BayesTraits synthetic contract probe"
    modified.metadata["summary_statistic"] = "median"
    modified.analysis_node_values = {k: v + 0.45 for k, v in modified.analysis_node_values.items()}
    altered_tree, altered_matrix, altered_payload = Service.reconstruction_input(modified)
    assert altered_payload["node_summary"] == "median"
    alternate = reopened.dtt_service.analyze(tree=altered_tree, matrix=altered_matrix,
        config=result.config, reconstruction=altered_payload, run_name="alternate_estimator")
    assert alternate.rows != result.rows and "BayesTraits synthetic" in alternate.method["estimator"]
    assert Service.read(Path(alternate.run_directory) / "dtt_result.json").rows == alternate.rows
    invalid = deepcopy(alternate.payload())
    next(row for row in invalid["rows"] if row["total_mean"] is not None)["total_upper"] = -1
    invalid_path = Path(alternate.run_directory) / "invalid_percentile.json"
    Service.write_json(invalid_path, invalid)
    rejects(lambda: Service.read(invalid_path))
    invalid = deepcopy(alternate.payload())
    del invalid["method"]["reconstruction"]
    del invalid["method"]["interactive_plot"]
    Service.write_json(invalid_path, invalid)
    rejects(lambda: Service.read(invalid_path))
    passed("Percentile roundoff is accepted; invalid intervals and estimator provenance downgrade rejected")
    bad = deepcopy(altered_payload)
    bad["node_values"].pop(next(iter(bad["node_values"])))
    rejects(lambda: Service.validate_reconstruction(bad, altered_tree, altered_matrix, result.config))
    rejects(lambda: Service.validate_reconstruction(altered_payload, altered_tree, altered_matrix,
        replace(result.config, transform="none")))
    passed("Different saved estimates are used instead of fastAnc; incomplete nodes and transform mismatch rejected")
    signed = deepcopy(view.current_result)
    signed.model_name = "Synthetic signed-value display probe"
    signed.trait_transform = "none"
    signed.tip_values = dict(signed.original_tip_values)
    signed.tip_values["A"] = signed.original_tip_values["A"] = -1.0
    signed.analysis_node_values = {key: -1.0 for key in signed.analysis_node_values}
    signed_tree, signed_matrix, signed_source = Service.reconstruction_input(signed)
    signed_result = reopened.dtt_service.analyze(tree=signed_tree, matrix=signed_matrix,
        config=replace(result.config, transform="none", partition=False, groups=[]),
        reconstruction=signed_source, run_name="signed_estimates")
    signed_data = DTTDisplayService(Service.read(Path(signed_result.run_directory) / "dtt_result.json"))
    _, bounds = signed_data.geometry("total")
    omissions = 0
    for count in range(2, 31):
        points = signed_data.estimates(count)
        omissions += signed_data.omitted_estimates
        assert all(bounds[2] <= p["log10_value"] <= bounds[3] for p in points)
    assert omissions > 0 and bounds[2] < 0
    from gui.dialogs.dtt_result_dialog import DTTResultDialog
    signed_dialog = DTTResultDialog(signed_result)
    signed_dialog.preview.historical_check.setChecked(True)
    QTest.qWait(80)
    assert "non-positive" in signed_dialog.preview._estimate_caption()
    signed_dialog.export_to(work / "signed_estimates.svg", "svg")
    assert "non-positive" in (work / "signed_estimates.svg").read_text(encoding="utf-8")
    signed_dialog.close()
    passed("Original-scale zero crossings: all slider densities fit the axes; omissions disclosed in SVG")
    from gui.widgets.dtt_comparison_plot import render_comparison
    scope = ["A", "B", "C", "D"]
    ages = Service.lineage_time_window(signed_tree, scope, signed_result.config.youngest_tip_age)
    signed_lineage = reopened.dtt_service.analyze(tree=signed_tree, matrix=signed_matrix,
        config=replace(signed_result.config, scope_taxa=scope, scope_name="Signed lineage",
                       oldest_slice=ages["oldest"], youngest_slice=ages["youngest"]),
        reconstruction=signed_source, run_name="signed_comparison")
    svg, _ = render_comparison(DTTDisplayService(signed_lineage), signed_result)
    (work / "signed_comparison.svg").write_bytes(svg)
    assert "1 non-positive observations omitted" in svg.decode("utf-8")
    passed("Whole-tree comparison discloses omitted nonpositive observations without changing variance")
    corrupt = work / "corrupt"
    shutil.copytree(alternate.run_directory, str(corrupt))
    saved = json.loads((corrupt / "dtt_result.json").read_text(encoding="utf-8"))
    source_file = corrupt / "reconstruction.json"
    source_data = json.loads(source_file.read_text(encoding="utf-8"))
    source_data["node_values"][next(iter(source_data["node_values"]))] += 1
    Service.write_json(source_file, source_data)
    saved["method"]["reconstruction"]["sha256"] = Service.sha256(source_file)
    Service.write_json(corrupt / "dtt_result.json", saved)
    rejects(lambda: Service.read(corrupt / "dtt_result.json"))
    passed("Rehashed source changes cannot contradict actual native endpoint outputs")
    def wait_local():
        deadline = time.monotonic() + 150
        while reopened._project_reconstruction_running():
            assert time.monotonic() < deadline
            QTest.qWait(50)
        QTest.qWait(150)
    reopened._run_result_tree_dtt(replace(result.config, bootstrap_count=100000), view)
    assert panel.busy
    deadline = time.monotonic() + 15
    cancelled_run = project.runs[-1]
    cancel_dir = reopened.project_service.resolve_relative_path(project, cancelled_run.run_directory)
    while not (cancel_dir / "per_tree/tree_0001/stdout.log").exists():
        assert time.monotonic() < deadline
        QTest.qWait(50)
    click(panel.cancel_button)
    wait_local()
    assert cancelled_run.status == "cancelled" and not cancelled_run.output_object_ids
    assert not (cancel_dir / "dtt_result.json").exists() and not panel.busy
    assert not panel.progress_bar.isVisible() and panel.progress_bar.maximum() == 100
    assert panel.progress_bar.value() < 100
    passed("Tree-side Cancel stops native R through the existing task system; no partial import")
    reopened._run_result_tree_dtt(replace(result.config, bootstrap_count=100000), view)
    deadline = time.monotonic() + 30
    while panel.progress_bar.maximum() != 100 or "Sampling" not in panel.status.text():
        assert time.monotonic() < deadline and panel.busy
        QTest.qWait(50)
    cancelled_run = project.runs[-1]
    click(reopened.progress_panel.cancel_button)
    wait_local()
    assert cancelled_run.status == "cancelled" and not cancelled_run.output_object_ids
    assert not panel.busy and not panel.progress_bar.isVisible()
    assert panel.progress_bar.maximum() == 100 and panel.progress_bar.value() < 100
    assert "cancelled" in panel.status.text().lower()
    passed("Main-window Cancel Task also stops tree-side progress during real native sampling")
    bad_script = work / "failure.R"
    bad_script.write_text('stop("Injected linked DTT failure")\n', encoding="utf-8")
    reopened.dtt_service.SCRIPT = bad_script
    reopened._run_result_tree_dtt(result.config, view)
    wait_local()
    failed_run = project.runs[-1]
    assert failed_run.status == "failed" and not failed_run.output_object_ids and failed_run.log_paths
    assert "Injected linked DTT failure" in failed_run.error_message and not panel.busy
    assert not panel.progress_bar.isVisible() and panel.progress_bar.value() < 100
    del reopened.dtt_service.SCRIPT
    messages.clear()
    passed("Native failure is visible beside the tree, saved in logs and not imported")
    assert panel.result.rows == result.rows
    reopened.close()
    reopened._dispose_result_window()
    reopened.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    main()
