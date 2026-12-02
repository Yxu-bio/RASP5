"""Focused baseline protocol checks and optional offline native-run verification."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"tools"))
from infrastructure.phytools.trait_history_reader import validate_fixed_Q, TraitHistoryReader
from weave_baseline_protocol import contract, fixed_geographic_table
from weave_forward import load_design, save
from run_weave_epoch_experiment import ROUTES, scores, read_receipt


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected ValueError")


def verify_suite(path):
    from check_weave_epoch_experiment import verify
    from infrastructure.biogeo_rs.cli import read_key_values
    from app.bootstrap import ApplicationBootstrap
    boot = ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    report = read_receipt(path/"suite.json", "rasp5-weave-simple-baseline-suite-v1")
    native, truths = [], {}
    for cell in report["cells"]:
        assert cell["exit_code"] == 0
        base = path/cell["name"]
        checked = verify(base)
        mode = cell["contract"]["parameter_mode"]
        if mode == "known":
            assert checked["totals"]["native_refits"] == 0
        else:
            assert checked["totals"]["native_fixed_evaluations"] == 0
        q = cell["contract"]["Q"]
        observed_count = 0
        for record in cell["records"]:
            truth = json.loads((base/"forward"/("sample-%06d" % record["replicate"])/"truth.json").read_text(encoding="utf-8"))
            key = (cell["contract"]["multiplier"], record["replicate"])
            if key in truths:
                assert truth == truths[key], "Known/refit cells did not use the same generating dataset"
            truths[key] = truth
            rec = json.loads((base/record["reconstruction_report"]).read_text(encoding="utf-8"))
            assert rec["parameter_mode"] == mode
            if rec["status"] == "ineligible_monomorphic":
                continue
            assert rec["status"] == "complete" and record["audit_status"] == "complete"
            effective = rec["geographic_fit"]
            if mode == "known":
                assert effective["optimization_converged"] is None and effective["optimization_performed"] is False
                assert rec["fixed_geographic_rates"] == cell["contract"]["geographic_rates"]
            else:
                assert effective["optimization_converged"] is True
            directory = base/Path(record["reconstruction_report"]).parent
            requests = list(directory.rglob("biogeo-rs-single/analysis.tsv"))
            assert len(requests) == 1
            request = read_key_values(requests[0].read_text(encoding="utf-8"))
            assert request["mode"] == ("evaluate" if mode == "known" else "optimize")
            assert request["root_prior"] == "equal" and request["include_null_range"] == "false"
            assert request["min_branch_length"] == "0.0"
            audit = base/Path(record["audit"]).parent
            manifests = list(audit.rglob("trait-histories.json"))
            assert len(manifests) == report["inner"]+1
            for manifest in manifests:
                reader = TraitHistoryReader(manifest, deep=True)
                assert reader.config.root_prior == "equal" and reader.config.model == "ARD"
                req = json.loads(reader.local("request.json").read_text(encoding="utf-8"))
                if mode == "known":
                    assert reader.Q == q == req["fixed_Q"]
                    assert reader.metadata["rate_matrix_mode"] == "fixed_developer"
                    assert reader.fit["rate_fit_log_likelihood"] is None
                else:
                    assert "fixed_Q" not in req and reader.metadata["rate_matrix_mode"] == "empirical"
            observed_count += 1
        native.append(dict(cell=cell["name"], verified=checked["totals"], actual_outer_pipelines=observed_count))
    return native


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--suite")
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    checks = []
    def passed(name):
        checks.append(name)
        print("PASS " + name, flush=True)
    Q = [[-.5,.5],[.2,-.2]]
    assert validate_fixed_Q(Q) == Q
    for bad in (None, [[0,0],[0,0]], [[-.5,.5]], [[-.5,.5],[.2,-.1]],
                [[-.5,.5],[-.2,.2]], [[float("nan"),.5],[.2,-.2]], [[True,False],[.2,-.2]]):
        rejects(lambda: validate_fixed_Q(bad))
    passed("Known-Q dimensions, finiteness, signs, row sums and boolean rejection")
    cfg = load_design(ROOT/"tools/weave_forward_designs/constant-equal-null.json")
    for mode in ("known", "refit"):
        for m, tail in ((1.,"upper"),(1.,"lower"),(3.,"upper"),(.3,"lower")):
            cfg["trait_multipliers"][1] = m
            assert contract(cfg, mode, tail)["tail"] == tail
            if m != 1:
                rejects(lambda: contract(cfg, mode, "lower" if tail == "upper" else "upper"))
    for field, value in (("periods", cfg["periods"]*2), ("root_trait", [1.,0.]),
                         ("root_range", [{"bits":1,"probability":1.}]), ("include_null_range", True), ("model", "DECJ")):
        bad = deepcopy(cfg)
        bad[field] = value
        rejects(lambda: contract(bad,"known","lower"))
    bad = deepcopy(cfg)
    bad["periods"][0]["dispersal"][0][1] = .01
    rejects(lambda: contract(bad,"refit","lower"))
    passed("Prespecified tails and simple-model/root/period restrictions")
    table = "biogeo-parameter-table-v1\nname\tmode\tvalue\tmin\tmax\ttransform\texpression\nd\tfree\t0.01\t0\t5\tlog\t\ne\tfree\t0.01\t0\t5\tlog\t\nj\tfixed\t0\t0\t3\tidentity\t\ny\tlinked\t\t0\t3\tidentity\t3-j\n"
    fixed = fixed_geographic_table(table, cfg)
    assert "d\tfixed\t0.2" in fixed and "e\tfixed\t0.1" in fixed and "y\tlinked\t" in fixed
    rejects(lambda: fixed_geographic_table(table.replace("j\tfixed", "j\tfree"), cfg))
    passed("Fixed rates preserve engine bounds and linked expressions; unknown free parameters rejected")
    obs = {route:dict(summary=dict(S=-1.)) for route in ROUTES}
    records = [dict(routes={route:dict(summary=dict(S=0.)) for route in ROUTES}) for _ in range(19)]
    for route in ROUTES:
        assert scores(obs,records,19,"lower")[route]["score"] == .05
        assert scores(obs,records,19,"lower")[route]["trigger_5pct"]
        assert scores(obs,records,19,"upper")[route]["score"] == 1.
    records[0]["routes"] = obs
    assert scores(obs,records,19,"lower")[ROUTES[0]]["score"] == .1
    records[0]["routes"].pop(ROUTES[-1])
    assert scores(obs,records,19,"lower")[ROUTES[-1]]["status"] == "unavailable"
    assert scores(obs,records,20,"lower")[ROUTES[0]]["status"] == "unavailable"
    rejects(lambda: scores(obs,records,19,"auto"))
    passed("Lower/upper exact ranks, inclusive ties, B=19 threshold and incomplete exclusion")
    native = verify_suite(Path(args.suite).resolve()) if args.suite else []
    if native:
        passed("Native fixed/refit requests, complete histories, reopened results, forward replay and independent ranks")
    save(output/"report.json", dict(status="passed", checks=checks, native=native))


if __name__ == "__main__":
    main()
