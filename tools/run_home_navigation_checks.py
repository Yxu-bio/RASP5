"""Native Qt welcome, menu, input-return and example-copy checks."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import call, patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--corhmm-project", type=Path)
    parser.add_argument("--scale", default="1")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    os.environ["TEMP"] = os.environ["TMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    os.environ["QT_SCALE_FACTOR"] = args.scale
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, QObject, QSettings, Qt, QTimer
    from PyQt5.QtGui import QDesktopServices
    from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QPushButton, QWidget
    from PyQt5.QtTest import QTest
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    sys.excepthook = sys.__excepthook__
    app.setQuitOnLastWindowClosed(False)

    class Hidden(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QWidget) and obj.isWindow():
                obj.setAttribute(Qt.WA_DontShowOnScreen)
            return False

    hidden = Hidden(app)
    app.installEventFilter(hidden)
    from gui import file_dialog_paths, project_home_resources
    from gui.main_window import MainWindow
    from gui.dialogs.new_project_dialog import NewProjectDialog
    from gui.regional_workflows import CladeDialog, RegionalBatchDialog
    from application.services.regional_batch_service import RegionalBatchService
    from app.version import DISPLAY_VERSION
    settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    settings.clear()
    checks = []
    hosts = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)

    def shot(widget, name):
        QTest.qWait(80)
        assert widget.grab().save(str(work / (name + ".png")))

    def wait_table(widget):
        deadline = time.monotonic() + 40
        while widget.loading:
            assert time.monotonic() < deadline
            QTest.qWait(20)
        QTest.qWait(30)

    def new_host():
        host = MainWindow()
        hosts.append(host)
        host.resize(1200, 850)
        host.show()
        QTest.qWait(80)
        return host

    with patch.object(file_dialog_paths, "_settings", return_value=settings):
        host = new_host()
        home = host.workspace.project_page
        assert home.brand.isVisible() and not host.workspace.title.isVisible()
        assert not host.project_dock.isVisible() and home.empty_recent.isVisible()
        assert 0 < home.empty_recent.y() - home.recent_label.y() <= 60
        top = {a.text(): a.menu() for a in host.menuBar().actions()}
        assert list(top) == ["File", "Data", "Biogeography", "Traits", "Regional Assembly", "View", "Help"]
        assert len(top["Regional Assembly"].actions()) == 5
        assert host.run_regional_assembly_action in top["Regional Assembly"].actions()
        geography = {a.text(): a.menu() for a in top["Biogeography"].actions()}
        assert "Stochastic Histories" in geography
        assert host.run_regional_assembly_action not in geography["Stochastic Histories"].actions()
        assert [a.text() for a in geography["Ancestral Range Reconstruction"].actions()] == ["Single Tree", "Tree Set"]
        with patch.object(QMessageBox, "information") as info:
            host.generate_bgb_bsm_action.trigger()
            host.open_bsm_event_table_action.trigger()
            assert info.call_count == 2
        shot(host, "welcome-empty")
        passed("Seven purpose-based menus; regional workflows are separate from BSM; empty selection cannot use stale results")

        trait_menu = top["Traits"]
        assert [a.text() for a in trait_menu.actions()] == [
            "Ancestral Trait Reconstruction", "Stochastic Histories", "Disparity Through Time (DTT)",
            "State Coexistence (PhyloWeave)...",
        ]
        reconstruction, histories, dtt = [action.menu() for action in trait_menu.actions()[:3]]
        assert [a.text() for a in reconstruction.actions()] == ["Single Tree", "Tree Set"]
        single_tree, tree_set = [action.menu() for action in reconstruction.actions()]
        assert [a.text() for a in single_tree.actions()] == ["phytools", "corHMM", "BayesTraits"]
        assert [a.text() for a in tree_set.actions()] == ["S-phytools", "S-BayesTraits"]
        assert [a.text() for a in histories.actions()] == [
            "phytools (Fit and Sample)...", "corHMM (From Selected Fit)...",
        ]
        assert [a.text() for a in dtt.actions()] == [
            "From Continuous Reconstruction...", "Across a Tree Set (S-DTT)...",
        ]
        assert all(not action.isVisible() for action in (
            host.run_ape_action, host.run_sape_action, host.run_weave_action,
        ))
        with patch.object(host, "new_project_analysis") as launch:
            for action in single_tree.actions() + tree_set.actions():
                action.trigger()
            host.run_trait_histories_action.trigger()
            host.run_sdtt_action.trigger()
        assert launch.call_args_list == [
            call("phytools"), call("corHMM"), call("BayesTraits"), call("S-phytools"),
            call("S-BayesTraits"), call("Discrete Trait Histories"), call("S-DTT"),
        ]
        with patch.object(host, "run_dtt") as dtt_from_fit:
            host.run_dtt_action.trigger()
            dtt_from_fit.assert_called_once_with()
        with patch.object(host.weave, "run") as weave:
            host.run_weave_state_state_action.trigger()
            weave.assert_called_once_with(comparison="state_state")
        with patch.object(QMessageBox, "information") as info:
            host.generate_corhmm_histories_action.trigger()
            assert "saved corHMM result" in info.call_args[0][2]
        anchor = host.menuBar().mapToGlobal(host.menuBar().actionGeometry(trait_menu.menuAction()).bottomLeft())
        for menu, name in ((trait_menu, "traits-menu"), (reconstruction, "trait-reconstruction-menu"),
                           (histories, "trait-history-menu"), (dtt, "trait-dtt-menu")):
            menu.popup(anchor)
            try:
                shot(menu, name)
            finally:
                menu.hide()
        passed("Traits menu is organized by purpose; existing actions still launch the right workflows")

        original_manifest = (args.project / host.project_service.MANIFEST_FILENAME).read_bytes()
        target = work / "project-copy"
        shutil.copytree(str(args.project), str(target))
        project = host.project_service.open(target)
        file_dialog_paths.remember_project(project)
        settings.setValue("global/recent_projects", json.dumps(file_dialog_paths.recent_projects() + [
            {"name": "Missing project", "path": str(work / "missing")},
            {"name": "Older project", "path": str(work / "older"), "opened_at": "2026-10-01T10:10:10"}]))
        home.refresh_recent()
        home.recent_list.setCurrentRow(0)
        home.pin_button.click()
        assert file_dialog_paths.recent_projects()[0]["pinned"]
        home.recent_list.setCurrentRow(1)
        assert "Unavailable" in home.recent_list.currentItem().text()
        home.remove_button.click()
        assert len(file_dialog_paths.recent_projects()) == 2
        assert target.is_dir() and (target / host.project_service.MANIFEST_FILENAME).is_file()
        shot(host, "welcome-recent")
        assert home.version_badge.isVisible() and home.brand.isAncestorOf(home.version_badge)
        assert not host.workspace.empty_workspace.isVisible()
        assert DISPLAY_VERSION in home.version_badge.toolTip()
        assert home.version_badge.width() >= home.version_badge.sizeHint().width()
        assert home.recent_list.height() >= 340
        list_bottom = home.recent_list.mapTo(home.body, home.recent_list.rect().bottomLeft()).y()
        assert 0 < home.footer.y() - list_bottom <= 28
        assert home.verticalScrollBar().maximum() == 0
        normal_height = home.recent_list.height()
        host.resize(1200, 580)
        QTest.qWait(100)
        assert home.recent_list.minimumHeight() <= home.recent_list.height() <= normal_height
        if args.scale == "1":
            assert normal_height - home.recent_list.height() >= 70
        assert home.verticalScrollBar().maximum() > 0
        shot(host, "welcome-short")
        passed("Recent projects uses spare height, footer stays adjacent, and full version remains available in the header")
        host.resize(720, 720)
        QTest.qWait(100)
        assert home._stacked and home.horizontalScrollBar().maximum() == 0
        assert home.recent_panel.geometry().bottom() < home.examples_panel.geometry().top()
        home.verticalScrollBar().setValue(home.verticalScrollBar().maximum())
        assert home.viewport().rect().contains(home.footer.mapTo(home.viewport(), home.footer.rect().bottomRight()))
        home.verticalScrollBar().setValue(0)
        shot(host, "welcome-narrow")
        host.resize(1200, 850)
        home.recent_list.itemActivated.emit(home.recent_list.item(0))
        assert host.current_project.project_id == project.project_id
        project = host.current_project
        before = deepcopy(project.to_dict())
        assert host.workspace.empty_workspace.isVisible() and not home.brand.isVisible()
        assert not home.footer.isVisible() and not host.workspace.subtitle.isVisible()
        shot(host, "project-empty-inspection")
        passed("Welcome actions work; a first visit shows an empty inspection pane")

        workspace = host.workspace
        runs = [run for run in project.runs if run.status == "completed" and run.method in ("DEC", "BioGeoBEARS Model Test")]
        assert runs, "Use a project with saved DEC or BioGeoBEARS comparison results"
        for run in runs:
            host.project_explorer.select_run(run.run_id)
            wait_table(workspace.result_text)
            assert not workspace.result_text.message.text().startswith("Cannot"), workspace.result_text.message.text()
            workspace.run_tabs.setCurrentIndex(1)
            count = workspace.source_links.count() - 1
            assert count > 0
            for index in range(count):
                workspace.parameters.verticalScrollBar().setValue(10)
                scroll = workspace.parameters.verticalScrollBar().value()
                workspace.source_links.itemAt(index).widget().findChild(QPushButton).click()
                assert workspace.identity[0] == "object", workspace.identity
                assert workspace.return_button.isVisible()
                host._refresh_project_explorer()
                assert workspace.return_button.isVisible()
                if index == 0:
                    shot(host, "input-return")
                workspace.return_button.click()
                assert workspace.identity == ("run", run.run_id)
                assert workspace.run_tabs.currentIndex() == 1
                assert workspace.parameters.verticalScrollBar().value() == scroll
                assert not workspace.return_button.isVisible()
            shot(host, "returned-parameters")
        assert project.to_dict() == before
        assert (args.project / host.project_service.MANIFEST_FILENAME).read_bytes() == original_manifest
        passed("Actual DEC/comparison inputs return to the same analysis, parameter tab and scroll position without changing project data")

        from domain.models.rasp_project import AnalysisRun
        source_run = next(run for run in runs if run.output_object_ids)
        linked = AnalysisRun("navigation-linked", "Navigation fixture", "completed",
                             input_object_ids=[source_run.output_object_ids[0]], started_at="2026-11-16T00:00:00")
        project.runs.append(linked)
        host.project_explorer.refresh()
        host.project_explorer.select_run(linked.run_id)
        workspace.run_tabs.setCurrentIndex(1)
        workspace.source_links.itemAt(0).widget().findChild(QPushButton).click()
        assert workspace.identity == ("run", source_run.run_id), workspace.identity
        assert workspace.return_button.isVisible()
        host._refresh_project_explorer()
        assert workspace.return_button.isVisible()
        workspace.return_button.click()
        assert workspace.identity == ("run", linked.run_id) and workspace.run_tabs.currentIndex() == 1
        workspace._open_input(source_run.input_object_ids[0])
        assert workspace.return_button.isVisible()
        project.runs.remove(linked)
        workspace.return_button.click()
        assert workspace._return_analysis is None and not workspace.return_button.isVisible()
        host.project_explorer.refresh()
        assert not workspace.navigation.isVisible()
        previous = workspace.identity
        folder = host.project_explorer.tree.topLevelItem(0)
        tree = host.project_explorer.tree
        was_expanded = folder.isExpanded()
        QTest.mouseClick(tree.viewport(), Qt.LeftButton, pos=tree.visualItemRect(folder).center())
        assert folder.isExpanded() != was_expanded
        assert host.project_explorer._selected_identity() == previous
        host._refresh_project_explorer()
        assert previous == workspace.identity and previous[1]
        assert project.to_dict() == before
        passed("Folder expansion preserves the inspected object; input return survives refresh or deletion")

        sibling = work / "backup" / target.name
        shutil.copytree(target, sibling)
        clone = host.project_service.open(sibling)
        assert clone.name == project.name and clone.project_id == project.project_id
        file_dialog_paths.remember_project(clone)
        picker = host.project_explorer.project_picker
        menu = picker.menu()
        assert menu.menuAction() in top["File"].actions()
        assert picker.isVisible() and picker.isEnabled() and str(target) in picker.toolTip()

        tree_id = project.objects_of_type("tree")[0].object_id
        host.project_explorer.select_object(tree_id)
        QTest.qWait(80)
        first_page = workspace._tree_pages[tree_id]
        popup_seen = []

        def capture_switcher():
            try:
                popup_seen.append(menu.isVisible())
                if menu.isVisible():
                    shot(menu, "project-switcher")
            finally:
                menu.hide()

        shot(host, "in-project-switcher-entry")
        QTimer.singleShot(100, capture_switcher)
        QTest.keyClick(picker, Qt.Key_Space)
        if not popup_seen:
            QTest.qWait(150)
        assert popup_seen == [True], "Project selector did not open from the keyboard"

        entries = {action.data(): action for action in menu.actions() if action.data()}
        assert list(entries)[0] == str(target), "The pinned project must stay first"
        current = entries[str(target)]
        assert current.isChecked() and not current.isEnabled() and current.text().endswith(" (Current)")
        assert entries[str(sibling)].isEnabled()
        assert entries[str(sibling)].text() != current.text()[:-len(" (Current)")]
        assert entries[str(sibling)].toolTip() == str(sibling)
        assert not entries[str(work / "older")].isEnabled()
        assert "Unavailable" in entries[str(work / "older")].text()
        with patch.object(host, "_project_reconstruction_running", return_value=True), patch.object(QMessageBox, "warning") as warning:
            entries[str(sibling)].trigger()
            warning.assert_called_once()
            assert host.current_project is project
        with patch.object(host.project_service, "save", side_effect=OSError("Disk full")), patch.object(QMessageBox, "critical") as error:
            entries[str(sibling)].trigger()
            error.assert_called_once()
            assert host.current_project is project and workspace._tree_pages[tree_id] is first_page

        entries[str(sibling)].trigger()
        assert Path(host.current_project.root_path) == sibling
        assert workspace.identity == ("", "") and not workspace._tree_pages
        assert host.dec_service.work_root == sibling / "runs"
        assert not host.project_explorer.tree.selectedItems()
        host.project_explorer.select_object(tree_id)
        QTest.qWait(80)
        assert workspace._tree_pages[tree_id] is not first_page
        host._refresh_recent_projects_menu()
        next(action for action in menu.actions() if action.data() == str(target)).trigger()
        assert Path(host.current_project.root_path) == target and workspace.identity == ("object", tree_id)
        assert (args.project / host.project_service.MANIFEST_FILENAME).read_bytes() == original_manifest
        with patch.object(host, "_choose_directory", return_value="") as choose:
            menu.actions()[-1].trigger()
            choose.assert_called_once_with("Open RASP5 Project Folder")

        # An unpinned current project may not fit in the eight stored entries.
        prefix = work / ("prefix" * 20)
        tail = Path("suffix" * 20) / "Same folder"
        long_paths = [str(prefix / parent / tail) for parent in ("first", "second")]
        fixed = [{"path": path, "name": "Same name", "pinned": True} for path in long_paths]
        fixed += [{"path": str(work / str(i)), "name": "Pinned %d" % i, "pinned": True} for i in range(6)]
        saved_recent = settings.value("global/recent_projects")
        try:
            settings.setValue("global/recent_projects", json.dumps(fixed))
            host._refresh_recent_projects_menu()
            entries = {action.data(): action for action in menu.actions() if action.data()}
            assert entries[str(target)].isChecked()
            assert entries[long_paths[0]].text() != entries[long_paths[1]].text()
            assert [entries[path].toolTip() for path in long_paths] == long_paths
        finally:
            settings.setValue("global/recent_projects", saved_recent)
        passed("Project picker switches between same-name copies safely, preserves pinned entries and blocks unsafe switches")

        table = workspace.result_text
        table._show_data({"tables": [{"title": "Check", "headers": ["Node", "Range", "Probability"],
                                     "rows": [[20, "C", 99.0], [21, "AC", 5.0], [22, "B", 20.0]]}]})
        table.search.setText("c")
        assert table.proxy.rowCount() == 2 and table.count.text() == "2 / 3 rows"
        table.search.setText("20")
        assert table.proxy.rowCount() == 2
        table.search.setText(">50")
        assert table.proxy.rowCount() == 0
        table.search.clear()
        assert table.proxy.rowCount() == 3 and table.model.rowCount() == 3
        assert table.search.placeholderText() == "Search table"
        passed("Search is case-insensitive literal substring matching across all columns, not a numeric comparison")

        with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
            for _title, _name, _symbol, page in project_home_resources.EXAMPLES:
                assert project_home_resources.open_guide(host, page)
                assert Path(opened.call_args[0][0].toLocalFile()).is_file()
            assert project_home_resources.open_guide(host)
            top["Help"].actions()[1].trigger()
            assert Path(opened.call_args[0][0].toLocalFile()).name == "data-index.html"
        for sample in ("Psychotria", "Primates"):
            errors = []

            def accept_example():
                dialog = app.activeModalWidget()
                try:
                    assert isinstance(dialog, NewProjectDialog)
                    dialog.location_edit.setText(str(work))
                    dialog.name_edit.setText(sample + " copy")
                    dialog.accept()
                    assert dialog.result() == QDialog.Accepted, dialog.error_label.text()
                except Exception as exc:
                    errors.append(exc)
                    if isinstance(dialog, QDialog):
                        dialog.reject()

            QTimer.singleShot(80, accept_example)
            assert project_home_resources.open_example(host, sample)
            assert not errors, errors
            copied = host.current_project
            assert len(copied.objects) == 2 and not copied.active_object_ids
            for item in copied.objects:
                destination = host.project_service.resolve_object_path(copied, item)
                assert destination.is_file() and Path(copied.root_path) in destination.parents
            assert workspace._return_analysis is None and not workspace.return_button.isVisible()
        source = root / "examples/tutorials/RegionalAssembly/Ding2020"
        hashes = {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob("*") if p.is_file()}
        example_host = new_host()
        button = example_host.workspace.project_page.example_buttons["Ding2020"]
        assert button.text() == "Create Example Project..." and button.isVisible()
        errors, configs = [], []

        def drive_project(accept):
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, NewProjectDialog)
                assert len(dialog.initial_inputs) == 34
                dialog.location_edit.setText(str(source))
                assert not dialog.create_button.isEnabled()
                assert "outside the original example folder" in dialog.error_label.text()
                dialog.location_edit.setText(str(work))
                dialog.name_edit.setText("Ding2020 example")
                if accept:
                    dialog.accept()
                    assert dialog.result() == QDialog.Accepted, dialog.error_label.text()
                    QTimer.singleShot(80, inspect_batch)
                else:
                    dialog.reject()
            except Exception as exc:
                errors.append(exc)
                dialog.reject()

        def accept_clade():
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, CladeDialog)
                dialog.accept()
                assert dialog.result() == QDialog.Accepted
            except Exception as exc:
                errors.append(exc)
                if isinstance(dialog, QDialog):
                    dialog.reject()

        def inspect_batch():
            dialog = app.activeModalWidget()
            try:
                assert isinstance(dialog, RegionalBatchDialog)
                assert dialog.table.rowCount() == 17
                assert dialog.clade_count.text() == "Clades (17)"
                assert not example_host.current_project.runs
                before = dialog.config
                if not configs:
                    dialog.table.selectRow(0)
                    QTimer.singleShot(80, accept_clade)
                    dialog.edit_clade()
                    assert dialog.config == before
                    shot(dialog, "ding2020-example-batch")
                configs.append(before)
            except Exception as exc:
                errors.append(exc)
            finally:
                dialog.reject()

        with patch.object(example_host, "_start_analysis_worker") as worker:
            QTimer.singleShot(80, lambda: drive_project(False))
            button.click()
            assert example_host.current_project is None and not (work / "Ding2020 example").exists()
            QTimer.singleShot(80, lambda: drive_project(True))
            button.click()
            assert not errors and len(configs) == 1, errors
            copied = example_host.current_project
            assert len(copied.objects) == 34 and not copied.runs and not copied.active_object_ids
            for item in copied.objects:
                original = Path(item.metadata["imported_from"])
                assert item.sha256 == hashes[str(original.relative_to(source))]
                assert hashlib.sha256(example_host.project_service.verify_object_path(copied, item).read_bytes()).hexdigest() == item.sha256
            config = configs[0]
            assert all(row["clade"] != "Primuloideae" and row["columns"] == list("HYTO") for row in config["clades"])
            assert all(row["model_config"]["selected_model"] == "DEC" and
                       row["model_config"]["root_prior"] == "equal" and
                       not row["model_config"]["include_null_range"] for row in config["clades"])
            jobs = RegionalBatchService(example_host.project_service).prepare(copied, config)
            assert len(jobs) == 17 and sum(len(job["matrix"].taxa_names) for job in jobs) == 3377
            worker.assert_not_called()
        assert example_host.close()
        example_host = new_host()
        with patch.object(example_host, "_start_analysis_worker") as worker:
            example_host._open_rasp_project_path(copied.root_path)
            assert example_host.current_project is not copied
            assert example_host.current_project.project_id == copied.project_id
            QTimer.singleShot(80, inspect_batch)
            example_host.regional_assembly.run_extended("batch")
            assert not errors and configs == [config, config], errors
            worker.assert_not_called()
        assert hashes == {str(p.relative_to(source)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob("*") if p.is_file()}
        passed("Three example projects use managed inputs; Ding2020 opens a valid 17-clade batch, restores after reopening and never starts a task")
        if args.corhmm_project:
            copy = work / "corhmm-project"
            shutil.copytree(args.corhmm_project, copy)
            history_host = new_host()
            fitted_project = history_host.project_service.open(copy)
            history_host._set_current_project(fitted_project, restore=False)
            fit = next(item for item in fitted_project.objects
                       if item.object_type == "trait_result" and item.metadata.get("method") == "corHMM")
            history_host.project_explorer.select_run(fit.generated_by_run_id)
            with patch.object(history_host.corhmm_histories, "run_for_result") as generate:
                history_host.generate_corhmm_histories_action.trigger()
                generate.assert_called_once_with(fit.object_id)
            passed("Traits > Stochastic Histories targets the selected saved corHMM fit")
        for window in hosts:
            wait_table(window.workspace.result_text)
            window.close()
            window.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
    (work / "report.json").write_text(json.dumps({"status": "passed", "scale": args.scale, "checks": checks}, indent=2), encoding="utf-8")
    app.quit()


if __name__ == "__main__":
    main()
