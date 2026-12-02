"""Real native progress, parallel aggregation and unchanged DTT sampling checks."""
import argparse
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import os
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--baseline-script", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use an isolated D: test directory.")
    runtime = work / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from application.services.dtt_analysis_service import DTTAnalysisService as Service
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from domain.models.dtt_config import DTTConfig
    from domain.models.state_matrix import StateMatrix
    runner = PhytoolsRunner(root / "engines/R/bin/Rscript.exe", root / "engines/R/site-library")
    service = Service(runner, work / "runs")
    tree = Tree("(((A:1,B:1):2,(C:1,D:1):2):4,((E:2,F:2):1,(G:2,H:2):1):4);", format=1)
    taxa = tree.get_leaf_names()
    matrix = StateMatrix(list(range(1, 9)), taxa, ["Size"],
        [{"Name": t, "Size": value} for t, value in zip(taxa, [1, 2, 3, 4, 8, 11, 17, 20])], "")
    config = DTTConfig(trait_column="Size", transform="log10", oldest_slice=7, youngest_slice=0,
        time_step=0.5, bootstrap_count=120, seed=29, dated_tree_confirmed=True,
        groups=[dict(name="Left", taxa=list("ABCD")), dict(name="Right", taxa=list("EFGH"))])
    checks = []
    def passed(message):
        checks.append(message)
        print("PASS: " + message, flush=True)
        Service.write_json(work / "report.json", dict(checks=checks))
    sidecar = work / "probe.tsv"
    valid = b"rasp5_dtt_progress_v1\t2\t15\t100\t120\n"
    sidecar.write_bytes(valid + b"rasp5_dtt_progress_v1\t3")
    assert Service._read_slice_progress(sidecar, 15) == (2, 100, 120)
    for bad in (valid.replace(b"v1", b"v9"), valid.replace(b"\t15\t", b"\t16\t"),
                b"rasp5_dtt_progress_v1\t2\t15\t121\t120\n", b"partial"):
        sidecar.write_bytes(bad)
        assert Service._read_slice_progress(sidecar, 15) is None
    assert Service._read_slice_progress(work / "missing.tsv", 15) is None
    passed("Only complete, versioned and bounded native progress records are accepted")
    events = []
    def progress(done, total, message):
        assert total == 0 or 0 <= done <= total == 1000
        events.append((done, total, message))
    current = service.analyze(tree=tree, matrix=matrix, config=config,
                              run_name="current", progress_callback=progress)
    ratios = [done for done, total, message in events if total]
    assert ratios == sorted(ratios) and ratios[-1] == 1000 and any(0 < d < 1000 for d in ratios), events
    assert [message for done, total, message in events if not total] == [
        "Preparing DTT inputs and ancestral estimates", "Summarizing DTT variance and intervals",
        "Validating DTT outputs and rendering figures", "Saving DTT results"]
    Service.write_json(work / "native_progress.json", events)
    passed("Real single-tree progress arrives during sampling, followed by explicit summary/render/save phases")
    frozen = Service(runner, work / "runs")
    frozen.SCRIPT = Path(args.baseline_script).resolve()
    previous = frozen.analyze(tree=tree, matrix=matrix, config=config, run_name="before")
    assert previous.rows == current.rows
    for name in ("replicates.tsv", "node_values.tsv", "trait_points.tsv", "slice_samples.tsv", "sample_branches.tsv"):
        a = Path(previous.run_directory) / "per_tree/tree_0001" / name
        b = Path(current.run_directory) / "per_tree/tree_0001" / name
        assert a.read_bytes() == b.read_bytes(), name
    passed("Pre-change and new native runners produce byte-identical draws, endpoints, nodes and summary values")
    entries = [SimpleNamespace(parsed_tree=tree), SimpleNamespace(parsed_tree=tree.copy())]
    events.clear()
    parallel = service.analyze(tree=tree, matrix=matrix, config=replace(config, threads=2),
        tree_entries=entries, run_name="parallel", progress_callback=progress)
    ratios = [done for done, total, message in events if total]
    assert ratios == sorted(ratios) and ratios[-1] == 1000 and any(0 < d < 1000 for d in ratios)
    assert any("2/2 trees complete" in message for done, total, message in events)
    assert Service.read(Path(parallel.run_directory) / "dtt_result.json").rows == parallel.rows
    Service.write_json(work / "parallel_progress.json", events)
    passed("Real two-worker S-DTT progress aggregates monotonically and completed results restore")


if __name__ == "__main__":
    main()
