"""Project declarations, time-only analysis preflight and effective history units."""
import argparse
import os
from pathlib import Path
import sys
from types import SimpleNamespace


def rejected(call, message):
    try:
        call()
    except ValueError as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError("Expected rejection: " + message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", type=Path, required=True)
    work = parser.parse_args().workdir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    os.environ["TMP"] = os.environ["TEMP"] = os.environ["RASP5_DATA_HOME"] = str(work)
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    app = boot.build_qt_application()
    from gui.main_window import MainWindow
    from ete3 import Tree
    from domain.models.rasp_project import ProjectObject, AnalysisRun
    from domain.services.tree_branch_scale import (check_regional_units, input_tree_units, validate_time_series)
    from application.services.dtt_analysis_service import DTTAnalysisService
    from application.services.sbgb_analysis_service import SBGBAnalysisService
    from application.services.sdec_analysis_service import SDECAnalysisService
    from application.services.sbiogeo_rs_analysis_service import SBiogeoRSAnalysisService

    host = MainWindow()
    project = host.project_service.create(work / "project", name="Branch units")
    path = work / "input.nwk"
    path.write_text("((A:1,B:1):1,C:2);", encoding="ascii")
    item = host.project_service.import_data_object(project, path, "tree")
    host._set_current_project(project, restore=False)
    ws = host.workspace
    ws.show_object(item.object_id)
    app.processEvents()
    for unit, mode in (("unknown", "phylogram"), ("non_time", "phylogram"), ("Ma", "chronogram")):
        i = ws.branch_units.findData(unit)
        ws.branch_units.setCurrentIndex(i)
        ws.branch_units.activated.emit(i)
        app.processEvents()
        reopened = host.project_service.open(project.root_path)
        assert reopened.object_by_id(item.object_id).metadata["branch_unit"] == unit
        ws.open_tree_window(item)
        view = ws._tree_windows[item.object_id]
        assert view.branch_mode_actions[mode].isChecked()
        assert view.branch_mode_actions["chronogram"].isEnabled() == (unit == "Ma")
        view.close()
    nexus = work / "members.nex"
    nexus.write_text("#NEXUS\nBEGIN TREES;\nTREE one = ((A:1,B:1):1,C:2);\nEND;\n", encoding="ascii")
    collection = host.project_service.import_data_object(project, nexus, "tree_set", metadata={"branch_unit": "Ma"})
    ws.open_tree_set_window(collection)
    browser = ws._tree_windows[collection.object_id]
    assert browser.worker.wait(5000)
    app.processEvents()
    assert browser.graph.renderer.adapter.branch_mode == "chronogram"
    browser.close()
    service = DTTAnalysisService(None)
    config = SimpleNamespace(dated_tree_confirmed=True, scope_taxa=[], partition=False)
    tree = Tree("(A:2,B:1);", format=1)
    tree._rasp_branch_unit = "non_time"
    rejected(lambda: service.validate_tree(tree, config), "time-calibrated")
    tree._rasp_branch_unit = "years"
    service.validate_tree(tree, config)
    missing = Tree("(A,B:2);", format=1)
    rejected(lambda: service.validate_tree(missing, config), "explicit")
    strat = SimpleNamespace(period_times=[0, 1, 3], validate=lambda: None)
    entries = [tree, missing]
    for cls in (SBGBAnalysisService, SDECAnalysisService, SBiogeoRSAnalysisService):
        obj = cls.__new__(cls)
        kwargs = {"run_directory":work} if cls is SBiogeoRSAnalysisService else {}
        rejected(lambda: obj.analyze(reference_tree=tree, matrix=True, tree_entries=entries, config=strat,
                                     **kwargs), "Tree 2")
    validate_time_series(SimpleNamespace(period_times=[0]), tree, entries, lambda e: e)
    selected = ProjectObject("sub", "tree", "selected", "", metadata={"source_tree_object_id": item.object_id})
    fit = ProjectObject("fit", "reconstruction_result", "fit", "", generated_by_run_id="run")
    project.objects.extend([selected, fit])
    run = AnalysisRun("run", "biogeo-rs", "completed", input_object_ids=["sub"])
    project.runs.append(run)
    item.metadata["branch_unit"] = "years"
    units = lambda: input_tree_units(project, fit, effective=True)
    assert units() == {"years"}
    rejected(lambda: check_regional_units(units(), 1), "conversion")
    check_regional_units(units(), 1.e-6)
    run.requested_config["root_age"] = "1"
    check_regional_units(units(), 1)
    item.metadata["branch_unit"] = "non_time"
    rejected(lambda: check_regional_units(units(), 1), "time-calibrated")
    print("PASS: project units persist; layout is not calibration; DTT, three stratified engines and history units checked.")


if __name__ == "__main__":
    main()
