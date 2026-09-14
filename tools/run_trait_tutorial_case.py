"""Reproduce trait examples and a two-chain BayesTraits case without editing a project."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--iterations", type=int, default=500000)
    parser.add_argument("--burnin", type=int, default=100000)
    parser.add_argument("--sample", type=int, default=100)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if any(work.iterdir()):
        raise ValueError("Use a new empty output directory; earlier runs are not overwritten.")
    runtime = work / "runtime"
    runtime.mkdir()
    os.environ["RASP5_DATA_HOME"] = os.environ["TEMP"] = os.environ["TMP"] = str(runtime)
    sys.path.insert(0, str(root))
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.bayestraits_analysis_service import BayesTraitsAnalysisService
    from application.services.phytools_analysis_service import PhytoolsAnalysisService
    from application.services.sphytools_analysis_service import SPhytoolsAnalysisService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from domain.models.bayestraits_config import BayesTraitsConfig
    from domain.models.phytools_config import PhytoolsConfig
    from infrastructure.io.csv_matrix_reader import CsvMatrixReader
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from tools.run_primate_bayestraits_continuous_test import _read_nexus_trees
    from types import SimpleNamespace

    data = work / "inputs"
    shutil.copytree(str(root / "data/benchmarks/primate/Trees_States"), str(data))
    tree = _read_nexus_trees(data / "Primates.tree", limit=1)[0]
    matrix = CsvMatrixReader().read(str(data / "characters.csv"))
    entries = [SimpleNamespace(parsed_tree=t) for t in _read_nexus_trees(data / "100Trees.trees", limit=3)]
    rscript = root / "engines/R/bin/Rscript.exe"
    rlib = root / "engines/R/site-library"
    phy = PhytoolsAnalysisService(rscript_path=rscript, site_library_path=rlib, work_root=work / "phytools")
    series = SPhytoolsAnalysisService(phy, work_root=work / "series")
    bayes = BayesTraitsAnalysisService(work_root=work / "bayestraits")
    snapshots = TraitResultSnapshotService()
    report = {"source": "data/benchmarks/primate/Trees_States", "full_tree_tips": len(tree),
              "iterations": args.iterations, "burnin": args.burnin, "sample_frequency": args.sample,
              "seeds": [20260914, 20260915], "runs": []}

    def save_result(name, result, started):
        path = work / (name + ".json")
        snapshots.write(result, path, project_root=work)
        report["runs"].append({"name": name, "nodes": len(getattr(result, "node_results", {})),
                               "seconds": round(time.monotonic() - started, 2),
                               "metadata": result.metadata, "snapshot": path.name})
        (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("PASS: " + name, flush=True)

    for method, column, name in (("FASTANC_CI", "Brain size species mean", "fastanc_ci"),
                                 ("ACE_ER", "Sociality", "ace_er")):
        config = PhytoolsConfig(matrix.state_columns, trait_column=column, method=method)
        started = time.monotonic()
        result = phy.analyze(tree=tree, matrix=matrix, config=config, run_name=name)
        assert len(result.node_results) == len(tree) - 1
        save_result(name, result, started)
        started = time.monotonic()
        result = series.analyze(reference_tree=tree, matrix=matrix, config=config,
                                tree_entries=entries, run_name_prefix="s_" + name, run_directory_name="s_" + name)
        assert result.effective_tree_count == 3
        save_result("s_" + name, result, started)

    # A genuine subtree preserves original lengths and observed trait values.
    candidates = [n for n in tree.traverse() if 6 <= len(n) <= 12]
    subtree = max(candidates, key=len).copy(method="deepcopy")
    subtree.dist = 0
    names = set(subtree.get_leaf_names())
    subtree.write(format=1, outfile=str(data / "bayes_subset.tree"))
    with (data / "characters.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = [r for r in reader if r["Name"] in names]
    with (data / "bayes_subset_traits.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    subset = CsvMatrixReader().read(str(data / "bayes_subset_traits.csv"))
    report["bayes_subset_taxa"] = sorted(names)
    for index, seed in enumerate(report["seeds"], 1):
        config = BayesTraitsConfig(subset.state_columns, trait_column="Brain size species mean",
            selected_trait_columns=["Brain size species mean"], model="CONTINUOUS_RANDOM_WALK",
            analysis_method="MCMC", continuous_asr=True, continuous_transform="log10",
            iterations=args.iterations, burnin=args.burnin, sample_frequency=args.sample,
            random_seed=seed, stones="")
        config.validate()
        started = time.monotonic()
        result = bayes.analyze(reference_tree=subtree, matrix=subset, config=config, run_name="chain_" + str(index))
        assert len(result.node_results) == len(subtree) - 1
        save_result("bayes_chain_" + str(index), result, started)
        run = work / "bayestraits" / ("chain_" + str(index))
        for stage, source in (("model_build", "model_build_trait.dat.Log.txt"), ("node_estimate", "trait.dat.Log.txt")):
            header, values = bayes.output_parser._read_generic_table(run / source)
            assert "Iteration" in header
            with (work / (stage + "_chain_" + str(index) + ".csv")).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(header)
                writer.writerows(values)
    diagnostic = subprocess.run([str(rscript), "--vanilla", str(root / "tools/trait_case_diagnostics.R"),
                                  str(work), str(args.burnin)],
                                 env=build_r_subprocess_environment(rlib), stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, universal_newlines=True)
    (work / "diagnostics.log").write_text(diagnostic.stdout, encoding="utf-8")
    print(diagnostic.stdout, flush=True)
    if diagnostic.returncode:
        raise RuntimeError("Diagnostics failed; see diagnostics.log. Analysis outputs have been retained.")
    report["diagnostics"] = "Calculated separately with coda; no automatic convergence claim."
    report["status"] = "completed"
    (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
