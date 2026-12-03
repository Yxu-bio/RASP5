"""Paired native sampler checks on two other empirical trees, plus a four-state control."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from check_empirical_bayestraits import (ROOT, BayesTraitsAnalysisService, BayesTraitsConfig,
                                        CsvMatrixReader, Tree, TreeReader, np)
from check_bayestraits_binary_moves import (MIXED_FLAG, STOCK_SHA, evaluate, integrate, launch,
                                           recorded_engine, tree_inputs)
from infrastructure.bayestraits.chain_diagnostics import compare_chains, read_chain
from infrastructure.bayestraits.binary_rate_reference import rate_reference
from infrastructure.r_runtime_environment import build_r_subprocess_environment

SEEDS = (2612021, 2612022, 2612023)
SCHEDULE = dict(iterations=5050000, burnin=50000, sample_frequency=10000)
CASES = ("butterfly_voltinism", "fish_paternal_care", "butterfly_overwintering")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def multistate_point_check(folder, states, traces):
    """Check selected saved draws, not integration over the 12-dimensional rate posterior."""
    line = next(l for l in (folder / "trait.trees").read_text().splitlines() if l.startswith("tree "))
    tree = Tree(line.split("=", 1)[1].strip(), format=1)
    obs = dict(l.split() for l in (folder / "trait.dat").read_text().splitlines())
    tags, names = {}, {}
    for words in (l.split() for l in (folder / "trait.ini").read_text().splitlines()):
        if words[:1] == ["AddTag"]:
            tags[words[1]] = frozenset(words[2:])
        elif words[:1] == ["AddNode"]:
            names[tags[words[2]]] = words[1]
    order = list(tree.traverse("postorder"))
    rate_sum = sum(np.asarray(traces["q"+a+b]) for a in states for b in states if a != b)
    steps = set([int(np.argmin(rate_sum)), int(np.argmax(rate_sum))] +
                np.linspace(0, len(rate_sum)-1, 4).astype(int).tolist())
    prob_error, likelihood_error = 0., 0.
    for k in sorted(steps):
        q = np.array([[0. if a == b else traces["q"+a+b][k] for b in states] for a in states])
        q -= np.diag(q.sum(axis=1))
        matrices = {n.dist: None for n in order if not n.is_root()}
        for d in matrices:
            # Uniformisation: exponentiate a stochastic matrix via a Poisson sum,
            # then square back to the branch duration. Independent of the engine eigensolver.
            duration = max(d, 1e-7)
            intensity = max(-np.diag(q))
            identity = np.eye(len(states))
            if intensity == 0:
                matrices[d] = identity
                continue
            squarings = max(0, int(np.ceil(np.log2(duration * intensity))))
            mu = duration * intensity / 2.**squarings
            step = identity + q/intensity
            term = np.exp(-mu)*identity
            transition = term.copy()
            for j in range(1, 22):  # mu <= 1; omitted Poisson mass < 3.5e-22.
                term = term.dot(step)*(mu/j)
                transition += term
            for _ in range(squarings):
                transition = transition.dot(transition)
            assert np.max(abs(transition.sum(axis=1)-1)) < 1e-9
            matrices[d] = transition
        partial, scale = {}, 0.
        for n in order:
            if n.is_leaf():
                partial[n] = np.array([float(obs[n.name] == s) for s in states])
                continue
            v = np.prod([matrices[c.dist].dot(partial.pop(c)) for c in n.children], axis=0)
            z = v.sum()
            assert np.isfinite(z) and z > 0
            partial[n] = v / z
            scale += np.log(z)
            tag = names[frozenset(n.get_leaf_names())]
            prob_error = max(prob_error, max(abs(traces[f"{tag} P({s})"][k] - p)
                                             for s, p in zip(states, partial[n])))
        likelihood_error = max(likelihood_error, abs(scale-traces["Lh"][k]))
    return dict(draws=len(steps), max_probability_error=prob_error, max_loglikelihood_error=likelihood_error)


def prepare(case, dest):
    butterfly = ROOT / "examples/tutorials/Butterflies48"
    if case == "fish_paternal_care":
        data = ROOT / "engines/R/site-library/phytools/data"
        sources = [data / name for name in ("bonyfish.tree.rda", "bonyfish.data.rda")]
        script = """
        a <- commandArgs(TRUE)
        .libPaths(c(a[1], .libPaths()))
        load(a[2]); load(a[3])
        s <- as.character(bonyfish.data$paternal_care)
        stopifnot(setequal(s, c("none","male")),
                  setequal(bonyfish.tree$tip.label, rownames(bonyfish.data)))
        ape::write.tree(bonyfish.tree, file="tree.nwk", digits=16)
        write.csv(data.frame(Name=rownames(bonyfish.data), paternal_care=as.integer(s=="male")),
                  "traits.csv", row.names=FALSE)
        """
        r_bin = ROOT / "engines/R/bin/x64"
        env = build_r_subprocess_environment(data.parent.parent)
        env["PATH"] = str(r_bin) + os.pathsep + env.get("PATH", "")
        subprocess.run([str(r_bin / "Rscript.exe"), "--vanilla", "-", str(data.parent.parent),
                        *map(str, sources)], input=script.encode("ascii"), cwd=str(dest), env=env, check=True)
        treefile, csvfile, trait = dest / "tree.nwk", dest / "traits.csv", "paternal_care"
    else:
        treefile, csvfile = butterfly / "reference_MCC_48.tree", butterfly / "traits_discrete.csv"
        trait = "Univoltine_recorded" if case == "butterfly_voltinism" else "Overwintering_stage"
        sources = (treefile, csvfile)
    tree = Tree(TreeReader().read_tree(str(treefile)), format=1)
    matrix = CsvMatrixReader().read(str(csvfile))
    assert sorted(tree.get_leaf_names()) == sorted(matrix.taxa_names)
    builder = BayesTraitsAnalysisService().dataset_builder
    records = builder.build_node_records(tree, {s: s for s in tree.get_leaf_names()})
    ids = [n["display_node_id"] for n in records]
    symbols = sorted(set(r[trait] for r in matrix.rows))
    assert (len(symbols), len(tree)) == ((4, 48) if case == "butterfly_overwintering"
                                        else (2, 90 if case == "fish_paternal_care" else 48))
    for seed in SEEDS:
        config = BayesTraitsConfig(trait_columns=[trait], selected_node_ids=ids, analysis_method="MCMC",
                                   stones="", random_seed=seed, **SCHEDULE)
        files = builder.build(reference_tree=tree, matrix=matrix, config=config,
                              output_dir=dest / "inputs", run_name=f"chain_{seed}")
        assert sorted(files.state_symbols) == symbols
    return dict(case=case, trait=trait, tips=len(tree), node_ids=ids, symbols=symbols,
                states=dict(Counter(r[trait] for r in matrix.rows)),
                source_sha256={p.name: digest(p) for p in sources})


def case_input_signature(prepared, actual, seed):
    """Each native run must match its reference input; seeds may differ, the model may not."""
    hashes = {n: digest(actual / n) for n in ("trait.dat", "trait.trees", "trait.ini")}
    if hashes != {n: digest(prepared / n) for n in hashes}:
        raise ValueError("Native inputs differ from the integration inputs: %s" % actual)
    commands = (actual / "trait.ini").read_text().splitlines()
    seeds = [line for line in commands if line.lower().startswith("seed ")]
    if seeds != ["Seed %d" % seed]:
        raise ValueError("Wrong seed in native commands: %s" % actual)
    hashes["commands_except_seed"] = sha256("\n".join(l for l in commands if l not in seeds).encode("utf-8")).hexdigest()
    del hashes["trait.ini"]
    return hashes


def analyze(dest, info, exes, replay):
    binary = len(info["symbols"]) == 2
    ref = None
    if binary:
        nodes = tree_inputs(dest / "inputs" / f"chain_{SEEDS[0]}")
        coarse, ref = integrate(nodes, 160), integrate(nodes, 240)
        assert all(np.isfinite(list(ref.values())))
        info["integration_delta_pp"] = 100 * max(abs(ref[k] - coarse[k]) for k in ref if k.startswith("Node"))
        assert info["integration_delta_pp"] < .001
        assert all(abs(coarse[n]/ref[n]-1) < 1e-5 for n in ("q01", "q10"))
    canonical = None
    info["methods"] = {}
    for mode, exe in exes.items():
        if mode == "mixed" and not binary:
            continue
        chains, point_checks = [], []
        fingerprint = STOCK_SHA if mode == "stock" else (None if replay else digest(exe))
        for seed in SEEDS:
            folder = dest / mode / f"chain_{seed}"
            fingerprint = recorded_engine(folder, fingerprint, [MIXED_FLAG] if mode == "mixed" else [],
                                          require_inputs=True)
            hashes = case_input_signature(dest / "inputs" / f"chain_{seed}", folder, seed)
            if canonical is not None and hashes != canonical:
                raise ValueError("Tree, observations or commands differ between runs: %s" % folder)
            canonical = hashes
            with (folder / "trait.dat.Log.txt").open() as f:
                metadata = []
                for line in f:
                    if line.startswith("Iteration\t"):
                        break
                    metadata.append(line.strip())
            assert any(l.startswith("Base frequency (PI's):") and l.endswith("None") for l in metadata)
            assert any("RASP binary mixed-scale v1" in l for l in metadata) == (mode == "mixed")
            for a in info["symbols"]:
                for b in info["symbols"]:
                    if a != b:
                        assert f"q{a}{b} - uniform 0.00 100.00" in metadata
            trace = read_chain(folder / "trait.dat.Log.txt", seed, info["node_ids"], info["symbols"],
                               BayesTraitsConfig(trait_columns=[info["trait"]], analysis_method="MCMC", **SCHEDULE))
            _, traces = trace
            assert len(trace[0]) == 501
            if binary:
                a, b = (np.asarray(traces[n]) for n in ("q01", "q10"))
                valid = np.minimum(a, b) > .002  # printed rates are rounded to six decimals
                assert valid.sum() >= 15
                ll, probs = evaluate(nodes, a[valid], b[valid])
                assert np.max(abs(ll - np.asarray(traces["Lh"])[valid])) < .005
                assert max(np.max(abs(p - np.asarray(traces[k])[valid])) for k, p in probs.items()) < .001
            else:
                point_checks.append(multistate_point_check(folder, info["symbols"], traces))
            chains.append(trace)
        diagnostics = compare_chains(chains)
        assert all(r["unavailable_draws"] == 0 for r in diagnostics)
        node_rows = [r for r in diagnostics if r["trace"].startswith("Node")]
        params = [r for r in diagnostics if not r["trace"].startswith("Node")]
        checked = [r for r in node_rows if not binary or r["trace"].endswith("P(1)")]
        summary = dict(retained_per_chain=len(chains[0][0]),
                       node_traces=dict(Counter(r["status"] for r in checked)),
                       n_nodes_with_review=len({r["trace"].split()[0] for r in checked if r["status"] == "Review"}),
                       parameter_traces=dict(Counter(r["status"] for r in params)),
                       params={r["trace"]: r["chain_means"] for r in params},
                       max_node_rhat=max((r["split_rhat"] for r in checked if r["split_rhat"] is not None), default=None),
                       min_node_ess=min((r["min_ess"] for r in checked if r["min_ess"] is not None), default=None))
        if binary:
            summary["displayed_max_error_pp"] = 100 * max(abs(r["chain_means"][0] - ref[r["trace"]]) for r in checked)
            summary["pooled_rate_relative_errors"] = {
                n: abs(float(np.mean(summary["params"][n])) / ref[n] - 1) for n in ("q01", "q10")}
            summary["reference_rate_means"] = {n: ref[n] for n in ("q01", "q10")}
            summary["reference_node_range"] = [fn(ref[r["trace"]] for r in checked) for fn in (min, max)]
            summary["reference_node_means"] = {r["trace"]: ref[r["trace"]] for r in checked}
            summary["native_rate_mean_gate_passed"] = bool(max(summary["pooled_rate_relative_errors"].values()) <= .15)
            inputs = dest / "inputs" / f"chain_{SEEDS[0]}"
            line = next(l for l in (inputs / "trait.trees").read_text().splitlines() if l.startswith("tree "))
            observations = dict(l.split() for l in (inputs / "trait.dat").read_text().splitlines())
            clades = {frozenset(node.get_leaf_names()): label for node, label in nodes if not node.is_leaf()}
            integrated = rate_reference(line.split("=", 1)[1].strip(), observations, info["symbols"],
                                        [ts for _, ts in chains], selected_clades=clades)
            assert integrated["status"] == "available", integrated
            for rate in integrated["rates"]:
                assert abs(rate["integrated_mean"]/ref[rate["rate"]]-1) < 1e-4
            ps = integrated["node_probabilities"]
            assert set(ps) == {r["trace"] for r in checked}
            summary["product_integration_max_error_pp"] = 100 * max(
                abs((v if integrated["node_state"] == "1" else 1-v) - ref[k]) for k, v in ps.items())
            assert summary["product_integration_max_error_pp"] < .001
            summary["integrated_rates"] = {k:v for k, v in integrated.items() if k != "node_probabilities"}
        else:
            summary["point_checks"] = point_checks
            assert all(c["max_probability_error"] < .001 and c["max_loglikelihood_error"] < .005 for c in point_checks)
        info["methods"][mode] = dict(summary=summary, traces=diagnostics,
                                      executable_sha256=fingerprint)
        print(info["case"], mode, {k: v for k,v in summary.items()
                                  if k not in ("reference_node_means", "params")}, flush=True)
    info["verified_analysis_inputs"] = canonical
    (dest / "report.json").write_text(json.dumps(info, indent=2, allow_nan=False), encoding="utf-8")
    if binary:
        m = info["methods"]["mixed"]["summary"]
        # Constant node traces are separately reported, not credited as passing diagnostics.
        assert m["n_nodes_with_review"] == 0 and set(m["parameter_traces"]) == {"No flag"}
        assert m["displayed_max_error_pp"] <= 3
        return m["native_rate_mean_gate_passed"]
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--cases", choices=CASES, nargs="+", default=CASES)
    p.add_argument("--check-existing", action="store_true")
    p.add_argument("--require-native-rate-means", action="store_true",
                   help="Also require uncorrected MCMC rate means within 15%% of the reference")
    args = p.parse_args()
    exe = ROOT / "engines/bayestraits/BayesTraitsV5.exe"
    exes = dict(stock=exe, mixed=exe.with_name("BayesTraitsV5-mixed.exe"))
    missed = []
    for case in args.cases:
        dest = args.output.resolve() / case
        if not args.check_existing:
            dest.mkdir(parents=True, exist_ok=True)
            if any(dest.iterdir()):
                raise ValueError("Choose a new or empty case directory: %s" % dest)
            info = prepare(case, dest)
            (dest / "case.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
            for mode, path in exes.items():
                if mode == "mixed" and len(info["symbols"]) != 2:
                    continue
                print("Sampling", case, mode, flush=True)
                (dest / mode).mkdir()
                with ThreadPoolExecutor(max_workers=3) as pool:
                    list(pool.map(lambda s: launch(dest / "inputs", dest / mode, path, s, mode == "mixed"), SEEDS))
        else:
            info = json.loads((dest / "case.json").read_text(encoding="utf-8"))
        if not analyze(dest, info, exes, args.check_existing):
            missed.append(case)
    if missed:
        print("Native MCMC rate means failed the pre-set 15% gate: " + ", ".join(missed))
        if args.require_native_rate_means:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
