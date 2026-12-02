"""Native R DTT checks. All generated inputs and outputs stay in --workdir on D:."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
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
    from ete3 import Tree
    from domain.models.state_matrix import StateMatrix
    from domain.models.dtt_config import DTTConfig
    from application.services.phytools_analysis_service import PhytoolsAnalysisService
    from application.services.dtt_analysis_service import DTTAnalysisService
    from infrastructure.process_launch import no_console_creationflags
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    runner = PhytoolsAnalysisService(rscript_path=root / "engines/R/bin/Rscript.exe",
        site_library_path=root / "engines/R/site-library", work_root=work / "unused").runner
    service = DTTAnalysisService(runner, work / "runs")
    tree = Tree("(((A:1,B:1):2,(C:1,D:1):2):4,((E:2,F:2):1,(G:2,H:2):1):4);", format=1)
    taxa = tree.get_leaf_names()
    values = [1, 2, 3, 4, 8, 11, 17, 20]
    matrix = StateMatrix(list(range(1,9)), taxa, ["Size"],
                         [{"Name": name, "Size": str(value)} for name, value in zip(taxa, values)], "")
    config = DTTConfig(trait_column="Size", transform="none", oldest_slice=7, youngest_slice=0, time_step=1,
                       bootstrap_count=12, seed=29, dated_tree_confirmed=True,
                       groups=[{"name": "Left", "taxa": list("ABCD")},
                               {"name": "Right", "taxa": list("EFGH")}])
    checks = []

    def passed(message):
        print("PASS: " + message, flush=True)
        checks.append(message)
        (work / "report.json").write_text(json.dumps({"checks": checks}, indent=2), encoding="utf-8")

    def rejects(function, message):
        try:
            function()
        except (ValueError, RuntimeError):
            passed(message)
        else:
            raise AssertionError(message)

    results = {}
    source = root / "runs/source_data/main_R_code/main_R_code/revised_bodysize_analyses.R"
    for mode in ("gradual", "equal", "gradual_corrected"):
        result = service.analyze(tree=tree, matrix=matrix, config=replace(config, split_method=mode), run_name=mode)
        results[mode] = result
        directory = Path(result.run_directory)
        request = directory / "per_tree/tree_0001/request.json"
        reference_script = root / "tools" / ("dtt_proximity_check.R" if mode == "gradual_corrected" else "dtt_reference_check.R")
        proc = subprocess.run([str(runner.resolve_rscript_path()), "--vanilla",
            str(reference_script), str(request), str(source)],
            env=build_r_subprocess_environment(runner.resolve_site_library_path()),
            creationflags=no_console_creationflags(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = proc.stdout.decode("utf-8", errors="replace")
        (work / (mode + "_reference.log")).write_text(text, encoding="utf-8")
        assert proc.returncode == 0, text
        passed(mode + (": independent proximity sampling and ANOVA match every replicate" if mode == "gradual_corrected" else
                       ": original deposited R function and independent ANOVA match every replicate"))
        with (directory / "per_tree/tree_0001/replicates.tsv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        for row in rows:
            assert math.isclose(float(row["total"]), float(row["within"]) + float(row["between"]), rel_tol=1e-10, abs_tol=1e-12)
            assert math.isclose(float(row["within"]), sum(float(row["within_g%d" % i]) for i in range(3)), rel_tol=1e-10, abs_tol=1e-12)
        for row in result.rows:
            assert math.isclose(row["total_mean"], row["within_mean"] + row["between_mean"], rel_tol=1e-10, abs_tol=1e-12)
            if row["total_mean"] > 0:
                assert math.isclose(row["within_fraction"] + row["between_fraction"], 1, abs_tol=1e-12)
        passed(mode + ": total = within + between, group contributions sum, fraction conservation")
        restored = service.read(directory / "dtt_result.json")
        assert restored.rows == result.rows
        passed(mode + ": completed snapshot restores without recalculation")
        import xml.etree.ElementTree as ET
        for mode_files in result.method["figures"].values():
            for extension, record in mode_files.items():
                path = directory / record["path"]
                assert path.stat().st_size > 500 and service.sha256(path) == record["sha256"]
                if extension == "svg":
                    assert ET.parse(str(path)).getroot().tag.endswith("svg")
                elif extension == "pdf":
                    assert path.read_bytes().startswith(b"%PDF-")
        passed(mode + ": all four PNG/SVG/PDF views exist with verified hashes")
    entries = [SimpleNamespace(parsed_tree=tree.copy()) for i in range(2)]
    serial = service.analyze(tree=tree, matrix=matrix, config=replace(config, threads=1), tree_entries=entries, run_name="serial")
    parallel = service.analyze(tree=tree, matrix=matrix, config=replace(config, threads=2), tree_entries=entries, run_name="parallel")
    assert serial.rows == parallel.rows and parallel.input_tree_count == 2
    assert [t["seed"] for t in parallel.per_tree] == [29, 30]
    assert [t["replicates_sha256"] for t in serial.per_tree] == [t["replicates_sha256"] for t in parallel.per_tree]
    passed("S-DTT: serial and two-worker native R results identical; per-tree seeds recorded")
    translated = dict(zip(taxa, ["B", "a", "\u00c4", "z", "b", "Z", "\u7532", "\u4e59"]))
    renamed_tree = tree.copy()
    for leaf in renamed_tree.get_leaves():
        leaf.name = translated[leaf.name]
    renamed_taxa = renamed_tree.get_leaf_names()
    renamed_matrix = StateMatrix(list(range(1, 9)), renamed_taxa, ["Size"],
        [{"Name": name, "Size": str(value)} for name, value in zip(renamed_taxa, values)], "")
    renamed_groups = [{"name": group["name"], "taxa": [translated[name] for name in group["taxa"]]}
                      for group in config.groups]
    renamed = service.analyze(tree=renamed_tree, matrix=renamed_matrix,
        config=replace(config, groups=renamed_groups),
        tree_entries=[SimpleNamespace(parsed_tree=renamed_tree.copy()) for i in range(2)],
        run_name="unicode_clade_keys")
    assert renamed.rows == parallel.rows
    passed("Mixed-case and Unicode clade keys match across Python and native R locales")
    nested = replace(config, groups=config.groups + [{"name": "Nested", "taxa": list("AB")}])
    nested_result = service.analyze(tree=tree, matrix=matrix, config=nested, run_name="nested")
    with (Path(nested_result.run_directory) / "per_tree/tree_0001/branches.csv").open(encoding="utf-8") as stream:
        mapping = {r["clade"]: int(r["group"]) for r in csv.DictReader(stream)}
    assert mapping["A"] == mapping["B"] == 3 and mapping["A|B"] == 1
    assert mapping["A|B|C|D"] == 0
    passed("Nested groups do not double count; stem branch retains parent group")
    scoped = service.analyze(tree=tree, matrix=matrix, config=replace(config, scope_taxa=list("ABCD"),
        scope_name="Left", oldest_slice=3, groups=[config.groups[0]]), run_name="scoped")
    whole_nodes = Path(results["gradual"].run_directory) / "per_tree/tree_0001/node_values.tsv"
    scope_nodes = Path(scoped.run_directory) / "per_tree/tree_0001/node_values.tsv"
    assert whole_nodes.read_bytes() == scope_nodes.read_bytes()
    assert scoped.rows[-1]["lineage_count_max"] == 4
    passed("Lineage selection keeps full-tree fastAnc estimates and original ages")
    constant = deepcopy(matrix)
    for row in constant.rows:
        row["Size"] = "4"
    flat = service.analyze(tree=tree, matrix=constant, config=config, run_name="constant")
    assert all(r["total_mean"] < 1e-25 for r in flat.rows)
    passed("Constant trait variance is effectively zero")
    gaps = service.analyze(tree=tree, matrix=matrix, config=replace(config, oldest_slice=9), run_name="empty_slices")
    assert gaps.rows[0]["total_mean"] is None and gaps.rows[0]["tree_count"] == 0
    assert gaps.rows[0]["replicate_count"] == 0
    passed("Unoccupied slices are NA, not artificial zero variance")
    for label, bad in (("unconfirmed dates", replace(config, dated_tree_confirmed=False)),
                       ("non-clade", replace(config, scope_taxa=list("AC"))),
                       ("duplicate groups", replace(config, groups=config.groups * 2))):
        rejects(lambda bad=bad: service.analyze(tree=tree, matrix=matrix, config=bad), label + " rejected")
    bad_tree = tree.copy()
    bad_tree.get_leaves()[0].dist = 0
    rejects(lambda: service.analyze(tree=bad_tree, matrix=matrix, config=config), "Zero-duration branches rejected without rescaling")
    bad_matrix = deepcopy(matrix)
    bad_matrix.rows[0]["Size"] = "NA"
    rejects(lambda: service._trait_values(tree, bad_matrix, config), "Missing trait rejected, not imputed")
    bad_matrix.rows[0]["Size"] = "0"
    rejects(lambda: service._trait_values(tree, bad_matrix, replace(config, transform="log10")), "Nonpositive log trait rejected")
    shifted = service.analyze(tree=tree, matrix=matrix,
        config=replace(config, transform="log10", youngest_tip_age=25, oldest_slice=32, youngest_slice=25),
        run_name="\u4e2d\u6587 path with spaces")
    assert shifted.rows[0]["time"] == 32 and shifted.rows[-1]["time"] == 25
    passed("Log10 transform and explicit tip-age offset; Chinese/space paths run natively")
    corrupt = work / "corrupt.json"
    payload = results["gradual"].payload()
    for key, value in (("format", "future_v9"), ("status", "running")):
        changed = dict(payload, **{key: value})
        service.write_json(corrupt, changed)
        rejects(lambda: service.read(corrupt), "Unknown/incomplete snapshot " + key + " rejected")
    payload = deepcopy(payload)
    payload["rows"][0]["total_mean"] += 1
    service.write_json(corrupt, payload)
    rejects(lambda: service.read(corrupt), "Broken variance identity rejected on restore")
    rejects(lambda: replace(config, bootstrap_count=1.5).validate(), "Fractional repeat count rejected")
    duplicate = deepcopy(matrix)
    duplicate.rows.append(duplicate.rows[0])
    rejects(lambda: service._trait_values(tree, duplicate, config), "Ambiguous duplicate matrix taxon rejected")
    altered = Tree("(((A:1,E:1):2,(C:1,D:1):2):4,((B:2,F:2):1,(G:2,H:2):1):4);", format=1)
    rejects(lambda: service.analyze(tree=tree, matrix=matrix, config=config,
            tree_entries=[SimpleNamespace(parsed_tree=altered)]), "Non-monophyletic S-DTT group rejected, not expanded")
    summary = deepcopy(results["gradual"].per_tree)
    for entry in summary:
        for row in entry["slices"]:
            row["replicates_per_size"] = 100000
            row["lineages"] = 10000
    rejects(lambda: service._summarize(Path(results["gradual"].run_directory), summary,
            service.time_grid(config), results["gradual"].method["groups"]), "Pooled draw memory guard rejects excessive allocation")
    def balanced(names):
        if len(names) == 1:
            return names[0] + ":1"
        middle = len(names) // 2
        return "(" + balanced(names[:middle]) + "," + balanced(names[middle:]) + "):1"
    large_taxa = ["T%02d" % i for i in range(32)]
    large_tree = Tree(balanced(large_taxa) + ";", format=1)
    large_matrix = StateMatrix(list(range(32)), large_taxa, ["Size"],
                               [{"Name": name, "Size": str(i + 1)} for i, name in enumerate(large_taxa)], "")
    excessive = replace(config, bootstrap_count=100000, oldest_slice=0.1, youngest_slice=0,
                        time_step=0.1, groups=[])
    try:
        service.analyze(tree=large_tree, matrix=large_matrix, config=excessive, run_name="native_memory_guard")
    except RuntimeError as exc:
        assert "draw limit" in str(exc), str(exc)
        passed("Native R draw memory guard fails explicitly before matrix allocation")
    else:
        raise AssertionError("Native memory guard did not run")
    print("DTT checks completed: %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
