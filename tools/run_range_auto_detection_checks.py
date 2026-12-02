"""Real Qt checks for automatic range input selection; artifacts stay in --workdir."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True, type=Path)
    work = parser.parse_args().workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QDialog, QDialogButtonBox
    from application.services.range_input_detection import detect_range_input
    from gui.main_window import MainWindow
    from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
    from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
    from gui.widgets.project_explorer import ProjectExplorerWidget

    window = MainWindow()
    project = window.project_service.create(work / "project", name="Automatic range checks")
    window._set_current_project(project, restore=False)
    checks = []
    dialogs = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")

    def write(name, content):
        path = work / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    tree = window._register_project_input(write("small.tree", "((a:1,b:1):1,(c:1,d:1):1);"), "tree")

    def import_matrix(name, header, values, role="range_matrix"):
        lines = ["Name," + header]
        lines += [taxon + "," + value for taxon, value in zip("abcd", values)]
        return window._register_project_input(write(name + ".csv", "\n".join(lines) + "\n"), role)

    def dialog(item, method="DEC", extra=None, cls=ProjectAnalysisDialog):
        defaults = {"tree": tree.object_id, item.object_type: item.object_id}
        defaults.update(extra or {})
        d = cls(window, method=method, defaults=defaults)
        dialogs.append(d)
        d.show()
        QTest.qWait(60)
        return d

    def screenshot(d, name):
        app.processEvents()
        assert d.grab().save(str(work / (name + ".png")))

    def expected(d, mode, columns, areas=None):
        selection = d.check_matching()
        assert selection is not None, d.error_label.text()
        profile = selection["input_profile"]
        assert profile["mode"] == mode, profile
        assert profile["source_columns"] == columns, profile
        if areas is not None:
            assert profile["area_names"] == areas, profile
        return profile

    try:
        encoded = import_matrix("encoded", "State", ["A", "F", "AF", "N"])
        d = dialog(encoded)
        expected(d, "encoded", ["State"], ["A", "F", "N"])
        assert not d.column_combo.isVisible() and not d.area_list.isVisible()
        assert "3 areas" in d.range_summary.text()
        screenshot(d, "automatic_encoded")
        d.accept()
        assert d.pages.currentIndex() == 1, d.error_label.text()
        d.pages.setCurrentIndex(0)
        expected(d, "encoded", ["State"], ["A", "F", "N"])
        d.reject()
        passed("Encoded State auto-selected; F/N preserved; Inputs/Parameters backtracking")

        for name, values, areas in (
            ("custom", ["F", "N", "T", "Y"], ["F", "N", "T", "Y"]),
            ("only_f", ["F"] * 4, ["F"]),
            ("separators", ["A+B", "A|F", "F", "B"], ["A", "B", "F"]),
        ):
            item = import_matrix(name, "Locality", values)
            d = dialog(item)
            expected(d, "encoded", ["Locality"], areas)
            assert not d.column_combo.isVisible()
            d.reject()
        passed("Custom encoded headers, all-F matrix, boolean-like uppercase area letters and separators")

        binary = import_matrix("binary", "A,F,N", ["1,0,0", "0,1,0", "0,0,1", "1,1,0"])
        d = dialog(binary)
        expected(d, "binary", ["A", "F", "N"], ["A", "F", "N"])
        assert not d.column_combo.isVisible() and not d.area_list.isVisible()
        screenshot(d, "automatic_binary")
        QTest.mouseClick(d.change_range_button, Qt.LeftButton)
        assert d.column_combo.isVisible() and d.area_list.isVisible()
        screenshot(d, "change_binary")
        d.reject()
        numeric = SimpleNamespace(state_columns=["A", "B"], rows=[{"A": 1, "B": 0}, {"A": 0, "B": 1}])
        assert detect_range_input(numeric, window.dec_service.dataset_builder)["mode"] == "binary"
        boolean = import_matrix("boolean", "A,F", ["true,false", "false,true", "1,0", "0,1"])
        expected(dialog(boolean), "binary", ["A", "F"])
        one = import_matrix("one_area", "Island", ["1"] * 4)
        expected(dialog(one), "binary", ["Island"])
        passed("0/1, numeric zero, full-word boolean and single-area binary tables auto-selected")

        letters = import_matrix("boolean_letters", "A,B", ["T,F", "F,T", "T,T", "T,F"])
        d = dialog(letters)
        assert not d.column_combo.currentData()
        d.column_combo.setCurrentIndex(d.column_combo.findData("__binary__"))
        expected(d, "binary", ["A", "B"], ["A", "B"])
        d.reject()
        old_binary = {"mode": "binary", "source_columns": ["A", "B"], "preferred_column": "A"}
        d = dialog(letters, extra={"input_profile": old_binary})
        expected(d, "binary", ["A", "B"], ["A", "B"])
        d.reject()
        passed("Ambiguous T/F-only data allows explicit binary selection and preserves recorded binary mode")

        locality = import_matrix("locality_with_flag", "Locality,Included", ["F,1", "N,1", "T,1", "Y,1"])
        d = dialog(locality)
        assert not d.column_combo.currentData(), "Another column's 1 must not convert F/N area codes to false"
        d.column_combo.setCurrentIndex(d.column_combo.findData("Locality"))
        expected(d, "encoded", ["Locality"], ["F", "N", "T", "Y"])
        d.reject()
        passed("Binary metadata alongside F/N/T/Y ranges cannot silently erase area codes")

        for method in [m for _category, methods in ProjectExplorerWidget.ANALYSIS_METHOD_GROUPS for m in methods]:
            if method in ProjectExplorerWidget.TRAIT_METHODS or method.startswith("S-"):
                continue
            d = dialog(encoded, method)
            expected(d, "encoded", ["State"], ["A", "F", "N"])
            coded = d._input_matrix(d._collect())
            assert coded.state_columns == ["A", "F", "N"]
            assert coded.rows[1]["F"] == "1", (method, coded.rows)
            d.reject()
        passed("Same auto-selected range profile reaches every single-tree geographic method")

        ambiguous = import_matrix("ambiguous", "First,Second", ["A,B", "F,A", "AF,AB", "N,B"])
        d = dialog(ambiguous)
        assert not d.column_combo.currentData()
        assert d.column_combo.isVisible() and not d.match_button.isEnabled()
        d.accept()
        assert d.pages.currentIndex() == 0
        screenshot(d, "ambiguous_columns")
        d.column_combo.setCurrentIndex(d.column_combo.findData("Second"))
        expected(d, "encoded", ["Second"], ["A", "B"])
        d.matrix_combo.setCurrentIndex(d.matrix_combo.findData(encoded.object_id))
        d.matrix_combo.setCurrentIndex(d.matrix_combo.findData(ambiguous.object_id))
        expected(d, "encoded", ["Second"], ["A", "B"])
        d.reject()
        assert "range_input" not in ambiguous.metadata
        d = dialog(ambiguous, cls=ProjectAnalysisInputsDialog)
        d.column_combo.setCurrentIndex(d.column_combo.findData("Second"))
        d.accept()
        assert d.result() == QDialog.Accepted, d.error_label.text()
        reopened = window.project_service.open(project.root_path)
        window._set_current_project(reopened, restore=False)
        d = dialog(reopened.object_by_id(ambiguous.object_id))
        expected(d, "encoded", ["Second"], ["A", "B"])
        assert not d.column_combo.isVisible()
        d.reject()
        passed("Ambiguity blocks auto-advance; manual correction survives matrix switches and project reopening; Cancel does not persist")

        mixed = import_matrix("mixed", "State,A,B", ["A,1,0", "B,0,1", "AB,1,1", "A,1,0"])
        d = dialog(mixed)
        assert not d.column_combo.currentData(), "Mixed representations must not be guessed"
        d.reject()
        named = import_matrix("named_with_notes", "State,Notes", ["A,first specimen", "F,second specimen", "AF,checked", "N,checked"])
        expected(dialog(named), "encoded", ["State"], ["A", "F", "N"])
        passed("Mixed encoded/binary asks for selection; named distribution plus prose notes auto-selects State")

        notes_first = import_matrix("notes_first", "Notes,State", ["first specimen,A", "checked,F", "checked,AF", "checked,N"])
        window._refresh_project_explorer()
        window.project_explorer.select_object(notes_first.object_id)
        assert window.workspace.selected_column(notes_first.object_id) == "Notes"
        def inspect_entry(entry):
            dialogs.append(entry)
            expected(entry, "encoded", ["State"], ["A", "F", "N"])
            return QDialog.Rejected
        with patch.object(ProjectAnalysisDialog, "exec_", new=inspect_entry):
            window.new_project_analysis("DEC")
        passed("Actual New Analysis entry ignores the matrix preview's default first column")

        bad = import_matrix("bad", "State", ["A", "F", "", "B"])
        d = dialog(bad)
        assert d.check_matching() is None
        assert "empty" in d.error_label.text().lower()
        assert "Lagrange" not in d.error_label.text()
        d.reject()
        continuous = import_matrix("continuous", "Length", ["1.5", "2.6", "3.7", "4.8"])
        d = dialog(continuous)
        assert not d.column_combo.currentData()
        d.column_combo.setCurrentIndex(d.column_combo.findData("Length"))
        assert d.check_matching() is None and "numeric" in d.error_label.text()
        d.reject()
        passed("Missing ranges and continuous data are not silently coerced; errors are engine-neutral")

        trait = import_matrix("traits", "Length", ["1.5", "2.6", "3.7", "4.8"], "trait_dataset")
        d = dialog(trait, "phytools")
        assert d.column_combo.isVisible() and not d.range_summary_row.isVisible()
        expected(d, "trait", ["Length"])
        d.reject()
        passed("Trait-column workflow unchanged")

        # Explicit subset from an old analysis must override automatic inference.
        subset = {"mode": "binary", "source_columns": ["A", "F"], "preferred_column": "A"}
        subset_item = import_matrix("subset", "A,F,N", ["1,0,0", "0,1,0", "1,0,1", "1,1,0"])
        d = dialog(subset_item, extra={"input_profile": subset})
        expected(d, "binary", ["A", "F"], ["A", "F"])
        d.reject()
        old_item = window.current_project.object_by_id(encoded.object_id)
        old_item.metadata.pop("range_input", None)
        old_item.metadata.pop("range_input_sha256", None)
        expected(dialog(old_item), "encoded", ["State"], ["A", "F", "N"])
        passed("Old project auto-detection and recorded analysis subset precedence")

        d = dialog(binary)
        for name, width, height in (("small", 760, 620), ("normal", 940, 700)):
            d.resize(width, height)
            app.processEvents()
            screenshot(d, "range_" + name)
            assert d.range_summary.isVisible()
        d.showMaximized()
        screenshot(d, "range_maximized")
        d.reject()
        passed("Shown Qt screenshots: normal, smaller and maximized")
    finally:
        for d in dialogs:
            d.close()
            d.deleteLater()
        window.close()
        QTest.qWait(100)
    print("Completed: " + str(work), flush=True)


if __name__ == "__main__":
    main()
