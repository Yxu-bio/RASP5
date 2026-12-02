"""Re-run two empirical single-tree ASRs and audit the tables against native logs."""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.bootstrap import ApplicationBootstrap

ApplicationBootstrap().inject_vendor_packages()
import numpy as np
from ete3 import Tree
from application.services.bayarea_analysis_service import BayAreaAnalysisService
from application.services.bayestraits_analysis_service import BayesTraitsAnalysisService
from application.services.result_table_service import ResultTableService
from domain.models.bayestraits_config import BayesTraitsConfig
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.tree_reader import TreeReader

CASES = {
    "binary": ("corHMM_Primates", "tree.nwk", "traits.csv", "T1"),
    "continuous": ("Anolis36", "reference_MCC.tree", "traits_continuous.csv", "Log_SVL"),
}
SEEDS = (2611301, 2611302, 2611303)


def native_log(path, schedule):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle, delimiter="\t")
        header = next(row for row in rows if row and row[0].strip() == "Iteration")
        samples = [row for row in rows if row and row[0].strip().isdigit()]
    iterations = [int(row[0]) for row in samples]
    if iterations != schedule:
        raise ValueError("MCMC sample generations differ from the request: " + str(path))
    return {name.strip(): np.asarray([float(row[i]) for row in samples])
            for i, name in enumerate(header) if name and name.strip() not in ("DepV", "IndV")}


def verify(kind, tree, matrix, result, folder, schedule):
    native = native_log(folder / "trait.dat.Log.txt", schedule)
    root = "|".join(sorted(tree.get_leaf_names()))
    clades = {"|".join(sorted(n.get_leaf_names())) for n in tree.traverse() if not n.is_leaf()}
    assert set(result.node_results) == clades
    tables = ResultTableService().from_result(result, trait=True)["tables"]
    by_id = {str(n.display_node_id): key for key, n in result.node_results.items()}
    expected_ids = {str(len(tree) + i): "|".join(sorted(n.get_leaf_names()))
                    for i, n in enumerate((n for n in tree.traverse("postorder") if not n.is_leaf()), 1)}
    assert by_id == expected_ids
    taxa = dict(zip(map(str, matrix.ids), matrix.taxa_names))
    commands = (folder / ("trait.ini" if kind == "binary" else "trait_estimate_nodes.ini")).read_text()
    tags, mapped = {}, {}
    for parts in (line.split() for line in commands.splitlines() if line.strip()):
        if parts[0] == "AddTag":
            tags[parts[1]] = "|".join(sorted(taxa[s] for s in parts[2:]))
        elif parts[0] in ("AddNode", "AddMRCA"):
            prefix = "Node" if kind == "binary" else "RASP_NODE_"
            assert parts[1].startswith(prefix)
            mapped[parts[1][len(prefix):]] = tags[parts[2]]
    assert mapped == {i: key for i, key in expected_ids.items() if kind == "binary" or key != root}
    discrepancies = []
    checks = {}
    if kind == "binary":
        table = next(t for t in tables if t["title"] == "All state probabilities")
        got = {(str(i), s): p for i, s, p in table["rows"]}
        assert len(got) == len(table["rows"]) == 2 * len(clades)
        for i in by_id:
            values = [native["Node%s P(%s)" % (i, state)] for state in ("0", "1")]
            assert min(v.min() for v in values) >= 0 and max(v.max() for v in values) <= 1
            assert np.max(np.abs(values[0] + values[1] - 1)) < 1e-5
            for state, v in zip(("0", "1"), values):
                discrepancies.append(abs(got[i, state] - 100 * np.mean(v)))
            checks["node " + i] = values[1]
        for n in ("Lh", "q01", "q10"):
            checks[n] = native[n]
    else:
        build = native_log(folder / "model_build_trait.dat.Log.txt", schedule)
        table = next(t for t in tables if t["title"] == "Node estimates")
        assert len(table["rows"]) == len(clades)
        assert {str(r[0]) for r in table["rows"]} == set(by_id)
        for i, median, lo, hi in table["rows"]:
            i = str(i)
            v = build["Alpha 1"] if by_id[i] == root else native["Est RASP_NODE_%s - 1" % i]
            discrepancies.extend(abs(np.percentile(v, [50, 2.5, 97.5]) - [median, lo, hi]))
            checks["node " + i] = v
        checks["build Lh"] = build["Lh"]
        checks["node stage Lh"] = native["Lh"]
        checks["build Sigma^2 1"] = build["Sigma^2 1"]
    assert np.isfinite(discrepancies).all() and all(np.isfinite(x).all() for x in checks.values())
    delta = max(discrepancies)
    assert delta <= (1e-4 if kind == "binary" else 1e-10), delta
    return checks, {"table_max_abs_error": delta, "internal_nodes": len(clades),
                    "root_id": result.node_results[root].display_node_id,
                    "samples": len(native["Iteration"]), "warnings": result.parse_warnings}


def run(kind, out, iterations, burnin, frequency):
    case, tree_file, matrix_file, column = CASES[kind]
    folder = ROOT / "examples" / "tutorials" / case
    tr, mat = folder / tree_file, folder / matrix_file
    tree = Tree(TreeReader().read_tree(str(tr)), format=1)
    matrix = CsvMatrixReader().read(str(mat))
    assert sorted(matrix.taxa_names) == sorted(tree.get_leaf_names())
    exe = ROOT / "engines/bayestraits/BayesTraitsV5.exe"
    service = BayesTraitsAnalysisService(executable_path=exe, work_root=out)
    ids = service.dataset_builder.build_node_records(tree, {s: s for s in tree.get_leaf_names()})
    traces, records = [], []
    for seed in SEEDS:
        name = "chain_%d" % seed
        config = BayesTraitsConfig(
            trait_columns=[column], trait_column=column, selected_trait_columns=[column],
            model="MULTISTATE" if kind == "binary" else "CONTINUOUS_RANDOM_WALK",
            analysis_method="MCMC", continuous_asr=(kind == "continuous"),
            selected_node_ids=[n["display_node_id"] for n in ids], stones="",
            random_seed=seed, iterations=iterations, sample_frequency=frequency, burnin=burnin)
        result = service.analyze(reference_tree=tree, matrix=matrix, config=config, run_name=name)
        series, record = verify(kind, tree, matrix, result, out / name,
                                list(range(burnin, iterations + 1, frequency)))
        traces.append(series)
        records.append(record)
        print(kind, seed, record, flush=True)
    calculator = BayAreaAnalysisService()
    diagnostics = {}
    for key in traces[0]:
        chains = [trace[key].tolist() for trace in traces]
        diag = [calculator.output_parser._trace_diagnostic(c) for c in chains]
        diagnostics[key] = {
            "means": [d["mean"] for d in diag], "split_rhat": calculator._split_rhat(chains),
            "ess_per_chain": [d["ess_approx"] for d in diag],
            "constant_chain": any(min(c) == max(c) for c in chains),
        }
    report = {"case": case, "seeds": SEEDS, "iterations": iterations, "burnin": burnin,
              "frequency": frequency, "input_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                                 for p in (tr, mat, exe)},
              "checks": records, "diagnostics": diagnostics}
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case", choices=sorted(CASES))
    cli.add_argument("output", type=Path, help="New output directory")
    cli.add_argument("--iterations", type=int, default=100000)
    cli.add_argument("--burnin", type=int, default=20000)
    cli.add_argument("--frequency", type=int, default=100)
    args = cli.parse_args()
    if not (0 < args.frequency <= args.burnin < args.iterations
            and args.burnin % args.frequency == args.iterations % args.frequency == 0):
        cli.error("Use multiples of the sampling interval for burn-in and iterations.")
    args.output.mkdir(parents=True, exist_ok=False)
    run(args.case, args.output.resolve(), args.iterations, args.burnin, args.frequency)
