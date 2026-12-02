"""Compare three native Primates T1 chains with independent binary-tree quadrature.

Run check_empirical_bayestraits.py binary BASE --iterations 5050000 --burnin
50000 --frequency 10000 first. Pass BASE, a new results directory, and the
patched executable here (or use --check-existing to audit completed chains).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from check_empirical_bayestraits import BayAreaAnalysisService, SEEDS, Tree, native_log, np
from infrastructure.run_provenance import engine_sha256, write_run_provenance

STOCK_SHA = "caf64a7979e20b81db3dbfb603ce3333c0cf8b5620a518eb7629d59350a4f997"
MIXED_FLAG = "--rasp-binary-moves"


def tree_inputs(folder):
    line = next(x for x in (folder / "trait.trees").read_text().splitlines()
                if x.lower().startswith("tree "))
    tree = Tree(line.partition("=")[2].strip(), format=1)
    values = dict(x.split() for x in (folder / "trait.dat").read_text().splitlines())
    tags, labels = {}, {}
    for line in (folder / "trait.ini").read_text().splitlines():
        parts = line.split()
        if parts[:1] == ["AddTag"]:
            tags[parts[1]] = frozenset(parts[2:])
        elif parts[:1] == ["AddNode"]:
            labels[tags[parts[2]]] = parts[1] + " P(1)"
    assert set(values.values()) == {"0", "1"} and set(values) == set(tree.get_leaf_names())
    assert len(labels) == sum(not n.is_leaf() for n in tree.traverse())
    return [(n, values[n.name] if n.is_leaf() else labels[frozenset(n.get_leaf_names())])
            for n in tree.traverse("postorder")]


def evaluate(nodes, a, b):
    """Transition matrix in closed form. Native AddNode uses subtree partials."""
    total = a + b
    p1, p0 = a / total, b / total
    partial, estimates = {}, {}
    for node, label in nodes:
        if node.is_leaf():
            partial[node] = (float(label == "0"), float(label == "1"), 0.)
            continue
        u, v, scale = 1., 1., 0.
        for child in node.children:
            x, y, child_scale = partial.pop(child)
            scale = scale + child_scale
            change = -np.expm1(-total * child.dist)
            u = u * ((1 - p1 * change) * x + p1 * change * y)
            v = v * (p0 * change * x + (1 - p0 * change) * y)
        norm = u + v
        estimates[label] = v / norm
        partial[node] = (u / norm, v / norm, scale + np.log(norm))
    # Native Pis None: both root weights are 1, not 1/2.
    return partial[node][2], estimates


def integrate(nodes, order):
    points, weights = np.polynomial.legendre.leggauss(order)
    lo, hi = np.log(1e-8), np.log(100.)
    rates = np.exp(lo + (points + 1) * (hi - lo) / 2)
    # Gauss quadrature in log coordinates, density uniform in each raw rate.
    weights = weights * (hi - lo) / 2 * rates
    norm, sums = 0., {}
    for offset in range(0, order, 24):
        stop = min(offset + 24, order)
        a, b = rates[offset:stop, None], rates[None, :]
        log_lh, ps = evaluate(nodes, a, b)
        w = np.exp(log_lh) * weights[offset:stop, None] * weights[None, :]
        norm += w.sum()
        for name, values in {**ps, "q01": a, "q10": b, "Lh": log_lh}.items():
            sums[name] = sums.get(name, 0.) + np.sum(w * values)
    return {k: v / norm for k, v in sums.items()}


def launch(base, dest, exe, seed, mixed=True):
    src, dst = base / f"chain_{seed}", dest / f"chain_{seed}"
    dst.mkdir()
    for name in ("trait.trees", "trait.dat", "trait.ini"):
        shutil.copy2(src / name, dst / name)
    extra_argv = [MIXED_FLAG] if mixed else []
    write_run_provenance(dst, analysis="BayesTraits binary sampler comparison",
                         engine_paths={"bayestraits_executable": exe},
                         launch_hashes={"bayestraits_executable": engine_sha256(exe)},
                         extra={"extra_argv": extra_argv, "stdin": "trait.ini",
                                "input_sha256": {name: hashlib.sha256((dst / name).read_bytes()).hexdigest()
                                                 for name in ("trait.trees", "trait.dat", "trait.ini")}})
    with (dst / "stdout.log").open("wb") as log:
        args = [str(exe), "trait.trees", "trait.dat"] + extra_argv
        subprocess.run(args,
                       input=(dst / "trait.ini").read_bytes(), cwd=dst, stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=900)


def recorded_engine(folder, expected, flags, require_inputs=False):
    path = folder / "rasp5_provenance.json"
    if not path.is_file():
        raise ValueError("Unverified historical executable (no launch record): %s. Rerun in a new directory." % folder)
    record = json.loads(path.read_text(encoding="utf-8"))
    engines = [r for r in record["engines"] if r["role"] == "bayestraits_executable"]
    fingerprint = str(engines[0].get("sha256", "")).lower() if len(engines) == 1 else ""
    if (len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint)
            or (expected is not None and fingerprint != expected)):
        raise ValueError("Executable differs from the fingerprint recorded when this chain started: %s" % folder)
    extra = record["extra"]
    if extra.get("extra_argv", []) != flags:
        raise ValueError("Sampler flags differ from this chain's launch record: %s" % folder)
    inputs = extra.get("input_sha256", {})
    if require_inputs and set(inputs) != {"trait.ini", "trait.trees", "trait.dat"}:
        raise ValueError("Missing input fingerprints in launch record: %s" % folder)
    for name, digest in inputs.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Recorded input changed after launch: %s" % (folder / name))
    return fingerprint


def assess(chains, ref):
    calc = BayAreaAnalysisService()
    results = {}
    for name, target in ref.items():
        traces = [c[name].tolist() for c in chains]
        ds = [calc.output_parser._trace_diagnostic(t) for t in traces]
        means = [d["mean"] for d in ds]
        results[name] = dict(reference=target, means=means,
                             abs_error=abs(np.mean(means) - target),
                             rhat=calc._split_rhat(traces), ess=[d["ess_approx"] for d in ds])
    nodes = [r for k, r in results.items() if k.startswith("Node")]
    summary = dict(nodes=len(nodes), rhat_fail=sum(n["rhat"] > 1.05 for n in nodes),
                   ess_fail=sum(min(n["ess"]) < 100 for n in nodes),
                   min_node_ess=min(min(n["ess"]) for n in nodes),
                   max_node_rhat=max(n["rhat"] for n in nodes),
                   max_displayed_chain_error_pp=100 * max(abs(n["means"][0] - n["reference"]) for n in nodes),
                   max_node_probability_error_pp=100 * max(n["abs_error"] for n in nodes),
                   node85=results["Node85 P(1)"])
    return dict(summary=summary, parameters=results)


def run(base, dest, exe, existing, same_build_control=False):
    mixed_sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    if not existing:
        dest.mkdir(parents=True, exist_ok=False)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda s: launch(base, dest, exe, s), SEEDS))
    schedule = list(range(50000, 5050001, 10000))
    nodes = tree_inputs(base / f"chain_{SEEDS[0]}")
    r1, ref = integrate(nodes, 160), integrate(nodes, 240)
    err = max(abs(r1[n] - ref[n]) for n in ref if n.startswith("Node"))
    assert err < 1e-6, err
    groups = []
    identities = {}
    directories = [base, dest]
    control = dest / "same_build_standard"
    if same_build_control and not control.exists():
        control.mkdir(exist_ok=False)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda s: launch(base, control, exe, s, mixed=False), SEEDS))
    if control.is_dir():
        directories.append(control)
    for directory in directories:
        chains = []
        label = "stock" if directory == base else "mixed" if directory == dest else "same_build_standard"
        identities[label] = []
        for seed in SEEDS:
            folder = directory / f"chain_{seed}"
            identities[label].append(recorded_engine(folder, STOCK_SHA if directory == base else mixed_sha,
                                                     [MIXED_FLAG] if directory == dest else []))
            for name in ("trait.ini", "trait.dat", "trait.trees"):
                assert (folder / name).read_bytes() == (base / folder.name / name).read_bytes()
            log = folder / "trait.dat.Log.txt"
            with log.open() as f:
                header = []
                for line in f:
                    if line.startswith("Iteration\t"):
                        break
                    header.append(line)
            header = "".join(header)
            assert ("RASP binary mixed-scale v1" in header) == (directory == dest)
            assert all(f"{rate} - uniform 0.00 100.00" in header for rate in ("q01", "q10"))
            assert any(l.startswith("Base frequency (PI's):") and l.endswith("None") for l in header.splitlines())
            c = native_log(log, schedule)
            # Check against the official likelihood and every logged node across
            # low and high rates. Native q columns are rounded to six decimals.
            mask = np.minimum(c["q01"], c["q10"]) > .002
            assert mask.sum() >= 40
            log_lh, ps = evaluate(nodes, c["q01"][mask], c["q10"][mask])
            assert np.max(abs(log_lh - c["Lh"][mask])) < .002
            assert max(np.max(abs(v - c[k][mask])) for k, v in ps.items()) < .0002
            chains.append(c)
        groups.append(assess(chains, ref))
    report = dict(stock=groups[0], mixed=groups[1], seeds=SEEDS, retained=len(schedule),
                  executable_sha256=identities["mixed"][0], chain_executable_sha256=identities,
                  integration_max_change_pp=100 * err)
    if len(groups) == 3:
        report["same_build_standard"] = groups[2]
    (dest / "mixing_report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    for label, group in zip(("stock", "mixed", "same_build_standard"), groups):
        print(label, json.dumps(group["summary"]))
        print({n: group["parameters"][n] for n in ("q01", "q10", "Lh")})
    mixed = groups[1]
    assert not mixed["summary"]["ess_fail"] and not mixed["summary"]["rhat_fail"]
    assert mixed["summary"]["max_node_probability_error_pp"] < 3
    assert all(v["rhat"] < 1.05 and min(v["ess"]) >= 100 for v in mixed["parameters"].values())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "output", "executable"):
        p.add_argument(name, type=Path)
    p.add_argument("--check-existing", action="store_true")
    p.add_argument("--same-build-control", action="store_true", help="Also run the same executable without the sampler switch")
    args = p.parse_args()
    run(args.baseline.resolve(), args.output.resolve(), args.executable.resolve(), args.check_existing, args.same_build_control)
