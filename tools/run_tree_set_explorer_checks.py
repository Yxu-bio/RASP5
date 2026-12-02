"""Native tree-set browsing and grouped analysis navigation regressions."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QSettings, Qt, QTimer
    from PyQt5.QtWidgets import QApplication, QWidget
    from PyQt5.QtTest import QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from gui import file_dialog_paths
    from gui.main_window import MainWindow
    from gui.dialogs.tree_set_view_dialog import TreeSetViewDialog, _TreeSetLoader
    from infrastructure.tree.tree_reader import TreeReader
    from domain.models.rasp_project import AnalysisRun, ProjectObject

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = Hidden(app)
    app.installEventFilter(hidden)
    checks = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)

    def until(condition):
        deadline = time.monotonic() + 30
        while not condition():
            assert time.monotonic() < deadline, "GUI timeout"
            QTest.qWait(20)
        QTest.qWait(30)

    def shot(widget, name):
        QTest.qWait(60)
        assert widget.grab().save(str(work / (name + ".png")))

    settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    with patch.object(file_dialog_paths, "_settings", return_value=settings):
        host = MainWindow()
        host.resize(1180, 780)
        host.show()
        project = host.project_service.create(work / "project", name="Explorer checks")
        host._set_current_project(project, restore=False)
        source = work / "mixed.trees"
        source.write_text("#NEXUS\nBegin trees;\n"
                          "tree first = ((A:1,B:1):1,(C:1,D:1):1);\n"
                          "tree second = ((A:1,C:1):1,(B:1,D:1):1);\n"
                          "tree unresolved = (A:1,B:1,C:1);\n"
                          "tree broken = (A:1,B:bad);\nEnd;\n", encoding="utf-8")
        item = host._import_and_load_tree_collection(str(source))
        before = deepcopy(project.to_dict())
        host.project_explorer.open_button.click()
        viewer = host.workspace._tree_windows[item.object_id]
        until(lambda: viewer.collection is not None)
        assert viewer.isVisible() and viewer.current_index == 0
        assert "4 trees" in viewer.summary.text() and "1 parse errors" in viewer.summary.text()
        assert viewer.graph.isVisible() and viewer.graph.renderer._tree.get_leaf_names() == ["A", "B", "C", "D"]
        first = viewer.graph.renderer._tree.write(format=1)
        viewer.next_button.click()
        assert viewer.current_index == 1 and viewer.graph.renderer._tree.write(format=1) != first
        viewer.next_button.click()
        assert "Non-binary" in viewer.tree_status.text() and viewer.graph.isVisible()
        viewer.next_button.click()
        assert "broken" in viewer.tree_status.text() and not viewer.graph.isVisible()
        assert not viewer.next_button.isEnabled()
        viewer.search.setText("first")
        assert viewer.proxy.rowCount() == 1 and viewer.current_index == 0
        assert viewer.graph.isVisible()
        viewer.search.setText("not-present")
        assert viewer.proxy.rowCount() == 0 and not viewer.graph.isVisible()
        viewer.search.clear()
        shot(viewer, "tree-set")
        viewer.resize(760, 520)
        shot(viewer, "tree-set-small")
        viewer.close()
        host.project_explorer.open_button.click()
        assert host.workspace._tree_windows[item.object_id] is viewer and viewer.isVisible()
        assert project.to_dict() == before
        assert host.current_tree is None and host.current_tree_collection is None
        passed("View Tree Set opens real trees; navigation/filter, non-binary/error rows and reopening preserve analysis inputs")

        large = TreeSetViewDialog(root / "data/benchmarks/psychotria/dataset.trees", "Psychotria", host)
        large.show()
        until(lambda: large.collection is not None)
        assert len(large.collection.entries) == 1001
        large.table.selectRow(1000)
        assert large.current_index == 1000 and large.graph.isVisible()
        shot(large, "tree-set-1001")
        large.close()
        large.deleteLater()
        failed = TreeSetViewDialog(work / "missing.trees", "Missing", host)
        failed.show()
        until(lambda: failed.worker is None)
        assert "Cannot open tree set" in failed.summary.text()
        failed.close()
        failed.deleteLater()
        passed("Real 1001-tree collection renders its last tree; file errors are shown rather than leaving an empty window")

        ready, release = threading.Event(), threading.Event()
        original = TreeReader.read_tree_collection

        def delayed(reader, path):
            ready.set()
            assert release.wait(5)
            return original(reader, path)

        with patch.object(TreeReader, "read_tree_collection", delayed):
            transient = TreeSetViewDialog(source, "Closing while loading", host)
            transient.show()
            until(ready.is_set)
            transient.close()
            transient.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            release.set()
            until(lambda: not app.findChildren(_TreeSetLoader))
        passed("Closing/deleting a loading preview leaves its worker owned safely until completion")

        for index, method in enumerate(("DEC", "DEC", "BioGeoBEARS Model Test", "phytools",
                                        "Discrete Trait Histories", "DTT", "BioGeoBEARS-DEC-BSM",
                                        "Regional Assembly", "Spatial range encoding", "Unknown tool")):
            project.runs.append(AnalysisRun("run%s" % index, method, "completed",
                                input_object_ids=[item.object_id], started_at="2026-11-%02dT10:20:00" % (index + 1)))
        orphan = ProjectObject("imported", "bsm_event_set", "Imported events", "data/events.json")
        figure = ProjectObject("figure", "tree_figure", "Saved tree", "figures/layout.json",
                               metadata={"source_result_object_id": "result"})
        result = ProjectObject("result", "reconstruction_result", "DEC result", "results/result.json",
                               generated_by_run_id="run0")
        project.runs[0].output_object_ids = [result.object_id]
        project.objects.extend([orphan, figure, result])
        explorer = host.project_explorer
        explorer.set_project(project)
        groups = {node.data(0, Qt.UserRole + 2).split(":", 1)[1]: node for node in explorer._walk_items()
                  if str(node.data(0, Qt.UserRole + 2) or "").startswith("analysis:")}
        assert groups["Ancestral Distributions"].childCount() == 2
        assert groups["Imported Results"].childCount() == 1
        assert all(not group.isExpanded() for group in groups.values())
        assert all(group.isFirstColumnSpanned() for group in groups.values())
        assert "2026-11-01" in explorer.run_label(project.runs[0])
        assert "2026-11-02" in explorer.run_label(project.runs[1])
        explorer.select_run("run0")
        selected = explorer.tree.currentItem()
        assert selected.parent().text(0) == "Ancestral Distributions (2)" and selected.parent().isExpanded()
        assert selected.childCount() == 1 and selected.child(0).data(0, Qt.UserRole + 1) == "figure"
        assert "mixed" in selected.toolTip(0)
        selected.setExpanded(True)
        selected.parent().setExpanded(False)
        explorer.refresh()
        selected = explorer.tree.currentItem()
        assert selected.data(0, Qt.UserRole + 1) == "run0"
        assert selected.isExpanded() and not selected.parent().isExpanded(), (selected.isExpanded(), selected.parent().isExpanded(), explorer._expansion)
        explorer.select_object("result")
        assert explorer._selected_identity() == ("run", "run0") and selected.parent().isExpanded()
        explorer.select_object(item.object_id)
        for node in explorer._walk_items():
            key = str(node.data(0, Qt.UserRole + 2) or "")
            if key.startswith("analysis:") or key == "root:data":
                node.setExpanded(False)
        shot(host, "grouped-analyses")
        assert len([n for n in explorer._walk_items() if n.data(0, Qt.UserRole) == "run"]) == 10
        project.runs[1].status = "running"
        explorer.refresh()
        assert next(n for n in explorer._walk_items() if n.text(0) == "Ancestral Distributions (2)").isExpanded()
        passed("Analyses grouped by purpose; all runs retained, figures attached, dates explicit, fold state stable and result selection revealed")
        host.workspace.close_tree_windows()
        host.close()
        host.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        app.removeEventFilter(hidden)
    (work / "report.json").write_text(json.dumps({"status": "passed", "checks": checks}, indent=2), encoding="utf-8")
    app.quit()


if __name__ == "__main__":
    main()
