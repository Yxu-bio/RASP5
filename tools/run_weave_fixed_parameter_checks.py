"""Native fixed-Q reproducibility and fixed-evaluation safety regression checks."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--saved-fixed-project", required=True)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from ete3 import Tree
    from application.services.trait_history_service import TraitHistoryService
    from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
    from domain.models.state_matrix import StateMatrix
    from domain.models.trait_history_config import TraitHistoryConfig
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.phytools.trait_history_reader import TraitHistoryReader
    from infrastructure.biogeo_rs.cli import read_key_values
    from infrastructure.task_cancellation import CancellationToken, cancellation_scope, AnalysisCancelled
    checks = []
    def passed(name):
        checks.append(name)
        print("PASS " + name, flush=True)
    def rejects(fn, exception=ValueError):
        try:
            fn()
        except exception:
            return
        raise AssertionError("Expected rejection")
    tree = Tree("((a:1,b:1):1,(c:1,d:1):1);", format=1)
    matrix = StateMatrix([], ["a","b","c","d"], ["State"],
                         [dict(Name=k, State=v) for k,v in zip("abcd", "0101")], "")
    cfg = TraitHistoryConfig(["State"], "State", model="ARD", histories=17, threads=1, seed=17)
    Q = [[-.4,.4],[.8,-.8]]
    service = TraitHistoryService(PhytoolsRunner(ROOT/"engines/R/bin/Rscript.exe", ROOT/"engines/R/site-library"))
    serial = service.analyze(tree=tree, matrix=matrix, config=cfg, directory=out/"serial", fixed_Q=Q)
    parallel_cfg = deepcopy(cfg)
    parallel_cfg.threads = 2
    parallel = service.analyze(tree=tree, matrix=matrix, config=parallel_cfg, directory=out/"parallel", fixed_Q=Q)
    assert serial.metadata["actual_threads"] == 1 and parallel.metadata["actual_threads"] == 2
    assert serial.Q == parallel.Q == Q
    assert all(serial.sample(i) == parallel.sample(i) for i in serial.samples)
    assert serial.fit["rate_fit_log_likelihood"] is None
    passed("17 native histories identical with one/two workers across multiple shards; no rate optimization")
    TraitHistoryReader(serial.path, deep=True)
    bad = deepcopy(serial.metadata)
    bad.update(rate_matrix_mode="empirical", uncertainty="histories_conditional_on_fitted_Q")
    fake = serial.path.with_name("mislabelled.json")
    fake.write_text(json.dumps(bad), encoding="utf-8")
    rejects(lambda: TraitHistoryReader(fake))
    bad["rate_matrix_mode"] = "future"
    fake.write_text(json.dumps(bad), encoding="utf-8")
    rejects(lambda: TraitHistoryReader(fake))
    passed("Saved fixed-Q result reopens and rejects fitted/unknown provenance labels")
    token = CancellationToken()
    def cancel(done, total, message):
        if done == 0:
            token.cancel()
    try:
        with cancellation_scope(token):
            rejects(lambda: service.analyze(tree=tree, matrix=matrix, config=cfg,
                directory=out/"cancelled", fixed_Q=Q, progress_callback=cancel), AnalysisCancelled)
        assert not (out/"cancelled/trait-histories.json").exists()
    finally:
        token.close()
    passed("Cancelled fixed-Q job cannot publish a complete history set")
    source = Path(args.saved_fixed_project).resolve()
    fits = list(source.rglob("biogeo-rs-single/result/metadata.tsv"))
    assert len(fits) == 1
    project = out/"bsm-project"
    fit = project/"runs/fixed/result"
    shutil.copytree(fits[0].parent, fit)
    run = project/"runs/bsm"
    run.mkdir()
    bsm = BiogeoRSBSMService()
    def request(allow=False):
        return bsm.analyze(fitted_result=fit, samples=1, seed=29, threads=1,
                           run_directory=run, allow_fixed_evaluation=allow)
    rejects(request)
    assert not (run/"biogeo-rs-bsm").exists()
    metadata = fit/"metadata.tsv"
    original = metadata.read_text(encoding="utf-8")
    values = read_key_values(original)
    assert values["mode"] == "evaluate" and values["optimization_performed"] == "false"
    changed = original.replace("mode\tevaluate", "mode\toptimize").replace(
        "optimization_performed\tfalse", "optimization_performed\ttrue")
    changed += "optimization_converged\tfalse\noptimization_converged_starts\t0\n"
    metadata.write_text(changed, encoding="utf-8")
    rejects(lambda: request(True))
    assert not (run/"biogeo-rs-bsm").exists()
    passed("Ordinary BSM rejects evaluate-only artifacts; developer opt-in cannot admit a nonconverged optimize result")
    (out/"report.json").write_text(json.dumps(dict(status="passed", checks=checks), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
