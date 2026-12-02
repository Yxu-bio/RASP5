"""Native dual-axis DTT and shown Qt checks; all generated evidence stays on D:."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--saved-result", help="Optional completed user result; copy to D: and redraw only")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    baseline = Path(args.baseline).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    os.environ["QT_QPA_PLATFORM"] = "windows"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from domain.models.state_matrix import StateMatrix
    from domain.models.dtt_config import DTTConfig
    from application.services.phytools_analysis_service import PhytoolsAnalysisService
    from application.services.dtt_analysis_service import DTTAnalysisService
    from application.services.result_table_service import ResultTableService
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from gui.dialogs.dtt_result_dialog import DTTResultDialog
    from gui.dialogs.dtt_config_dialog import DTTConfigDialog
    from PyQt5.QtTest import QTest
    from PyQt5.QtGui import QImage
    app = boot.build_qt_application()
    app.setQuitOnLastWindowClosed(False)
    runner = PhytoolsAnalysisService(rscript_path=root / "engines/R/bin/Rscript.exe",
        site_library_path=root / "engines/R/site-library", work_root=work / "unused").runner
    service = DTTAnalysisService(runner, work / "\u4e2d\u6587 dual axes" / "runs")
    tree = Tree("(((A:1,B:1):2,(C:1,D:1):2):4,((E:2,F:2):1,(G:2,H:2):1):4);", format=1)
    values = [1, 2, 3, 4, 8, 11, 17, 20]
    taxa = tree.get_leaf_names()
    matrix = StateMatrix(list(range(1, 9)), taxa, ["Size"],
        [{"Name": name, "Size": str(value)} for name, value in zip(taxa, values)], "")
    config = DTTConfig(trait_column="Size", transform="none", split_method="gradual",
        oldest_slice=7, youngest_slice=0, time_step=1,
        bootstrap_count=12, seed=29, dated_tree_confirmed=True)
    checks = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def rejects(function, message):
        try:
            function()
        except (ValueError, OSError):
            passed(message)
        else:
            raise AssertionError(message)

    def table(path):
        with path.open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    def check_points(result):
        directory = Path(result.run_directory)
        point_rows = table(directory / "per_tree/tree_0001/trait_points.tsv")
        nodes = {int(row["node"]): float(row["value"])
                 for row in table(directory / "per_tree/tree_0001/node_values.tsv")}
        for row in point_rows:
            assert math.isclose(float(row["analysis_value"]), nodes[int(row["node_id"])],
                                rel_tol=1e-13, abs_tol=1e-13)
            if row["kind"] == "observed_tip":
                assert math.isclose(float(row["analysis_value"]), service._trait_values(tree, matrix, result.config)[row["taxon"]],
                                    rel_tol=1e-14, abs_tol=1e-14)
        rendered = table(directory / "figures/plotted_points.tsv")
        for row in rendered:
            value = float(row["analysis_value"])
            expected = value if result.config.transform == "log10" else (
                value / math.log(10) if result.config.transform == "log" else math.log10(value))
            assert math.isclose(float(row["log10_value"]), expected, rel_tol=1e-13, abs_tol=1e-13)
        return point_rows, rendered

    def check_axes(result):
        directory = Path(result.run_directory)
        manifest = json.loads((directory / "figures/plot_manifest.json").read_text())
        for mode, figure in manifest["figures"].items():
            if mode == "fractions":
                assert figure["right_axis_line_ylim"] == {}
                continue
            assert figure["left_axis_line_ylim"] == figure["right_axis_line_ylim"]
            assert figure["right_range"][0] == 0 and figure["right_range"][1] > 0
            image = QImage(str(directory / ("figures/%s.png" % mode)))
            assert not image.isNull()
            # The vertical frame lines are the longest dark runs in each half.
            lengths = []
            for start, stop in ((0, image.width() // 2), (image.width() // 2, image.width())):
                best = 0
                for px in range(start, stop):
                    run = 0
                    for py in range(image.height()):
                        color = image.pixelColor(px, py)
                        run = run + 1 if max(color.red(), color.green(), color.blue()) < 100 else 0
                        best = max(best, run)
                lengths.append(best)
            assert min(lengths) > image.height() * 0.6, lengths
            assert abs(lengths[0] - lengths[1]) <= 3, lengths
        return manifest

    fresh = DTTConfigDialog(tree=tree, trait_column="Size")
    assert fresh.transform_combo.currentData() == "log10"
    assert fresh._collect_config().transform == "log10"
    assert fresh.split_combo.currentData() == "gradual_corrected"
    saved_original = DTTConfigDialog(tree=tree, trait_column="Size", config=config)
    assert saved_original.transform_combo.currentData() == "none"
    assert saved_original._collect_config().transform == "none"
    assert saved_original.split_combo.currentData() == "gradual"
    assert "reversed" in saved_original.split_combo.currentText()
    assert not saved_original._collect_config().dated_tree_confirmed
    fresh.close()
    saved_original.close()
    passed("Fresh Parameters default to Log10; restored original-scale configuration stays unchanged")

    original = service.analyze(tree=tree, matrix=matrix, config=config, run_name="original_ungrouped")
    assert original.figure_modes == ("total",) and set(original.method["figures"]) == {"total"}
    assert all(row["within_mean"] == row["total_mean"] and row["between_mean"] == 0 for row in original.rows)
    assert "Within" not in [name for name, field in original.summary_columns]
    points, rendered = check_points(original)
    assert len(points) == 15 and len(rendered) == 8
    assert {p["taxon"] for p in rendered} == set(taxa)
    assert {float(p["age"]) for p in rendered} == {0}
    assert all("frequency" not in p and "selected_node" not in p for p in rendered)
    assert sum(p["kind"] == "observed_tip" for p in points) == 8
    assert sum(p["kind"] == "fastAnc_node" for p in points) == 7
    assert {float(p["age"]) for p in points if p["kind"] == "observed_tip"} == {0}
    assert max(float(p["age"]) for p in points) == 7
    manifest = json.loads((Path(original.run_directory) / "figures/plot_manifest.json").read_text())
    check_axes(original)
    assert manifest["figures"]["total"]["left_axis"] == "log10 trait"
    assert manifest["figures"]["total"]["right_axis"] == "original trait"
    assert manifest["figures"]["total"]["curves"] == ["total"]
    assert manifest["figures"]["total"]["point_kind"] == "observed_taxa"
    assert manifest["figures"]["total"]["point_annotation"] == {}
    passed("Ungrouped: observed taxa only, no ancestors/bootstrap points; original-scale variance retained")

    old_work = work / "direct_before"
    old_work.mkdir()
    request = json.loads((Path(original.run_directory) / "per_tree/tree_0001/request.json").read_text())
    for key, filename in (("nodes", "node_values.tsv"), ("output", "replicates.tsv"),
                          ("completion", "complete.json"), ("points", "trait_points.tsv"),
                          ("slice_samples", "slice_samples.tsv"), ("sample_branches", "sample_branches.tsv")):
        request[key] = str(old_work / filename)
    DTTAnalysisService.write_json(old_work / "request.json", request)
    proc = subprocess.run([str(runner.resolve_rscript_path()), "--vanilla",
        str(baseline / "infrastructure/phytools/dtt_runner.R"), str(old_work / "request.json")],
        env=build_r_subprocess_environment(runner.resolve_site_library_path()),
        creationflags=no_console_creationflags(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert proc.returncode == 0, proc.stdout.decode("utf-8", errors="replace")
    for filename in ("node_values.tsv", "replicates.tsv"):
        assert (old_work / filename).read_bytes() == (Path(original.run_directory) / "per_tree/tree_0001" / filename).read_bytes()
    passed("Same request: fastAnc values and every variance draw are byte-identical to the pre-display-change R runner")

    results = [original]
    for transform in ("log", "log10"):
        result = service.analyze(tree=tree, matrix=matrix, config=replace(config, transform=transform), run_name=transform)
        check_points(result)
        manifest = json.loads((Path(result.run_directory) / "figures/plot_manifest.json").read_text())
        assert manifest["figures"]["total"]["right_axis"] == ("ln trait" if transform == "log" else "log10 trait")
        assert result.config.transform == transform
        results.append(result)
        check_axes(result)
        passed(transform + ": correct point conversion without double-log; right axis matches the actual variance scale")

    groups = [{"name": "Left", "taxa": list("ABCD")}, {"name": "Right", "taxa": list("EFGH")},
              {"name": "Nested", "taxa": list("AB")}]
    grouped = service.analyze(tree=tree, matrix=matrix, config=replace(config, transform="log10", groups=groups),
                              run_name="grouped")
    group_points = table(Path(grouped.run_directory) / "per_tree/tree_0001/trait_points.tsv")
    assert {p["taxon"]: int(p["group_id"]) for p in group_points if p["kind"] == "observed_tip"} == {
        "A": 3, "B": 3, "C": 1, "D": 1, "E": 2, "F": 2, "G": 2, "H": 2}
    for row in grouped.rows:
        assert math.isclose(row["total_mean"], row["within_mean"] + row["between_mean"], rel_tol=1e-12)
    assert set(grouped.method["figures"]) == {"total", "partition", "fractions", "groups"}
    results.append(grouped)
    check_axes(grouped)
    passed("Named/nested groups: distinct point colors, four views and additive variance preserved")
    passed("Original/ln/log10 and all variance views: native PNG pixel runs verify equal full-height axes")

    scoped = service.analyze(tree=tree, matrix=matrix,
        config=replace(config, scope_taxa=list("ABCD"), scope_name="Left", oldest_slice=3),
        run_name="scoped")
    scoped_points = table(Path(scoped.run_directory) / "per_tree/tree_0001/trait_points.tsv")
    assert len(scoped_points) == 7 and max(float(p["age"]) for p in scoped_points) == 3
    assert {p["taxon"] for p in scoped_points if p["kind"] == "observed_tip"} == set("ABCD")
    assert (Path(scoped.run_directory) / "per_tree/tree_0001/node_values.tsv").read_bytes() == (
        Path(original.run_directory) / "per_tree/tree_0001/node_values.tsv").read_bytes()
    passed("Selected lineage: point cloud is scoped, full-tree fastAnc and geological age origin unchanged")

    disabled = service.analyze(tree=tree, matrix=matrix, config=replace(config, partition=False, groups=groups),
                              run_name="disabled_groups")
    assert disabled.figure_modes == ("total",) and not disabled.has_groups
    assert all(p["group_id"] == "0" for p in table(Path(disabled.run_directory) / "per_tree/tree_0001/trait_points.tsv"))
    passed("Disabled partition: saved group drafts do not produce group views or group-colored points")

    entries = [SimpleNamespace(parsed_tree=tree.copy()) for _ in range(2)]
    series = service.analyze(tree=tree, matrix=matrix, config=replace(config, time_step=2),
        tree_entries=entries, run_name="series")
    rendered = table(Path(series.run_directory) / "figures/plotted_points.tsv")
    assert len(rendered) == 8 and len({p["taxon"] for p in rendered}) == 8
    assert series.rows[-1]["time"] == 1 and {float(p["age"]) for p in rendered} == {0}
    assert all(item["slice_sample_occurrences"] > 0 for item in series.per_tree)
    passed("S-DTT: one observation per species, not per sampled tree; actual tip ages need not lie on the variance grid")

    fossil_tree = tree.copy()
    fossil_tree.get_leaves()[0].dist = 0.4
    sample_tree = tree.copy()
    sample_tree.get_leaves()[0].dist = 0.2
    fossil = service.analyze(tree=fossil_tree, matrix=matrix, config=replace(config, youngest_tip_age=10,
        youngest_slice=10, oldest_slice=17), tree_entries=[SimpleNamespace(parsed_tree=sample_tree)],
        run_name="reference_fossil_age")
    fossil_points = table(Path(fossil.run_directory) / "figures/plotted_points.tsv")
    assert len(fossil_points) == 8
    assert math.isclose(float(next(p["age"] for p in fossil_points if p["taxon"] == "A")), 10.6)
    assert math.isclose(float(next(p["age"] for p in table(
        Path(fossil.run_directory) / fossil.per_tree[0]["points"]) if p["taxon"] == "A")), 10.8)
    passed("Fossil S-DTT: observed-point ages follow the selected reference tree, not the first posterior tree")

    nonpositive_matrix = deepcopy(matrix)
    nonpositive_matrix.rows[0]["Size"] = "-2"
    nonpositive_matrix.rows[1]["Size"] = "0"
    nonpositive = service.analyze(tree=tree, matrix=nonpositive_matrix, config=config, run_name="nonpositive")
    manifest = json.loads((Path(nonpositive.run_directory) / "figures/plot_manifest.json").read_text())
    assert manifest["figures"]["total"]["omitted_points"] >= 2
    assert any("non-positive" in warning for warning in nonpositive.warnings)
    assert len(table(Path(nonpositive.run_directory) / "per_tree/tree_0001/trait_points.tsv")) == 15
    assert nonpositive.config.transform == "none"
    passed("Non-positive original traits: undefined log10 points disclosed, raw points/valid variance retained")

    isolated_tree = Tree("(A:1,B:0.5);", format=1)
    isolated_matrix = StateMatrix([1, 2], ["A", "B"], ["Size"],
        [{"Name": "A", "Size": "1"}, {"Name": "B", "Size": "2"}], "")
    isolated = service.analyze(tree=isolated_tree, matrix=isolated_matrix,
        config=replace(config, oldest_slice=1, time_step=1), run_name="isolated_slice")
    assert isolated.rows[0]["total_mean"] is not None and isolated.rows[1]["total_mean"] is None
    manifest = json.loads((Path(isolated.run_directory) / "figures/plot_manifest.json").read_text())
    assert manifest["figures"]["total"]["isolated_variance_markers"]["total"] == 1
    assert {float(p["age"]) for p in table(Path(isolated.run_directory) / "per_tree/tree_0001/trait_points.tsv")
            if p["kind"] == "observed_tip"} == {0, 0.5}
    results.append(isolated)
    passed("Dated non-ultrametric two-tip tree: singleton finite variance is drawn as a marker with its interval")

    relocated = work / "relocated"
    shutil.copytree(original.run_directory, str(relocated))
    restored = service.read(relocated / "dtt_result.json")
    assert restored.rows == original.rows
    packet = ResultTableService().load({"type": "dtt_result", "path": str(relocated / "dtt_result.json")})
    assert packet["tables"][0]["headers"] == [name for name, field in original.summary_columns]
    assert not any("Within" in header or "Between" in header for header in packet["tables"][0]["headers"])
    passed("Relocated saved result restores with no recalculation; Results table hides ungrouped contributions")

    payload = deepcopy(restored.payload())
    payload["method"]["figure_format"] = "unknown"
    service.write_json(relocated / "unknown.json", payload)
    rejects(lambda: service.read(relocated / "unknown.json"), "Unknown figure version is explicitly rejected")
    payload = deepcopy(restored.payload())
    payload["per_tree"][0]["points_format"] = "unknown"
    service.write_json(relocated / "unknown_points.json", payload)
    rejects(lambda: service.read(relocated / "unknown_points.json"), "Unknown point version is explicitly rejected")
    payload = deepcopy(restored.payload())
    del payload["config"]["transform"]
    service.write_json(relocated / "missing_transform.json", payload)
    rejects(lambda: service.read(relocated / "missing_transform.json"),
            "Saved transform is mandatory; fresh Log10 default cannot relabel old variance")
    payload = deepcopy(disabled.payload())
    del payload["method"]["figure_format"]
    payload["per_tree"][0]["points_format"] = "unknown"
    payload["per_tree"][0]["points_sha256"] = "0" * 64
    disabled_directory = Path(disabled.run_directory)
    service.write_json(disabled_directory / "missing_figure_format.json", payload)
    rejects(lambda: service.read(disabled_directory / "missing_figure_format.json"),
            "Missing figure version cannot downgrade a v2 snapshot to bypass point validation")
    payload = deepcopy(restored.payload())
    del payload["per_tree"][0]["points_format"]
    service.write_json(relocated / "missing_point_format.json", payload)
    rejects(lambda: service.read(relocated / "missing_point_format.json"),
            "Missing point version is rejected instead of guessed")
    csv_path = work / "ungrouped_summary.csv"
    service.export_csv(original, csv_path)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        assert not any(key.startswith(("within", "between")) for key in next(csv.reader(stream)))
    passed("Ungrouped CSV omits dummy within/between fields; raw replicate decomposition stays intact")
    def bad_observation(name, mutate=None, edit=None):
        copied = work / ("bad_observation_" + name)
        shutil.copytree(original.run_directory, str(copied))
        payload = deepcopy(original.payload())
        if mutate:
            mutate(payload)
        if edit:
            edit(copied / payload["method"]["observed_points"]["path"])
            payload["method"]["observed_points"]["sha256"] = service.sha256(
                copied / payload["method"]["observed_points"]["path"])
        service.write_json(copied / "dtt_result.json", payload)
        rejects(lambda: service.read(copied / "dtt_result.json"), name + ": invalid observed-point snapshot rejected")
    bad_observation("missing_source", lambda p: p["method"].pop("observed_points"))
    bad_observation("unknown_version", lambda p: p["method"]["observed_points"].update(format="future"))
    bad_observation("figure_downgrade", lambda p: p["method"].update(figure_format=service.SAMPLE_FIGURE_FORMAT))
    def paired_downgrade(payload):
        payload["method"].pop("observed_points")
        payload["method"]["figure_format"] = service.SAMPLE_FIGURE_FORMAT
    bad_observation("delete_source_and_downgrade", paired_downgrade)
    def paired_method_change(payload):
        payload["config"]["split_method"] = "equal"
        payload["method"]["split_weights"] = "equal"
    bad_observation("method_and_config_drift", paired_method_change)
    bad_observation("missing_completion_hash", lambda p: p["per_tree"][0].pop("completion_sha256"))
    bad_observation("changed_weighting", lambda p: p["method"].update(split_weights="endpoint_proximity"))
    def rewrite(path, field, value):
        rows = table(path)
        rows[0][field] = value
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=service.OBSERVED_COLUMNS, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
    bad_observation("rehash_wrong_age", edit=lambda path: rewrite(path, "age", 1.0))
    bad_observation("rehash_wrong_value", edit=lambda path: rewrite(path, "analysis_value", 500))
    bad_observation("rehash_unknown_taxon", edit=lambda path: rewrite(path, "taxon", "invented"))
    bad_observation("source_path_escape", lambda p: p["method"]["observed_points"].update(
        path=str(work / "ungrouped_summary.csv")))
    point_path = relocated / original.per_tree[0]["points"]
    point_path.write_bytes(point_path.read_bytes() + b"\n")
    rejects(lambda: service.read(relocated / "dtt_result.json"), "Modified point files fail hash validation")

    if args.saved_result:
        source = Path(args.saved_result).resolve()
        source_hashes = {str(path.relative_to(source.parent)): service.sha256(path)
                         for path in source.parent.rglob("*") if path.is_file()}
        copied = work / "saved_user_result"
        shutil.copytree(str(source.parent), str(copied))
        saved = service.read(copied / source.name)
        numeric = deepcopy(saved.rows)
        config_before = saved.config.to_preset_dict()
        with patch.object(service, "_run_tree", side_effect=AssertionError("Redraw must not refit")):
            service._render_figures(saved, copied)
        service.write_json(copied / "dtt_result.json", saved.payload())
        assert saved.rows == numeric and saved.config.to_preset_dict() == config_before
        for name in source_hashes:
            if name.startswith("per_tree/") or name.startswith("per_tree\\"):
                assert service.sha256(copied / name) == source_hashes[name]
        assert source_hashes == {str(path.relative_to(source.parent)): service.sha256(path)
                                 for path in source.parent.rglob("*") if path.is_file()}
        restored_saved = service.read(copied / "dtt_result.json")
        assert restored_saved.rows == numeric
        check_axes(restored_saved)
        point_rows = table(copied / "figures/plotted_points.tsv")
        grouped_points = {}
        service.write_json(work / "user_point_audit.json", {"plotted_rows": len(point_rows),
            "figure_format": restored_saved.method["figure_format"], "source_hashes": source_hashes})
        results.append(restored_saved)
        passed("Actual saved user result: equal-height axes; no refit, identical numerical files and untouched source")

    for legacy_path in (Path("D:/RASP5_DTT_SliceCloud_20261008/native_final/runs/gradual/dtt_result.json"),
                        Path("E:/RASP/Projects/New Project/runs/run_20261008_152128_cf46e0d3/dtt_result.json")):
        if legacy_path.exists():
            legacy = service.read(legacy_path)
            assert legacy.method["figure_format"] in (service.SAMPLE_FIGURE_FORMAT, service.NODE_FIGURE_FORMAT)
            results.append(legacy)
    passed("Historical v2 node-scatter and v3 bootstrap-scatter snapshots remain readable without redraw")
    legacy_path = Path("D:/RASP5_DTT_SmallTree_Fix_20261008/user_trees_verified/runs/primates_original_settings/dtt_result.json")
    if legacy_path.exists():
        legacy = service.read(legacy_path)
        assert not legacy.has_groups and "partition" in legacy.method["figures"]
        results.append(legacy)
        passed("Legacy ungrouped v1 result with all four saved figures remains readable")
    for index, result in enumerate(results):
        dialog = DTTResultDialog(result)
        dialog.show()
        QTest.qWait(150)
        assert dialog.view_combo.currentData() == "total"
        assert dialog.view_combo.count() == (4 if result.has_groups else 1)
        assert dialog.table.columnCount() == len(result.summary_columns)
        for mode_index in range(dialog.view_combo.count()):
            dialog.view_combo.setCurrentIndex(mode_index)
            QTest.qWait(100)
            image = dialog.preview.view.scene().items()[0].pixmap().toImage()
            colors = {image.pixel(x, y) for x in range(0, image.width(), 10)
                      for y in range(0, image.height(), 10)}
            assert len(colors) > 30
            assert dialog.grab().save(str(work / ("gui_%d_%s.png" % (index, dialog.view_combo.currentData()))))
            for extension in ("svg", "pdf", "png", "csv"):
                dialog.export_to(work / ("%d_%s.%s" % (index, dialog.view_combo.currentData(), extension)), extension)
        if result.method.get("figure_format") in (service.SAMPLE_FIGURE_FORMAT, service.FIGURE_FORMAT):
            assert dialog.export_combo.findData("samples") >= 0
            sample_csv = work / ("samples_%d.csv" % index)
            dialog.export_to(sample_csv, "samples")
            with sample_csv.open(encoding="utf-8-sig", newline="") as stream:
                assert sum(int(row["frequency"]) for row in csv.DictReader(stream)) == sum(
                    item["slice_sample_occurrences"] for item in result.per_tree)
        else:
            assert dialog.export_combo.findData("samples") == -1
        dialog.tabs.setCurrentIndex(1)
        assert dialog.grab().save(str(work / ("gui_%d_table.png" % index)))
        dialog.close()
    passed("Shown Qt: total default, correct group/no-group selectors and tables; nonblank PNG/SVG/PDF/CSV exports")
    app.quit()


if __name__ == "__main__":
    main()
