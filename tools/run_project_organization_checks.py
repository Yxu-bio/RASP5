"""Shown GUI checks for fixed project defaults and categorized analysis methods."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    work = parser.parse_args().workdir.resolve()
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import QSettings, Qt
    from PyQt5.QtTest import QSignalSpy, QTest
    from PyQt5.QtWidgets import QDialogButtonBox
    from gui import file_dialog_paths
    from gui.dialogs import new_project_dialog
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.main_window import MainWindow
    from gui.widgets.project_explorer import ProjectExplorerWidget

    checks = []
    screenshots = []

    def shot(widget, name):
        QTest.qWait(100)
        path = work / (name + ".png")
        assert widget.grab().save(str(path))
        screenshots.append(str(path))

    settings = QSettings(str(work / "paths.ini"), QSettings.IniFormat)
    settings.setValue("global/project_create", str(work / "old custom location"))
    default = work / "Projects"
    assert file_dialog_paths.default_project_location() == root / "Projects"
    with patch.object(file_dialog_paths, "_settings", return_value=settings), \
         patch.object(file_dialog_paths, "default_project_location", return_value=default), \
         patch.object(new_project_dialog, "default_project_location", return_value=default):
        assert Path(file_dialog_paths.initial_path(None, "project_create")) == default
        assert default.is_dir() and not list(default.iterdir())
        checks.append("Installation Projects default is independent of remembered paths; creates only the container")
        host = MainWindow()
        host.resize(1200, 800)
        host.show()
        project = host.project_service.create(work / "custom project", name="Organization Checks")
        host._set_current_project(project, restore=False)
        assert Path(file_dialog_paths.initial_path(host, "project_create")) == default
        checks.append("An open custom project does not replace the fixed new-project default")

        unavailable = work / "unavailable Projects"
        with patch.object(file_dialog_paths, "default_project_location", return_value=unavailable), \
             patch.object(new_project_dialog, "default_project_location", return_value=unavailable), \
             patch.object(Path, "mkdir", side_effect=PermissionError("Denied")):
            location = file_dialog_paths.initial_path(host, "project_create")
            assert Path(location) == unavailable
        with patch.object(new_project_dialog, "default_project_location", return_value=unavailable):
            d = new_project_dialog.NewProjectDialog(host.project_service, location, host)
            d.show()
            assert not d.create_button.isEnabled()
            assert "Choose another Location" in d.error_label.text()
            assert d.browse_button.isEnabled() and d.location_edit.isEnabled()
            shot(d, "unavailable_default")
            d.location_edit.setText(str(default))
            assert d.create_button.isEnabled()
            d.reject()
        checks.append("Unavailable installation folder stays explicit and can be overridden without silent fallback")

        groups = ProjectExplorerWidget.ANALYSIS_METHOD_GROUPS
        expected = {"DIVA", "S-DIVA", "DEC", "S-DEC", "BioGeoBEARS", "S-BioGeoBEARS",
                    "S-biogeo-rs", "biogeo-rs", "BayArea", "BBM", "BioGeoBEARS Model Test",
                    "biogeo-rs Model Test", "BayesTraits", "S-BayesTraits", "phytools",
                    "S-phytools", "S-DTT", "Discrete Trait Histories", "corHMM"}
        methods = [method for _, members in groups for method in members]
        assert len(methods) == len(expected) and set(methods) == expected
        assert set(ProjectExplorerWidget.RANGE_METHODS + ProjectExplorerWidget.TRAIT_METHODS) == expected
        from PyQt5.QtWidgets import QMenu, QMessageBox
        for method, action in (("ape", host.run_ape_action), ("S-ape", host.run_sape_action)):
            assert not action.isVisible()
            assert not any(action in menu.actions() for menu in host.findChildren(QMenu))
            assert not ProjectExplorerWidget.analysis_method_for_run(method)
            with patch.object(QMessageBox, "information") as notice:
                host.new_project_analysis(method)
                assert notice.call_count == 1
        checks.append("ape and S-ape have no menu, new-analysis or repeat-analysis entry; stale shortcuts do not select another backend")
        d = ProjectAnalysisDialog(host, method="DEC")
        d.show()
        shot(d, "analysis_single_tree")
        d.category_combo.showPopup()
        QTest.qWait(100)
        shot(app.activePopupWidget(), "category_choices")
        d.category_combo.hidePopup()
        for index, (_, members) in enumerate(groups):
            d.category_combo.setCurrentIndex(index)
            assert [d.method_combo.itemText(i) for i in range(d.method_combo.count())] == list(members)
            for method in members:
                spy = QSignalSpy(d.method_combo.currentTextChanged)
                previous = d.method_combo.currentText()
                d.method_combo.setCurrentText(method)
                assert d.method_combo.currentText() == method
                assert len(spy) == int(previous != method)
                assert d.category_combo.currentIndex() == index
                assert d.tree_set_row.isHidden() == (not method.startswith("S-"))
                assert d.sampling_widget.isHidden() == (not method.startswith("S-"))
                assert d._matrix_role == ("trait_dataset" if method in ProjectExplorerWidget.TRAIT_METHODS else "range_matrix")
                assert d.pages.currentIndex() == 0
        checks.append("All public categories retain correct range/trait/tree-set controls without retired ape methods")
        for method in reversed(methods):
            spy = QSignalSpy(d.method_combo.currentTextChanged)
            previous = d.method_combo.currentText()
            d.method_combo.setCurrentText(method)
            assert d.method_combo.currentText() == method
            assert len(spy) == int(previous != method), (method, len(spy))
            assert method in groups[d.category_combo.currentIndex()][1]
        d.method_combo.setCurrentText("BBM")
        d.method_combo.setCurrentText("S-DEC")
        d.category_combo.setCurrentIndex(0)
        assert d.method_combo.currentText() == "BBM"
        d.category_combo.setCurrentIndex(1)
        assert d.method_combo.currentText() == "S-DEC"
        checks.append("Direct method shortcuts select the right category; returning to a category retains its last method")

        d.method_combo.setCurrentText("BioGeoBEARS Model Test")
        shot(d, "analysis_model_comparison")
        d.method_combo.showPopup()
        QTest.qWait(100)
        shot(app.activePopupWidget(), "comparison_methods")
        d.method_combo.hidePopup()
        d.method_combo.setCurrentText("S-phytools")
        shot(d, "analysis_trait_tree_set")
        d.resize(640, 600)
        shot(d, "analysis_small")
        for widget in (d.category_combo, d.method_combo, d.buttons.button(QDialogButtonBox.Cancel)):
            assert d.rect().contains(widget.mapTo(d, widget.rect().bottomRight()))
        d.category_combo.setFocus()
        QTest.keyClick(d.category_combo, Qt.Key_Up)
        assert d.category_combo.currentIndex() == 3
        assert d.method_combo.currentText() in groups[3][1]
        d.reject()
        for method in ("biogeo-rs", "S-BioGeoBEARS", "S-phytools"):
            shortcut = ProjectAnalysisDialog(host, method=method)
            assert shortcut.method_combo.currentText() == method
            assert method in groups[shortcut.category_combo.currentIndex()][1]
            shortcut.close()
        assert not project.runs
        checks.append("Keyboard navigation, menu-preselected methods, cancellation and compact layout remain usable")
        from application.services.trait_result_snapshot_service import TraitResultSnapshotService
        from domain.models.biogeobears_result import BioGeoBEARSResult, BioGeoBEARSNodeResult
        from domain.models.phytools_config import PhytoolsConfig
        snapshots = TraitResultSnapshotService()
        for method, count in (("ape", 1), ("S-ape", 3)):
            result = BioGeoBEARSResult(reference_tree=None, model_name=method,
                state_order=["0", "1"], input_tree_count=count, effective_tree_count=count,
                node_results={"a|b": BioGeoBEARSNodeResult(node_key="a|b",
                    state_supports={"0": 25.0, "1": 75.0},
                    supporting_tree_count=count, total_tree_count=count)})
            result.config = PhytoolsConfig(trait_columns=["State"], trait_column="State", method="ACE_ER")
            saved = work / (method + "-legacy-result.json")
            snapshots.write(result, saved, work)
            before = saved.read_bytes()
            restored = snapshots.read(saved, reference_tree=None, project_root=work)
            assert restored.model_name == method
            assert restored.node_results == result.node_results
            assert restored.effective_tree_count == count
            assert saved.read_bytes() == before
        checks.append("Saved ape/S-ape snapshots retain node values, backend identity and tree counts without rewriting")
        host.close()
        host.deleteLater()
        QTest.qWait(150)

    (work / "report.json").write_text(json.dumps({"checks": checks, "screenshots": screenshots}, indent=2), encoding="utf-8")
    print("Project organization checks passed: %d groups. Evidence: %s" % (len(checks), work), flush=True)


if __name__ == "__main__":
    main()
