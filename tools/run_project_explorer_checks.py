"""Verify project tree roles, icons and keyboard navigation in native Qt."""
import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--scale", default="1")
    parser.add_argument("--regional-project", type=Path, help="Optional 17-clade example manifest (read-only)")
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ.update(TEMP=str(work), TMP=str(work), RASP5_DATA_HOME=str(work),
                      QT_QPA_PLATFORM="windows", QT_SCALE_FACTOR=args.scale)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from PyQt5.QtCore import QEvent, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    from domain.models.rasp_project import AnalysisRun, ProjectObject, RASPProject
    from gui.icons import icon, status_icon
    from gui.widgets.analysis_result_summary import AnalysisResultSummary
    from gui.widgets.project_explorer import ProjectExplorerWidget

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    sys.excepthook = sys.__excepthook__
    explorer = ProjectExplorerWidget()
    explorer.setAttribute(Qt.WA_DontShowOnScreen)
    explorer.resize(365, 880)
    project = RASPProject("sample", "Psychotria", str(work), "", "")

    data = [
        ("tree", "Psychotria", {"tip_count": 19}, "Network", "tree"),
        ("tree_set", "Posterior trees", {"tree_count": 100}, "FileStack", "tree"),
        ("range_matrix", "Island ranges", {"row_count": 19}, "Table2", "matrix"),
        ("occurrence", "Field records", {"record_count": 128}, "MapPin", "spatial"),
        ("area_definition", "Hawaiian islands", {"area_count": 4}, "Map", "spatial"),
        ("trait_dataset", "Fruit traits", {"row_count": 19}, "TableProperties", "trait"),
    ]
    for kind, label, metadata, _, _ in data:
        project.objects.append(ProjectObject(kind, kind, label, "", metadata=metadata))

    results = [
        ("DEC", "reconstruction_result", "ChartPie", "accent", {}),
        ("Model Test", "model_comparison", "ChartColumn", "matrix", {}),
        ("phytools", "trait_result", "GitFork", "trait", {}),
        ("BayesTraits fit", "trait_result", "FileChartColumn", "trait",
         {"result_kind": "trait_model_statistics"}),
        ("phytools histories", "trait_history_set", "Workflow", "trait", {}),
        ("corHMM histories", "corhmm_history_set", "Workflow", "trait", {}),
        ("DTT", "dtt_result", "ChartLine", "trait", {}),
        ("BioGeoBEARS BSM", "bsm_event_set", "Route", "accent", {}),
        ("Source Attribution", "biogeo_rs_sources", "Signpost", "accent", {}),
        ("Regional Assembly", "regional_study_result", "MapPinned", "spatial", {}),
        ("Assign Areas", "spatial_assignment", "MapPinCheck", "spatial", {}),
    ]
    for label, kind, _, _, metadata in results:
        project.runs.append(AnalysisRun(label, label, "completed", output_object_ids=[label],
                                        display_name=label))
        project.objects.append(ProjectObject(label, kind, label, "", generated_by_run_id=label,
                                             metadata=metadata))
    project.runs.append(AnalysisRun("pending", "corHMM histories", "failed",
                                    display_name="corHMM histories (failed)"))
    project.objects.append(ProjectObject("figure", "tree_figure", "Range figure", "",
                                         metadata={"source_result_object_id": "DEC"}))

    explorer.set_project(project)
    explorer.show()
    tree = explorer.tree
    app.processEvents()
    assert not tree.alternatingRowColors()
    summary = AnalysisResultSummary()
    assert summary.table.alternatingRowColors()

    def rendered(symbol):
        return symbol.pixmap(17, 17).toImage()

    rows = {row.data(0, Qt.UserRole + 1): row for row in explorer._walk_items()
            if row.data(0, Qt.UserRole + 1)}
    expected = [(identity, name, tone) for identity, _, _, name, tone in data]
    expected += [(identity, name, tone) for identity, _, name, tone, _ in results]
    for identity, name, tone in expected:
        row = rows[identity]
        assert rendered(row.icon(0)) == rendered(icon(name, tone)), identity
        assert row.background(0).style() == Qt.NoBrush
        assert row.flags() & Qt.ItemIsSelectable
    assert rendered(rows["pending"].icon(0)) == rendered(icon("Workflow", "trait"))
    assert rows["pending"].text(1) == "Failed"
    assert rendered(rows["pending"].icon(1)) == rendered(status_icon("failed"))
    assert rendered(rows["DEC"].icon(1)) == rendered(status_icon("completed"))
    assert rows["figure"].parent() is rows["DEC"]
    assert rendered(rows["figure"].icon(0)) == rendered(icon("FileImage"))

    for index in range(tree.topLevelItemCount()):
        root = tree.topLevelItem(index)
        assert root.background(0).style() == Qt.SolidPattern
        assert root.isFirstColumnSpanned() and not root.flags() & Qt.ItemIsSelectable
        for i in range(root.childCount()):
            folder = root.child(i)
            assert folder.background(0).style() == Qt.NoBrush
            assert folder.isFirstColumnSpanned() and not folder.flags() & Qt.ItemIsSelectable
            assert rendered(folder.icon(0)) == rendered(icon("FolderClosed"))
    assert tree.visualItemRect(rows["tree"]).x() > tree.visualItemRect(rows["tree"].parent()).x()

    explorer.select_object("tree")
    tree.setFocus()
    QTest.keyClick(tree, Qt.Key_Down)
    assert tree.currentItem() is rows["tree_set"].parent()
    QTest.keyClick(tree, Qt.Key_Down)
    assert tree.currentItem() is rows["tree_set"]
    assert explorer.grab().save(str(work / "data.png"))

    tree.topLevelItem(0).setExpanded(False)
    for i in range(tree.topLevelItem(1).childCount()):
        tree.topLevelItem(1).child(i).setExpanded(True)
    explorer.select_run("BioGeoBEARS BSM")
    tree.verticalScrollBar().setValue(0)
    app.processEvents()
    assert explorer.grab().save(str(work / "analyses.png"))
    explorer.refresh()
    assert explorer._selected_identity() == ("run", "BioGeoBEARS BSM")
    assert not tree.topLevelItem(0).isExpanded()

    # These legacy or secondary results remain in their saved groups.
    for label, kind, symbol, tone in (
        ("biogeo-rs Stochastic Histories", "biogeo_rs_bsm", "Route", "accent"),
        ("Link saved analyses", "analysis_link", "Link2", "muted"),
        ("State Coexistence", "weave_state_state_result", "Layers2", "accent"),
    ):
        project.runs.append(AnalysisRun(label, label, "completed", output_object_ids=[label],
                                        display_name=label))
        project.objects.append(ProjectObject(label, kind, label, "", generated_by_run_id=label))
        explorer.refresh()
        explorer.select_run(label)
        assert rendered(tree.currentItem().icon(0)) == rendered(icon(symbol, tone)), label
    stochastic = project.run_by_id("biogeo-rs Stochastic Histories")
    stochastic.output_object_ids.clear()
    for status in ("running", "failed"):
        stochastic.status = status
        explorer.refresh()
        explorer.select_run(stochastic.run_id)
        row = tree.currentItem()
        assert row.parent().text(0).startswith("Biogeographic Histories")
        assert rendered(row.icon(0)) == rendered(icon("Route", "accent"))

    check_history_links(explorer, project)
    if args.regional_project:
        check_regional_example(explorer, args.regional_project, work, app)

    explorer.close()
    explorer.deleteLater()
    summary.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    print("PASS: folder hierarchy, data and result icons, separate status, keyboard selection and refresh")


def check_history_links(explorer, project):
    from PyQt5.QtCore import Qt
    from domain.models.rasp_project import AnalysisRun, ProjectObject

    # Same tree/model/minute, deliberately interleaved with sources from two different runs.
    project.run_by_id("DEC").input_object_ids = ["tree"]
    project.run_by_id("Model Test").input_object_ids = ["tree"]
    for key in ("first", "second"):
        project.runs.append(AnalysisRun(key, "biogeo-rs BSM", "completed", ["DEC"], [key],
                                        started_at="2026-11-10T10:01:00"))
        project.objects.append(ProjectObject(key, "biogeo_rs_bsm", key, "", generated_by_run_id=key,
                                             metadata={"source_model": "DEC", "completed_samples": 100}))
    for key, inputs, ref, status, date in [
            ("early", ["first"], "", "completed", "11"), ("indirect", [], "second", "completed", "12"),
            ("conflict", ["first"], "second", "completed", "13"),
            ("new", ["first"], "", "running", "14")]:
        project.runs.append(AnalysisRun(key, "biogeo-rs Sources", status, inputs,
                                        [key] if ref else [], started_at="2026-11-" + date,
                                        requested_config={"allocation_mode": "sample", "source_seed": 0}))
        if ref:
            project.objects.append(ProjectObject(key, "biogeo_rs_sources", key, "", generated_by_run_id=key,
                                                 metadata={"source_bsm_object_id": ref}))
    project.objects.append(ProjectObject("map", "bsm_network_layout", "Map", "",
                                         metadata={"source_bsm_object_id": "indirect"}))
    project.run_by_id("second").input_object_ids = ["Model Test"]
    project.runs.append(AnalysisRun("disputed", "biogeo-rs Sources", "failed",
                                    requested_config={"source_bsm_object_id": "first"},
                                    effective_parameters={"source_bsm_object_id": "second"}))
    explorer.refresh()
    rows = {row.data(0, Qt.UserRole + 1): row for row in explorer._walk_items()}
    first, second = rows["first"], rows["second"]
    folder = first.parent()
    assert first.text(0).startswith("Psychotria") and "DEC" in first.text(0) and "100" in first.text(0)
    assert first.text(0).endswith("#1") and second.text(0).endswith("#2")
    assert first.child(0) is rows["new"] and first.child(1) is rows["early"]
    assert rows["indirect"].parent() is second and rows["map"].parent() is rows["indirect"]
    assert rows["conflict"].parent() is folder and "unlinked" in rows["conflict"].text(0)
    assert rows["disputed"].parent() is folder and "unlinked" in rows["disputed"].text(0)
    assert folder.indexOfChild(first) < folder.indexOfChild(rows["conflict"]) < folder.indexOfChild(second)
    assert rows["new"].text(1) == "Running" and "seed 0" in rows["new"].text(0)
    assert first.isExpanded() and first.text(1) == "" and first.data(1, Qt.AccessibleTextRole) == "Completed"
    assert rows["BioGeoBEARS BSM"].text(0) == "BioGeoBEARS BSM"
    print("PASS: interleaved histories, duplicate labels, source modes, unlinked runs and nested layouts")


def check_regional_example(explorer, manifest, work, app):
    import json
    from PyQt5.QtCore import Qt
    from domain.models.rasp_project import RASPProject

    project = RASPProject.from_dict(json.loads(manifest.read_text(encoding="utf-8-sig")), str(manifest.parent))
    explorer.set_project(project)
    observed = []
    explorer.run_selected.connect(observed.append)
    sources = [obj for obj in project.objects if obj.object_type == "biogeo_rs_sources"]
    assert len(sources) == 17
    parents = set()
    for source in sources:
        bsm = project.object_by_id(source.metadata["source_bsm_object_id"])
        explorer.select_object(source.object_id)
        row = explorer.tree.currentItem()
        parent = row.parent()
        assert row.text(0) == "Route probabilities" and row.data(0, Qt.UserRole + 1) == source.generated_by_run_id
        assert parent.data(0, Qt.UserRole + 1) == bsm.generated_by_run_id and parent.isExpanded()
        assert parent.text(0).startswith(source.name.split(" | ")[0] + " ")
        assert explorer.result_for_run(observed[-1]).object_id == source.object_id
        explorer.select_run(bsm.generated_by_run_id)
        assert explorer.result_for_run(observed[-1]).object_id == bsm.object_id
        parents.add(bsm.generated_by_run_id)
        parent.setExpanded(False)
    assert len(parents) == parent.parent().childCount() == 17
    explorer.tree.topLevelItem(0).setExpanded(False)
    folder = parent.parent()
    for i in range(2):
        folder.child(i).setExpanded(True)
    selected = folder.child(0).child(0)
    explorer.select_run(selected.data(0, Qt.UserRole + 1))
    explorer.refresh()
    assert explorer._selected_identity() == ("run", observed[-1])
    assert explorer.tree.currentItem().parent().isExpanded()
    app.processEvents()
    assert explorer.grab().save(str(work / "regional-histories.png"))
    print("PASS: 17 real BSM/source pairs, both result selections, refresh and rendered navigator")


if __name__ == "__main__":
    main()
