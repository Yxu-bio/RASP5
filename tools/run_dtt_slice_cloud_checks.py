"""Audit actual native DTT endpoint selections; generated evidence stays on D:."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--runs", required=True, help="Completed run_dtt_checks.py native runs directory")
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    work.mkdir(parents=True, exist_ok=True)
    runtime = work / "runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from application.services.phytools_analysis_service import PhytoolsAnalysisService
    from domain.models.state_matrix import StateMatrix
    from dataclasses import replace
    from types import SimpleNamespace
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from ete3 import Tree
    checks = []

    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        Service.write_json(work / "report.json", {"checks": checks})

    def table(path):
        with Path(path).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    # Instrument the exact pre-change runner, not the new frequency counter.
    # Individual selections are recorded without RNG calls or changing statistics.
    reference = (Path(args.baseline) / "infrastructure/phytools/dtt_runner.R").read_text(encoding="utf-8")
    anchor = "    observed <- values[as.character(selected)]"
    assert reference.count(anchor) == 1 and "endpoint_counts" not in reference
    reference = reference.replace("set.seed(request$seed)",
        'audit <- file(request$audit, "w", encoding="UTF-8")\n'
        'writeLines("time\\tsample_size\\treplicate\\tbranch_id\\tselected_node\\tgroup_id\\tanalysis_value", audit)\n'
        "set.seed(request$seed)")
    reference = reference.replace(anchor, anchor + """
    write.table(data.frame(time=formatC(rep(time, b), digits=17, format="g"),
      sample_size=b, replicate=replicate, branch_id=crossed[boot], selected_node=selected,
      group_id=groups[crossed[boot]], analysis_value=formatC(as.numeric(observed), digits=17, format="g")),
      audit, sep="\\t", quote=FALSE, row.names=FALSE, col.names=FALSE)
""")
    reference += "\nclose(audit)\n"
    script = work / "individual_reference.R"
    script.write_text(reference, encoding="utf-8")
    runs = Path(args.runs)
    for mode in ("gradual", "equal"):
        result = Service.read(runs / mode / "dtt_result.json")
        native = Path(result.run_directory) / "per_tree/tree_0001"
        direct = work / ("direct_" + mode)
        direct.mkdir()
        request = json.loads((native / "request.json").read_text(encoding="utf-8"))
        for key, filename in (("nodes", "node_values.tsv"), ("points", "trait_points.tsv"),
                              ("output", "replicates.tsv"), ("completion", "complete.json")):
            request[key] = str(direct / filename)
        request["audit"] = str(direct / "individual_selections.tsv")
        Service.write_json(direct / "request.json", request)
        process = subprocess.run([str(root / "engines/R/bin/Rscript.exe"), "--vanilla",
            str(script), str(direct / "request.json")],
            env=build_r_subprocess_environment(root / "engines/R/site-library"),
            creationflags=no_console_creationflags(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (direct / "engine.log").write_bytes(process.stdout)
        assert process.returncode == 0, process.stdout.decode("utf-8", errors="replace")
        for filename in ("node_values.tsv", "replicates.tsv", "trait_points.tsv"):
            assert (native / filename).read_bytes() == (direct / filename).read_bytes()
        actual = table(native / "slice_samples.tsv")
        selections = table(direct / "individual_selections.tsv")

        def key(row):
            return (float(row["time"]), int(row["branch_id"]), int(row["selected_node"]),
                    int(row["group_id"]), float(row["analysis_value"]))

        assert Counter(key(row) for row in selections) == Counter(
            {key(row): int(row["frequency"]) for row in actual})
        passed(mode + ": every frequency equals independently recorded pre-change selections; RNG/statistic bytes unchanged")
        draws = defaultdict(list)
        for row in selections:
            draws[(float(row["time"]), int(row["sample_size"]), int(row["replicate"]))].append(row)
        for row in table(native / "replicates.tsv"):
            selected = draws[(float(row["time"]), int(row["sample_size"]), int(row["replicate"]))]
            values = [float(item["analysis_value"]) for item in selected]
            mean = sum(values) / len(values)
            total = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
            groups = defaultdict(list)
            for item in selected:
                groups[int(item["group_id"])].append(float(item["analysis_value"]))
            within = sum(sum((value - sum(g) / len(g)) ** 2 for value in g) for g in groups.values()) / (len(values) - 1)
            between = sum(len(g) * (sum(g) / len(g) - mean) ** 2 for g in groups.values()) / (len(values) - 1)
            for field, value in (("total", total), ("within", within), ("between", between)):
                assert math.isclose(float(row[field]), value, rel_tol=1e-11, abs_tol=1e-11)
        passed(mode + ": saved selections independently reconstruct every total/within/between variance draw")
        plotted = table(Path(result.run_directory) / "figures/plotted_points.tsv")
        if result.method["figure_format"] == Service.FIGURE_FORMAT:
            assert len(plotted) == len({p["taxon"] for p in plotted})
            assert all("frequency" not in p and "selected_node" not in p for p in plotted)
            assert result.method["point_plot"]["kind"] == "observed_taxa"
            passed(mode + ": bootstrap audit frequencies remain separate from the once-per-taxon observation layer")
            continue
        shown = table(Path(result.run_directory) / "figures/displayed_samples.tsv")
        by_position = Counter()
        for row in plotted:
            by_position[(float(row["time"]), float(row["log10_value"]), int(row["group_id"]))] += int(row["frequency"])
        assert by_position == Counter({(float(row["time"]), float(row["log10_value"]),
            int(row["group_id"])): int(row["frequency"]) for row in shown})
        totals = Counter()
        for row in shown:
            totals[float(row["time"])] += int(row["frequency"])
        for row in shown:
            assert math.isclose(float(row["relative_frequency"]),
                int(row["frequency"]) / totals[float(row["time"])], rel_tol=1e-13, abs_tol=1e-13)
        assert all(time in Service.time_grid(result.config) for time, value, group in by_position)
        assert len({value for time, value, group in by_position if time == 6}) > 1
        assert sum(totals.values()) == result.per_tree[0]["slice_sample_occurrences"]
        assert len(selections) > len(actual) and totals[0] > result.per_tree[0]["slices"][-1]["lineages"]
        passed(mode + ": display combination preserves distribution/frequencies; early slice has branch samples, repeats are not lineages")

    serial = Service.read(runs / "serial/dtt_result.json")
    parallel = Service.read(runs / "parallel/dtt_result.json")
    for field in ("slice_samples_sha256", "sample_branches_sha256", "slice_sample_occurrences"):
        assert [item[field] for item in serial.per_tree] == [item[field] for item in parallel.per_tree]
    passed("S-DTT serial/two-worker sample clouds and branch dictionaries are identical")

    original = Service.read(runs / "gradual/dtt_result.json")
    def reject_case(name, mutate=None, edit=None, source=original):
        directory = work / ("reject_" + name)
        shutil.copytree(source.run_directory, str(directory))
        payload = deepcopy(source.payload())
        if mutate:
            mutate(payload)
        if edit:
            item = payload["per_tree"][0]
            path = directory / item["slice_samples"]
            rows = table(path)
            edit(rows)
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
                writer.writeheader()
                writer.writerows(rows)
            item["slice_samples_sha256"] = Service.sha256(path)
        Service.write_json(directory / "dtt_result.json", payload)
        try:
            Service.read(directory / "dtt_result.json")
        except ValueError:
            passed("Reject " + name)
        else:
            raise AssertionError("Accepted invalid result: " + name)

    reject_case("unknown_sample_format", lambda p: p["per_tree"][0].update(slice_samples_format="unknown"))
    reject_case("missing_sample_path", lambda p: p["per_tree"][0].pop("slice_samples"))
    reject_case("missing_branch_mapping", lambda p: p["per_tree"][0].pop("sample_branches"))
    reject_case("wrong_sample_hash", lambda p: p["per_tree"][0].update(slice_samples_sha256="0" * 64))
    reject_case("wrong_branch_hash", lambda p: p["per_tree"][0].update(sample_branches_sha256="0" * 64))
    reject_case("wrong_total", lambda p: p["per_tree"][0].update(slice_sample_occurrences=1))
    reject_case("rehashed_wrong_frequency", edit=lambda rows: rows[0].update(frequency=str(int(rows[0]["frequency"]) + 1)))
    reject_case("rehashed_wrong_time", edit=lambda rows: rows[0].update(time="100"))
    reject_case("rehashed_wrong_value", edit=lambda rows: rows[0].update(analysis_value="999"))
    reject_case("rehashed_wrong_node", edit=lambda rows: rows[0].update(selected_node="999"))
    reject_case("rehashed_wrong_group", edit=lambda rows: rows[0].update(group_id="999"))
    reject_case("rehashed_duplicate", edit=lambda rows: rows.append(dict(rows[0])))
    reject_case("rehashed_unknown_columns", edit=lambda rows: [row.update(unknown="1") for row in rows])
    reject_case("legacy_downgrade", lambda p: p["method"].update(figure_format=Service.NODE_FIGURE_FORMAT))
    reject_case("missing_figure_format", lambda p: p["method"].pop("figure_format"))
    reject_case("mixed_tree_markers", lambda p: p["per_tree"][0].pop("slice_samples_format"), source=serial)
    tree = Tree("(((A:1,B:1):2,(C:1,D:1):2):4,((E:2,F:2):1,(G:2,H:2):1):4);", format=1)
    shorter = tree.copy()
    for node in shorter.traverse():
        node.dist *= 0.1
    names = tree.get_leaf_names()
    matrix = StateMatrix(list(range(1, 9)), names, ["Size"],
        [{"Name": name, "Size": str(index + 1)} for index, name in enumerate(names)], "")
    service = Service(PhytoolsAnalysisService(rscript_path=root / "engines/R/bin/Rscript.exe",
        site_library_path=root / "engines/R/site-library", work_root=work / "unused").runner, work / "runs")
    empty = service.analyze(tree=tree, matrix=matrix, config=replace(original.config, oldest_slice=7,
        youngest_slice=6, time_step=0.25, threads=2),
        tree_entries=[SimpleNamespace(parsed_tree=t) for t in (tree, shorter)], run_name="one_empty_tree")
    assert empty.per_tree[1]["slice_samples_rows"] == empty.per_tree[1]["slice_sample_occurrences"] == 0
    assert empty.input_tree_count == 2 and all(row["tree_count"] == 1 for row in empty.rows)
    assert Service.read(Path(empty.run_directory) / "dtt_result.json").rows == empty.rows
    passed("S-DTT tree with no samples is retained, contributes NA and does not break native plotting/reopening")
    negative_matrix = deepcopy(matrix)
    for index, row in enumerate(negative_matrix.rows):
        row["Size"] = str(-index - 1)
    negative = service.analyze(tree=tree, matrix=negative_matrix,
        config=replace(original.config, groups=[], partition=False, transform="none"), run_name="all_nonpositive")
    manifest = json.loads((Path(negative.run_directory) / "figures/plot_manifest.json").read_text(encoding="utf-8"))
    figure = manifest["figures"]["total"]
    assert figure["plotted_points"] == 0
    assert figure["omitted_points"] == (negative.method["point_plot"]["omitted_observations"]
        if negative.method["figure_format"] == Service.FIGURE_FORMAT else negative.per_tree[0]["slice_sample_occurrences"])
    assert figure["point_annotation"] == "No log10 trait points in this window"
    assert all(row["total_mean"] is not None for row in negative.rows)
    assert Service.read(Path(negative.run_directory) / "dtt_result.json").rows == negative.rows
    passed("All non-positive samples: only one empty-state annotation; full frequencies, valid variance and reopening preserved")
    with patch.object(Service, "MAX_SAMPLE_ROWS", 1):
        try:
            Service.validate_sample_cloud_limit([tree], original.config)
        except ValueError:
            passed("Excessive point clouds are rejected before native launch, never silently thinned")
        else:
            raise AssertionError("Missing cloud size guard")
    with patch("application.services.dtt_analysis_service.check_cancelled", side_effect=RuntimeError("cancel_probe")):
        try:
            Service._validate_slice_samples(Path(original.run_directory), original.per_tree[0],
                original.config, len(original.method["groups"]))
        except RuntimeError as exc:
            assert str(exc) == "cancel_probe"
            passed("Sample validation observes task cancellation")
        else:
            raise AssertionError("Cancellation ignored")


if __name__ == "__main__":
    main()
