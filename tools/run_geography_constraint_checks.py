"""Exercise the shared geography editors and real node-constrained engine runs."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workdir", required=True, type=Path)
    p.add_argument("--r-home", required=True, type=Path)
    p.add_argument("--scale", default="1")
    p.add_argument("--ui-only", action="store_true")
    args = p.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    os.environ.update(TEMP=str(work), TMP=str(work), RASP5_DATA_HOME=str(work),
                      QT_QPA_PLATFORM="windows", QT_SCALE_FACTOR=args.scale)

    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from PyQt5.QtCore import QEvent, Qt
    from PyQt5.QtWidgets import QApplication
    from domain.models.node_range_constraint import NodeRangeConstraint
    from domain.models.sbgb_config import SBGBConfig
    from domain.models.sdec_config import SDECConfig
    from gui.dialogs.dec_config_dialog import DECConfigDialog
    from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = boot.build_qt_application()
    sys.excepthook = sys.__excepthook__
    tree = Tree("((a:1,b:1):1,(c:1,d:1):1);", format=1)
    areas = list("ABCD")
    dec_ui = DECConfigDialog(area_names=areas, tree=tree, root_age="2")
    bgb_ui = SBGBConfigDialog(area_names=areas, tree=tree, root_age="2")
    assert dec_ui.max_areas_spin.value() == 2 and bgb_ui.max_areas_spin.value() == 4
    bgb_ui.time_editor.split_at(0.7)
    assert bgb_ui.validated_config().period_times[-1] > 2
    legacy_base = SBGBConfig.default_for_areas(areas)
    legacy_base.node_constraints = [NodeRangeConstraint("a", "b", "A")]
    legacy_base.period_matrix_drafts = {"distances": []}
    legacy = SBGBConfig.from_preset_json_text("{}", area_names=areas, base_config=legacy_base)
    assert not legacy.node_constraints and not legacy.period_matrix_drafts

    def capture(dialog, widget, name):
        dialog.setAttribute(Qt.WA_DontShowOnScreen)
        dialog.tabs.setCurrentWidget(widget)
        dialog.resize(920, 630)
        dialog.show()
        app.processEvents()
        assert dialog.grab().save(str(work / (name + ".png")))

    def matrices(*values):
        return [[[value] * len(areas) for _ in areas] for value in values]

    time = bgb_ui.time_editor
    time.load([0, 0.5, 1, 2], matrices(0.2, 0.3, 0.4))
    time.periods.setCurrentRow(1)
    assert float(time.matrix.item(0, 1).text()) == 0.3
    time.kind.setCurrentIndex(time.kind.findData("areas_adjacency"))
    assert float(time.matrix.item(0, 1).text()) == 1
    time.matrix.item(0, 1).setText("0")
    time.kind.setCurrentIndex(0)
    assert float(time.matrix.item(0, 1).text()) == 0.3
    time.merge_at(0, keep_older=True)
    assert time.times() == [0, 1, 2] and [m[0][1] for m in time.values()] == [0.3, 0.4]
    time.split_at(0.5)
    assert [m[0][1] for m in time.values()] == [0.3, 0.3, 0.4]
    config = bgb_ui._collect_config()
    restored = SBGBConfig.from_preset_json_text(config.to_preset_json_text(), area_names=areas)
    assert restored.period_matrix_drafts["areas_adjacency"][0][0][1] == "0"
    assert restored.engine_kwargs() == config.engine_kwargs()
    capture(bgb_ui, time, "bgb-time")

    time = dec_ui.time_editor
    time.load([0, 1, 2], matrices(0.25, 0.5), include=["", "1000"], exclude=["", "0001"])
    time.periods.setCurrentRow(1)
    time.split_at(1.5)
    assert time.rules() == (["", "1000", "1000"], ["", "0001", "0001"])
    assert [m[0][1] for m in time.values()] == [0.25, 0.5, 0.5]
    capture(dec_ui, dec_ui.constraint_pages, "lagrange-time")

    bgb_ui.include_list.setCurrentItem(bgb_ui.include_list.findItems("AB", Qt.MatchExactly)[0])
    bgb_ui._move_selected_to_exclude()
    bgb_ui.range_table.item(2, 3).setCheckState(Qt.Unchecked)
    assert set(bgb_ui._collect_config().exclude_ranges) >= {"AB", "CD", "ACD"}
    bgb_ui.range_table.item(2, 3).setCheckState(Qt.Checked)
    assert bgb_ui._collect_config().exclude_ranges == ["AB"]
    capture(bgb_ui, bgb_ui.range_table.parentWidget(), "bgb-ranges")

    for dialog in (dec_ui, bgb_ui):
        node = dialog.node_editor
        capture(dialog, node, type(dialog).__name__ + "-node-empty")
        assert node._graph.tree_widget is not None
        node._graph.node_clicked.emit({"tip_names": ["a", "b"], "is_leaf": False})
        node.area_checks["A"].setChecked(True)
        node.add_button.click()
        constraint, = node.constraints()
        assert asdict(constraint) == dict(taxon1="a", taxon2="b", range_name="A", mode="include",
                                          clade_tips=["a", "b"])
        capture(dialog, node, type(dialog).__name__ + "-node")
        bad_tree = Tree("((a:1,c:1):1,(b:1,d:1):1);", format=1)
        try:
            constraint.resolve(bad_tree)
        except ValueError as exc:
            assert "clade" in str(exc)
        else:
            raise AssertionError("A constraint moved to a different clade.")
        dialog.close()
        dialog.deleteLater()
    pipe_tree = Tree("(('a|b':1,c:1):1,d:2);", format=1, quoted_node_names=True)
    pipe_dialog = DECConfigDialog(area_names=areas, tree=pipe_tree)
    pipe_dialog.node_editor._pick({"tip_names": ["a|b", "c"]})
    pipe_dialog.node_editor.area_checks["A"].setChecked(True)
    pipe_dialog.node_editor.add_constraint()
    assert pipe_dialog.node_editor.constraints()[0].clade_tips == ["a|b", "c"]
    pipe_dialog.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    print("PASS: shared time editor, draft/preset round trip, range-rule overrides and tree selection", flush=True)
    if args.ui_only:
        return

    from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
    from application.services.biogeobears_model_test_service import BioGeoBEARSModelTestService
    from application.services.dec_analysis_service import DECAnalysisService
    from application.services.sbgb_analysis_service import SBGBAnalysisService
    from application.services.sdec_analysis_service import SDECAnalysisService
    bgb = BioGeoBEARSAnalysisService(
        rscript_path=args.r_home / "bin/x64/Rscript.exe",
        wrapper_script_path=root / "engines/biogeobears/bgb_runner.R",
        site_library_path=args.r_home / "site-library", work_root=work / "bgb")
    dec = DECAnalysisService(engine_path=root / "engines/lagrange-ng/lagrange-ng.exe",
                             work_root=work / "lagrange")
    matrix = SimpleNamespace(state_columns=["State"],
                             rows=[{"Name": t, "State": state} for t, state in zip("abcd", "ABAB")])
    all_stats = {}
    for name, service, config_type, field in (
        ("BGB", bgb, SBGBConfig, "node_constraints"), ("Lagrange", dec, SDECConfig, "mrca_constraints"),
    ):
        scores = {}
        for mode in ("plain", "include", "fixed"):
            config = config_type.default_for_areas(list("AB"))
            if name == "Lagrange":
                config.mode = "evaluate"
                config.use_fixed_rates = True
                config.dispersion = config.extinction = 1.0
            if mode != "plain":
                constraint = NodeRangeConstraint("a", "b", "A", mode, ["a", "b"])
                setattr(config, field, [constraint])
            config = config_type.from_preset_json_text(config.to_preset_json_text(), area_names=list("AB"))
            result = service.analyze(tree=tree.copy(), matrix=matrix, config=config, run_name=mode)
            if name == "BGB":
                raw = json.loads(Path(result.results_json_path).read_text(encoding="utf-8"))
                row = next(row for row in raw["node_results"] if row["clade_key"] == "a|b")
                weights = {key: 100 * prob for key, prob in row["top_probabilities"].items()}
                score = raw["optim_summary"]["optim_result"][0]["value"]
            else:
                node = result.node_results["a|b"]
                weights = dict(zip(node.pie_labels, node.pie_percents))
                if mode != "plain":
                    assert ("fossil %s" % mode) in Path(result.generated_config_path).read_text()
                score = None
            if mode != "plain":
                assert weights.get("B", 0) < 1e-8, (name, mode, weights)
            if mode == "plain":
                assert weights.get("B", 0) > 0, (name, weights)
            if mode == "include":
                assert weights.get("AB", 0) > 0, (name, weights)
            if mode == "fixed":
                assert abs(weights["A"] - 100) < 0.001 and weights.get("AB", 0) < 1e-8, (name, weights)
            scores[mode] = {"node_probabilities_pct": weights, "likelihood": score}
        if name == "BGB":
            assert scores["plain"]["likelihood"] > scores["include"]["likelihood"] > scores["fixed"]["likelihood"]
        all_stats[name] = scores
        print("PASS: %s applies both constraint modes to the selected node" % name, flush=True)
    stratified = SBGBConfig.default_for_areas(list("AB"))
    stratified.period_times = [0, 0.7, 2.1]
    stratified.period_matrices = [[[1, 1], [1, 1]], [[1, 0.5], [0.75, 1]]]
    stratified.node_constraints = [
        NodeRangeConstraint("a", "b", "A", "fixed", ["a", "b"]),
        NodeRangeConstraint("c", "d", "B", "include", ["c", "d"]),
    ]
    fit = bgb.analyze(tree=tree.copy(), matrix=matrix, config=stratified, run_name="stratified")
    raw = json.loads(Path(fit.results_json_path).read_text(encoding="utf-8"))
    probs = {r["clade_key"]: r["top_probabilities"] for r in raw["node_results"]}
    assert abs(probs["a|b"]["A"] - 1) < 1e-8 and probs["c|d"]["A"] < 1e-8, probs
    print("PASS: time-stratified BGB applies two node constraints to their own clades", flush=True)
    engines = (
        (SBGBAnalysisService(bgb, work_root=work / "sbgb"), SBGBConfig, "node_constraints"),
        (SDECAnalysisService(dec, work_root=work / "sdec"), SDECConfig, "mrca_constraints"),
    )
    reference = Tree("(((a:0.5,b:0.5):0.5,c:1):1,d:2);", format=1)
    alternate = Tree("(((a:0.4,c:0.4):0.6,b:1):1,d:2);", format=1)
    incompatible = Tree("((a:1,c:1):1,(b:1,d:1):1);", format=1)
    for engine, config_type, key in engines:
        config = config_type.default_for_areas(list("AB"))
        setattr(config, key, [NodeRangeConstraint("a", "c", "A", "fixed", ["a", "b", "c"])])
        result = engine.analyze(reference_tree=reference, matrix=matrix, tree_entries=[reference, alternate], config=config)
        node = result.node_results["a|b|c"]
        assert result.effective_tree_count == 2 and node.pie_labels == ["A"], (engine, node)
        try:
            engine.analyze(reference_tree=reference, matrix=matrix,
                           tree_entries=[reference, incompatible], config=config)
        except ValueError as exc:
            assert "tree 2" in str(exc) and "clade" in str(exc)
        else:
            raise AssertionError("Incompatible tree collection did not fail closed.")
    print("PASS: S-BGB and S-DEC constrain the same clade on two trees and reject a conflicting topology", flush=True)
    compare = SBGBConfig.default_for_areas(list("AB"))
    compare.test_j_models = False
    compare.node_constraints = [NodeRangeConstraint("a", "b", "A", "include", ["a", "b"])]
    compared = BioGeoBEARSModelTestService(bgb).analyze(tree=tree, matrix=matrix, config=compare)
    assert compared.effective_model_count == 3, compared
    paths = sorted((work / "bgb").glob("bgb_model_test_*/bgb_result.json"))
    assert len(paths) == 3
    for path in paths:
        raw = json.loads(path.read_text(encoding="utf-8"))
        row = next(row for row in raw["node_results"] if row["clade_key"] == "a|b")
        assert row["top_probabilities"].get("B", 0) < 1e-10
    print("PASS: each model in BGB comparison applies the same node evidence", flush=True)
    short_tree = Tree("((a:0,b:1):1,(c:1,d:1):1);", format=1)
    try:
        bgb.analyze(tree=short_tree, matrix=matrix, config=compare, run_name="short-branch")
    except RuntimeError as exc:
        assert "child branches" in str(exc), exc
    else:
        raise AssertionError("An unhandled short branch would silently ignore the requested evidence.")
    print("PASS: constrained BGB rejects short branches instead of dropping the evidence", flush=True)
    (work / "engine-results.json").write_text(json.dumps(all_stats, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
