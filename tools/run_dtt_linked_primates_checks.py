"""Real Primates ASR -> tree-linked DTT, with all generated data on D:."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from PyQt5.QtCore import Qt, QCoreApplication, QEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QMessageBox
    from gui.main_window import MainWindow
    from domain.models.phytools_config import PhytoolsConfig
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from application.services.dtt_display_service import DTTDisplayService
    sources = [root / "Projects/New Project/data/trees/Primates.tree",
               root / "Projects/New Project/data/traits/characters.csv"]
    hashes = [Service.sha256(p) for p in sources]
    errors = []
    original_hook = sys.excepthook
    def unhandled(kind, value, trace):
        errors.append(str(value))
        original_hook(kind, value, trace)
    sys.excepthook = unhandled
    window = MainWindow()
    window.show()
    project = window.project_service.create(work / "Primates project", name="Primates linked DTT")
    window._set_current_project(project, restore=False)
    for path, kind in zip(sources, ("tree", "trait_dataset")):
        item = window._register_project_input(path, kind)
        window._activate_project_object(item.object_id)
    def wait():
        deadline = time.monotonic() + 300
        while window._project_reconstruction_running():
            assert time.monotonic() < deadline
            QTest.qWait(100)
        QTest.qWait(200)
        assert not errors, errors
        assert project.runs[-1].status == "completed"
    with patch.object(QMessageBox, "warning", side_effect=lambda *a: errors.append(str(a[1:]))), \
         patch.object(QMessageBox, "critical", side_effect=lambda *a: errors.append(str(a[1:]))):
        trait = "Brain size species mean"
        window.run_phytools(prepared_config=PhytoolsConfig([trait], trait_column=trait,
                                                          continuous_transform="log10"))
        wait()
        item = project.object_by_id(project.runs[-1].output_object_ids[0])
        window._activate_project_object(item.object_id)
        view = window.current_result_window
        from ete3 import Tree
        native_tree_path = window.project_service.resolve_relative_path(project, project.runs[-1].run_directory) / "tree.nwk"
        native_tree = Tree(native_tree_path.read_text(encoding="utf-8"), format=1)
        branches = lambda t: {tuple(sorted(n.get_leaf_names())): n.dist for n in t.traverse() if not n.is_root()}
        assert branches(native_tree) == branches(view.current_result.reference_tree)
        view.resize(1280, 900)
        view.dtt_action.setChecked(True)
        QTest.qWait(150)
        editor = view.dtt_panel.editor
        editor.bootstrap_spin.setValue(30)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            view.dtt_panel.run_button.click()
        wait()
        result = view.dtt_panel.result
        assert result.figure_modes == ("total",)
        preview = view.dtt_panel.result_widget.preview
        before = result.payload()
        preview.historical_check.setChecked(True)
        counts = {}
        for count in (2, 10, 30):
            started = time.monotonic()
            preview.slice_slider.setValue(count)
            QTest.qWait(100)
            assert time.monotonic() - started < 1
            counts[count] = len(preview.visible_estimates)
            assert len({p["time"] for p in preview.visible_estimates}) == count
            assert len({(p["time"], p["branch_id"]) for p in preview.visible_estimates}) == counts[count]
            assert view.grab().save(str(work / ("primates_%s_slices.png" % count)))
        assert counts[2] < counts[10] < counts[30]
        assert result.payload() == before
        preview.slice_slider.setValue(10)
        QTest.qWait(100)
        for kind in ("svg", "pdf", "png", "estimates"):
            view.dtt_panel.result_widget.export_to(work / ("primates." + ("csv" if kind == "estimates" else kind)), kind)
        restored = Service.read(Path(result.run_directory) / "dtt_result.json")
        assert restored.rows == result.rows
        with (Path(result.run_directory) / "observed_points.tsv").open(encoding="utf-8") as stream:
            observations = list(csv.DictReader(stream, delimiter="\t"))
        assert len(observations) == len(view.current_result.tip_values)
        assert len({p["taxon"] for p in observations}) == len(observations)
        tree, matrix, payload = Service.reconstruction_input(view.current_result)
        direct = window.dtt_service.analyze(tree=tree, matrix=matrix, config=result.config, run_name="direct_fastanc")
        for a, b in zip(result.rows, direct.rows):
            for key in a:
                assert a[key] == b[key] or (a[key] is not None and b[key] is not None and
                    math.isclose(a[key], b[key], rel_tol=1e-10, abs_tol=1e-12)), key
        assert hashes == [Service.sha256(p) for p in sources]
        Service.write_json(work / "report.json", dict(observed_taxa=len(observations),
            display_points=counts, source_model=payload["model"], source_transform=payload["transform"],
            source_inputs_unchanged=True, same_as_full_tree_fastanc=True, run_directory=result.run_directory))
        print("PASS: Actual Primates ASR, %s taxa, live counts %s, saved/read/exported; source unchanged" %
              (len(observations), counts), flush=True)
    window.close()
    window._dispose_result_window()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    assert not errors, errors


if __name__ == "__main__":
    main()
