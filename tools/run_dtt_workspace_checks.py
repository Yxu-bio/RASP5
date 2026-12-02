"""Real Primates GUI: additive DTT analyses, reuse, comparison and deselection."""
import argparse
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from unittest.mock import patch
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--source-project", required=True)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use an isolated D: test directory")
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QCoreApplication, QEvent, QTimer, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from application.services.dtt_workspace_service import DTTWorkspaceService as Workspace
    from gui.main_window import MainWindow
    checks, errors = [], []
    def exception(kind, value, trace):
        errors.append(str(value))
        (work / "exception.log").write_text("".join(traceback.format_exception(kind, value, trace)), encoding="utf-8")
    sys.excepthook = exception
    project_path = work / "Primates project"
    shutil.copytree(args.source_project, str(project_path))
    window = MainWindow()
    window.show()
    project = window.project_service.open(project_path)
    window._set_current_project(project, restore=False)
    baseline_item = next(item for item in project.objects if item.object_type == "dtt_result")
    source_id = baseline_item.metadata["source_result_object_id"]
    beats = [0]
    timer = QTimer()
    timer.setInterval(20)
    timer.timeout.connect(lambda: beats.__setitem__(0, beats[0] + 1))
    timer.start()
    def passed(name):
        checks.append(name)
        print("PASS: " + name, flush=True)
        Service.write_json(work / "report.json", dict(checks=checks, errors=errors, scale=args.scale))
    def wait(owner=window):
        end = time.monotonic() + 300
        while owner._project_reconstruction_running():
            assert time.monotonic() < end, "Task timeout"
            QTest.qWait(60)
        QTest.qWait(150)
        assert not errors, errors
    def shot(view, name):
        QTest.qWait(150)
        assert view.grab().save(str(work / (name + ".png")))
    def tree_click(view, key, expected=None):
        graphics = view.tree_panel.tree_widget
        adapter = view.renderer.adapter
        item = next(item for item in graphics.scene().items() if type(item).__name__ == "_CircleItem" and
            not getattr(item.node, "_rasp_dummy", False) and adapter._build_clade_signature(item.node) == key)
        graphics.centerOn(item)
        QTest.qWait(50)
        point = graphics.mapFromScene(item.mapToScene(item.boundingRect().center()))
        QTest.mouseClick(graphics.viewport(), Qt.LeftButton, pos=point)
        QTest.qWait(80)
        assert view.current_selected_clade_key == (key if expected is None else expected)
    with patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))):
        window._activate_project_object(source_id)
        view = window.current_result_window
        assert view is not None, errors
        view.resize(1380, 940)
        view.show()
        view.activateWindow()
        with patch.object(window.dtt_service.runner, "resolve_rscript_path", side_effect=AssertionError("No R on restore")):
            view.dtt_action.setChecked(True)
        QTest.qWait(100)
        panel = view.dtt_panel
        baseline = panel.result
        assert baseline is not None and not baseline.config.scope_taxa
        assert len(panel.results) == 1
        before_hash = Service.sha256(Path(baseline.run_directory) / "dtt_result.json")
        source_hash = project.object_by_id(source_id).sha256
        count = len(project.runs)
        candidates = [key for key in view.current_result.reference_node_ids if 6 <= len(key.split("|")) <= 20]
        key = min(candidates, key=lambda k: abs(len(k.split("|")) - 14))
        passed("Opening the ASR tree restores its existing whole-tree DTT without launching R")
        settings = panel.editor._collect_config().to_preset_dict()
        tree_click(view, key)
        assert panel.editor._collect_config().to_preset_dict() == settings
        assert panel.result is baseline and len(project.runs) == count
        tree_click(view, key, expected="")
        assert view.statusBar().currentMessage() == "No node selected"
        assert not panel.add_lineage_button.isEnabled() and not panel.add_group_button.isEnabled()
        tree_click(view, key)
        view.activateWindow()
        view.tree_panel.tree_widget.setFocus()
        QTest.qWait(80)
        QTest.keyClick(view.tree_panel.tree_widget, Qt.Key_Escape)
        QTest.qWait(100)
        assert not view.current_selected_clade_key and not panel.selected_key
        assert view.statusBar().currentMessage() == "No node selected"
        assert panel.result is baseline and panel.editor._collect_config().to_preset_dict() == settings
        passed("Actual node clicks only select; repeat click and Escape clear selection without changing analysis")
        tree_click(view, key)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            panel.add_lineage_button.click()
        assert len(project.runs) == count and panel.result is baseline
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            panel.add_lineage_button.click()
        assert panel.busy and panel.result is baseline and panel.result_widget.isVisible()
        ticks = beats[0]
        wait()
        lineage = panel.result
        assert beats[0] > ticks + 5 and lineage is not baseline
        assert len(project.runs) == count + 1 and len(panel.results) == 2
        assert set(lineage.config.scope_taxa) == set(key.split("|"))
        assert Workspace.same_source(lineage, baseline)
        assert Service.sha256(Path(baseline.run_directory) / "dtt_result.json") == before_hash
        item = project.object_by_id(project.runs[-1].output_object_ids[0])
        assert lineage.config.scope_name.split(" | ")[0] in item.name
        passed("Add lineage runs a real background task, appends a distinct named result and preserves whole-tree output")
        with patch.object(window.dtt_service, "analyze", side_effect=AssertionError("Unexpected recalculation")), \
             patch.object(window.dtt_service.runner, "resolve_rscript_path", side_effect=AssertionError("Unexpected R")), \
             patch.object(QMessageBox, "question", side_effect=AssertionError("Cached result needs no confirmation")):
            panel.whole_button.click()
            assert panel.result is baseline
            assert len(view.current_selected_clade_key.split("|")) == len(view.current_result.tip_values)
            tree_click(view, key)
            panel.add_lineage_button.click()
            assert panel.result is lineage and len(project.runs) == count + 1
        assert len(panel.results) == 2
        passed("Whole tree returns to its saved plot; re-adding an identical lineage instantly reuses the saved result")
        widget = panel.result_widget
        assert widget.comparison_check.isEnabled()
        widget.comparison_check.setChecked(True)
        QTest.qWait(100)
        assert not errors, errors
        preview = widget.preview
        assert preview.comparison_geometry is not None
        _, bounds = preview.geometry()
        assert bounds[0] > baseline.config.oldest_slice and bounds[1] < baseline.config.youngest_slice
        preview.historical_check.setChecked(True)
        preview.slice_slider.setValue(7)
        QTest.qWait(100)
        sparse = len(preview.visible_estimates)
        preview.slice_slider.setValue(18)
        QTest.qWait(100)
        assert len(preview.visible_estimates) > sparse
        assert all(lineage.config.youngest_slice <= p["time"] <= lineage.config.oldest_slice for p in preview.visible_estimates)
        shot(view, "01_lineage_comparison")
        passed("Comparison uses absolute shared ages, grey whole-tree curve and only the selected lineage's estimates")
        for extension in ("svg", "png", "pdf", "comparison"):
            widget.export_to(work / ("comparison." + ("csv" if extension == "comparison" else extension)), extension)
        document = ET.parse(str(work / "comparison.svg"))
        namespace = "{http://www.w3.org/2000/svg}"
        assert document.find(".//" + namespace + "metadata[@id='rasp5-dtt-comparison']") is not None
        metadata = document.find(".//" + namespace + "metadata[@id='rasp5-dtt-comparison']")
        assert metadata.attrib["data-curve-count"] == "2" and metadata.attrib["data-band"] == "selected-only"
        curves = json.loads(metadata.text)["curves"]
        assert curves[0]["rows"] == baseline.rows and curves[1]["rows"] == lineage.rows
        with (work / "comparison.csv").open(encoding="utf-8-sig", newline="") as stream:
            exported = list(csv.DictReader(stream))
        assert len(exported) == len(baseline.rows) + len(lineage.rows)
        assert len(set(row["run"] for row in exported)) == 2
        passed("Displayed comparison exports SVG/PDF/PNG and two labelled unchanged summary series in CSV")
        changed = deepcopy(lineage)
        changed.config.seed += 1
        assert not Workspace.comparison_compatible(changed, baseline)
        assert Workspace.config_key(changed.config) != Workspace.config_key(lineage.config)
        changed = deepcopy(baseline)
        changed.method["reconstruction"]["sha256"] = "changed"
        assert not Workspace.comparison_compatible(lineage, changed)
        passed("Cache and comparison reject changed sampling settings or reconstruction fingerprints")
        exercise_groups_and_restore(window, view, baseline, lineage, key, source_id, source_hash,
                                    work, errors, passed, wait, shot, tree_click)
    timer.stop()
    window.close()
    window._dispose_result_window()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not errors, errors


def exercise_groups_and_restore(window, view, baseline, lineage, key, source_id, source_hash,
                                work, errors, passed, wait, shot, tree_click):
    from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, QRect, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from gui.main_window import MainWindow
    panel = view.dtt_panel
    panel.whole_button.click()
    tree_click(view, key)
    panel.add_group_button.click()
    assert panel.editor.section_tabs.currentIndex() == 1
    assert not panel.editor._collect_config().scope_taxa
    assert panel.editor.groups_table.topLevelItemCount() == 1
    assert panel.result is baseline
    tree_click(view, key, expected="")
    assert panel.editor.groups_table.topLevelItemCount() == 1
    assert not panel.add_group_button.isEnabled()
    shot(view, "02_variance_groups")
    viewport = panel.scroll.viewport()
    for control in (panel.editor.partition_check, panel.editor.groups_table, panel.editor.group_name,
                    panel.editor.add_button, panel.editor.remove_button):
        rect = QRect(control.mapTo(viewport, QPoint()), control.size())
        assert viewport.rect().contains(rect), "Clipped group control: %s" % control.objectName()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        panel.run_button.click()
    wait()
    grouped = panel.result
    assert grouped.has_groups and not grouped.config.scope_taxa and len(panel.results) == 3
    assert baseline in panel.results.values() and lineage in panel.results.values()
    assert all(row["total_mean"] is None or abs(row["total_mean"] - row["within_mean"] - row["between_mean"]) < 1e-10
               for row in grouped.rows)
    passed("Explicit groups preserve scope and the existing whole-tree plot; decomposition appends a separate result")
    panel.result_widget.view_combo.setCurrentIndex(panel.result_widget.view_combo.findData("partition"))
    shot(view, "03_decomposition")
    panel.whole_button.click()
    assert panel.result is baseline
    panel.settings_button.setChecked(True)
    panel.editor.seed_spin.setValue(baseline.config.seed + 1)
    assert "unchanged" in panel.status.text()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        panel.run_button.click()
    wait()
    assert len(panel.results) == 4 and panel.result.config.seed != baseline.config.seed
    assert baseline in panel.results.values()
    passed("Updating parameters creates another result version without overwriting the baseline")
    panel.show_result(lineage)
    assert panel.result_widget.comparison_check.isChecked()
    assert panel.result_widget.comparison_baseline is baseline
    panel.save_view()
    project = window.current_project
    lineage_item = next(item for item in project.objects if item.object_type == "dtt_result" and
        window.project_service.resolve_relative_path(project, item.relative_path).parent.resolve() == Path(lineage.run_directory).resolve())
    window.project_service.save(project)
    window.close()
    window._dispose_result_window()
    relocated = work / "relocated \u793a\u4f8b project"
    shutil.copytree(str(project.root_path), str(relocated))
    reopened = MainWindow()
    reopened.show()
    project = reopened.project_service.open(relocated)
    reopened._set_current_project(project, restore=False)
    with patch.object(reopened.dtt_service.runner, "resolve_rscript_path", side_effect=AssertionError("Reopen must not launch R")):
        reopened._activate_project_object(lineage_item.object_id)
    restored = reopened.current_result_window
    assert restored is not None, errors
    restored.resize(1380, 940)
    restored_panel = restored.dtt_panel
    assert len(restored_panel.results) == 4
    assert restored_panel.result.rows == lineage.rows
    assert restored_panel.result_widget.comparison_check.isChecked()
    assert restored_panel.result_widget.preview.comparison_geometry is not None
    assert restored_panel.result_widget.preview.slice_slider.value() == 18
    assert project.object_by_id(source_id).sha256 == source_hash
    shot(restored, "04_restored_workspace")
    passed("Relocated Chinese-path project restores every result, active lineage, comparison and slider without R")
    restored_panel.whole_button.click()
    tree_click(restored, key)
    restored.activateWindow()
    restored.tree_panel.tree_widget.setFocus()
    QTest.qWait(80)
    QTest.keyClick(restored.tree_panel.tree_widget, Qt.Key_Escape)
    QTest.qWait(60)
    assert not restored.current_selected_clade_key
    assert len(restored_panel.results) == 4
    passed("Deselecting after project reopen preserves every saved analysis")
    reopened.close()
    reopened._dispose_result_window()
    reopened.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    main()
