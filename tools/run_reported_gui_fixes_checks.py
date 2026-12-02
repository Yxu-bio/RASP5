"""Native, hidden-window regressions for the four reported project/tree issues.

Run each --case in a fresh process; all generated artifacts belong in --workdir.
"""
import argparse
import faulthandler
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path
from unittest.mock import patch


def main():
    faulthandler.enable()
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--case", choices=("data", "mrca", "tree", "supported", "layout", "rectangular"), required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve() / args.case
    (work / "runtime").mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(work / "runtime")
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QPoint, QSettings, Qt, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QCheckBox, QMessageBox, QTabWidget, QWidget
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)

    class HiddenWindows(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = HiddenWindows(app)
    app.installEventFilter(hidden)
    from gui import file_dialog_paths
    file_dialog_paths._settings = lambda: QSettings(str(work / "runtime/settings.ini"), QSettings.IniFormat)
    checks = []
    timings = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)

    def grab(widget, name):
        QTest.qWait(50)
        assert widget.grab().save(str(work / (name + ".png")))

    def click(widget):
        assert widget.isVisible() and widget.isEnabled(), widget
        start = time.monotonic()
        faulthandler.dump_traceback_later(10, repeat=True)
        pos = QPoint(8, widget.height() // 2) if isinstance(widget, QCheckBox) else widget.rect().center()
        QTest.mouseClick(widget, Qt.LeftButton, pos=pos)
        QTest.qWait(30)
        faulthandler.cancel_dump_traceback_later()
        elapsed = time.monotonic() - start
        timings.append({"control": widget.text(), "seconds": elapsed})
        print("CLICK %.2fs: %s" % (elapsed, widget.text()), flush=True)

    if args.case in ("layout", "rectangular"):
        import importlib
        name = "run_tree_layout_editing_checks" if args.case == "layout" else "run_rectangular_support_checks"
        regression = importlib.import_module("tools." + name)
        with patch.object(ApplicationBootstrap, "build_qt_application", return_value=app), \
                patch.object(sys, "argv", [name, "--workdir", str(work)]):
            regression.main()
        passed("Existing %s regressions passed" % args.case)
    elif args.case == "data":
        from gui.main_window import MainWindow
        from domain.models.rasp_project import AnalysisRun
        window = MainWindow()
        window.resize(1280, 850)
        window.show()
        service = window.project_service
        project = service.create(work / ("project_" + str(int(time.time()))))
        window._set_current_project(project, restore=False)
        for name in ("Psychotria.tree", "distribution.csv"):
            shutil.copy2(str(root / "data/benchmarks/psychotria" / name), str(work / name))
        tree = window._import_and_load_tree(str(work / "Psychotria.tree"))
        matrix = window._import_and_load_matrix(str(work / "distribution.csv"))
        explorer = window.project_explorer
        explorer.select_object(matrix.object_id)
        QTest.qWait(60)
        assert not explorer.open_button.isVisible()
        assert window.workspace.stack.currentWidget().rowCount() == 19
        assert explorer.delete_run_button.isEnabled() and explorer.delete_run_button.text() == "Delete..."
        grab(window, "matrix_and_delete")
        passed("Matrix selection shows the full table without a redundant View Matrix button")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            click(explorer.delete_run_button)
        assert project.object_by_id(matrix.object_id) is matrix
        passed("Delete cancellation retains data")

        run = AnalysisRun("test_run", "DEC", "completed", input_object_ids=[matrix.object_id])
        project.runs.append(run)
        service.save(project)
        with patch.object(QMessageBox, "warning") as warning, patch.object(QMessageBox, "question") as question:
            click(explorer.delete_run_button)
        assert warning.called and "test_run" in warning.call_args[0][2] and not question.called
        assert project.object_by_id(matrix.object_id) is matrix
        project.runs.remove(run)
        passed("Referenced inputs cannot be deleted; the UI identifies the dependent analysis")

        tree.metadata["attached_area_definition_object_id"] = matrix.object_id
        assert service.data_object_deletion_blockers(project, matrix.object_id) == [tree.name]
        tree.metadata.clear()
        tree.metadata["source_file_manifest"] = [{"path": matrix.relative_path}]
        assert service.data_object_deletion_blockers(project, matrix.object_id) == [tree.name]
        tree.metadata.clear()
        service.save(project)
        with patch.object(service, "save", side_effect=OSError("Test save failure")):
            try:
                service.delete_data_object(project, matrix.object_id)
                raise AssertionError("Save failure swallowed")
            except OSError:
                pass
        assert project.object_by_id(matrix.object_id) is matrix
        assert service.resolve_object_path(project, matrix).exists()
        passed("Linked data and failed manifest saves retain the object and file")

        explorer.select_object(tree.object_id)
        QTest.qWait(80)
        click(explorer.open_button)
        preview = window.workspace._tree_windows[tree.object_id]
        assert preview.isVisible()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            click(explorer.delete_run_button)
        assert project.object_by_id(tree.object_id) is None
        assert tree.object_id not in window.workspace._tree_windows
        assert tree.object_id not in window.workspace._tree_pages
        assert window.current_tree is None and "tree" not in project.active_object_ids
        assert (work / "Psychotria.tree").exists()
        assert not service.resolve_object_path(project, tree).exists()
        passed("Deleting the active tree closes its view, clears active input and keeps the original")

        explorer.select_object(matrix.object_id)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            click(explorer.delete_run_button)
        assert window.current_matrix is None and matrix.object_id not in window.workspace._matrix_pages
        assert not service.open(project.root_path).objects
        passed("Deleting the active matrix clears table/session state and remains deleted after reopening")

        for kind in ("tree_set", "trait_dataset", "occurrence", "area_definition"):
            # Deletion routing is format-independent; these files are test-only objects.
            source = work / (kind + ".txt")
            source.write_text(kind, encoding="utf-8")
            item = service.import_data_object(project, source, kind)
            window._refresh_project_explorer()
            explorer.select_object(item.object_id)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                click(explorer.delete_run_button)
            assert project.object_by_id(item.object_id) is None
            assert source.exists() and not service.resolve_object_path(project, item).exists()
        passed("The same Delete control removes tree sets, traits, occurrences and area layers")

        from ete3 import Tree
        from gui.dialogs.result_view_window import ResultViewWindow
        from visualization.renderers.diva_result_renderer import DivaResultRenderer
        from tools.run_large_tree_rendering_checks import build_diva_result
        unrelated_tree = Tree("((A:1,B:1):1,C:2);", format=1)
        unrelated_result = build_diva_result(unrelated_tree)
        result_renderer = DivaResultRenderer()
        result_renderer.set_tree(unrelated_tree)
        result_renderer.set_result(unrelated_result)
        result_window = ResultViewWindow()
        result_window.set_renderer(result_renderer)
        result_window.set_result(unrelated_result)
        result_window.show()
        QTest.qWait(60)
        edit_state = result_renderer.adapter.tree_layout()
        edit_state["labels"]["r"]["A"] = {"names": [35.0, 18.0]}
        result_renderer.adapter.set_tree_layout(edit_state)
        window.current_result_window = result_window
        unused_set = service.import_data_object(project, work / "Psychotria.tree", "tree_set")
        service.set_active_object(project, "tree_set", unused_set.object_id)
        window.current_tree_collection_path = str(service.resolve_object_path(project, unused_set))
        window._refresh_project_explorer()
        explorer.select_object(unused_set.object_id)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            click(explorer.delete_run_button)
        assert window.current_tree_collection is None and not window.current_tree_collection_path
        assert window.current_result_window is result_window and result_window.isVisible()
        assert result_window.current_result is unrelated_result
        assert result_renderer.adapter.tree_layout() == edit_state
        passed("Deleting an unused active tree set preserves the unrelated result and unsaved label layout")
        result_window.close()
        window.current_result_window = None

        run = service.begin_analysis_run(project, "DEC", [])
        run.status = "completed"
        service.save(project)
        window._refresh_project_explorer()
        explorer.select_run(run.run_id)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            click(explorer.delete_run_button)
        assert project.run_by_id(run.run_id) is run
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            click(explorer.delete_run_button)
        deadline = time.monotonic() + 30
        while window.project_run_delete_worker is not None and time.monotonic() < deadline:
            QTest.qWait(30)
        assert window.project_run_delete_worker is None and project.run_by_id(run.run_id) is None
        passed("The generic Delete button still cancels/deletes an analysis through the existing worker")

        shared1 = service.import_data_object(project, work / "Psychotria.tree", "tree")
        shared_path = service.resolve_object_path(project, shared1)
        shared2 = service.import_data_object(project, shared_path, "tree_set")
        service.delete_data_object(project, shared1.object_id)
        assert shared_path.exists() and service.verify_object_path(project, shared2) == shared_path
        passed("Shared project files remain usable by the surviving object")
        explorer.set_busy(True)
        assert not explorer.delete_run_button.isEnabled()
        passed("Deletion is unavailable while the project is busy")
        window.close()

    elif args.case == "mrca":
        from gui.dialogs.dec_config_dialog import DECConfigDialog
        from gui.dialogs.sdec_config_dialog import SDECConfigDialog
        for cls in (DECConfigDialog, SDECConfigDialog):
            dialog = cls(area_names=list("ABCD"), taxon_names=["A", "B", "C", "D"])
            dialog.show()
            tabs = dialog.findChild(QTabWidget)
            tabs.setCurrentIndex(tabs.count() - 1)
            editor = dialog.node_editor
            assert not editor.remove_button.isEnabled()
            for left, right in ((0, 1), (0, 2), (1, 3)):
                editor.taxon1.setCurrentIndex(left + 1)
                editor.taxon2.setCurrentIndex(right + 1)
                editor.area_checks["A"].setChecked(True)
                click(editor.add_button)
            table = editor.table
            assert table.columnCount() == 3 and table.rowCount() == 3
            QTest.mouseClick(table.viewport(), Qt.LeftButton, pos=table.visualItemRect(table.item(0, 0)).center())
            grab(dialog, cls.__name__ + "_selected")
            click(editor.remove_button)
            assert table.rowCount() == 2 and editor.constraints()[0].taxon2 == "C"
            table.selectAll()
            click(editor.remove_button)
            assert table.rowCount() == 0 and not editor.remove_button.isEnabled()
            assert editor.constraints() == []
            dialog.close()
            dialog.deleteLater()
        passed("DEC and S-DEC: Add, click row, Remove, multiselect Remove and empty state")

    else:
        from ete3 import Tree
        from gui.dialogs.result_view_window import ResultViewWindow
        from infrastructure.tree.tree_reader import TreeReader
        from infrastructure.tree.tree_annotations import TreeLabel, input_support
        from visualization.renderers.diva_result_renderer import DivaResultRenderer
        target = work / "Ponerinae.tree"
        shutil.copy2(str(root / "data/benchmarks/dore_ponerinae/final_inputs/Ponerinae_phylogeny_MCC_1534t.tree"), str(target))
        tree = Tree(TreeReader().read_tree(str(target)), format=1)
        if args.case == "supported":
            # Display-only fixture: add known support to the real topology, never claim inferred results.
            for node in tree.traverse():
                if not node.is_leaf() and not node.is_root():
                    node._rasp_input_support = 0.97
        original = [(n.name, n.dist, n.support) for n in tree.traverse()]
        renderer = DivaResultRenderer()
        renderer.set_tree(tree)
        window = ResultViewWindow()
        window.resize(1400, 900)
        window.set_renderer(renderer)
        window.show()
        QTest.qWait(100)
        assert window.circular_tree_action.isChecked()
        has_support = any(input_support(n) is not None for n in tree.traverse())
        assert window.show_branch_support_action.isEnabled() == has_support
        if not has_support:
            assert "no supplied" in window.show_branch_support_action.toolTip()
        passed("1534-tip tree: support availability matches the actual input (%s)" % has_support)
        view = window.tree_panel.tree_widget
        labels = [item for item in view.scene().items() if isinstance(item, TreeLabel)]
        points = {node: item.content.mapToScene(item.branch_length, item.center)
                  for node, item in renderer.adapter._scene.n2i.items()}
        transform = view.transform()
        window.show_tree_settings(window.appearance_labels_page)
        for action, kind in ((window.show_leaf_name_action, "names"),
                             (window.show_branch_length_action, "lengths"),
                             (window.show_branch_support_action, "support")):
            if not action.isEnabled():
                continue
            before_image = view.viewport().grab().toImage()
            click(window.annotation_checks[action])
            assert view.viewport().grab().toImage() != before_image, "The canvas did not change for " + kind
            group = [label for label in labels if label.kind == kind]
            assert group and all(label.isVisible() for label in group)
            sizes = {round(math.hypot(label.transform().m11(), label.transform().m12()), 8) for label in group}
            assert len(sizes) == 1, sizes
            assert all(label.readable_at(0.01) for label in group)
            click(window.annotation_checks[action])
            assert all(not label.isVisible() for label in group)
            click(window.annotation_checks[action])
            assert view is window.tree_panel.tree_widget and view.transform() == transform
        assert original == [(n.name, n.dist, n.support) for n in tree.traverse()]
        assert points == {node: item.content.mapToScene(item.branch_length, item.center)
                          for node, item in renderer.adapter._scene.n2i.items()}
        passed("Real toolbar toggles show/hide uniformly sized labels without rebuilding or moving branches")
        grab(window, "circular_all_labels_fit")
        target_label = next(label for label in labels if label.kind == "lengths" and label.node.is_leaf())
        device = target_label.deviceTransform(view.viewportTransform())
        height = target_label.boundingRect().height() * math.hypot(device.m11(), device.m12())
        factor = max(6.0, 12.0 / height)
        view.scale(factor, factor)
        view.centerOn(target_label.sceneBoundingRect().center())
        grab(window, "circular_zoomed")
        renderer.export_tree_svg(str(work / "circular.svg"))
        assert (work / "circular.svg").stat().st_size > 1000
        passed("Native Qt screenshots and SVG export completed for the 1534-tip view")
        window.close()

    (work / "checks_summary.json").write_text(json.dumps({"checks": checks, "click_timings": timings}, indent=2), encoding="utf-8")
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    print("Cleanup: deferred windows", flush=True)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    QTimer.singleShot(0, app.quit)
    app.exec_()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
