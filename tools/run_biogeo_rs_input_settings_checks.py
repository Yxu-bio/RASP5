"""Real-engine root scaling/range constraint checks; generated files stay on D:."""
import csv
import io
import json
import math
import os
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infrastructure/tree/backend/ete3_vendor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ete3 import Tree
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QTabWidget
from PyQt5.QtGui import QFontDatabase
from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.biogeo_rs_posterior_service import BiogeoRSPosteriorService
from application.services.sbiogeo_rs_analysis_service import SBiogeoRSAnalysisService
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from domain.models.biogeo_rs_config import BiogeoRSConfig
from domain.models.tree_collection import TreeCollectionEntry
from gui.dialogs.biogeo_rs_config_dialog import BiogeoRSConfigDialog
from infrastructure.biogeo_rs.cli import read_key_values
from infrastructure.biogeo_rs.input_settings import (
    RANGE_FORMAT, stage_tree, _read_allowed, validate_range_constraints,
    parse_engine_tree, write_engine_tree,
)
from infrastructure.biogeo_rs.visual_strata import FORMAT, write_visual_strata
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from gui.presentation import apply_interface_style, interface_font


def native_geometry(artifact):
    directory = Path(artifact) / "posteriors"
    with (directory / "edges.tsv").open() as stream:
        edges = {r["child_id"]: (float(r["length"]), r["is_direct_ancestor_hook"])
                 for r in csv.DictReader(stream, delimiter="\t")}
    with (directory / "nodes.tsv").open() as stream:
        nodes = {r["node_id"]: (r["label"], r["fossil_status"], r["is_direct_ancestor"])
                 for r in csv.DictReader(stream, delimiter="\t")}
    return edges, nodes


def fixed_dec(config, factor):
    fixed = deepcopy(config)
    assert fixed.selected_model == "DEC"
    source = io.StringIO(fixed.parameter_tables["DEC"])
    output = io.StringIO()
    output.write(source.readline())
    reader = csv.DictReader(source, delimiter="\t")
    writer = csv.DictWriter(output, fieldnames=reader.fieldnames, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in reader:
        if row["name"] in ("d", "e"):
            row.update(mode="fixed", value=str({"d": .04, "e": .02}[row["name"]] / factor))
        writer.writerow(row)
    fixed.parameter_tables["DEC"] = output.getvalue()
    return fixed


def reject(action, fragment):
    try:
        action()
    except (ValueError, RuntimeError) as exc:
        assert fragment.lower() in str(exc).lower(), str(exc)
    else:
        raise AssertionError("Expected rejection: " + fragment)


def main():
    out = Path("D:/RASP5_Rust_Settings_20260930") / datetime.now().strftime("%H%M%S_%f")
    out.mkdir(parents=True)
    print("OUTPUT", out, flush=True)
    source = out / "\u6811 with spaces.nwk"
    text = "(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);"
    source.write_text(text, encoding="utf-8")
    matrix_path = out / "ranges.csv"
    matrix_path.write_text("Name,A,B,C\na,1,0,0\nb,1,0,0\nc,0,1,0\nd,0,0,1\n"
                           "e,0,1,0\nf,0,0,1\ng,1,0,0\nh,0,1,0\n")
    matrix = CsvMatrixReader().read(str(matrix_path))
    tree = Tree(text, format=1)
    service = BiogeoRSModelService()
    single = BiogeoRSSingleModelService()
    base = service.default_config(3)
    base.root_age = "10"
    base.optimization_max_iterations = 1000
    base.range_constraints = {"format": RANGE_FORMAT, "areas": ["A", "B", "C"],
                              "mode": "exclude", "ranges": [["A", "B", "C"]]}
    assert BiogeoRSConfig.from_preset_dict(base.to_preset_dict()).to_preset_dict() == base.to_preset_dict()
    for bad_age in ("nan", "inf", "-1", "0", "bad"):
        bad = deepcopy(base)
        bad.root_age = bad_age
        reject(bad.validate, "" if bad_age == "bad" else "root age")
    reject(lambda: validate_range_constraints(dict(base.range_constraints, ranges=[["F"]]), 3), "known")
    reject(lambda: validate_range_constraints(dict(base.range_constraints, ranges=[["A"], ["A"]]), 3), "duplicate")
    reject(lambda: validate_range_constraints(dict(base.range_constraints, ranges=[[]]), 3), "null")
    reject(lambda: validate_range_constraints(base.range_constraints, 2), "maximum")
    missing = out / "missing.nwk"
    missing.write_text("((a,b:0):1,(c:1,d:1):1);")
    bad_inputs = out / "missing-inputs"
    bad_inputs.mkdir()
    reject(lambda: stage_tree(missing, bad_inputs, base), "missing")
    filled = deepcopy(base)
    filled.min_branch_length = .2
    filled.missing_branch_length_fill = ".5"
    fill_inputs = out / "filled-inputs"
    fill_inputs.mkdir()
    filled_path, threshold = stage_tree(missing, fill_inputs, filled)
    filled_tree = Tree(filled_path.read_text(), format=1, quoted_node_names=True)
    assert math.isclose(filled_tree.get_farthest_leaf()[1], 10)
    assert (filled_tree & "b").dist == 0 and threshold == 1
    preparation = json.loads((fill_inputs / "tree-preparation.json").read_text())
    assert preparation["filled_branches"] == 1 and preparation["engine_min_branch_length"] == threshold
    reject(lambda: write_engine_tree(parse_engine_tree("(a:1,b:1):2;"), preserve_missing=True), "root branch")
    for length, age, valid in [(.20000000000000004, .05, True), (.19999999999999998, .005, False)]:
        near = out / ("near-threshold-%s.nwk" % valid)
        near.write_text("(left:%r,right:1);" % length)
        directory = out / near.stem
        directory.mkdir()
        settings = deepcopy(filled)
        settings.root_age = str(age)
        if valid:
            staged, effective = stage_tree(near, directory, settings)
            assert (parse_engine_tree(staged.read_text()) & "left").dist == effective
        else:
            reject(lambda: stage_tree(near, directory, settings), "classification")

    app = QApplication.instance() or QApplication([])
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    app.setFont(interface_font())
    apply_interface_style(app)
    editor = BiogeoRSConfigDialog(service, 3, config=base, area_names=["A", "B", "C"])
    editor.show()
    app.processEvents()
    editor.grab().save(str(out / "root-settings.png"))
    editor.findChild(QTabWidget).setCurrentIndex(3)
    app.processEvents()
    editor.grab().save(str(out / "range-settings.png"))
    assert editor._collect_config().range_constraints == base.range_constraints
    editor.ranges_editor.add_range(["A", "B"])
    assert len(editor.ranges_editor.constraints(3)["ranges"]) == 2
    editor.ranges_editor._remove_selected()
    assert len(editor.ranges_editor.constraints(3)["ranges"]) == 1
    editor.resize(720, 500)
    app.processEvents()
    editor.grab().save(str(out / "range-settings-small.png"))
    editor.close()
    print("PASS configuration, branch handling and GUI controls", flush=True)

    for include in (False, True):
        config = deepcopy(base)
        config.include_null_range = include
        directory = out / ("six_" + str(include))
        result = service.analyze(tree=tree, matrix=matrix, source_tree_path=source,
                                 config=config, run_directory=directory)
        request = directory / "biogeo-rs/workflow.tsv"
        assert source.read_text() == text
        allowed_path = directory / "biogeo-rs/inputs/range-constraints/rasp-range-constraints-0000.tsv"
        states = _read_allowed(allowed_path, ["A", "B", "C"])
        assert (frozenset() in states) == include and frozenset(["A", "B", "C"]) not in states
        direct = out / ("direct_" + str(include))
        service.cli.run(["model-workflow", "--request", str(request), "--output-dir", str(direct)])
        artifacts = list((directory / "biogeo-rs/workflow-result").rglob("metadata.tsv"))
        fits = [p.parent for p in artifacts if
                read_key_values(p.read_text(encoding="utf-8-sig")).get("format") == "biogeo-analysis-result-v3"]
        assert len(fits) == 6
        for fitted in fits:
            relative = fitted.relative_to(directory / "biogeo-rs/workflow-result")
            a = read_key_values((fitted / "metadata.tsv").read_text())
            b = read_key_values((direct / relative / "metadata.tsv").read_text())
            assert a["lnL"] == b["lnL"] and a["optimization_converged"] == b["optimization_converged"]
        converged = next(p for p in fits if
                         read_key_values((p / "metadata.tsv").read_text())["optimization_converged"] == "true")
        posterior = BiogeoRSPosteriorService().analyze(
            comparison_directory=directory, fitted_result=converged,
            model_name="DEC", run_directory=out / ("posterior_" + str(include)))
        assert math.isclose(posterior.reference_tree.get_farthest_leaf()[1], 10)
        assert all("ABC" not in n.state_supports or n.state_supports["ABC"] < 1e-8
                   for n in posterior.node_results.values())
        print("PASS six models, direct CLI equality and posterior replay; null =", include, flush=True)

    config = deepcopy(base)
    config.visual_strata = {"format": FORMAT, "areas": ["A", "B", "C"],
                            "periods": [{"oldest_age": 5, "matrix": [[1]*3 for _ in range(3)]},
                                        {"oldest_age": 10, "matrix": [[1]*3 for _ in range(3)]}]}
    result = single.analyze(tree=tree, matrix=matrix, source_tree_path=source,
                            config=config, run_directory=out / "single")
    assert math.isclose(result.reference_tree.get_farthest_leaf()[1], 10)
    saved = BiogeographicResultSnapshotService().write(result, out / "single/result.json", out)
    restored = BiogeographicResultSnapshotService().read(saved, reference_tree=tree, project_root=out)
    assert restored.requested_config["root_age"] == "10"
    assert restored.requested_config["range_constraints"] == config.range_constraints
    assert math.isclose(restored.reference_tree.get_farthest_leaf()[1], 10)
    from infrastructure.biogeo_rs.posteriors import fitted_display_tree
    source_copy = tree.copy()
    for node in source_copy.traverse():
        node.swap_children()
    marked = (source_copy & "a").up
    marked.name, marked._rasp_input_support = "named clade", 98.0
    marked.add_feature("S", "Hawaii")
    display, changed = fitted_display_tree(source_copy, restored.model_statistics)
    assert changed and display.get_leaf_names() == source_copy.get_leaf_names()
    assert math.isclose(display.get_farthest_leaf()[1], 10)
    assert (display & "a").up.name == marked.name and (display & "a").up._rasp_input_support == 98.0
    assert (display & "a").up.S == "Hawaii"
    assert source_copy.get_farthest_leaf()[1] == 3
    bad_hash = deepcopy(restored.model_statistics)
    bad_hash["artifact_sha256"]["posteriors/edges.tsv"] = "0" * 64
    reject(lambda: fitted_display_tree(source_copy, bad_hash), "changed")
    fix_branches = deepcopy(base)
    fix_branches.root_age = ""
    fix_branches.missing_branch_length_fill = ".75"
    fix_branches.min_branch_length = .2
    uneven = out / "uneven.nwk"
    uneven.write_text(text.replace("a:1,b:1", "a,b:0").replace("c:1,d:1", "c:0.05,d:1"))
    parsed = parse_engine_tree(uneven.read_text())
    floored = single.analyze(tree=parsed, matrix=matrix, source_tree_path=uneven,
                             config=fix_branches, run_directory=out / "floor-no-scaling")
    display, changed = fitted_display_tree(parsed, floored.model_statistics)
    assert changed and (display & "a").dist == .75 and (display & "b").dist == 0
    with (Path(floored.model_statistics["artifact_path"]) / "posteriors/edges.tsv").open() as stream:
        native_lengths = {row["child_id"]: float(row["length"]) for row in csv.DictReader(stream, delimiter="\t")}
    with (Path(floored.model_statistics["artifact_path"]) / "posteriors/nodes.tsv").open() as stream:
        c_id = next(row["node_id"] for row in csv.DictReader(stream, delimiter="\t") if row["label"] == "c")
    assert (display & "c").dist == native_lengths[c_id]
    assert (parsed & "b").dist == 0
    print("PASS native edge lengths with rescaling, missing lengths, a short edge and a zero-length ancestor hook",
          flush=True)
    old_edges, old_nodes = native_geometry(floored.model_statistics["artifact_path"])
    for target, factor in [("3", 1), ("6", 2), ("1.5", .5)]:
        scaled = deepcopy(fix_branches)
        scaled.root_age = target
        same = single.analyze(tree=parsed, matrix=matrix, source_tree_path=uneven,
                              config=scaled, run_directory=out / ("threshold-age-" + target))
        artifact = Path(same.model_statistics["artifact_path"])
        edges, nodes = native_geometry(artifact)
        assert nodes == old_nodes and edges.keys() == old_edges.keys()
        assert edges == {key: (length * factor, hook) for key, (length, hook) in old_edges.items()}
        assert float(read_key_values((artifact / "metadata.tsv").read_text())["min_branch_length"]) == .2 * factor
        if factor == 1:
            assert same.effective_parameters["lnL"] == floored.effective_parameters["lnL"]
            for name in ("nodes.tsv", "edges.tsv", "node_posteriors.tsv", "split_posteriors.tsv"):
                assert (artifact / "posteriors" / name).read_bytes() == (
                    Path(floored.model_statistics["artifact_path"]) / "posteriors" / name).read_bytes()
    print("PASS native identity-scale likelihood and posterior bytes; direct-ancestor hooks at half and double scale",
          flush=True)
    evaluations = []
    for target, factor in [("", 1), ("6", 2)]:
        fixed = fixed_dec(fix_branches, factor)
        fixed.root_age = target
        evaluation = single.analyze(tree=parsed, matrix=matrix, source_tree_path=uneven, config=fixed,
                                    evaluate_only=True, run_directory=out / ("fixed-units-" + str(factor)))
        assert evaluation.effective_parameters["engine_short_branch_threshold"] == .2 * factor
        evaluations.append(evaluation)
    ln_diff = abs(evaluations[0].effective_parameters["lnL"] - evaluations[1].effective_parameters["lnL"])
    probabilities = []
    for evaluation in evaluations:
        with (Path(evaluation.model_statistics["artifact_path"]) / "posteriors/node_posteriors.tsv").open() as stream:
            probabilities.append({(r["node_id"], r["state_index"]): float(r["probability"])
                                  for r in csv.DictReader(stream, delimiter="\t")})
    assert probabilities[0].keys() == probabilities[1].keys() and probabilities[0]
    probability_diff = max(abs(v - probabilities[1][k]) for k, v in probabilities[0].items())
    assert ln_diff < 1e-7 and probability_diff < 1e-7, (ln_diff, probability_diff)
    print("PASS fixed DEC unit conversion; differences in lnL and node probabilities:", ln_diff, probability_diff,
          flush=True)
    boundary = out / "native-threshold-equality.nwk"
    boundary.write_text(uneven.read_text().replace("c:0.05", "c:0.2"))
    exactly = single.analyze(tree=parse_engine_tree(boundary.read_text()), matrix=matrix, source_tree_path=boundary,
                             config=fixed_dec(fix_branches, 1), evaluate_only=True, run_directory=out / "boundary")
    boundary_edges, boundary_nodes = native_geometry(exactly.model_statistics["artifact_path"])
    tip_c = next(k for k, values in boundary_nodes.items() if values[0] == "c")
    assert boundary_edges[tip_c] == (.2, "false"), boundary_edges[tip_c]
    comparison = service.analyze(tree=parsed, matrix=matrix, source_tree_path=uneven,
                                 config=scaled, run_directory=out / "threshold-comparison")
    for row in comparison.rows:
        assert float(read_key_values((Path(row.artifact_path) / "metadata.tsv").read_text())["min_branch_length"]) == .1
    candidate = next(row for row in comparison.rows if row.success and row.converged)
    posterior = BiogeoRSPosteriorService().analyze(comparison_directory=out / "threshold-comparison",
        fitted_result=candidate.artifact_path, model_name=candidate.model_name, run_directory=out / "threshold-replay")
    assert native_geometry(posterior.model_statistics["artifact_path"]) == (edges, old_nodes)
    print("PASS six-model threshold and selected model posterior replay", flush=True)
    sampled = [TreeCollectionEntry("missing", "", "", parsed, True),
               TreeCollectionEntry("full", "", "", parse_engine_tree(text.replace(":1", ":2")), True)]
    group = SBiogeoRSAnalysisService().analyze(reference_tree=parsed, matrix=matrix, tree_entries=sampled,
                                               config=scaled, run_directory=out / "threshold-series")
    assert group.effective_tree_count == 2, group.tree_failure_reasons
    assert math.isclose((group.reference_tree & "a").dist, .375)
    artifacts = {Path(p).parents[1].name: Path(p) for p in group.per_tree_engine_result_paths}
    assert set(artifacts) == {"tree_000001", "tree_000002"}
    assert native_geometry(artifacts["tree_000001"]) == (edges, old_nodes)
    assert set(native_geometry(artifacts["tree_000002"])[0].values()) == {(.5, "false")}
    for key, factor in [("tree_000001", .5), ("tree_000002", .25)]:
        artifact = artifacts[key]
        record = json.loads((artifact.parent / "inputs/tree-preparation.json").read_text())
        assert record["scale_factor"] == factor and record["input_min_branch_length"] == .2
        assert float(read_key_values((artifact / "metadata.tsv").read_text())["min_branch_length"]) == .2 * factor
    print("PASS independently scaled tree-set thresholds, omitted and measured lengths", flush=True)
    snapshots = BiogeographicResultSnapshotService()
    for index, current in enumerate((same, group)):
        path = snapshots.write(current, out / ("scaled-%s.json" % index), out)
        assert not any("Legacy root scaling" in w for w in snapshots.read(path, parsed, out).parse_warnings)
        legacy = json.loads(path.read_text(encoding="utf-8"))
        del legacy["model_statistics"]["tree_preparation_format"]
        legacy_path = out / ("legacy-scaled-%s.json" % index)
        legacy_path.write_text(json.dumps(legacy), encoding="utf-8")
        before = legacy_path.read_bytes()
        reopened = snapshots.read(legacy_path, parsed, out)
        assert any("Legacy root scaling" in w for w in reopened.parse_warnings)
        assert legacy_path.read_bytes() == before
        for field, value in [("min_branch_length", 0), ("root_age", "")]:
            unaffected = deepcopy(legacy)
            unaffected["requested_config"][field] = value
            legacy_path.write_text(json.dumps(unaffected), encoding="utf-8")
            assert not any("Legacy root scaling" in w for w in snapshots.read(legacy_path, parsed, out).parse_warnings)
    from gui.main_window import MainWindow
    from visualization.renderers.biogeobears_result_renderer import BioGeoBEARSResultRenderer
    window = MainWindow()
    window.current_tree = parsed
    parsed._rasp_branch_unit = "Ma"
    (parsed & "a").up._rasp_input_support = 97
    ctx = {"result": snapshots.read(out / "scaled-1.json", parsed, out), "renderer_cls": BioGeoBEARSResultRenderer}
    for legacy, height, geometry in [(False, 1.5, "scaled_reference"), (True, 3, "input")]:
        _, renderer = window._build_active_renderer({}, {}, ctx, legacy_geometry=legacy)
        assert renderer.branch_geometry == geometry
        assert math.isclose(renderer._tree.get_farthest_leaf()[1], height)
        # The old input has an omitted length: it cannot supply a measured axis.
        assert math.isclose(renderer.adapter.branch_length_span, 0 if legacy else height)
        assert renderer._tree._rasp_branch_unit == ("Ma" if legacy else "unknown")
        assert (renderer._tree & "a").up._rasp_input_support == 97
    assert parsed.get_farthest_leaf()[1] == 3
    window.close()
    print("PASS reopened tree-set viewer uses scaled reference lengths and preserves legacy figure geometry", flush=True)
    reject(lambda: BiogeographicResultSnapshotService().read(
        saved, reference_tree=Tree("(wrong:1,taxa:1);", format=1), project_root=out), "topology")
    reordered = tree.copy()
    for node in reordered.traverse():
        node.swap_children()
        node.dist *= 2
    assert BiogeographicResultSnapshotService().read(saved, reordered, out).reference_node_ids == restored.reference_node_ids
    rerooted = tree.copy()
    rerooted.set_outgroup(rerooted & "a")
    reject(lambda: BiogeographicResultSnapshotService().read(saved, rerooted, out), "topology")
    unresolved = tree.copy()
    (unresolved & "a").up.delete()
    reject(lambda: BiogeographicResultSnapshotService().read(saved, unresolved, out), "topology")
    from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
    (out / "bsm").mkdir()
    bsm = BiogeoRSBSMService().analyze(
        fitted_result=str(out / "single/biogeo-rs-single/result"), samples=8, seed=7,
        threads="auto", run_directory=out / "bsm")
    assert bsm["completed_samples"] == 8
    print("PASS single-model visual strata and snapshot reopen", flush=True)

    entries = [TreeCollectionEntry("first", "", "", tree, True),
               TreeCollectionEntry("second", text.replace(":1", ":2"), text.replace(":1", ":2"),
                                   Tree(text.replace(":1", ":2"), format=1), True)]
    series = SBiogeoRSAnalysisService().analyze(
        reference_tree=tree, matrix=matrix, tree_entries=entries,
        config=config, run_directory=out / "series")
    assert series.effective_tree_count == 2, series.tree_failure_reasons
    assert math.isclose(series.reference_tree.get_farthest_leaf()[1], 10)
    for preparation in (out / "series").rglob("tree-preparation.json"):
        assert json.loads(preparation.read_text())["requested_root_age"] == 10
    print("PASS tree-set independent scaling and range restrictions", flush=True)

    ext = write_visual_strata(config.visual_strata, ["A", "B", "C"], out / "external")
    # Intersect a user-supplied existing state list, preserving the original dependencies.
    statefile = ext.parent / "allowed.tsv"
    statefile.write_text("# format\tbiogeo-allowed-ranges-v1\nrange\tA\tB\tC\n"
                         "A\t1\t0\t0\nB\t0\t1\t0\nC\t0\t0\t1\nA+B\t1\t1\t0\n")
    lines = ext.read_text().splitlines()
    ext.write_text(lines[0] + "\tallowed_ranges\n" +
                   "\n".join(line + "\tallowed.tsv" for line in lines[1:]) + "\n")
    original = ext.read_bytes()
    external = deepcopy(base)
    external.modifier_paths["dispersal_strata"] = str(ext)
    staged = out / "external-run"
    staged.mkdir()
    req, _ = single._prepare_request(tree, matrix, source, external, staged)
    plan, _ = service.cli.run(["analysis-plan", "--request", str(req)])
    assert read_key_values(plan)["status"] == "valid" and ext.read_bytes() == original
    staged_states = _read_allowed(staged / "inputs/dispersal_strata/rasp-range-constraints-0000.tsv",
                                  ["A", "B", "C"])
    assert len(staged_states) == 4
    allowed = deepcopy(base)
    allowed.range_constraints = dict(base.range_constraints, mode="allow",
                                     ranges=[["A"], ["B"], ["C"], ["A", "B"]])
    allow_root = out / "allow"
    allow_root.mkdir()
    req, _ = single._prepare_request(tree, matrix, source, allowed, allow_root)
    plan, _ = service.cli.run(["analysis-plan", "--request", str(req)])
    assert read_key_values(plan)["status"] == "valid"
    conflict = deepcopy(base)
    conflict.range_constraints["ranges"] = [["A"]]
    conflict_root = out / "tip-conflict"
    conflict_root.mkdir()
    reject(lambda: single._prepare_request(tree, matrix, source, conflict, conflict_root), "taxon a")
    print("PASS external intersection, allow-list and observed-tip rejection", flush=True)
    quoted_source = out / "apostrophe.nwk"
    quoted_text = text.replace("a:", "'O''Brien':")
    quoted_source.write_text(quoted_text)
    quoted_tree = parse_engine_tree(quoted_text)
    assert "O'Brien" in parse_engine_tree(write_engine_tree(quoted_tree)).get_leaf_names()
    quoted_matrix_path = out / "apostrophe.csv"
    quoted_matrix_path.write_text(matrix_path.read_text().replace("\na,", "\nO'Brien,"))
    quoted_result = single.analyze(
        tree=quoted_tree, matrix=CsvMatrixReader().read(str(quoted_matrix_path)),
        source_tree_path=quoted_source, config=base, run_directory=out / "quoted-run")
    quoted_snapshot = BiogeographicResultSnapshotService().write(
        quoted_result, out / "quoted-run/snapshot.json", out)
    quoted_restored = BiogeographicResultSnapshotService().read(
        quoted_snapshot, reference_tree=quoted_tree, project_root=out)
    assert "O'Brien" in quoted_restored.reference_tree.get_leaf_names()
    assert math.isclose(quoted_restored.reference_tree.get_farthest_leaf()[1], 10)
    special = parse_engine_tree("""("O'Brien":1,'tip[1]':1)'root''label';""")
    assert parse_engine_tree(write_engine_tree(special)).name == "root'label"
    assert "tip[1]" in parse_engine_tree(write_engine_tree(special)).get_leaf_names()
    print("PASS apostrophe labels: scaling, real CLI, result parsing and snapshot reopen", flush=True)
    (out / "summary.json").write_text(json.dumps({"status": "passed", "output": str(out)}, indent=2))
    print("ALL INPUT SETTINGS CHECKS PASSED", flush=True)


if __name__ == "__main__":
    main()
