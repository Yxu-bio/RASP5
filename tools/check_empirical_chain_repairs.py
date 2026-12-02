"""Native primate MultiState replay and BBM trace-format regressions."""
import argparse
import json
import re
from pathlib import Path
from types import SimpleNamespace

from check_empirical_bayestraits import (
    ROOT, SEEDS, BayesTraitsAnalysisService, BayesTraitsConfig, CsvMatrixReader,
    ResultTableService, Tree, TreeReader, verify,
)
from application.services.trait_result_snapshot_service import TraitResultSnapshotService
from infrastructure.mrbayes.bbm_output_parser import BBMOutputParser
from infrastructure.mrbayes.mrbayes_runner import MrBayesRunner


def check_bbm(out):
    from infrastructure.bayestraits.chain_diagnostics import compare_chains, read_chain
    cases = [([1, 1, 1, 1], "Constant trace"), ([1, 3, float("nan"), 4], "Incomplete"),
             ([], "Incomplete"), ([1, 2, 3, 4], "Review")]
    for values, status in cases:
        assert compare_chains([(range(4), {"test": [1, 1, 1, 1] if status == "Constant trace" else [1, 2, 3, 4]}),
                               (range(4), {"test": values})])[0]["status"] == status
    mixed = compare_chains([(range(4), {"q01": c}) for c in ([1]*4, [1, 2, 1, 2])])[0]
    assert mixed["status"] == "Review" and mixed["min_ess"] <= 4 and mixed["constant_chains"] == 1
    path = out / "invalid_native.Log.txt"
    path.write_text("Seed: 10\nIteration\tLh\tNode5 P(0)\tNode5 P(1)\n" +
                    "\n".join("%d\t-10\t0.5\t%s" % (i, "0.7" if i == 4 else "0.5") for i in range(1, 5)))
    sample = read_chain(path, 10, ["5"], ["0", "1"],
                        SimpleNamespace(burnin=1, iterations=4, sample_frequency=1))
    results = {r["trace"]: r for r in compare_chains([sample, sample])}
    assert all(results[k]["status"] == "Incomplete" for k in ("q01", "q10", "Node5 P(0)", "Node5 P(1)"))
    assert results["q10"]["unavailable_draws"] == 8 and results["Node5 P(0)"]["unavailable_draws"] == 2
    config = SimpleNamespace(chain_length=2, sample_frequency=1, discard_samples=0)
    files = SimpleNamespace(config=config, area_names=["A"], selected_node_ids=["12"],
                            node_records=[dict(display_node_id="12", node_index=5)])
    parser = BBMOutputParser()
    path = out / "trace.p"
    columns = ["Gen", "p(1){1@c5}", "p(0){1@c5}"]
    for pi in (False, True):
        header = columns + (["pi(0)", "pi(1)"] if pi else [])
        data = ["\t".join([str(i), ".25", ".75"] + ([".4", ".6"] if pi else [])) for i in range(3)]
        path.write_text("\n".join(["\t".join(header)] + data))
        assert parser._read_run_probabilities(path, files) == {"12": [(0.75, 0.25)]}
        assert parser._sample_accounting[str(path)]["frequency_sampled"] == pi
    for text in (path.read_text().replace("pi(0)", "pi(1)"),
                 path.read_text().replace("p(0){1@c5}", "p(0){1@c4}"),
                 path.read_text().replace(".75", "nan")):
        path.write_text(text)
        try:
            parser._read_run_probabilities(path, files)
        except ValueError:
            continue
        raise AssertionError("Accepted malformed BBM output")


def check_native_bbm(out):
    import run_bbm_legacy_case_checks as bbm
    data = ROOT / "examples/tutorials/Anolis36"
    cases = [("Psychotria", *bbm.load_inputs()),
             ("Anolis36", Tree(TreeReader().read_tree(str(data / "reference_MCC.tree")), format=1),
              CsvMatrixReader().read(str(data / "ranges_4_regions.csv")))]
    for name, tree, matrix in cases:
        builder = bbm.BBMDatasetBuilder()
        areas, rows = builder._dec_builder._collect_area_names_and_rows(matrix)
        records = builder.build_node_records(tree, builder._collect_taxon_ids(matrix, [t for t, _ in rows]))
        cfg = bbm.BBMConfig.default_for_areas(areas, node_ids=[r["display_node_id"] for r in records])
        files = builder.build(tree=tree, matrix=matrix, config=cfg, output_dir=out, run_name=name)
        files.nexus_path.write_text(bbm.inject_seed(files.nexus_path.read_text()))
        MrBayesRunner(bbm.CURRENT_ENGINE).run(files)
        result = BBMOutputParser().parse(reference_tree=tree, run_files=files)
        assert result.model_statistics["bbm_state_frequencies"] == "fixed"
        expected = {frozenset(r["constraint_taxa"]) for r in records}
        for path in files.workdir.glob("*.run*.t"):
            names, seen = {}, 0
            for line in path.read_text().splitlines():
                alias = re.fullmatch(r"\s*(\d+) (TID\d+|OG\d+)[,;]", line)
                if alias:
                    names[alias[1]] = alias[2]
                if " = [&U] " in line:
                    sampled = Tree(line.split(" = [&U] ")[1], format=1)
                    sides = {frozenset(names[x] for x in n.get_leaf_names()) for n in sampled.traverse()}
                    taxa = set(names.values())
                    assert expected <= sides | {frozenset(taxa - s) for s in sides}
                    seen += 1
            assert seen == cfg.chain_length // cfg.sample_frequency + 1
        assert len(list(files.workdir.glob("*.run*.t"))) == 2
        print(name, len(records), "nodes;", seen, "trees per run; all constraints verified", flush=True)


def run(out, long):
    out.mkdir(parents=True, exist_ok=False)
    check_bbm(out)
    check_native_bbm(out)
    data = ROOT / "examples/tutorials/corHMM_Primates"
    tree = Tree(TreeReader().read_tree(str(data / "tree.nwk")), format=1)
    matrix = CsvMatrixReader().read(str(data / "traits.csv"))
    service = BayesTraitsAnalysisService(work_root=out)
    nodes = service.dataset_builder.build_node_records(tree, {s: s for s in tree.get_leaf_names()})
    cfg = BayesTraitsConfig.default_for_columns(["T1"], [n["display_node_id"] for n in nodes])
    cfg.analysis_method, cfg.random_seed, cfg.stones = "MCMC", SEEDS[0], ""
    cfg.restrict_all = "RestrictAll 1"
    try:
        cfg.validate()
    except ValueError as exc:
        assert "no parameters to sample" in str(exc)
    else:
        raise AssertionError("Accepted a fixed-rate single-tree MCMC with no free parameters")
    cfg.restrict_all = ""
    for field, command in (("revjump_hp", "RevJumpHP"), ("hyper_prior_all", "HyperPriorAll")):
        setattr(cfg, field, command + " exponential 0 10")
        cfg.validate()
        assert getattr(cfg, field) == command + " exp 0 10"
        setattr(cfg, field, "")
    if not long:
        cfg.iterations, cfg.burnin, cfg.sample_frequency = 100000, 20000, 100
    result = service.analyze(reference_tree=tree, matrix=matrix, config=cfg, run_name="primate")
    schedule = list(range(cfg.burnin, cfg.iterations + 1, cfg.sample_frequency))
    _, report = verify("binary", tree, matrix, result, out / "primate", schedule)
    diagnostics = result.model_statistics["bayestraits_chain_diagnostics"]
    assert [c["seed"] for c in diagnostics["chains"]] == list(SEEDS)
    assert len(diagnostics["traces"]) == 2 * len(nodes) + 3
    assert all(c["retained"] == len(schedule) for c in diagnostics["chains"])
    flagged = [row["trace"] for row in diagnostics["traces"] if row["status"] == "Review"]
    assert any(name.startswith("Node") for name in flagged)
    assert any("flagged traces" in w for w in result.parse_warnings)
    snap = TraitResultSnapshotService()
    path = out / "snapshot.json"
    snap.write(result, path, out)
    restored = snap.read(path, tree, out)
    assert restored.model_statistics["bayestraits_chain_diagnostics"] == diagnostics
    table = next(t for t in ResultTableService().from_result(restored, trait=True)["tables"]
                 if t["title"] == "Chain diagnostics")
    assert len(table["rows"]) == len(diagnostics["traces"])
    assert all(not c["constant_rates_and_likelihood"] for c in diagnostics["chains"])
    by_node = next(t for t in ResultTableService().from_result(restored, trait=True)["tables"]
                   if t["title"] == "Node probabilities by chain")
    for i, record in enumerate(diagnostics["chains"]):
        header, rows = service.output_parser._read_probability_table(out / "primate" / record["log"])
        cols = {key: i for i, key in enumerate(header)}
        for trace, label, *values in by_node["rows"]:
            direct = 100 * sum(float(r[cols[trace]]) for r in rows) / len(rows)
            assert abs(direct - values[i]) < 1e-10
    del result.model_statistics["bayestraits_chain_diagnostics"]
    snap.write(result, out / "legacy_trait.json", out)
    legacy = snap.read(out / "legacy_trait.json", tree, out)
    assert any("No between-chain diagnostics" in w for w in legacy.parse_warnings)
    cfg.iterations, cfg.burnin, cfg.sample_frequency = 100000, 50000, 10000
    cfg.extra_commands = "ScaleTrees 0.1\nPriorAll uniform 0 1000"
    stalled = service.analyze(reference_tree=tree, matrix=matrix, config=cfg, run_name="primate_stalled")
    stalled_stats = stalled.model_statistics["bayestraits_chain_diagnostics"]
    assert all(c["constant_rates_and_likelihood"] for c in stalled_stats["chains"])
    assert any("chain(s): 1, 2, 3" in w for w in stalled.parse_warnings)
    cfg.independent_chains = 1
    single = service.analyze(reference_tree=tree, matrix=matrix, config=cfg, run_name="primate_stalled_single")
    assert any("did not change across retained" in w for w in single.parse_warnings)
    print(json.dumps(dict(report, flagged=len(flagged), traces=len(diagnostics["traces"])), indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--long", action="store_true")
    args = p.parse_args()
    run(args.output.resolve(), args.long)
