"""Test retained rate sampling on the verified 90-tip binary fish case, without refitting a different model."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import shutil
import subprocess

from check_bayestraits_binary_moves import MIXED_FLAG, integrate, recorded_engine, tree_inputs
from check_bayestraits_external_cases import ROOT, SEEDS, SCHEDULE, digest
from domain.models.bayestraits_config import BayesTraitsConfig
from infrastructure.bayestraits.chain_diagnostics import read_chain
from infrastructure.run_provenance import write_run_provenance
import numpy as np


def load(folder, seed, frequency):
    cfg = BayesTraitsConfig(trait_columns=["care"], analysis_method="MCMC",
                            **dict(SCHEDULE, sample_frequency=frequency))
    steps, traces = read_chain(folder / "trait.dat.Log.txt", seed, [], ["0", "1"], cfg)
    return np.asarray(steps), np.asarray([traces[k] for k in ("q01", "q10", "Lh")])


def run(case, dest, exe, interval, replay):
    if not 0 < interval < 10000 or 10000 % interval:
        raise ValueError("Interval must be a positive divisor of 10000 smaller than 10000.")
    info = json.loads((case / "case.json").read_text())
    assert (info["case"], info["tips"]) == ("fish_paternal_care", 90)
    dirs = [case / "mixed" / ("chain_%d" % s) for s in SEEDS]
    fingerprint = recorded_engine(dirs[0], None, [MIXED_FLAG], require_inputs=True) if replay else digest(exe)
    for src in dirs:
        recorded_engine(src, fingerprint, [MIXED_FLAG], require_inputs=True)
    assert all(len({digest(src / name) for src in dirs}) == 1 for name in ("trait.trees", "trait.dat"))
    original_max = max(float(np.max(load(src, seed, 10000)[1][:2].sum(axis=0))) for seed, src in zip(SEEDS, dirs))
    if not replay:
        dest.mkdir(parents=True, exist_ok=False)

    def sample(seed, src):
        dst = dest / ("chain_%d" % seed)
        lines = (src / "trait.ini").read_text().splitlines()
        controls = [l for l in lines if l.strip() and not l.startswith(("AddTag ", "AddNode "))]
        assert controls == ["1", "2", "Seed %d" % seed, "Sample 10000", "Iterations 5050000", "BurnIn 50000", "run"]
        commands = "\n".join("Sample %d" % interval if l == "Sample 10000" else l for l in controls) + "\n"
        if not replay:
            dst.mkdir()
            for name in ("trait.dat", "trait.trees"):
                shutil.copyfile(src / name, dst / name)
            (dst / "trait.ini").write_text(commands)
            write_run_provenance(dst, analysis="BayesTraits rate recording interval check",
                                 engine_paths={"bayestraits_executable": exe},
                                 launch_hashes={"bayestraits_executable": fingerprint},
                                 extra={"extra_argv": [MIXED_FLAG], "stdin": "trait.ini",
                                        "input_sha256": {n: digest(dst / n) for n in ("trait.dat", "trait.trees", "trait.ini")}})
            with (dst / "stdout.log").open("wb") as stream:
                subprocess.run([str(exe), "trait.trees", "trait.dat", MIXED_FLAG], cwd=dst,
                               input=commands.encode("ascii"), stdout=stream, stderr=subprocess.STDOUT,
                               check=True, timeout=1200)
        recorded_engine(dst, fingerprint, [MIXED_FLAG], require_inputs=True)
        assert all(digest(src / n) == digest(dst / n) for n in ("trait.dat", "trait.trees"))
        assert (dst / "trait.ini").read_text() == commands
        old_steps, old = load(src, seed, 10000)
        steps, values = load(dst, seed, interval)
        retained = np.isin(steps, old_steps)
        thinned = values[:, retained]
        assert np.array_equal(steps[retained], old_steps)
        assert len(old_steps) == 501 and len(steps) == (5050000-50000)//interval+1
        assert np.isfinite(values).all() and np.isfinite(old).all()
        match = np.all(thinned == old, axis=0)
        speeds = values[:2].sum(axis=0)
        stats = {"seed": seed, "matching_original_rows": int(np.sum(match)), "original_rows": len(old_steps),
                 "dense_max_total_rate": float(np.max(speeds)), "dense_above_original_max": int(np.sum(speeds > original_max)),
                 "dense_rows": len(steps), "original_means": np.mean(old[:2], axis=1).tolist(),
                 "thinned_means": np.mean(thinned[:2], axis=1).tolist(), "dense_means": np.mean(values[:2], axis=1).tolist()}
        print(json.dumps(stats), flush=True)
        return stats

    with ThreadPoolExecutor(max_workers=len(SEEDS)) as pool:
        stats = list(pool.map(sample, SEEDS, dirs))
    nodes = tree_inputs(dirs[0])
    estimates = [[v[n] for n in ("q01", "q10")] for v in (integrate(nodes, 160), integrate(nodes, 240))]
    assert np.allclose(*estimates, rtol=1e-5, atol=0)
    target = np.array(estimates[-1])
    worst = max(float(np.max(np.abs(np.array(row["dense_means"])/target-1))) for row in stats)
    report = {"integrated_q01_q10": target.tolist(), "chains": stats, "interval": interval, "original_max_total_rate": original_max,
              "worst_chain_relative_error": worst, "all_chains_within_15_percent": worst <= .15,
              "all_shared_draws_match_original": all(r["matching_original_rows"] == r["original_rows"] for r in stats)}
    (dest / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    if not report["all_shared_draws_match_original"]:
        raise ValueError("The common rate and likelihood draws differ: this is not the same-trajectory comparison.")
    print("Integrated means:", target, "largest single-chain relative error:", worst, flush=True)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path, help="fish_paternal_care directory from check_bayestraits_external_cases.py")
    p.add_argument("output", type=Path)
    p.add_argument("--interval", type=int, default=100)
    p.add_argument("--check-existing", action="store_true")
    args = p.parse_args()
    run(args.case.resolve(), args.output.resolve(), ROOT / "engines/bayestraits/BayesTraitsV5-mixed.exe",
        args.interval, args.check_existing)
