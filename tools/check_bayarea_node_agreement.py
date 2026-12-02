"""Empirical native BayArea node agreement, persisted result tables, and damaged-log checks."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import run_bayarea_convergence_benchmark as bench
from application.services.biogeographic_result_snapshot_service import BiogeographicResultSnapshotService
from application.services.result_table_service import ResultTableService
from domain.models.bayarea_config import bayarea_recommended_parameters
from infrastructure.bayarea.bayarea_output_parser import BayAreaOutputParser


def check_reader(out):
    path = out / "test_states.txt"
    header = "n\tlnL\tnode_index\tstates\n"
    good = ["2\t-2\t0\t10", "2\t-2\t2\t11", "4\t-2\t2\t00"]
    files = SimpleNamespace(area_states_path=path, area_names=["A", "B"], taxon_count=2,
                            node_index_to_clade={2: "x|y"}, chain_length=4, sample_frequency=2, burnin=0)
    path.write_text(header + "\n".join(good))
    assert len(list(BayAreaOutputParser._state_samples(files))) == 3
    for broken in (good[:-1], good + good[-1:], good[:1] + good[2:],
                   good[:2] + ["4\t-2\t2\t1?"], good[:2] + ["4\t-2\t2\t1"],
                   good[:2] + ["4\t-2\t2\t100"], good[:2] + ["4\tnan\t2\t10"]):
        path.write_text(header + "\n".join(broken))
        try:
            list(BayAreaOutputParser._state_samples(files))
        except ValueError:
            continue
        raise AssertionError("Damaged native state samples accepted")
    # Ties are sets, not a single arbitrary winner, and proportions use each
    # chain's own denominator. Here TV is 50%, not the 100% sum of differences.
    node = SimpleNamespace(raw_method_payload={"bayarea_counts_by_chain": [{"A": 2, "B": 2}, {"B": 8}],
                                               "bayarea_counts": {"A": 2, "B": 10}, "bayarea_samples": 12})
    payloads = [SimpleNamespace(display_node_id="7", clade_key="x|y")]
    tables = ResultTableService()._bayarea_node_tables(SimpleNamespace(get_node_result=lambda key: node), payloads, 2)
    assert tables[0]["rows"] == [[7, 50.0, "1 vs 2", "A, B", "B"]]


def oracle(record, matrix, ref_ids, burnin):
    info = json.loads(Path(record["manifest_path"]).read_text())
    full, kept = defaultdict(Counter), defaultdict(Counter)
    with Path(record["area_states_path"]).open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            key = info["node_index_to_clade"].get(row["node_index"])
            if key:
                full[key][row["states"]] += 1
                if int(row["n"]) >= burnin:
                    label = "".join(a for a, b in zip(info["area_names"], row["states"]) if b == "1") or "/"
                    kept[ref_ids[key]][label] += 1

    # Compare untrimmed occupancy with the engine's own annotated tree, using
    # descendant taxon names, not RASP's native node numbering, for identity.
    nhx = Path(record["nhx_path"]).read_text()
    mapping = re.search(r"(?is)\btranslate\s+(.*?);", nhx).group(1)
    taxa = {str(r["ID"]): r["Name"] for r in matrix.rows}
    tips = {token: taxa[label] for token, label in re.findall(r"(\d+)\s+(\d+)", mapping)}
    tree = re.search(r"(?im)^tree TREE1 = (.*?;)", nhx).group(1)
    tree = re.sub(r"(\d+)\[&area_pp=\{[^}]+\}\]", r"\1", tree)
    tree = re.sub(r"\)\[&area_pp=\{([^}]+)\}\]", lambda m: ")" + m[1].replace(",", "_"), tree)
    internal = [n for n in bench.Tree(tree, format=1).traverse() if not n.is_leaf()]
    assert len(internal) == len(full) == len(ref_ids)
    for n in internal:
        key = "|".join(sorted(tips[s] for s in n.get_leaf_names()))
        counts = full[key]
        actual = [sum(v for bits, v in counts.items() if bits[j] == "1") / sum(counts.values())
                  for j in range(len(info["area_names"]))]
        native = list(map(float, n.name.split("_")))
        assert len(native) == len(actual) and max(abs(a-b) for a, b in zip(native, actual)) < 1e-5, key
    return kept


def check(out, long, model):
    spec = bench.read_json(bench.DEFAULT_SPEC)
    get = lambda name: bench.resolve_input(spec, name)[0]
    tree = bench.Tree(bench.TreeReader().read_tree(str(get("tree"))), format=1)
    matrix = bench.CsvMatrixReader().read(str(get("matrix")))
    areas = bench.infer_sdiva_area_names(matrix)
    cfg = bench.BayAreaConfig.default_for_areas(areas)
    cfg.model_type = model
    for name, val in bayarea_recommended_parameters(model).items():
        setattr(cfg, name, val)
    cfg.coordinates = bench.load_coordinates(get("coordinates"), areas)
    cfg.independent_chains = cfg.parallel_chains = 4 if long else 2
    cfg.chain_length, cfg.sample_frequency = (5000000, 1000) if long else (100000, 1000)
    cfg.burnin, cfg.seed = cfg.chain_length // 10, 261130
    exe = bench.PROJECT_ROOT / "engines/bayarea/bin/bayarea.exe"
    assert bench.sha256(exe) == spec["inputs"]["sha256"]["engine"]
    service = bench.BayAreaAnalysisService(executable_path=exe, work_root=out)
    result = service.analyze(tree=tree, matrix=matrix, config=cfg, run_name=model)
    snapshot = BiogeographicResultSnapshotService()
    saved = snapshot.write(result, out / "result.json", out)
    restored = snapshot.read(saved, tree, out)
    ref_ids = {key: int(node.display_node_id) for key, node in restored.node_results.items()}
    runs = restored.model_statistics["bayarea_chain_runs"]
    expected = [oracle(r, matrix, ref_ids, cfg.burnin) for r in runs]
    tables = {t["title"]: t for t in ResultTableService().from_result(restored)["tables"]}
    per_range = {(i, s): v for i, s, *v in tables["Range probabilities by chain"]["rows"]}
    pooled = {(i, s): v for i, s, v in tables["All range probabilities"]["rows"]}
    summary = tables["Node agreement across chains"]["rows"]
    assert len(summary) == len(set(ref_ids.values()))
    for node, distance, pair, *tops in summary:
        counts = [c[node] for c in expected]
        totals = [sum(c.values()) for c in counts]
        assert set(totals) == {(cfg.chain_length - cfg.burnin) // cfg.sample_frequency + 1}
        union = set().union(*counts)
        assert set(s for i, s in per_range if i == node) == union
        assert tops == [", ".join(sorted(s for s, v in c.items() if v == max(c.values()))) for c in counts]
        for s in union:
            assert per_range[node, s] == [100 * c[s] / n for c, n in zip(counts, totals)]
            assert abs(pooled[node, s] - 100 * sum(c[s] for c in counts) / sum(totals)) < 1e-12
        dists = {(i+1, j+1): 100*(1-sum(min(counts[i][s] / totals[i], counts[j][s] / totals[j]) for s in union))
                 for i, j in combinations(range(len(totals)), 2)}
        assert abs(distance-max(dists.values())) < 1e-10 and abs(distance-dists[tuple(map(int, pair.split(" vs ")))]) < 1e-10
    assert [r[1] for r in summary] == sorted((r[1] for r in summary), reverse=True)
    if not long:
        counts = next(iter(restored.node_results.values())).raw_method_payload["bayarea_counts_by_chain"][0]
        state, n = counts.popitem()
        damaged = ResultTableService().from_result(restored)
        assert any("Chain comparisons are unavailable" in w for w in damaged["warnings"])
        assert all("by chain" not in t["title"] and "across chains" not in t["title"] for t in damaged["tables"])
        assert next(t for t in damaged["tables"] if t["title"] == "All range probabilities")["rows"] == tables["All range probabilities"]["rows"]
        counts[state] = n
        for n in restored.node_results.values():
            del n.raw_method_payload["bayarea_counts_by_chain"]
        legacy = ResultTableService().from_result(restored)["tables"]
        assert all("across chains" not in t["title"] and "by chain" not in t["title"] for t in legacy)
        assert "not saved" in legacy[0]["note"]
        later = cfg.burnin * 2
        for incomplete in ([], runs[:1]):
            restored.model_statistics["bayarea_chain_runs"] = incomplete
            try:
                service.reparse_existing_result(reference_tree=tree, result=restored, burnin=later)
            except ValueError as exc:
                assert "expected 2 chain records" in str(exc)
            else:
                raise AssertionError("A partial chain inventory was accepted")
        restored.model_statistics["bayarea_chain_runs"] = runs
        logs = [Path(r["workdir"]) / "analysis_result.log" for r in runs] + [Path(restored.analysis_log_path)]
        before = [p.read_bytes() for p in logs]
        broken = [runs[0], dict(runs[1], area_states_path=str(out / "missing_state_samples.txt"))]
        restored.model_statistics["bayarea_chain_runs"] = broken
        try:
            service.reparse_existing_result(reference_tree=tree, result=restored, burnin=later)
        except FileNotFoundError:
            assert [p.read_bytes() for p in logs] == before
        else:
            raise AssertionError("Reprocessing succeeded with a missing second chain")
        restored.model_statistics["bayarea_chain_runs"] = runs
        revised = service.reparse_existing_result(reference_tree=tree, result=restored, burnin=later)
        assert revised.model_statistics["burnin"] == later
        assert revised.model_statistics["bayarea_split_rhat"] == service._multi_chain_rhat(runs, later)
        after = [oracle(r, matrix, ref_ids, later) for r in runs]
        for key, node in revised.node_results.items():
            assert node.raw_method_payload["bayarea_counts_by_chain"] == [d[ref_ids[key]] for d in after]
    report = dict(model=model, cycles=cfg.chain_length, retained_per_chain=totals, nodes=len(ref_ids),
                  top_sets_agree=sum(len(set(row[3:])) == 1 for row in summary),
                  worst_node=summary[0], seeds=[r["seed"] for r in runs])
    (out / "checks.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--long", action="store_true")
    parser.add_argument("--model", choices=["DISTANCE_NORM", "INDEPENDENCE"], default="DISTANCE_NORM")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    check_reader(args.output)
    check(args.output.resolve(), args.long, args.model)
